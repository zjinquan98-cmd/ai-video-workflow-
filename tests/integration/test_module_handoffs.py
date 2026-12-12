"""Executable producer-to-consumer handoff integration tests.

These tests use complete, schema-valid structured module outputs written to disk.
They validate the M01 -> M02 handoff through the catalog router and the consumer's
real content/bundle gate. They do not invoke an LLM or external creative provider.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

UNIT_DIR = Path(__file__).resolve().parents[1] / "unit"
if str(UNIT_DIR) not in sys.path:
    sys.path.insert(0, str(UNIT_DIR))

from test_m01_bundle_validator import M01BundleValidatorTests
from test_m02_bundle_validator import M02BundleValidatorTests
from tools.workflow_engine import WorkflowEngine


ROOT = Path(__file__).resolve().parents[2]


def artifact_record(module_id: str, task_id: str, artifact_type: str, artifact_id: str) -> dict:
    return {
        "artifact_id": artifact_id,
        "artifact_type": artifact_type,
        "title": artifact_type.replace("_", " ").title(),
        "version": "1.0.0",
        "source_module_id": module_id,
        "source_task_id": task_id,
        "content_ref": f"artifacts/{artifact_id}.json",
        "media_type": "application/json",
    }


def write_payload(root: Path, record: dict, payload: dict) -> None:
    path = root / record["content_ref"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def readiness_consumer_envelope(envelope: dict) -> dict:
    """Create a schema-valid NOT RUN consumer shell carrying only its declared inputs."""
    return {
        "schema_version": "1.0.0",
        "project_id": envelope["project_id"],
        "task_id": envelope["task_id"],
        "module_id": envelope["module_id"],
        "status": "NOT RUN",
        "contract_version": "1.0.0",
        "module_version": "1.0.0",
        "input_artifacts": envelope.get("input_artifacts", []),
        "artifacts": [],
        "decisions": [],
        "warnings": [],
        "errors": [],
        "validation_results": [],
    }


class ModuleHandoffIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.story = M01BundleValidatorTests()
        self.story.setUp()
        self.character = M02BundleValidatorTests()
        self.character.setUp()

    def test_int_002_fixture_backed_m01_scene_output_is_consumed_by_m03(self):
        from test_m03_bundle_validator import M03BundleValidatorTests

        cinematography = M03BundleValidatorTests()
        cinematography.setUp()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            contracts = root / "contracts"
            contracts.mkdir()
            (contracts / "module-catalog.json").write_text(
                (ROOT / "contracts/module-catalog.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            engine = WorkflowEngine(root=root)

            story_payloads = {
                "story_concept": self.story.story,
                "narrative_outline": self.story.outline,
                "scene_breakdown": self.story.scenes,
                "character_motivation_map": self.story.motivation,
                "dialogue_script": self.story.dialogue,
                "causal_chain": self.story.causal,
                "narrative_constraints": self.story.constraints,
            }
            story_task = "integration-int002-m01"
            story_records = [
                artifact_record("M01", story_task, kind, f"int002-m01-{kind}")
                for kind in story_payloads
            ]
            for record, payload in zip(story_records, story_payloads.values()):
                write_payload(root, record, payload)
            story_envelope = {
                "schema_version": "1.0.0", "project_id": "p",
                "task_id": story_task, "module_id": "M01", "status": "PASS",
                "contract_version": "1.0.0", "module_version": "1.0.0",
                "input_artifacts": [], "artifacts": story_records,
                "decisions": [], "warnings": [], "errors": [],
                "validation_results": [{
                    "check_id": "INT-002-M01", "status": "PASS",
                    "method": "TOOL_EXECUTION",
                    "summary": "M01 story bundle validated before cinematography handoff.",
                    "evidence_refs": ["test-output://INT-002/M01"],
                }],
            }
            self.assertEqual(
                engine._validate_artifact_contents(story_envelope)["m01_bundle_status"],
                "PASS",
            )
            readiness = engine.check_module_readiness([story_envelope], "M03")
            self.assertEqual(readiness["status"], "PASS")

            m03_payloads = {
                "shot_list": cinematography.shot_specs[0],
                "camera_plan": cinematography.camera_plan,
                "lighting_plan": cinematography.lighting_plan,
                "spatial_continuity_map": cinematography.spatial_map,
                "shot_spatial_sequence": cinematography.sequence,
            }
            m03_task = "integration-int002-m03"
            m03_records = [
                artifact_record("M03", m03_task, kind, f"int002-m03-{kind}")
                for kind in m03_payloads
            ]
            for record, payload in zip(m03_records, m03_payloads.values()):
                write_payload(root, record, payload)
            required_story_inputs = {
                "narrative_outline", "scene_breakdown", "narrative_constraints"
            }
            m03_inputs = [
                {key: value for key, value in record.items() if key != "title"}
                for record in story_records
                if record["artifact_type"] in required_story_inputs
            ]
            m03_envelope = {
                "project_id": "p", "task_id": m03_task, "module_id": "M03",
                "input_artifacts": m03_inputs,
                "artifacts": m03_records,
            }
            bound_readiness = engine.check_module_readiness(
                [story_envelope], "M03",
                consumer_envelope=readiness_consumer_envelope(m03_envelope),
            )
            self.assertEqual(bound_readiness["consumer_input_binding"]["status"], "PASS")
            result = engine._validate_artifact_contents(m03_envelope)
            self.assertEqual(result["m03_bundle_status"], "PASS")
            self.assertEqual(len(result["schema_validated_artifact_ids"]), 8)

            tampered = json.loads(json.dumps(m03_envelope))
            tampered["input_artifacts"][0]["source_module_id"] = "M02"
            with self.assertRaisesRegex(ValueError, "must originate from M01"):
                engine._validate_artifact_contents(tampered)

    def test_int_003_int_004_m02_and_m03_sources_are_bound_into_m04_prompt_package(self):
        import hashlib
        from test_m03_bundle_validator import M03BundleValidatorTests
        from test_m04_bundle_validator import M04BundleValidatorTests

        cinematography = M03BundleValidatorTests()
        cinematography.setUp()
        prompt = M04BundleValidatorTests()
        prompt.setUp()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            contracts = root / "contracts"
            contracts.mkdir()
            (contracts / "module-catalog.json").write_text(
                (ROOT / "contracts/module-catalog.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            engine = WorkflowEngine(root=root)

            character_payloads = {
                "character_bible": self.character.bible,
                "character_continuity_sheet": self.character.sheet,
                "prop_state_ledger": self.character.props,
                "character_continuity_sequence": self.character.sequence,
            }
            cinematography_payloads = {
                "shot_list": cinematography.shot_specs[0],
                "camera_plan": cinematography.camera_plan,
                "lighting_plan": cinematography.lighting_plan,
                "spatial_continuity_map": cinematography.spatial_map,
                "shot_spatial_sequence": cinematography.sequence,
            }
            for payload in [*character_payloads.values(), *cinematography_payloads.values()]:
                payload["project_id"] = "project-1"

            for nested_shot in cinematography.sequence.get("shot_specs", []):
                nested_shot["project_id"] = "project-1"

            upstream_records = []
            producer_envelopes = []
            for module_id, task_id, payloads in (
                ("M02", "integration-int003-m02", character_payloads),
                ("M03", "integration-int004-m03", cinematography_payloads),
            ):
                records = []
                for kind, payload in payloads.items():
                    matching_ref = next(
                        item for item in prompt.package["source_artifact_refs"]
                        if item["artifact_type"] == kind
                    )
                    record = artifact_record(
                        module_id, task_id, kind, matching_ref["artifact_id"]
                    )
                    write_payload(root, record, payload)
                    records.append(record)
                    upstream_records.append(record)
                producer_envelopes.append({
                    "schema_version": "1.0.0", "project_id": "project-1",
                    "task_id": task_id, "module_id": module_id, "status": "PASS",
                    "contract_version": "1.0.0", "module_version": "1.0.0",
                    "input_artifacts": [], "artifacts": records,
                    "decisions": [], "warnings": [], "errors": [],
                    "validation_results": [{
                        "check_id": f"{module_id}-fixture-bundle",
                        "status": "PASS", "method": "TOOL_EXECUTION",
                        "summary": "Fixture producer payloads are schema-valid and bundle-validated in their dedicated integration/unit gates.",
                        "evidence_refs": [f"test-output://{module_id}/fixture"],
                    }],
                })

            self.story.motivation["project_id"] = "project-1"
            self.story.scenes["project_id"] = "project-1"
            self.character.voices["project_id"] = "project-1"
            from tools.m02_bundle_validator import validate_m02_bundle
            from tools.m03_bundle_validator import validate_m03_bundle
            self.assertEqual(
                validate_m02_bundle(
                    self.character.bible, self.character.sheet, self.character.props,
                    self.character.voices, self.character.sequence,
                    character_motivation_map=self.story.motivation,
                    scene_breakdown=self.story.scenes,
                ),
                [],
            )
            self.assertEqual(
                validate_m03_bundle(
                    cinematography.shot_specs, cinematography.camera_plan,
                    cinematography.lighting_plan, cinematography.spatial_map,
                    cinematography.sequence,
                    scene_breakdown=self.story.scenes,
                    character_bible=self.character.bible,
                ),
                [],
            )

            readiness = engine.check_module_readiness(producer_envelopes, "M04")
            self.assertEqual(readiness["status"], "PASS")
            self.assertEqual(readiness["required_producers"], ["M02", "M03"])

            prompt.package["project_id"] = "project-1"
            prompt.timed["project_id"] = "project-1"
            prompt.constraints["project_id"] = "project-1"
            prompt.compatibility["project_id"] = "project-1"
            for source_ref in prompt.package["source_artifact_refs"]:
                record = next(
                    item for item in upstream_records
                    if item["artifact_id"] == source_ref["artifact_id"]
                )
                digest = hashlib.sha256((root / record["content_ref"]).read_bytes()).hexdigest()
                source_ref["artifact_type"] = record["artifact_type"]
                source_ref["version"] = record["version"]
                source_ref["sha256"] = digest

            m04_payloads = {
                "video_prompt_package": prompt.package,
                "timed_shot_instruction": prompt.timed,
                "generation_constraints": prompt.constraints,
                "model_compatibility_report": prompt.compatibility,
            }
            m04_task = "integration-int003-int004-m04"
            m04_records = [
                artifact_record("M04", m04_task, kind, f"int003-int004-m04-{kind}")
                for kind in m04_payloads
            ]
            for record, payload in zip(m04_records, m04_payloads.values()):
                write_payload(root, record, payload)

            m04_inputs = []
            for record in upstream_records:
                input_record = dict(record)
                input_record.pop("title", None)
                m04_inputs.append(input_record)
            m04_envelope = {
                "project_id": "project-1", "task_id": m04_task, "module_id": "M04",
                "input_artifacts": m04_inputs, "artifacts": m04_records,
            }
            bound_readiness = engine.check_module_readiness(
                producer_envelopes, "M04",
                consumer_envelope=readiness_consumer_envelope(m04_envelope),
            )
            self.assertEqual(bound_readiness["consumer_input_binding"]["status"], "PASS")
            result = engine._validate_artifact_contents(m04_envelope)
            self.assertEqual(result["m04_bundle_status"], "PASS")
            self.assertEqual(len(result["schema_validated_artifact_ids"]), 13)

            tampered = json.loads(json.dumps(m04_envelope))
            tampered_record = next(
                item for item in tampered["input_artifacts"]
                if item["artifact_type"] == "character_bible"
            )
            tampered_record["source_module_id"] = "M01"
            with self.assertRaisesRegex(ValueError, "must originate from M02"):
                engine._validate_artifact_contents(tampered)

    def test_int_005_m01_m02_m04_inputs_are_reconciled_by_m05_audio_gate(self):
        import hashlib
        from test_m04_bundle_validator import M04BundleValidatorTests
        from test_m05_bundle_validator import M05BundleValidatorTests

        prompt_fixture = M04BundleValidatorTests()
        prompt_fixture.setUp()
        audio = M05BundleValidatorTests()
        audio.setUp()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            contracts = root / "contracts"
            contracts.mkdir()
            (contracts / "module-catalog.json").write_text(
                (ROOT / "contracts/module-catalog.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            engine = WorkflowEngine(root=root)

            audio.dialogue_script["project_id"] = "p"
            audio.voice_identity["project_id"] = "p"
            audio.timed_shots["project_id"] = "p"
            audio.dialogue_plan["project_id"] = "p"
            audio.mix_spec["project_id"] = "p"
            prompt_fixture.constraints["project_id"] = "p"
            prompt_fixture.compatibility["project_id"] = "p"
            self.story.constraints["project_id"] = "p"

            producer_specs = [
                ("M01", "integration-int005-m01", {
                    "dialogue_script": audio.dialogue_script,
                    "narrative_constraints": self.story.constraints,
                }),
                ("M02", "integration-int005-m02", {
                    "voice_identity_spec": audio.voice_identity,
                }),
                ("M04", "integration-int005-m04", {
                    "timed_shot_instruction": audio.timed_shots,
                    "generation_constraints": prompt_fixture.constraints,
                    "model_compatibility_report": prompt_fixture.compatibility,
                }),
            ]
            producer_envelopes = []
            source_records = []
            for module_id, task_id, payloads in producer_specs:
                records = []
                for kind, payload in payloads.items():
                    artifact_id = {
                        "dialogue_script": "script-1",
                        "voice_identity_spec": "voice-spec-1",
                        "timed_shot_instruction": "timed-shots-1",
                        "generation_constraints": "generation-constraints-1",
                        "model_compatibility_report": "compatibility-1",
                        "narrative_constraints": "narrative-constraints-1",
                    }[kind]
                    record = artifact_record(module_id, task_id, kind, artifact_id)
                    write_payload(root, record, payload)
                    records.append(record)
                    source_records.append(record)
                producer_envelopes.append({
                    "schema_version": "1.0.0", "project_id": "p",
                    "task_id": task_id, "module_id": module_id, "status": "PASS",
                    "contract_version": "1.0.0", "module_version": "1.0.0",
                    "input_artifacts": [], "artifacts": records,
                    "decisions": [], "warnings": [], "errors": [],
                    "validation_results": [{
                        "check_id": f"{module_id}-INT005",
                        "status": "PASS", "method": "TOOL_EXECUTION",
                        "summary": "Fixture producer payloads are schema-valid.",
                        "evidence_refs": [f"test-output://INT-005/{module_id}"],
                    }],
                })

            readiness = engine.check_module_readiness(producer_envelopes, "M05")
            self.assertEqual(readiness["status"], "PASS")
            self.assertEqual(readiness["required_producers"], ["M01", "M02", "M04"])

            dialogue_record = next(
                item for item in source_records if item["artifact_type"] == "dialogue_script"
            )
            dialogue_path = root / dialogue_record["content_ref"]
            dialogue_hash = hashlib.sha256(dialogue_path.read_bytes()).hexdigest()
            audio.dialogue_plan["source_dialogue_refs"][0].update({
                "artifact_id": dialogue_record["artifact_id"],
                "version": dialogue_record["version"],
                "sha256": dialogue_hash,
            })

            cue_sheet = {
                "project_id": "p", "cue_sheet_id": "cue-sheet-1",
                "version": "1.0.0", "cues": audio.audio_cues,
            }
            sync_set = {
                "project_id": "p", "reference_set_id": "sync-set-1",
                "version": "1.0.0", "references": audio.sync_references,
            }
            m05_payloads = {
                "dialogue_track_plan": audio.dialogue_plan,
                "audio_cue_sheet": cue_sheet,
                "sync_reference_set": sync_set,
                "audio_mix_spec": audio.mix_spec,
            }
            m05_task = "integration-int005-m05"
            output_records = [
                artifact_record("M05", m05_task, kind, f"int005-m05-{kind}")
                for kind in m05_payloads
            ]
            audio_bytes = b"fixture-backed audio asset bytes"
            audio_record = artifact_record("M05", m05_task, "audio_asset", "audio-1")
            audio_record["content_ref"] = "artifacts/audio-1.wav"
            audio_record["media_type"] = "audio/wav"
            audio_path = root / audio_record["content_ref"]
            audio_path.parent.mkdir(parents=True, exist_ok=True)
            audio_path.write_bytes(audio_bytes)
            audio_record["sha256"] = hashlib.sha256(audio_bytes).hexdigest()
            output_records.append(audio_record)
            for record, payload in zip(output_records[:-1], m05_payloads.values()):
                write_payload(root, record, payload)

            input_records = []
            for record in source_records:
                item = dict(record)
                item.pop("title", None)
                input_records.append(item)
            m05_envelope = {
                "project_id": "p", "task_id": m05_task, "module_id": "M05",
                "input_artifacts": input_records, "artifacts": output_records,
            }
            bound_readiness = engine.check_module_readiness(
                producer_envelopes, "M05",
                consumer_envelope=readiness_consumer_envelope(m05_envelope),
            )
            self.assertEqual(bound_readiness["consumer_input_binding"]["status"], "PASS")
            result = engine._validate_artifact_contents(m05_envelope)
            self.assertEqual(result["m05_bundle_status"], "PASS")
            self.assertEqual(len(result["schema_validated_artifact_ids"]), 10)

            tampered = json.loads(json.dumps(m05_envelope))
            voice_input = next(
                item for item in tampered["input_artifacts"]
                if item["artifact_type"] == "voice_identity_spec"
            )
            voice_input["source_module_id"] = "M01"
            with self.assertRaisesRegex(ValueError, "voice_identity_spec must originate from M02"):
                engine._validate_artifact_contents(tampered)

            wrong_prompt_source = json.loads(json.dumps(m05_envelope))
            constraints_input = next(
                item for item in wrong_prompt_source["input_artifacts"]
                if item["artifact_type"] == "generation_constraints"
            )
            constraints_input["source_module_id"] = "M03"
            with self.assertRaisesRegex(ValueError, "generation_constraints must originate from M04"):
                engine._validate_artifact_contents(wrong_prompt_source)

    def test_int_006_m04_m05_inputs_are_reconciled_by_m06_edit_export_gate(self):
        import hashlib
        from test_m04_bundle_validator import M04BundleValidatorTests
        from test_m05_bundle_validator import M05BundleValidatorTests
        from test_m06_bundle_validator import M06BundleValidatorTests

        prompt = M04BundleValidatorTests()
        prompt.setUp()
        audio = M05BundleValidatorTests()
        audio.setUp()
        edit = M06BundleValidatorTests()
        edit.setUp()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            contracts = root / "contracts"
            contracts.mkdir()
            (contracts / "module-catalog.json").write_text(
                (ROOT / "contracts/module-catalog.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            engine = WorkflowEngine(root=root)
            prompt.package["project_id"] = "p"
            prompt.timed["project_id"] = "p"
            prompt.constraints["project_id"] = "p"
            prompt.compatibility["project_id"] = "p"
            edit.continuity["project_id"] = "p"
            edit.edl["project_id"] = "p"
            edit.edit_timeline["project_id"] = "p"
            edit.sync_report["project_id"] = "p"
            edit.export_manifest["project_id"] = "p"
            audio.dialogue_plan["project_id"] = "p"
            audio.mix_spec["project_id"] = "p"

            continuity_record = artifact_record(
                "M04", "integration-int006-m04", "cross_shot_continuity_sequence",
                "continuity-sequence-ref-1",
            )
            m04_payloads = {
                "video_prompt_package": prompt.package,
                "timed_shot_instruction": prompt.timed,
                "generation_constraints": prompt.constraints,
                "cross_shot_continuity_sequence": edit.continuity,
            }
            m04_records = []
            for kind, payload in m04_payloads.items():
                record = continuity_record if kind == "cross_shot_continuity_sequence" else artifact_record(
                    "M04", "integration-int006-m04", kind, f"int006-m04-{kind}"
                )
                write_payload(root, record, payload)
                m04_records.append(record)

            audio.audio_cues[0]["project_id"] = "p"
            audio.sync_references[0]["project_id"] = "p"
            audio.mix_spec["stems"][0]["source_asset_ids"] = ["source-audio-1"]
            cue_sheet = {
                "project_id": "p", "cue_sheet_id": "cue-sheet-1",
                "version": "1.0.0", "cues": audio.audio_cues,
            }
            sync_set = {
                "project_id": "p", "reference_set_id": "sync-set-1",
                "version": "1.0.0", "references": audio.sync_references,
            }
            source_audio_bytes = b"fixture-backed source audio bytes"
            source_audio_record = artifact_record(
                "M05", "integration-int006-m05", "audio_asset", "source-audio-1"
            )
            source_audio_record["content_ref"] = "artifacts/source-audio.wav"
            source_audio_record["media_type"] = "audio/wav"
            source_audio_path = root / source_audio_record["content_ref"]
            source_audio_path.parent.mkdir(parents=True, exist_ok=True)
            source_audio_path.write_bytes(source_audio_bytes)
            source_audio_record["sha256"] = hashlib.sha256(source_audio_bytes).hexdigest()

            m05_payloads = {
                "dialogue_track_plan": audio.dialogue_plan,
                "audio_cue_sheet": cue_sheet,
                "sync_reference_set": sync_set,
                "audio_mix_spec": audio.mix_spec,
            }
            m05_records = []
            for kind, payload in m05_payloads.items():
                record = artifact_record(
                    "M05", "integration-int006-m05", kind,
                    {"dialogue_track_plan": "dialogue-plan-1",
                     "audio_cue_sheet": "cue-sheet-1",
                     "sync_reference_set": "sync-set-1",
                     "audio_mix_spec": "mix-spec-1"}[kind],
                )
                write_payload(root, record, payload)
                m05_records.append(record)
            m05_records.append(source_audio_record)

            def producer_envelope(module_id, task_id, records):
                return {
                    "schema_version": "1.0.0", "project_id": "p",
                    "task_id": task_id, "module_id": module_id, "status": "PASS",
                    "contract_version": "1.0.0", "module_version": "1.0.0",
                    "input_artifacts": [], "artifacts": records,
                    "decisions": [], "warnings": [], "errors": [],
                    "validation_results": [{
                        "check_id": f"{module_id}-INT006",
                        "status": "PASS", "method": "TOOL_EXECUTION",
                        "summary": "Fixture producer payloads are schema-valid.",
                        "evidence_refs": [f"test-output://INT-006/{module_id}"],
                    }],
                }

            readiness = engine.check_module_readiness([
                producer_envelope("M04", "integration-int006-m04", m04_records),
                producer_envelope("M05", "integration-int006-m05", m05_records),
            ], "M06")
            self.assertEqual(readiness["status"], "PASS")
            self.assertEqual(readiness["required_producers"], ["M04", "M05"])

            video_bytes = b"fixture-backed edited video bytes"
            mix_bytes = b"fixture-backed final audio mix bytes"
            video_path = root / "artifacts/edited_video.mp4"
            mix_path = root / "artifacts/audio_mix.wav"
            video_path.parent.mkdir(parents=True, exist_ok=True)
            video_path.write_bytes(video_bytes)
            mix_path.write_bytes(mix_bytes)
            video_hash = hashlib.sha256(video_bytes).hexdigest()
            mix_hash = hashlib.sha256(mix_bytes).hexdigest()
            source_audio_hash = source_audio_record["sha256"]

            edit.video_asset.update({
                "sha256": video_hash, "content_ref": "artifacts/edited_video.mp4"
            })
            edit.audio_asset.update({
                "sha256": mix_hash, "content_ref": "artifacts/audio_mix.wav"
            })
            edit.sync_report.update({
                "video_sha256": video_hash, "audio_sha256": mix_hash,
            })
            edit.sync_report["results"][0].update({
                "event_id": "phase-1", "cue_id": "cue-1",
                "expected_relationship": "simultaneous", "expected_offset": 0,
                "tolerance": 0.05, "measurement_unit": "seconds",
            })
            edit.edit_timeline["tracks"][0]["clips"][0]["sync_event_refs"] = ["phase-1"]
            edit.export_manifest["actual_output"].update({
                "sha256": video_hash, "content_ref": "artifacts/edited_video.mp4"
            })
            source_ref = {
                "asset_id": "source-audio-1", "asset_type": "audio_asset",
                "version": "1.0.0", "sha256": source_audio_hash,
            }
            edit.edl["source_asset_refs"].append(source_ref)
            edit.export_manifest["source_asset_refs"].append(dict(source_ref))
            edit.edl["decisions"].append({
                "decision_id": "decision-audio-1", "sequence": 2, "clip_id": "audio-clip-1",
                "source_asset_id": "source-audio-1", "source_asset_version": "1.0.0",
                "scene_id": "scene-1", "shot_id": "shot-1", "track_id": "dialogue-main",
                "source_in": 0, "source_out": 5, "timeline_start": 0, "timeline_end": 5,
                "narrative_purpose": "Place the synchronized dialogue cue.", "audio_behavior": "carry",
                "transition_in": {"type": "cut", "duration": 0},
                "transition_out": {"type": "cut", "duration": 0},
                "continuity_review_status": "PASS",
            })
            edit.edit_timeline["tracks"].append({
                "track_id": "dialogue-main", "track_type": "dialogue",
                "clips": [{
                    "clip_id": "audio-clip-1", "source_asset_id": "source-audio-1",
                    "source_asset_version": "1.0.0", "source_in": 0, "source_out": 5,
                    "timeline_start": 0, "timeline_end": 5,
                    "audio_cue_refs": ["cue-1"], "sync_event_refs": [],
                }],
            })

            m06_payloads = {
                "edit_decision_list": edit.edl,
                "edit_timeline": edit.edit_timeline,
                "sync_report": edit.sync_report,
                "export_manifest": edit.export_manifest,
            }
            m06_task = "integration-int006-m06"
            output_records = []
            for kind, payload in m06_payloads.items():
                record = artifact_record(
                    "M06", m06_task, kind, f"int006-m06-{kind}"
                )
                if kind == "cross_shot_continuity_sequence":
                    record["artifact_id"] = "continuity-sequence-ref-1"
                    record["source_module_id"] = "M04"
                    record["source_task_id"] = "integration-int006-m04"
                elif kind == "audio_cue_sheet":
                    record["artifact_id"] = "cue-sheet-1"
                    record["source_module_id"] = "M05"
                    record["source_task_id"] = "integration-int006-m05"
                elif kind == "sync_reference_set":
                    record["artifact_id"] = "sync-set-1"
                    record["source_module_id"] = "M05"
                    record["source_task_id"] = "integration-int006-m05"
                elif kind == "audio_mix_spec":
                    record["artifact_id"] = "mix-spec-1"
                    record["source_module_id"] = "M05"
                    record["source_task_id"] = "integration-int006-m05"
                write_payload(root, record, payload)
                output_records.append(record)

            video_record = artifact_record("M06", m06_task, "edited_video", "video-1")
            video_record.update({
                "content_ref": "artifacts/edited_video.mp4",
                "media_type": "video/mp4", "sha256": video_hash,
            })
            mix_record = artifact_record("M06", m06_task, "audio_mix", "audio-1")
            mix_record.update({
                "content_ref": "artifacts/audio_mix.wav",
                "media_type": "audio/wav", "sha256": mix_hash,
            })
            output_records.extend([video_record, mix_record])

            input_records = []
            for record in [*m04_records, *m05_records]:
                item = dict(record)
                item.pop("title", None)
                input_records.append(item)
            m06_envelope = {
                "project_id": "p", "task_id": m06_task, "module_id": "M06",
                "input_artifacts": input_records, "artifacts": output_records,
            }
            bound_readiness = engine.check_module_readiness(
                [
                    producer_envelope("M04", "integration-int006-m04", m04_records),
                    producer_envelope("M05", "integration-int006-m05", m05_records),
                ],
                "M06",
                consumer_envelope=readiness_consumer_envelope(m06_envelope),
            )
            self.assertEqual(bound_readiness["consumer_input_binding"]["status"], "PASS")
            result = engine._validate_artifact_contents(m06_envelope)
            self.assertEqual(result["m06_bundle_status"], "PASS")
            self.assertEqual(len(result["schema_validated_artifact_ids"]), 12)

            tampered = json.loads(json.dumps(m06_envelope))
            continuity_input = next(
                item for item in tampered["input_artifacts"]
                if item["artifact_type"] == "cross_shot_continuity_sequence"
            )
            continuity_input["source_module_id"] = "M03"
            with self.assertRaisesRegex(ValueError, "cross_shot_continuity_sequence must originate from M04"):
                engine._validate_artifact_contents(tampered)

            wrong_audio_source = json.loads(json.dumps(m06_envelope))
            dialogue_input = next(
                item for item in wrong_audio_source["input_artifacts"]
                if item["artifact_type"] == "dialogue_track_plan"
            )
            dialogue_input["source_module_id"] = "M04"
            with self.assertRaisesRegex(ValueError, "dialogue_track_plan must originate from M05"):
                engine._validate_artifact_contents(wrong_audio_source)

    def test_int_007_all_six_producers_reach_m07_and_release_evidence_is_verified(self):
        import hashlib
        from test_m03_bundle_validator import M03BundleValidatorTests
        from test_m04_bundle_validator import M04BundleValidatorTests
        from test_m05_bundle_validator import M05BundleValidatorTests
        from test_m06_bundle_validator import M06BundleValidatorTests
        from test_m07_bundle_validator import M07BundleValidatorTests

        cinematography = M03BundleValidatorTests()
        cinematography.setUp()
        prompt = M04BundleValidatorTests()
        prompt.setUp()
        audio = M05BundleValidatorTests()
        audio.setUp()
        edit = M06BundleValidatorTests()
        edit.setUp()
        release_fixture = M07BundleValidatorTests()
        release_fixture.setUp()

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            contracts = root / "contracts"
            contracts.mkdir()
            (contracts / "module-catalog.json").write_text(
                (ROOT / "contracts/module-catalog.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            engine = WorkflowEngine(root=root)

            m01_payloads = {
                "story_concept": self.story.story,
                "narrative_outline": self.story.outline,
                "scene_breakdown": self.story.scenes,
                "character_motivation_map": self.story.motivation,
                "dialogue_script": self.story.dialogue,
                "causal_chain": self.story.causal,
                "narrative_constraints": self.story.constraints,
            }
            m02_payloads = {
                "character_bible": self.character.bible,
                "character_continuity_sheet": self.character.sheet,
                "prop_state_ledger": self.character.props,
                "voice_identity_spec": self.character.voices,
                "character_continuity_sequence": self.character.sequence,
            }
            m03_payloads = {
                "shot_list": cinematography.shot_specs[0],
                "camera_plan": cinematography.camera_plan,
                "lighting_plan": cinematography.lighting_plan,
                "spatial_continuity_map": cinematography.spatial_map,
                "shot_spatial_sequence": cinematography.sequence,
            }
            m04_payloads = {
                "video_prompt_package": prompt.package,
                "timed_shot_instruction": prompt.timed,
                "generation_constraints": prompt.constraints,
                "model_compatibility_report": prompt.compatibility,
                "cross_shot_continuity_sequence": edit.continuity,
            }
            m05_payloads = {
                "dialogue_track_plan": audio.dialogue_plan,
                "audio_cue_sheet": {
                    "project_id": "p", "cue_sheet_id": "cue-sheet-1",
                    "version": "1.0.0", "cues": audio.audio_cues,
                },
                "sync_reference_set": {
                    "project_id": "p", "reference_set_id": "sync-set-1",
                    "version": "1.0.0", "references": audio.sync_references,
                },
                "audio_mix_spec": audio.mix_spec,
            }
            m06_payloads = {
                "edit_decision_list": edit.edl,
                "edit_timeline": edit.edit_timeline,
                "sync_report": edit.sync_report,
                "export_manifest": edit.export_manifest,
            }

            video_bytes = b"INT-007 fixture-backed edited video bytes"
            video_hash = hashlib.sha256(video_bytes).hexdigest()
            audio_mix_bytes = b"INT-007 fixture-backed final audio mix bytes"
            audio_mix_hash = hashlib.sha256(audio_mix_bytes).hexdigest()
            audio_source_bytes = b"INT-007 fixture-backed source audio bytes"
            audio_source_hash = hashlib.sha256(audio_source_bytes).hexdigest()
            audio.mix_spec["stems"][0]["source_asset_ids"] = ["source-audio-1"]
            edit.sync_report["audio_sha256"] = audio_mix_hash
            edit.export_manifest["actual_output"].update({
                "content_ref": "artifacts/edited_video.mp4",
                "sha256": video_hash,
            })
            edit.sync_report["video_sha256"] = video_hash

            all_payload_groups = [
                ("M01", "integration-int007-m01", m01_payloads),
                ("M02", "integration-int007-m02", m02_payloads),
                ("M03", "integration-int007-m03", m03_payloads),
                ("M04", "integration-int007-m04", m04_payloads),
                ("M05", "integration-int007-m05", m05_payloads),
                ("M06", "integration-int007-m06", m06_payloads),
            ]
            producer_envelopes = []
            all_input_records = []
            for module_id, task_id, payloads in all_payload_groups:
                records = []
                for kind, payload in payloads.items():
                    payload["project_id"] = "p"
                    if kind == "cross_shot_continuity_sequence":
                        for nested_shot in payload.get("shot_specs", []):
                            nested_shot["project_id"] = "p"
                    artifact_id = (
                        "video-1" if kind == "edited_video"
                        else f"int007-{module_id.lower()}-{kind}"
                    )
                    record = artifact_record(module_id, task_id, kind, artifact_id)
                    write_payload(root, record, payload)
                    records.append(record)
                    all_input_records.append(record)
                if module_id == "M05":
                    source_audio_record = artifact_record(
                        "M05", task_id, "audio_asset", "source-audio-1"
                    )
                    source_audio_record.update({
                        "content_ref": "artifacts/source-audio.wav",
                        "media_type": "audio/wav",
                        "sha256": audio_source_hash,
                    })
                    source_audio_path = root / source_audio_record["content_ref"]
                    source_audio_path.parent.mkdir(parents=True, exist_ok=True)
                    source_audio_path.write_bytes(audio_source_bytes)
                    records.append(source_audio_record)
                    all_input_records.append(source_audio_record)
                if module_id == "M06":
                    audio_mix_record = artifact_record(
                        "M06", task_id, "audio_mix", "audio-1"
                    )
                    audio_mix_record.update({
                        "content_ref": "artifacts/audio_mix.wav",
                        "media_type": "audio/wav",
                        "sha256": audio_mix_hash,
                    })
                    audio_mix_path = root / audio_mix_record["content_ref"]
                    audio_mix_path.parent.mkdir(parents=True, exist_ok=True)
                    audio_mix_path.write_bytes(audio_mix_bytes)
                    records.append(audio_mix_record)
                    all_input_records.append(audio_mix_record)
                    video_record = artifact_record(
                        "M06", task_id, "edited_video", "video-1"
                    )
                    video_record.update({
                        "content_ref": "artifacts/edited_video.mp4",
                        "media_type": "video/mp4",
                        "sha256": video_hash,
                    })
                    video_path = root / video_record["content_ref"]
                    video_path.parent.mkdir(parents=True, exist_ok=True)
                    video_path.write_bytes(video_bytes)
                    records.append(video_record)
                    all_input_records.append(video_record)
                producer_envelopes.append({
                    "schema_version": "1.0.0", "project_id": "p",
                    "task_id": task_id, "module_id": module_id, "status": "PASS",
                    "contract_version": "1.0.0", "module_version": "1.0.0",
                    "input_artifacts": [], "artifacts": records,
                    "decisions": [], "warnings": [], "errors": [],
                    "validation_results": [{
                        "check_id": f"{module_id}-INT007",
                        "status": "PASS", "method": "TOOL_EXECUTION",
                        "summary": "Fixture-backed producer payloads are present for M07 readiness.",
                        "evidence_refs": [f"test-output://INT-007/{module_id}"],
                    }],
                })

            readiness = engine.check_module_readiness(producer_envelopes, "M07")
            self.assertEqual(readiness["status"], "PASS")
            self.assertEqual(readiness["required_producers"], [
                "M01", "M02", "M03", "M04", "M05", "M06"
            ])

            video_record = next(
                item for item in all_input_records
                if item["artifact_type"] == "edited_video"
            )
            video_bytes = (root / video_record["content_ref"]).read_bytes()
            video_hash = hashlib.sha256(video_bytes).hexdigest()
            release_fixture.release["candidate_asset_refs"][0].update({
                "asset_id": video_record["artifact_id"],
                "version": video_record["version"],
                "sha256": video_hash,
            })
            for index, item in enumerate(release_fixture.evidence_bundle["items"]):
                evidence_path = root / item["content_ref"]
                evidence_path.parent.mkdir(parents=True, exist_ok=True)
                if item["evidence_type"] == "video":
                    evidence_bytes = video_bytes
                    item["source_asset_id"] = video_record["artifact_id"]
                elif item["evidence_type"] == "audio":
                    evidence_bytes = audio_mix_bytes
                    item["source_asset_id"] = "audio-1"
                elif item["evidence_type"] == "measurement_report":
                    evidence_bytes = json.dumps({
                        "project_id": "p",
                        "video_asset_id": video_record["artifact_id"],
                        "video_sha256": video_hash,
                    }).encode("utf-8")
                elif item["evidence_type"] == "risk_acceptance":
                    evidence_bytes = json.dumps({
                        "project_id": "p",
                        "defect_id": release_fixture.defect["defect_id"],
                        **release_fixture.defect["risk_acceptance"],
                    }).encode("utf-8")
                elif (
                    item["evidence_type"] in {"inspection_note", "media_frame"}
                    and item["media_type"] == "application/json"
                ):
                    evidence_bytes = json.dumps({
                        "project_id": "p",
                        "video_asset_id": video_record["artifact_id"],
                        "video_sha256": video_hash,
                    }).encode("utf-8")
                else:
                    evidence_bytes = f"INT-007 evidence fixture {index}".encode("utf-8")
                evidence_path.write_bytes(evidence_bytes)
                item["sha256"] = hashlib.sha256(evidence_bytes).hexdigest()

            m07_payloads = {
                "test_report": release_fixture.test_report,
                "defect_record": release_fixture.defect,
                "evidence_bundle": release_fixture.evidence_bundle,
                "release_decision": release_fixture.release,
            }
            m07_task = "integration-int007-m07"
            output_records = [
                artifact_record("M07", m07_task, kind, f"int007-m07-{kind}")
                for kind in m07_payloads
            ]
            for record, payload in zip(output_records, m07_payloads.values()):
                write_payload(root, record, payload)

            m07_inputs = []
            for record in all_input_records:
                item = dict(record)
                item.pop("title", None)
                m07_inputs.append(item)
            m07_envelope = {
                "project_id": "p", "task_id": m07_task, "module_id": "M07",
                "input_artifacts": m07_inputs, "artifacts": output_records,
            }
            bound_readiness = engine.check_module_readiness(
                producer_envelopes, "M07",
                consumer_envelope=readiness_consumer_envelope(m07_envelope),
            )
            self.assertEqual(bound_readiness["consumer_input_binding"]["status"], "PASS")
            result = engine._validate_artifact_contents(m07_envelope)
            self.assertEqual(result["m07_bundle_status"], "PASS")
            expected_schema_count = 4 + sum(
                1 for item in m07_inputs
                if item["artifact_type"] in engine.catalog.get("artifact_schemas", {})
            )
            self.assertEqual(len(result["schema_validated_artifact_ids"]), expected_schema_count)

            empty_inputs = json.loads(json.dumps(m07_envelope))
            empty_inputs["input_artifacts"] = []
            with self.assertRaisesRegex(ValueError, "missing required upstream input artifacts"):
                engine._validate_artifact_contents(empty_inputs)

            release_record = next(
                item for item in output_records
                if item["artifact_type"] == "release_decision"
            )
            release_path = root / release_record["content_ref"]
            valid_release = json.loads(release_path.read_text(encoding="utf-8"))
            invalid_release = json.loads(json.dumps(valid_release))
            invalid_release["candidate_asset_refs"][0]["sha256"] = "f" * 64
            release_path.write_text(json.dumps(invalid_release), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "does not match supplied M06 edited_video bytes"):
                engine._validate_artifact_contents(m07_envelope)
            invalid_type_release = json.loads(json.dumps(valid_release))
            invalid_type_release["candidate_asset_refs"][0]["asset_type"] = "audio_mix"
            release_path.write_text(json.dumps(invalid_type_release), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "asset_type must be edited_video"):
                engine._validate_artifact_contents(m07_envelope)
            release_path.write_text(json.dumps(valid_release), encoding="utf-8")

            tampered = json.loads(json.dumps(m07_envelope))
            wrong_source = next(
                item for item in tampered["input_artifacts"]
                if item["artifact_type"] == "character_bible"
            )
            wrong_source["source_module_id"] = "M01"
            with self.assertRaisesRegex(ValueError, "character_bible must originate from M02"):
                engine._validate_artifact_contents(tampered)

            ci_log = root / "logs/ci.txt"
            ci_log.write_bytes(b"tampered evidence after bundle assembly")
            with self.assertRaisesRegex(ValueError, "M07 cross-artifact governance acceptance failed"):
                engine._validate_artifact_contents(m07_envelope)

            incomplete = json.loads(json.dumps(producer_envelopes))
            m04 = next(item for item in incomplete if item["module_id"] == "M04")
            m04["artifacts"] = [
                item for item in m04["artifacts"]
                if item["artifact_type"] != "cross_shot_continuity_sequence"
            ]
            with self.assertRaisesRegex(ValueError, "missing artifacts from M04"):
                engine.check_module_readiness(incomplete, "M07")


    def test_int_001_fixture_backed_m01_outputs_are_consumed_and_accepted_by_m02(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            contracts = root / "contracts"
            contracts.mkdir()
            (contracts / "module-catalog.json").write_text(
                (ROOT / "contracts/module-catalog.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            engine = WorkflowEngine(root=root)

            m01_payloads = {
                "story_concept": self.story.story,
                "narrative_outline": self.story.outline,
                "scene_breakdown": self.story.scenes,
                "character_motivation_map": self.story.motivation,
                "dialogue_script": self.story.dialogue,
                "causal_chain": self.story.causal,
                "narrative_constraints": self.story.constraints,
            }
            m01_task = "integration-m01-story"
            m01_records = [
                artifact_record("M01", m01_task, kind, f"m01-{kind}")
                for kind in m01_payloads
            ]
            for record, payload in zip(m01_records, m01_payloads.values()):
                write_payload(root, record, payload)

            m01_envelope = {
                "schema_version": "1.0.0",
                "project_id": "p",
                "task_id": m01_task,
                "module_id": "M01",
                "status": "PASS",
                "contract_version": "1.0.0",
                "module_version": "1.0.0",
                "input_artifacts": [],
                "artifacts": m01_records,
                "decisions": [],
                "warnings": [],
                "errors": [],
                "validation_results": [{
                    "check_id": "INT-001-M01-BUNDLE",
                    "status": "PASS",
                    "method": "TOOL_EXECUTION",
                    "summary": "M01 payload schemas and cross-artifact bundle validated.",
                    "evidence_refs": ["test-output://INT-001/M01"],
                }],
            }
            m01_result = engine._validate_artifact_contents(m01_envelope)
            self.assertEqual(m01_result["m01_bundle_status"], "PASS")
            self.assertEqual(len(m01_result["schema_validated_artifact_ids"]), 7)

            readiness = engine.check_module_readiness([m01_envelope], "M02")
            self.assertEqual(readiness["status"], "PASS")
            self.assertEqual(readiness["verified_artifacts_by_producer"]["M01"], sorted([
                "character_motivation_map", "scene_breakdown", "narrative_constraints"
            ]))

            m02_payloads = {
                "character_bible": self.character.bible,
                "character_continuity_sheet": self.character.sheet,
                "prop_state_ledger": self.character.props,
                "voice_identity_spec": self.character.voices,
                "character_continuity_sequence": self.character.sequence,
            }
            m02_task = "integration-m02-character"
            m02_records = [
                artifact_record("M02", m02_task, kind, f"m02-{kind}")
                for kind in m02_payloads
            ]
            for record, payload in zip(m02_records, m02_payloads.values()):
                write_payload(root, record, payload)

            required_m01_types = {
                "character_motivation_map", "scene_breakdown", "narrative_constraints"
            }
            m02_inputs = [
                dict(record, title=None)
                for record in m01_records
                if record["artifact_type"] in required_m01_types
            ]
            for record in m02_inputs:
                record.pop("title", None)

            m02_envelope = {
                "project_id": "p",
                "task_id": m02_task,
                "module_id": "M02",
                "input_artifacts": m02_inputs,
                "artifacts": m02_records,
            }
            bound_readiness = engine.check_module_readiness(
                [m01_envelope], "M02",
                consumer_envelope=readiness_consumer_envelope(m02_envelope),
            )
            self.assertEqual(bound_readiness["consumer_input_binding"]["status"], "PASS")
            m02_result = engine._validate_artifact_contents(m02_envelope)
            self.assertEqual(m02_result["m02_bundle_status"], "PASS")
            self.assertEqual(len(m02_result["schema_validated_artifact_ids"]), 8)

            # The consumer must fail closed if an upstream record is relabeled.
            tampered = json.loads(json.dumps(m02_envelope))
            tampered["input_artifacts"][0]["source_module_id"] = "M03"
            with self.assertRaisesRegex(ValueError, "must originate from M01"):
                engine._validate_artifact_contents(tampered)


if __name__ == "__main__":
    unittest.main()
