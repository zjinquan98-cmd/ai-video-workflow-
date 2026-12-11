#!/usr/bin/env python3
"""Deterministic workflow contract router for seven-module artifact handoffs.

This engine validates module envelopes and checks catalog-declared handoff
requirements. It does not execute creative skills or call generation services.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from tools.validate_artifact import SCHEMAS, validate
from tools.m01_bundle_validator import validate_m01_bundle
from tools.m02_bundle_validator import validate_m02_bundle
from tools.m03_bundle_validator import validate_m03_bundle
from tools.m04_bundle_validator import validate_m04_bundle
from tools.m05_bundle_validator import validate_m05_bundle
from tools.m06_bundle_validator import validate_m06_bundle
from tools.m07_bundle_validator import validate_m07_bundle

ROOT = Path(__file__).resolve().parents[1]


class WorkflowError(ValueError):
    pass


class WorkflowEngine:
    def __init__(self, root: Path = ROOT):
        self.root = Path(root)
        self.catalog = json.loads(
            (self.root / "contracts/module-catalog.json").read_text(encoding="utf-8")
        )
        self.modules = {item["module_id"]: item for item in self.catalog["modules"]}

    def validate_envelope(self, envelope: dict[str, Any]) -> list[str]:
        errors = validate("module_envelope", envelope)
        if errors:
            return errors

        module_id = envelope["module_id"]
        module = self.modules.get(module_id)
        if module is None:
            return [f"module_id {module_id!r} is not registered"]

        declared = set(module["produces"])
        seen: set[str] = set()
        for index, artifact in enumerate(envelope.get("artifacts", [])):
            artifact_type = artifact["artifact_type"]
            if artifact_type not in declared:
                errors.append(
                    f"artifacts[{index}] type {artifact_type!r} is not declared "
                    f"as an output of {module_id}"
                )
            if artifact["source_module_id"] != module_id:
                errors.append(
                    f"artifacts[{index}] source_module_id must match envelope module_id {module_id}"
                )
            if artifact["source_task_id"] != envelope["task_id"]:
                errors.append(
                    f"artifacts[{index}] source_task_id must match envelope task_id "
                    f"{envelope['task_id']}"
                )
            artifact_id = artifact["artifact_id"]
            if artifact_id in seen:
                errors.append(f"duplicate artifact_id {artifact_id!r}")
            seen.add(artifact_id)
        return errors

    def check_handoff(
        self,
        producer_envelope: dict[str, Any],
        consumer_module_id: str,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        errors = self.validate_envelope(producer_envelope)
        if errors:
            raise WorkflowError("producer envelope invalid: " + "; ".join(errors))

        producer_id = producer_envelope["module_id"]
        if consumer_module_id not in self.modules:
            raise WorkflowError(f"unknown consumer module {consumer_module_id!r}")

        matching = [
            edge for edge in self.catalog["handoffs"]
            if edge["from"] == producer_id and edge["to"] == consumer_module_id
        ]
        if not matching:
            raise WorkflowError(f"no catalog handoff is declared from {producer_id} to {consumer_module_id}")
        if producer_envelope["status"] != "PASS":
            raise WorkflowError(
                f"handoff blocked: producer status is {producer_envelope['status']}, not PASS"
            )

        if context is not None and not isinstance(context, dict):
            raise WorkflowError("handoff context must be a JSON object")
        context = context if context is not None else {}
        for edge in matching:
            condition_id = edge.get("condition_id")
            if condition_id is not None and context.get(condition_id) is not True:
                raise WorkflowError(
                    f"conditional handoff {producer_id} -> {consumer_module_id} blocked: "
                    f"context must explicitly set {condition_id}=true"
                )

        required = {
            artifact_type
            for edge in matching
            for artifact_type in edge["required_artifact_types"]
        }
        supplied = {
            artifact["artifact_type"]
            for artifact in producer_envelope.get("artifacts", [])
        }
        missing = sorted(required - supplied)
        if missing:
            raise WorkflowError("handoff missing required artifact types: " + ", ".join(missing))

        return {
            "status": "PASS",
            "producer_module_id": producer_id,
            "consumer_module_id": consumer_module_id,
            "contract_version": self.catalog["contract_version"],
            "required_artifact_types": sorted(required),
            "provided_artifact_types": sorted(required & supplied),
            "conditions_satisfied": {
                edge["condition_id"]: True
                for edge in matching if edge.get("condition_id") is not None
            },
            "message": "Catalog-declared handoff requirements are satisfied.",
            "scope": "Envelope, explicit handoff conditions, and artifact-type routing only; downstream module execution is not performed.",
        }

    def _validate_artifact_contents(
        self, envelope: dict[str, Any]
    ) -> dict[str, Any]:
        """Read repository-relative JSON payloads and validate known schemas."""
        schema_results: list[str] = []
        structure_only: list[str] = []
        binary_integrity_only: list[str] = []
        text_content_only: list[str] = []
        m01_payloads: dict[str, dict[str, Any]] = {}
        m02_payloads: dict[str, dict[str, Any]] = {}
        m02_input_payloads: dict[str, dict[str, Any]] = {}
        m02_input_records: dict[str, dict[str, Any]] = {}
        m03_shot_specs: list[dict[str, Any]] = []
        m03_payloads: dict[str, dict[str, Any]] = {}
        m03_input_payloads: dict[str, dict[str, Any]] = {}
        m03_input_records: dict[str, dict[str, Any]] = {}
        m04_payloads: dict[str, dict[str, Any]] = {}
        m04_input_records: dict[str, dict[str, Any]] = {}
        m05_payloads: dict[str, dict[str, Any]] = {}
        m05_artifact_records: dict[str, dict[str, Any]] = {}
        m06_payloads: dict[str, dict[str, Any]] = {}
        m06_artifact_records: dict[str, dict[str, Any]] = {}
        m07_payloads: dict[str, dict[str, Any]] = {}
        m07_defects: list[dict[str, Any]] = []
        m07_input_records: dict[str, dict[str, Any]] = {}
        root = self.root.resolve()
        schema_paths = self.catalog.get("artifact_schemas", {})
        schema_names = {
            Path(schema_path).name: schema_name
            for schema_name, schema_path in SCHEMAS.items()
        }
        artifact_records = list(envelope.get("artifacts", []))
        if envelope.get("module_id") in {"M02", "M03", "M04", "M05", "M06", "M07"}:
            # M02-M06 acceptance is cross-module: include immutable upstream
            # input references as well as this module's outputs.
            artifact_records = list(envelope.get("input_artifacts", [])) + artifact_records
        for artifact in artifact_records:
            artifact_id = artifact["artifact_id"]
            raw_ref = artifact["content_ref"]
            relative = Path(raw_ref)
            if relative.is_absolute() or not relative.parts or ".." in relative.parts:
                raise WorkflowError(
                    f"artifact {artifact_id} has unsafe repository-relative content_ref {raw_ref!r}"
                )
            candidate = (root / relative).resolve()
            if not candidate.is_relative_to(root) or not candidate.is_file():
                raise WorkflowError(
                    f"artifact {artifact_id} content_ref does not resolve to a file inside repository root: {raw_ref}"
                )
            expected_hash = artifact.get("sha256")
            if expected_hash:
                digest = hashlib.sha256()
                try:
                    with candidate.open("rb") as content_file:
                        for chunk in iter(lambda: content_file.read(1024 * 1024), b""):
                            digest.update(chunk)
                except OSError as exc:
                    raise WorkflowError(
                        f"artifact {artifact_id} content_ref cannot be read: {exc}"
                    ) from exc
                if digest.hexdigest().lower() != expected_hash.lower():
                    raise WorkflowError(f"artifact {artifact_id} sha256 does not match content_ref bytes")
            schema_path = schema_paths.get(artifact["artifact_type"])
            media_type = artifact.get("media_type", "").lower()
            is_text = media_type.startswith("text/") or candidate.suffix.lower() in {".txt", ".md", ".yaml", ".yml", ".csv"}
            # An explicit text media type takes precedence over a catalog schema mapping:
            # some deliverables (for example, creator-facing Markdown notes) are text artifacts,
            # not JSON instances of the machine-readable contract.
            is_json = (
                media_type == "application/json"
                or media_type.endswith("+json")
                or candidate.suffix.lower() == ".json"
                or (bool(schema_path) and not is_text)
            )
            if envelope.get("module_id") == "M04" and artifact in envelope.get("input_artifacts", []):
                m04_input_records[artifact["artifact_id"]] = {
                    **artifact, "_candidate_path": candidate, "_sha256": expected_hash
                }
            if envelope.get("module_id") == "M05":
                m05_artifact_records[artifact["artifact_type"]] = {
                    **artifact, "_candidate_path": candidate, "_sha256": expected_hash
                }
            if envelope.get("module_id") == "M06":
                m06_artifact_records[artifact["artifact_type"]] = {
                    **artifact, "_candidate_path": candidate, "_sha256": expected_hash
                }
            if envelope.get("module_id") == "M07" and artifact in envelope.get("input_artifacts", []):
                artifact_type = artifact["artifact_type"]
                if artifact_type in m07_input_records:
                    raise WorkflowError(f"M07 input_artifacts contains duplicate artifact_type {artifact_type!r}")
                m07_input_records[artifact_type] = {
                    **artifact, "_candidate_path": candidate, "_sha256": expected_hash
                }
            if not is_json and is_text:
                try:
                    text_payload = candidate.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError) as exc:
                    raise WorkflowError(
                        f"artifact {artifact_id} content_ref is not readable UTF-8 text: {exc}"
                    ) from exc
                if not text_payload.strip():
                    raise WorkflowError(f"artifact {artifact_id} text content is empty")
                text_content_only.append(artifact_id)
                continue
            if not is_json:
                binary_integrity_only.append(artifact_id)
                continue
            try:
                payload = json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise WorkflowError(
                    f"artifact {artifact_id} content_ref is not readable UTF-8 JSON: {exc}"
                ) from exc
            if not isinstance(payload, dict):
                raise WorkflowError(f"artifact {artifact_id} payload root must be a JSON object")
            payload_project = payload.get("project_id")
            if payload_project is not None and payload_project != envelope["project_id"]:
                raise WorkflowError(
                    f"artifact {artifact_id} payload project_id does not match producer envelope"
                )
            if schema_path:
                artifact_type = artifact["artifact_type"]
                # Prefer the canonical artifact type as the validator key. The catalog may
                # intentionally use a public alias (shot_list) for a differently named schema
                # (shot_spec), so retain a filename fallback for those explicit aliases.
                schema_name = "shot_spec" if artifact_type == "shot_list" else artifact_type
                if schema_name not in SCHEMAS:
                    schema_name = schema_names.get(Path(schema_path).name)
                if not schema_name:
                    raise WorkflowError(
                        f"artifact {artifact_id} references an unregistered schema {schema_path}"
                    )
                errors = validate(schema_name, payload)
                if errors:
                    raise WorkflowError(
                        f"artifact {artifact_id} fails {schema_name} validation: "
                        + "; ".join(errors)
                    )
                schema_results.append(artifact_id)
                if envelope.get("module_id") == "M01" and artifact["artifact_type"] in {
                    "story_concept", "narrative_outline", "scene_breakdown",
                    "character_motivation_map", "dialogue_script", "causal_chain", "narrative_constraints",
                }:
                    m01_payloads[artifact["artifact_type"]] = payload
                if envelope.get("module_id") == "M02" and artifact["artifact_type"] in {
                    "character_bible", "character_continuity_sheet", "prop_state_ledger",
                    "voice_identity_spec", "character_continuity_sequence",
                }:
                    m02_payloads[artifact["artifact_type"]] = payload
                if envelope.get("module_id") == "M02" and artifact["artifact_type"] in {
                    "character_motivation_map", "scene_breakdown", "narrative_constraints",
                }:
                    m02_input_payloads[artifact["artifact_type"]] = payload
                    m02_input_records[artifact["artifact_type"]] = artifact
                if envelope.get("module_id") == "M03" and artifact["artifact_type"] in {
                    "scene_breakdown", "character_bible",
                }:
                    m03_input_payloads[artifact["artifact_type"]] = payload
                    m03_input_records[artifact["artifact_type"]] = artifact
                if envelope.get("module_id") == "M03":
                    if artifact["artifact_type"] == "shot_list":
                        m03_shot_specs.append(payload)
                    elif artifact["artifact_type"] in {
                        "camera_plan", "lighting_plan", "spatial_continuity_map", "shot_spatial_sequence",
                    }:
                        m03_payloads[artifact["artifact_type"]] = payload
                if envelope.get("module_id") == "M04" and artifact["artifact_type"] in {
                    "video_prompt_package", "timed_shot_instruction",
                    "generation_constraints", "model_compatibility_report",
                }:
                    m04_payloads[artifact["artifact_type"]] = payload
                if envelope.get("module_id") == "M05" and artifact["artifact_type"] in {
                    "dialogue_script", "voice_identity_spec", "timed_shot_instruction",
                    "dialogue_track_plan", "audio_cue_sheet", "sync_reference_set", "audio_mix_spec",
                }:
                    m05_payloads[artifact["artifact_type"]] = payload
                if envelope.get("module_id") == "M06" and artifact["artifact_type"] in {
                    "edit_decision_list", "edit_timeline", "cross_shot_continuity_sequence",
                    "continuity_sequence", "sync_report", "export_manifest",
                    "audio_cue_sheet", "sync_reference_set", "audio_mix_spec",
                }:
                    m06_payloads[artifact["artifact_type"]] = payload
                if envelope.get("module_id") == "M07":
                    if artifact["artifact_type"] == "defect_record":
                        m07_defects.append(payload)
                    elif artifact["artifact_type"] in {
                        "test_report", "evidence_bundle", "release_decision",
                    }:
                        m07_payloads[artifact["artifact_type"]] = payload
            else:
                structure_only.append(artifact_id)
        m01_bundle_status = None
        if envelope.get("module_id") == "M01":
            required_m01 = {
                "story_concept", "narrative_outline", "scene_breakdown",
                "character_motivation_map", "dialogue_script", "causal_chain", "narrative_constraints",
            }
            missing_m01 = sorted(required_m01 - set(m01_payloads))
            if missing_m01:
                raise WorkflowError(
                    "M01 content verification requires all seven structured payloads: "
                    + ", ".join(missing_m01)
                )
            bundle_errors = validate_m01_bundle(
                m01_payloads["story_concept"],
                m01_payloads["narrative_outline"],
                m01_payloads["scene_breakdown"],
                m01_payloads["character_motivation_map"],
                m01_payloads["dialogue_script"],
                m01_payloads["causal_chain"],
                m01_payloads["narrative_constraints"],
            )
            if bundle_errors:
                raise WorkflowError("M01 cross-artifact acceptance failed: " + "; ".join(bundle_errors))
            m01_bundle_status = "PASS"
        m02_bundle_status = None
        if envelope.get("module_id") == "M02":
            required_m02 = {
                "character_bible", "character_continuity_sheet", "prop_state_ledger",
                "voice_identity_spec", "character_continuity_sequence",
            }
            required_m02_inputs = {"character_motivation_map", "scene_breakdown", "narrative_constraints"}
            missing_m02 = sorted(required_m02 - set(m02_payloads))
            missing_m02_inputs = sorted(required_m02_inputs - set(m02_input_payloads))
            missing_m02.extend("input:" + name for name in missing_m02_inputs)
            if missing_m02:
                raise WorkflowError(
                    "M02 content verification requires all five structured payloads: "
                    + ", ".join(missing_m02)
                )
            for artifact_type, expected_source in (
                ("character_motivation_map", "M01"),
                ("scene_breakdown", "M01"),
                ("narrative_constraints", "M01"),
            ):
                actual_source = m02_input_records[artifact_type].get("source_module_id")
                if actual_source != expected_source:
                    raise WorkflowError(
                        f"M02 input {artifact_type} must originate from {expected_source}; got {actual_source!r}"
                    )
            bundle_errors = validate_m02_bundle(
                m02_payloads["character_bible"],
                m02_payloads["character_continuity_sheet"],
                m02_payloads["prop_state_ledger"],
                m02_payloads["voice_identity_spec"],
                m02_payloads["character_continuity_sequence"],
                character_motivation_map=m02_input_payloads["character_motivation_map"],
                scene_breakdown=m02_input_payloads["scene_breakdown"],
            )
            if bundle_errors:
                raise WorkflowError("M02 cross-artifact acceptance failed: " + "; ".join(bundle_errors))
            m02_bundle_status = "PASS"
        m03_bundle_status = None
        if envelope.get("module_id") == "M03":
            required_m03 = {
                "camera_plan", "lighting_plan", "spatial_continuity_map", "shot_spatial_sequence",
            }
            missing_m03 = sorted(required_m03 - set(m03_payloads))
            if not m03_shot_specs or missing_m03:
                missing = sorted(set(missing_m03) | ({"shot_list"} if not m03_shot_specs else set()))
                raise WorkflowError(
                    "M03 content verification requires shot specs and all four design payloads: "
                    + ", ".join(missing)
                )
            for artifact_type, expected_source in (
                ("scene_breakdown", "M01"),
                ("character_bible", "M02"),
            ):
                if artifact_type in m03_input_records:
                    actual_source = m03_input_records[artifact_type].get("source_module_id")
                    if actual_source != expected_source:
                        raise WorkflowError(
                            f"M03 input {artifact_type} must originate from {expected_source}; got {actual_source!r}"
                        )
            producer_by_type = {
                artifact_type: module["module_id"]
                for module in self.catalog["modules"]
                for artifact_type in module["produces"]
            }
            for record in envelope.get("input_artifacts", []):
                artifact_type = record["artifact_type"]
                expected_source = producer_by_type.get(artifact_type)
                if expected_source and record.get("source_module_id") != expected_source:
                    raise WorkflowError(
                        f"M03 input {artifact_type} must originate from {expected_source}; "
                        f"got {record.get('source_module_id')!r}"
                    )
            bundle_errors = validate_m03_bundle(
                m03_shot_specs,
                m03_payloads["camera_plan"],
                m03_payloads["lighting_plan"],
                m03_payloads["spatial_continuity_map"],
                m03_payloads["shot_spatial_sequence"],
                scene_breakdown=m03_input_payloads.get("scene_breakdown"),
                character_bible=m03_input_payloads.get("character_bible"),
            )
            if bundle_errors:
                raise WorkflowError("M03 cross-artifact acceptance failed: " + "; ".join(bundle_errors))
            m03_bundle_status = "PASS"
        m04_bundle_status = None
        if envelope.get("module_id") == "M04":
            required_m04 = {
                "video_prompt_package", "timed_shot_instruction",
                "generation_constraints", "model_compatibility_report",
            }
            missing_m04 = sorted(required_m04 - set(m04_payloads))
            if missing_m04:
                raise WorkflowError(
                    "M04 content verification requires all four structured payloads: "
                    + ", ".join(missing_m04)
                )
            bundle_errors = validate_m04_bundle(
                m04_payloads["video_prompt_package"],
                m04_payloads["timed_shot_instruction"],
                m04_payloads["generation_constraints"],
                m04_payloads["model_compatibility_report"],
            )
            if bundle_errors:
                raise WorkflowError("M04 cross-artifact acceptance failed: " + "; ".join(bundle_errors))
            supplied_refs = {item["artifact_id"]: item for item in m04_input_records.values()}
            declared_refs = {
                item["artifact_id"]: item
                for item in m04_payloads["video_prompt_package"]["source_artifact_refs"]
            }
            if set(declared_refs) != set(supplied_refs):
                missing = sorted(set(supplied_refs) - set(declared_refs))
                unknown = sorted(set(declared_refs) - set(supplied_refs))
                if missing:
                    raise WorkflowError("M04 prompt package omits supplied upstream inputs: " + ", ".join(missing))
                if unknown:
                    raise WorkflowError("M04 prompt package references upstream artifacts not supplied to this task: " + ", ".join(unknown))
            for artifact_id, declared in declared_refs.items():
                supplied = supplied_refs[artifact_id]
                expected_producer = {
                    "character_bible": "M02",
                    "character_continuity_sheet": "M02",
                    "prop_state_ledger": "M02",
                    "character_continuity_sequence": "M02",
                    "shot_list": "M03",
                    "camera_plan": "M03",
                    "lighting_plan": "M03",
                    "spatial_continuity_map": "M03",
                    "shot_spatial_sequence": "M03",
                }.get(supplied["artifact_type"])
                if expected_producer is None:
                    raise WorkflowError(
                        f"M04 prompt source reference {artifact_id} uses unsupported upstream artifact type {supplied['artifact_type']!r}"
                    )
                if supplied.get("source_module_id") != expected_producer:
                    raise WorkflowError(
                        f"M04 prompt source reference {artifact_id} must originate from {expected_producer}"
                    )
                digest = supplied.get("_sha256") or hashlib.sha256(supplied["_candidate_path"].read_bytes()).hexdigest()
                for field, actual in (
                    ("artifact_type", supplied["artifact_type"]),
                    ("version", supplied["version"]),
                    ("sha256", digest),
                ):
                    if declared[field] != actual:
                        raise WorkflowError(
                            f"M04 prompt source reference {artifact_id} {field} does not match the supplied upstream artifact"
                        )
            m04_bundle_status = "PASS"
        m05_bundle_status = None
        if envelope.get("module_id") == "M05":
            required_m05 = {
                "dialogue_script", "voice_identity_spec", "timed_shot_instruction",
                "dialogue_track_plan", "audio_cue_sheet", "sync_reference_set", "audio_mix_spec",
            }
            missing_m05 = sorted(required_m05 - set(m05_payloads))
            audio_asset_record = m05_artifact_records.get("audio_asset")
            if not audio_asset_record:
                missing_m05.append("audio_asset")
            if missing_m05:
                raise WorkflowError(
                    "M05 content verification requires upstream dialogue/voice/timed-shot inputs and all audio outputs: "
                    + ", ".join(sorted(set(missing_m05)))
                )
            dialogue_record = m05_artifact_records.get("dialogue_script")
            if not dialogue_record:
                raise WorkflowError("M05 content verification requires dialogue_script input artifact metadata")
            for artifact_type, expected_source in (
                ("dialogue_script", "M01"),
                ("narrative_constraints", "M01"),
                ("voice_identity_spec", "M02"),
                ("timed_shot_instruction", "M04"),
                ("generation_constraints", "M04"),
                ("model_compatibility_report", "M04"),
                ("dialogue_track_plan", "M05"),
                ("audio_cue_sheet", "M05"),
                ("sync_reference_set", "M05"),
                ("audio_mix_spec", "M05"),
                ("audio_asset", "M05"),
            ):
                record = m05_artifact_records.get(artifact_type)
                if record and record.get("source_module_id") != expected_source:
                    raise WorkflowError(
                        f"M05 artifact {artifact_type} must originate from {expected_source}; got {record.get('source_module_id')!r}"
                    )
            def artifact_sha(record: dict[str, Any]) -> str:
                supplied = record.get("_sha256")
                if supplied:
                    return supplied
                return hashlib.sha256(record["_candidate_path"].read_bytes()).hexdigest()
            dialogue_ref = {
                "artifact_id": dialogue_record["artifact_id"],
                "version": dialogue_record["version"],
                "sha256": artifact_sha(dialogue_record),
            }
            audio_assets = [{
                "asset_id": audio_asset_record["artifact_id"],
                "version": audio_asset_record["version"],
                "sha256": artifact_sha(audio_asset_record),
                "content_ref": audio_asset_record["content_ref"],
            }]
            bundle_errors = validate_m05_bundle(
                m05_payloads["dialogue_track_plan"],
                m05_payloads["dialogue_script"],
                dialogue_ref,
                m05_payloads["voice_identity_spec"],
                m05_payloads["timed_shot_instruction"],
                m05_payloads["audio_cue_sheet"],
                m05_payloads["sync_reference_set"],
                m05_payloads["audio_mix_spec"],
                audio_assets,
            )
            if bundle_errors:
                raise WorkflowError("M05 cross-artifact audio acceptance failed: " + "; ".join(bundle_errors))
            m05_bundle_status = "PASS"
        m06_bundle_status = None
        if envelope.get("module_id") == "M06":
            required_m06 = {
                "edit_decision_list", "edit_timeline", "cross_shot_continuity_sequence",
                "sync_report", "export_manifest", "audio_cue_sheet",
                "sync_reference_set", "audio_mix_spec",
            }
            missing_m06 = sorted(required_m06 - set(m06_payloads))
            video_record = m06_artifact_records.get("edited_video")
            audio_record = m06_artifact_records.get("audio_mix")
            source_audio_record = m06_artifact_records.get("audio_asset")
            if not video_record:
                missing_m06.append("edited_video")
            if not audio_record:
                missing_m06.append("audio_mix")
            if not source_audio_record:
                missing_m06.append("audio_asset")
            if missing_m06:
                raise WorkflowError(
                    "M06 content verification requires EDL, timeline, continuity, sync, export and actual media assets: "
                    + ", ".join(sorted(set(missing_m06)))
                )
            for artifact_type, expected_source in (
                ("video_prompt_package", "M04"),
                ("timed_shot_instruction", "M04"),
                ("generation_constraints", "M04"),
                ("cross_shot_continuity_sequence", "M04"),
                ("dialogue_track_plan", "M05"),
                ("audio_cue_sheet", "M05"),
                ("sync_reference_set", "M05"),
                ("audio_mix_spec", "M05"),
                ("audio_asset", "M05"),
                ("edit_decision_list", "M06"),
                ("edit_timeline", "M06"),
                ("sync_report", "M06"),
                ("export_manifest", "M06"),
                ("edited_video", "M06"),
                ("audio_mix", "M06"),
            ):
                record = m06_artifact_records.get(artifact_type)
                if record and record.get("source_module_id") != expected_source:
                    raise WorkflowError(
                        f"M06 artifact {artifact_type} must originate from {expected_source}; got {record.get('source_module_id')!r}"
                    )
            def media_asset(record: dict[str, Any]) -> dict[str, Any]:
                digest = record.get("_sha256") or hashlib.sha256(record["_candidate_path"].read_bytes()).hexdigest()
                return {
                    "project_id": envelope["project_id"],
                    "asset_id": record["artifact_id"],
                    "version": record["version"],
                    "sha256": digest,
                    "content_ref": record["content_ref"],
                }
            continuity = m06_payloads["cross_shot_continuity_sequence"]
            bundle_errors = validate_m06_bundle(
                m06_payloads["edit_decision_list"],
                m06_payloads["edit_timeline"],
                continuity,
                m06_payloads["sync_report"],
                m06_payloads["export_manifest"],
                media_asset(video_record),
                media_asset(audio_record),
                asset_root=root,
                continuity_sequence_artifact_id=m06_artifact_records["cross_shot_continuity_sequence"]["artifact_id"],
                audio_cue_sheet=m06_payloads["audio_cue_sheet"],
                sync_reference_set=m06_payloads["sync_reference_set"],
                audio_mix_spec=m06_payloads["audio_mix_spec"],
                source_audio_asset=media_asset(source_audio_record),
            )
            if bundle_errors:
                raise WorkflowError("M06 cross-artifact edit/export acceptance failed: " + "; ".join(bundle_errors))
            m06_bundle_status = "PASS"
        m07_bundle_status = None
        if envelope.get("module_id") == "M07":
            required_m07 = {"test_report", "evidence_bundle", "release_decision"}
            missing_m07 = sorted(required_m07 - set(m07_payloads))
            if missing_m07:
                raise WorkflowError(
                    "M07 content verification requires test_report, evidence_bundle and release_decision: "
                    + ", ".join(missing_m07)
                )
            # A schema-valid production envelope always declares input_artifacts.
            # Only isolated evidence-gate unit tests may omit the key entirely.
            if "input_artifacts" in envelope:
                release_groups = self.catalog.get("release_required_inputs", [])
                required_by_type: dict[str, str] = {}
                for group_index, group in enumerate(release_groups):
                    source_id = group.get("source_module_id")
                    if source_id not in self.modules:
                        raise WorkflowError(
                            f"release_required_inputs[{group_index}] has unknown source_module_id {source_id!r}"
                        )
                    artifact_types = group.get("artifact_types", [])
                    if not artifact_types or len(artifact_types) != len(set(artifact_types)):
                        raise WorkflowError(
                            f"release_required_inputs[{group_index}] must contain unique, nonempty artifact_types"
                        )
                    for artifact_type in artifact_types:
                        if artifact_type in required_by_type:
                            raise WorkflowError(
                                f"release_required_inputs duplicates artifact_type {artifact_type!r}"
                            )
                        if artifact_type not in self.modules[source_id]["produces"]:
                            raise WorkflowError(
                                f"release_required_inputs maps {artifact_type!r} to {source_id}, "
                                "which does not produce that artifact"
                            )
                        required_by_type[artifact_type] = source_id
                if not required_by_type:
                    required_by_type = {
                        artifact_type: edge["from"]
                        for edge in self.catalog["handoffs"]
                        if edge["to"] == "M07"
                        for artifact_type in edge["required_artifact_types"]
                    }
                missing_inputs = sorted(set(required_by_type) - set(m07_input_records))
                if missing_inputs:
                    raise WorkflowError(
                        "M07 content verification is missing required upstream input artifacts: "
                        + ", ".join(missing_inputs)
                    )
                producer_by_type = {
                    artifact_type: module["module_id"]
                    for module in self.catalog["modules"]
                    for artifact_type in module["produces"]
                }
                for artifact_type, record in m07_input_records.items():
                    expected_source = producer_by_type.get(artifact_type)
                    if expected_source is None or record.get("source_module_id") != expected_source:
                        raise WorkflowError(
                            f"M07 input {artifact_type} must originate from {expected_source}; "
                            f"got {record.get('source_module_id')!r}"
                        )
                video_record = m07_input_records["edited_video"]
                video_digest = video_record.get("_sha256") or hashlib.sha256(
                    video_record["_candidate_path"].read_bytes()
                ).hexdigest()
                candidate_refs = [
                    item for item in m07_payloads["release_decision"]["candidate_asset_refs"]
                    if item["asset_id"] == video_record["artifact_id"]
                ]
                if len(candidate_refs) != 1:
                    raise WorkflowError(
                        "M07 release candidate must resolve to exactly one supplied M06 edited_video artifact"
                    )
                candidate_ref = candidate_refs[0]
                if candidate_ref["asset_type"] != "edited_video":
                    raise WorkflowError(
                        "M07 release candidate asset_type must be edited_video"
                    )
                if candidate_ref["version"] != video_record["version"] or candidate_ref["sha256"] != video_digest:
                    raise WorkflowError(
                        "M07 release candidate version/SHA-256 does not match supplied M06 edited_video bytes"
                    )
            bundle_errors = validate_m07_bundle(
                m07_payloads["test_report"],
                m07_payloads["evidence_bundle"],
                m07_payloads["release_decision"],
                m07_defects,
                evidence_root=root,
            )
            if bundle_errors:
                raise WorkflowError("M07 cross-artifact governance acceptance failed: " + "; ".join(bundle_errors))
            m07_bundle_status = "PASS"
        return {
            "schema_validated_artifact_ids": schema_results,
            "m01_bundle_status": m01_bundle_status,
            "m02_bundle_status": m02_bundle_status,
            "m03_bundle_status": m03_bundle_status,
            "m04_bundle_status": m04_bundle_status,
            "m05_bundle_status": m05_bundle_status,
            "m06_bundle_status": m06_bundle_status,
            "m07_bundle_status": m07_bundle_status,
            "structure_only_artifact_ids": structure_only,
            "binary_integrity_only_artifact_ids": binary_integrity_only,
            "text_content_only_artifact_ids": text_content_only,
        }

    def check_module_readiness(
        self,
        producer_envelopes: list[dict[str, Any]],
        consumer_module_id: str,
        context: dict[str, Any] | None = None,
        verify_content: bool = False,
        consumer_envelope: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Validate upstream producers and optionally bind their outputs to consumer input refs."""
        if consumer_module_id not in self.modules:
            raise WorkflowError(f"unknown consumer module {consumer_module_id!r}")
        if context is not None and not isinstance(context, dict):
            raise WorkflowError("handoff context must be a JSON object")
        context = context if context is not None else {}

        incoming = [
            edge for edge in self.catalog["handoffs"]
            if edge["to"] == consumer_module_id
        ]
        known_conditions = {
            edge["condition_id"] for edge in incoming if edge.get("condition_id") is not None
        }
        unknown_conditions = sorted(set(context) - known_conditions)
        if unknown_conditions:
            raise WorkflowError(
                "unknown readiness context condition(s): " + ", ".join(unknown_conditions)
            )
        for condition_id in known_conditions:
            if condition_id in context and not isinstance(context[condition_id], bool):
                raise WorkflowError(
                    f"readiness condition {condition_id} must be a JSON boolean"
                )

        active_edges = [
            edge for edge in incoming
            if edge.get("condition_id") is None
            or context.get(edge["condition_id"]) is True
        ]
        expected_by_producer: dict[str, set[str]] = {}
        for edge in active_edges:
            expected_by_producer.setdefault(edge["from"], set()).update(
                edge["required_artifact_types"]
            )

        supplied_by_producer: dict[str, dict[str, Any]] = {}
        project_ids: set[str] = set()
        for envelope in producer_envelopes:
            errors = self.validate_envelope(envelope)
            if errors:
                raise WorkflowError(
                    "producer envelope invalid: " + "; ".join(errors)
                )
            producer_id = envelope["module_id"]
            if producer_id not in expected_by_producer:
                raise WorkflowError(
                    f"unexpected producer {producer_id} for consumer {consumer_module_id}"
                )
            if producer_id in supplied_by_producer:
                raise WorkflowError(f"duplicate producer envelope for {producer_id}")
            if envelope["status"] != "PASS":
                raise WorkflowError(
                    f"handoff blocked: producer {producer_id} status is "
                    f"{envelope['status']}, not PASS"
                )
            supplied_by_producer[producer_id] = envelope
            project_ids.add(envelope["project_id"])

        if len(project_ids) > 1:
            raise WorkflowError("producer envelopes belong to different project_id values")

        missing_producers = sorted(set(expected_by_producer) - set(supplied_by_producer))
        if missing_producers:
            raise WorkflowError(
                "module readiness missing producer envelope(s): "
                + ", ".join(missing_producers)
            )

        consumer_input_binding: dict[str, Any] | None = None
        if consumer_envelope is not None:
            consumer_errors = self.validate_envelope(consumer_envelope)
            if consumer_errors:
                raise WorkflowError(
                    "consumer envelope invalid: " + "; ".join(consumer_errors)
                )
            if consumer_envelope["module_id"] != consumer_module_id:
                raise WorkflowError(
                    f"consumer envelope module_id must be {consumer_module_id}"
                )
            producer_project = next(iter(project_ids)) if project_ids else None
            if producer_project is not None and consumer_envelope["project_id"] != producer_project:
                raise WorkflowError("consumer envelope project_id does not match producer project_id")

            produced_by_id: dict[str, tuple[str, dict[str, Any]]] = {}
            for producer_id, producer_envelope in supplied_by_producer.items():
                for artifact in producer_envelope.get("artifacts", []):
                    artifact_id = artifact["artifact_id"]
                    if artifact_id in produced_by_id:
                        raise WorkflowError(
                            f"producer envelopes contain duplicate artifact_id {artifact_id!r}"
                        )
                    produced_by_id[artifact_id] = (producer_id, artifact)

            seen_input_ids: set[str] = set()
            seen_input_types: dict[str, set[str]] = {}
            bound_ids_by_producer: dict[str, list[str]] = {}
            for index, input_ref in enumerate(consumer_envelope.get("input_artifacts", [])):
                artifact_id = input_ref["artifact_id"]
                if artifact_id in seen_input_ids:
                    raise WorkflowError(
                        f"consumer input_artifacts contains duplicate artifact_id {artifact_id!r}"
                    )
                seen_input_ids.add(artifact_id)
                supplied = produced_by_id.get(artifact_id)
                if supplied is None:
                    raise WorkflowError(
                        f"consumer input_artifacts[{index}] artifact_id {artifact_id!r} "
                        "does not resolve to a supplied producer output"
                    )
                producer_id, output_ref = supplied
                if producer_id not in expected_by_producer:
                    raise WorkflowError(
                        f"consumer input artifact {artifact_id} comes from unexpected producer {producer_id}"
                    )
                for field in (
                    "artifact_type", "version", "source_module_id",
                    "source_task_id", "content_ref",
                ):
                    if input_ref.get(field) != output_ref.get(field):
                        raise WorkflowError(
                            f"consumer input artifact {artifact_id} {field} does not match "
                            "the supplied producer output"
                        )
                if input_ref.get("media_type") and output_ref.get("media_type") and (
                    input_ref["media_type"] != output_ref["media_type"]
                ):
                    raise WorkflowError(
                        f"consumer input artifact {artifact_id} media_type does not match "
                        "the supplied producer output"
                    )
                if input_ref.get("sha256") is not None and (
                    input_ref.get("sha256") != output_ref.get("sha256")
                ):
                    raise WorkflowError(
                        f"consumer input artifact {artifact_id} sha256 does not match "
                        "the supplied producer output"
                    )
                seen_input_types.setdefault(producer_id, set()).add(input_ref["artifact_type"])
                bound_ids_by_producer.setdefault(producer_id, []).append(artifact_id)

            for producer_id, required_types in expected_by_producer.items():
                missing_refs = sorted(required_types - seen_input_types.get(producer_id, set()))
                if missing_refs:
                    raise WorkflowError(
                        f"consumer envelope is missing input_artifacts from {producer_id}: "
                        + ", ".join(missing_refs)
                    )
            consumer_input_binding = {
                "status": "PASS",
                "bound_artifact_ids_by_producer": {
                    producer_id: sorted(artifact_ids)
                    for producer_id, artifact_ids in sorted(bound_ids_by_producer.items())
                },
                "scope": "Exact artifact ID, type, version, producer module/task, media type when supplied, and content_ref binding; payload execution is separate.",
            }

        readiness: dict[str, list[str]] = {}
        content_validation: dict[str, dict[str, Any]] = {}
        for producer_id, required_types in sorted(expected_by_producer.items()):
            supplied_types = {
                item["artifact_type"]
                for item in supplied_by_producer[producer_id].get("artifacts", [])
            }
            missing_types = sorted(required_types - supplied_types)
            if missing_types:
                raise WorkflowError(
                    f"module readiness missing artifacts from {producer_id}: "
                    + ", ".join(missing_types)
                )
            readiness[producer_id] = sorted(required_types)
            if verify_content:
                content_validation[producer_id] = self._validate_artifact_contents(
                    supplied_by_producer[producer_id]
                )

        return {
            "status": "PASS",
            "consumer_module_id": consumer_module_id,
            "project_id": next(iter(project_ids)) if project_ids else None,
            "required_producers": sorted(expected_by_producer),
            "verified_artifacts_by_producer": readiness,
            "consumer_input_binding": consumer_input_binding,
            "content_validation": content_validation if verify_content else None,
            "conditions_satisfied": {
                condition_id: True
                for condition_id in sorted(known_conditions)
                if context.get(condition_id) is True
            },
            "message": "All required upstream producer envelopes and artifacts are present.",
            "scope": "Producer envelope, project identity, explicit conditions, required artifact-type readiness, optional exact consumer-input binding, and optional payload/schema verification; consumer module execution is not performed.",
        }

    def module_summary(self) -> list[dict[str, Any]]:
        return [
            {
                "module_id": item["module_id"],
                "slug": item["slug"],
                "name": item["name"],
                "produces": item["produces"],
            }
            for item in self.catalog["modules"]
        ]


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise WorkflowError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise WorkflowError(f"JSON input {path} must contain an object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("list-modules", help="List registered modules and output types")

    validate_parser = subparsers.add_parser("validate-envelope", help="Validate a module envelope")
    validate_parser.add_argument("--input", required=True, type=Path)

    handoff_parser = subparsers.add_parser("check-handoff", help="Check one producer-to-consumer handoff")
    handoff_parser.add_argument("--producer-envelope", required=True, type=Path)
    handoff_parser.add_argument("--consumer", required=True, choices=[f"M0{i}" for i in range(1, 8)])
    handoff_parser.add_argument(
        "--context",
        type=Path,
        help="Optional JSON object containing explicit boolean handoff conditions",
    )

    readiness_parser = subparsers.add_parser(
        "check-readiness", help="Check all required upstream producers before a module starts"
    )
    readiness_parser.add_argument(
        "--producer-envelope", required=True, action="append", type=Path,
        help="Upstream producer envelope; repeat once for each required producer",
    )
    readiness_parser.add_argument(
        "--consumer", required=True, choices=[f"M0{i}" for i in range(1, 8)]
    )
    readiness_parser.add_argument(
        "--context", type=Path,
        help="Optional JSON object containing explicit boolean readiness conditions",
    )
    readiness_parser.add_argument(
        "--verify-content", action="store_true",
        help="Read every upstream content_ref as repository-relative JSON and validate registered schemas",
    )

    readiness_parser.add_argument(
        "--consumer-envelope", type=Path,
        help="Optional consumer envelope whose input_artifacts must bind exactly to the supplied producer outputs",
    )

    args = parser.parse_args()
    engine = WorkflowEngine()
    try:
        if args.command == "list-modules":
            print(json.dumps({"modules": engine.module_summary()}, indent=2))
            return 0
        if args.command == "validate-envelope":
            envelope = _read_json(args.input)
            errors = engine.validate_envelope(envelope)
            if errors:
                print(json.dumps({"status": "FAIL", "errors": errors}, indent=2))
                return 1
            print(json.dumps({"status": "PASS", "module_id": envelope["module_id"]}, indent=2))
            return 0
        if args.command == "check-handoff":
            envelope = _read_json(args.producer_envelope)
            context = _read_json(args.context) if args.context else None
            result = engine.check_handoff(envelope, args.consumer, context=context)
            print(json.dumps(result, indent=2))
            return 0
        if args.command == "check-readiness":
            envelopes = [_read_json(path) for path in args.producer_envelope]
            context = _read_json(args.context) if args.context else None
            consumer_envelope = _read_json(args.consumer_envelope) if args.consumer_envelope else None
            result = engine.check_module_readiness(
                envelopes, args.consumer, context=context,
                verify_content=args.verify_content,
                consumer_envelope=consumer_envelope,
            )
            print(json.dumps(result, indent=2))
            return 0
    except WorkflowError as exc:
        print(json.dumps({"status": "BLOCKED", "reason": str(exc)}, indent=2))
        return 2
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
