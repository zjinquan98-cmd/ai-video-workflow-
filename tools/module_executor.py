#!/usr/bin/env python3
"""Execute a workflow module through a configured external agent adapter.

The adapter is a user-supplied process. This tool does not itself provide an AI
model, API key, Codex runtime, or media-generation service.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from tools.media_hash import sha256_file
from tools.workflow_engine import WorkflowEngine
from tools.validate_artifact import validate as validate_artifact

ROOT = Path(__file__).resolve().parents[1]
REQUEST_SCHEMA = ROOT / "contracts/module-execution-request.schema.json"
SAFE_ARTIFACT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,95}$")


class ModuleExecutionError(RuntimeError):
    pass


def _validate_request(request: dict[str, Any]) -> None:
    schema = json.loads(REQUEST_SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = list(Draft202012Validator(schema).iter_errors(request))
    if errors:
        raise ValueError("execution request schema invalid: " + "; ".join(
            f"{'/'.join(map(str, error.absolute_path)) or '/'}: {error.message}"
            for error in errors
        ))


def _load_inputs(request: dict[str, Any], repo_root: Path) -> list[dict[str, Any]]:
    loaded = []
    for artifact in request["input_artifacts"]:
        ref = Path(artifact["content_ref"])
        if ref.is_absolute():
            raise ValueError(f"input content_ref must be repository-relative: {ref}")
        resolved = (repo_root / ref).resolve()
        if repo_root.resolve() not in resolved.parents:
            raise ValueError(f"input content_ref escapes repository root: {ref}")
        if not resolved.is_file():
            raise ValueError(f"input artifact content not found: {ref}")
        if resolved.stat().st_size > 10 * 1024 * 1024:
            raise ValueError(f"input artifact exceeds 10 MiB limit: {ref}")
        loaded.append({
            "reference": artifact,
            "content_text": resolved.read_text(encoding="utf-8"),
            "content_sha256": sha256_file(resolved),
        })
    return loaded


M07_REQUIRED_RELEASE_CHECKS = {
    "source_media_identity",
    "frame_plan_provenance",
    "timeline_asset_provenance",
    "structured_continuity",
    "frame_evidence_integrity",
    "visual_review_provenance",
    "frame_shot_coverage",
    "visual_review",
    "audio_video_sync",
    "technical_media_qc",
    "shot_media_acceptance",
    "render_provenance",
    "source_render_frame_comparison",
    "temporal_video_quality_review",
    "audio_listening_review",
}


def _validate_m06_media_delivery(
    envelope: dict[str, Any],
    payloads: dict[str, Any],
    request: dict[str, Any],
    repo_root: Path,
) -> None:
    """Bind M06 PASS to one real, hash-verified rendered MP4 and export manifest."""
    if request.get("module_id") != "M06" or envelope.get("status") != "PASS":
        return

    def fail(message: str) -> None:
        raise ModuleExecutionError("M06 PASS claim rejected: " + message)

    artifacts = envelope.get("artifacts", [])
    video_refs = [item for item in artifacts if item.get("artifact_type") == "edited_video"]
    export_refs = [item for item in artifacts if item.get("artifact_type") == "export_manifest"]
    if len(video_refs) != 1:
        fail("exactly one edited_video output is required")
    if len(export_refs) != 1:
        fail("exactly one export_manifest output is required")

    video_id = video_refs[0].get("artifact_id")
    export_id = export_refs[0].get("artifact_id")
    video = payloads.get(video_id)
    export = payloads.get(export_id)
    if not isinstance(video, dict) or not isinstance(export, dict):
        fail("edited_video and export_manifest payloads must be JSON objects")

    video_errors = validate_artifact("edited_video", video)
    if video_errors:
        fail("edited_video contract invalid: " + "; ".join(video_errors))
    export_errors = validate_artifact("export_manifest", export)
    if export_errors:
        fail("export_manifest contract invalid: " + "; ".join(export_errors))

    if video.get("project_id") != request.get("project_id"):
        fail("edited_video project_id does not match the execution request")
    for field in ("project_id", "video_asset_id", "file_name", "media_type", "size_bytes", "sha256"):
        export_field = "file_name" if field == "file_name" else field
        if export.get(export_field) != video.get(field):
            fail(f"export_manifest {export_field} does not match edited_video")

    if export.get("edited_video_artifact_id") != video_id:
        fail("export_manifest edited_video_artifact_id does not reference the exact edited_video artifact")

    relative = Path(video["file_path"])
    if relative.is_absolute() or "\\" in video["file_path"] or ".." in relative.parts:
        fail("edited_video file_path must be a normalized repository-relative path without traversal")
    candidate = repo_root / relative
    try:
        resolved_root = repo_root.resolve(strict=True)
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(resolved_root)
    except (OSError, ValueError):
        fail("edited_video file_path is missing or escapes the repository workspace")
    current = candidate
    while current != repo_root and current != current.parent:
        if current.is_symlink():
            fail("edited_video file_path must not traverse symlinks")
        current = current.parent
    if not resolved.is_file():
        fail("edited_video file_path must identify a regular file")
    if resolved.stat().st_size != video["size_bytes"]:
        fail("edited_video size_bytes does not match the current file")
    actual_hash = sha256_file(resolved)
    if actual_hash != video["sha256"]:
        fail("edited_video sha256 does not match the current file")


def _resolve_m07_workspace_path(
    repo_root: Path,
    value: str,
    label: str,
    expect_directory: bool = False,
) -> Path:
    if not isinstance(value, str) or not value:
        raise ModuleExecutionError(f"M07 trusted release gate rejected: {label} must be a non-empty path")
    relative = Path(value)
    if relative.is_absolute() or "\\" in value or ".." in relative.parts:
        raise ModuleExecutionError(f"M07 trusted release gate rejected: {label} must be a normalized workspace-relative path")
    candidate = repo_root / relative
    try:
        root = repo_root.resolve(strict=True)
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError) as exc:
        raise ModuleExecutionError(f"M07 trusted release gate rejected: {label} is missing or escapes the workspace") from exc
    current = candidate
    while current != repo_root and current != current.parent:
        if current.is_symlink():
            raise ModuleExecutionError(f"M07 trusted release gate rejected: {label} must not traverse symlinks")
        current = current.parent
    if expect_directory and not resolved.is_dir():
        raise ModuleExecutionError(f"M07 trusted release gate rejected: {label} must be an existing directory")
    if not expect_directory and not resolved.is_file():
        raise ModuleExecutionError(f"M07 trusted release gate rejected: {label} must be an existing regular file")
    return resolved


def _run_trusted_m07_release_gate(
    envelope: dict[str, Any],
    payloads: dict[str, Any],
    request: dict[str, Any],
    inputs: list[dict[str, Any]],
    repo_root: Path,
) -> None:
    """Run the repository's release-gate implementation in-process for every M07 PASS."""
    if request.get("module_id") != "M07" or envelope.get("status") != "PASS":
        return

    def fail(message: str) -> None:
        raise ModuleExecutionError("M07 trusted release gate rejected PASS: " + message)

    def unique_input(artifact_type: str) -> dict[str, Any]:
        found = [item for item in inputs if item.get("reference", {}).get("artifact_type") == artifact_type]
        if len(found) != 1:
            fail(f"exactly one {artifact_type} input is required")
        return found[0]

    def unique_output(artifact_type: str) -> tuple[dict[str, Any], dict[str, Any]]:
        refs = [item for item in envelope.get("artifacts", []) if item.get("artifact_type") == artifact_type]
        if len(refs) != 1:
            fail(f"exactly one {artifact_type} output is required")
        payload = payloads.get(refs[0].get("artifact_id"))
        if not isinstance(payload, dict):
            fail(f"{artifact_type} output payload must be a JSON object")
        return refs[0], payload

    manifest_input = unique_input("release_gate_execution_manifest")
    if manifest_input.get("reference", {}).get("source_module_id") != "EXTERNAL":
        fail("release_gate_execution_manifest must originate from EXTERNAL")
    try:
        manifest = json.loads(manifest_input["content_text"])
    except (KeyError, json.JSONDecodeError, TypeError) as exc:
        fail(f"execution manifest cannot be parsed: {exc}")
    manifest_errors = validate_artifact("release_gate_execution_manifest", manifest)
    if manifest_errors:
        fail("execution manifest contract invalid: " + "; ".join(manifest_errors))
    if manifest.get("project_id") != request.get("project_id"):
        fail("execution manifest project_id does not match the execution request")

    video_input = unique_input("edited_video")
    export_input = unique_input("export_manifest")
    timeline_input = unique_input("edit_timeline")
    continuity_input = unique_input("cross_shot_continuity_sequence")
    audio_input = unique_input("audio_review_input")
    expected_sources = {
        "edited_video": "M06",
        "export_manifest": "M06",
        "edit_timeline": "M06",
        "cross_shot_continuity_sequence": "M04",
        "audio_review_input": "EXTERNAL",
    }
    for item, label in (
        (video_input, "edited_video"),
        (export_input, "export_manifest"),
        (timeline_input, "edit_timeline"),
        (continuity_input, "cross_shot_continuity_sequence"),
        (audio_input, "audio_review_input"),
    ):
        ref = item.get("reference", {})
        expected_source = expected_sources[label]
        if ref.get("source_module_id") != expected_source:
            fail(
                f"{label} source_module_id must be {expected_source}, "
                f"got {ref.get('source_module_id')!r}"
            )

    try:
        video = json.loads(video_input["content_text"])
        export = json.loads(export_input["content_text"])
    except (KeyError, json.JSONDecodeError, TypeError) as exc:
        fail(f"M06 video handoff cannot be parsed: {exc}")
    for schema_name, payload in (("edited_video", video), ("export_manifest", export)):
        errors = validate_artifact(schema_name, payload)
        if errors:
            fail(f"{schema_name} input contract invalid: " + "; ".join(errors))
    video_ref = video_input["reference"]
    if export.get("edited_video_artifact_id") != video_ref.get("artifact_id"):
        fail("M06 export manifest does not reference the exact edited_video input artifact")
    for field in ("project_id", "video_asset_id", "file_name", "media_type", "size_bytes", "sha256"):
        if export.get(field) != video.get(field):
            fail(f"M06 export manifest {field} does not match edited_video")
    if video.get("project_id") != request.get("project_id"):
        fail("M06 edited_video project_id does not match the M07 execution request")
    if manifest.get("video_asset_id") != video.get("video_asset_id"):
        fail("execution manifest video_asset_id does not match the M06 edited_video")
    if manifest.get("video_sha256") != video.get("sha256"):
        fail("execution manifest video_sha256 does not match the M06 edited_video")
    video_path = _resolve_m07_workspace_path(repo_root, video.get("file_path"), "M06 final video")
    if video_path.name != video.get("file_name"):
        fail("M06 final video filename does not match its resolved path")
    if video_path.stat().st_size != video.get("size_bytes") or sha256_file(video_path) != video.get("sha256"):
        fail("M06 final video bytes changed after the M06 handoff")

    def input_path(item: dict[str, Any], label: str) -> Path:
        reference = item.get("reference", {})
        resolved = _resolve_m07_workspace_path(repo_root, reference.get("content_ref"), label)
        if sha256_file(resolved) != item.get("content_sha256"):
            fail(f"{label} changed after the executor loaded it")
        return resolved

    manifest_file_path = input_path(manifest_input, "external trusted release gate manifest")
    video_metadata_path = input_path(video_input, "M06 edited_video metadata")
    export_metadata_path = input_path(export_input, "M06 export_manifest metadata")
    timeline_path = input_path(timeline_input, "M06 edit timeline input")
    continuity_path = input_path(continuity_input, "M04 continuity sequence input")
    audio_input_path = input_path(audio_input, "external audio review input")
    if sha256_file(audio_input_path) != audio_input.get("content_sha256"):
        fail("external audio review input changed after it was loaded")

    manifest_path_fields = {
        "frame_manifest_path": "media_frame_evidence",
        "visual_review_report_path": "visual_review_report",
        "media_sync_report_path": "media_sync_report",
        "technical_qc_report_path": "media_technical_qc_report",
        "frame_sample_plan_path": "frame_sample_plan",
    }
    evidence_hash_fields = {
        "frame_manifest_path": "frame_manifest_sha256",
        "visual_review_input_path": "visual_review_input_sha256",
        "visual_review_report_path": "visual_review_report_sha256",
        "media_sync_report_path": "media_sync_report_sha256",
        "technical_qc_report_path": "technical_qc_report_sha256",
        "frame_sample_plan_path": "frame_sample_plan_sha256",
        "render_receipt_path": "render_receipt_sha256",
        "source_render_comparison_path": "source_render_comparison_sha256",
        "temporal_review_manifest_path": "temporal_review_manifest_sha256",
        "temporal_review_input_path": "temporal_review_input_sha256",
        "temporal_review_report_path": "temporal_review_report_sha256",
    }
    evidence_paths = {}
    for field, hash_field in evidence_hash_fields.items():
        resolved = _resolve_m07_workspace_path(repo_root, manifest[field], field)
        if sha256_file(resolved) != manifest[hash_field]:
            fail(f"{field} SHA-256 does not match the external trusted manifest")
        evidence_paths[field] = resolved
    asset_archive_dir = _resolve_m07_workspace_path(repo_root, manifest["asset_archive_dir"], "asset_archive_dir", True)
    shot_acceptance_dir = _resolve_m07_workspace_path(repo_root, manifest["shot_acceptance_dir"], "shot_acceptance_dir", True)

    for field, artifact_type in manifest_path_fields.items():
        _, payload = unique_output(artifact_type)
        try:
            on_disk = json.loads(evidence_paths[field].read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            fail(f"{field} cannot be read as JSON: {exc}")
        if on_disk != payload:
            fail(f"{artifact_type} output payload differs from the independently addressed evidence file")

    _, audio_report = unique_output("audio_review_report")
    audio_errors = validate_artifact("audio_review_report", audio_report)
    if audio_errors:
        fail("audio_review_report contract invalid: " + "; ".join(audio_errors))

    from tools.release_gate import build_release_report, ReleaseGateError

    try:
        with tempfile.TemporaryDirectory(prefix="m07-trusted-gate-", dir=repo_root) as temp_name:
            audio_report_path = Path(temp_name) / "audio-review-report.json"
            audio_report_path.write_text(json.dumps(audio_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            trusted_report = build_release_report(
                video_path,
                continuity_path,
                evidence_paths["frame_manifest_path"],
                evidence_paths["visual_review_report_path"],
                evidence_paths["media_sync_report_path"],
                evidence_paths["technical_qc_report_path"],
                shot_acceptance_dir,
                evidence_paths["visual_review_input_path"],
                timeline_path,
                evidence_paths["frame_sample_plan_path"],
                asset_archive_dir,
                evidence_paths["render_receipt_path"],
                evidence_paths["source_render_comparison_path"],
                evidence_paths["temporal_review_manifest_path"],
                evidence_paths["temporal_review_input_path"],
                evidence_paths["temporal_review_report_path"],
                audio_input_path,
                audio_report_path,
            )
    except (OSError, ValueError, KeyError, TypeError, ReleaseGateError) as exc:
        fail(f"trusted in-process release gate execution failed: {exc}")

    if trusted_report.get("status") != "PASS":
        failed = [
            f"{item.get('check_id')}={item.get('status')}"
            for item in trusted_report.get("checks", [])
            if item.get("status") != "PASS"
        ]
        fail("trusted release gate status is not PASS: " + ", ".join(failed))

    gate_ref, _ = unique_output("release_gate_report")
    payloads[gate_ref["artifact_id"]] = trusted_report


def _validate_m07_pass_claim(
    envelope: dict[str, Any],
    payloads: dict[str, Any],
    request: dict[str, Any],
    inputs: list[dict[str, Any]],
) -> None:
    """Require M07 PASS to carry a complete, schema-valid, identity-bound release decision.

    This is an independent contract/consistency check, not a cryptographic
    attestation that the adapter actually ran the media checks or that a human
    reviewer was truthful. The adapter process remains outside this executor's
    trust boundary.
    """
    if request.get("module_id") != "M07" or envelope.get("status") != "PASS":
        return

    def fail(message: str) -> None:
        raise ModuleExecutionError("M07 PASS claim rejected: " + message)

    artifacts = envelope.get("artifacts", [])
    gate_refs = [item for item in artifacts if item.get("artifact_type") == "release_gate_report"]
    audio_refs = [item for item in artifacts if item.get("artifact_type") == "audio_review_report"]
    if len(gate_refs) != 1:
        fail("exactly one release_gate_report output is required")
    if len(audio_refs) != 1:
        fail("exactly one audio_review_report output is required")

    gate_payload = payloads.get(gate_refs[0].get("artifact_id"))
    audio_payload = payloads.get(audio_refs[0].get("artifact_id"))
    if not isinstance(gate_payload, dict):
        fail("release_gate_report payload must be a JSON object")
    if not isinstance(audio_payload, dict):
        fail("audio_review_report payload must be a JSON object")

    gate_errors = validate_artifact("release_gate_report", gate_payload)
    if gate_errors:
        fail("release_gate_report contract invalid: " + "; ".join(gate_errors))
    audio_errors = validate_artifact("audio_review_report", audio_payload)
    if audio_errors:
        fail("audio_review_report contract invalid: " + "; ".join(audio_errors))

    if gate_payload.get("status") != "PASS":
        fail(f"release_gate_report status is {gate_payload.get('status')!r}, not PASS")
    if gate_payload.get("project_id") != request.get("project_id"):
        fail("release_gate_report project_id does not match the execution request")

    checks = gate_payload.get("checks", [])
    check_ids = [item.get("check_id") for item in checks]
    if len(check_ids) != len(set(check_ids)):
        fail("release_gate_report contains duplicate check IDs")
    missing = sorted(M07_REQUIRED_RELEASE_CHECKS - set(check_ids))
    extra = sorted(set(check_ids) - M07_REQUIRED_RELEASE_CHECKS)
    if missing or extra:
        fail(f"release_gate_report check coverage mismatch; missing={missing}, extra={extra}")
    non_pass = sorted(
        f"{item.get('check_id')}={item.get('status')}"
        for item in checks if item.get("status") != "PASS"
    )
    if non_pass:
        fail("release_gate_report contains non-PASS checks: " + ", ".join(non_pass))

    audio_inputs = [
        item for item in inputs
        if item.get("reference", {}).get("artifact_type") == "audio_review_input"
    ]
    if len(audio_inputs) != 1:
        fail("exactly one external audio_review_input is required")
    try:
        audio_input = json.loads(audio_inputs[0]["content_text"])
    except (KeyError, json.JSONDecodeError, TypeError) as exc:
        fail(f"audio_review_input cannot be parsed: {exc}")
    input_errors = validate_artifact("audio_review_input", audio_input)
    if input_errors:
        fail("audio_review_input contract invalid: " + "; ".join(input_errors))

    identity_fields = ("project_id", "video_asset_id", "video_file_name", "video_sha256")
    for field in identity_fields:
        expected = audio_input.get(field)
        if audio_payload.get(field) != expected:
            fail(f"audio_review_report {field} does not match the supplied reviewer input")
        if gate_payload.get(field) != expected:
            fail(f"release_gate_report {field} does not match the supplied reviewer input")
    if audio_payload.get("status") != "PASS":
        fail(f"audio_review_report status is {audio_payload.get('status')!r}, not PASS")
    if audio_payload.get("failed_assessments"):
        fail("audio_review_report has failed, blocked, or not-run assessments")
    for category, counts in audio_payload.get("category_summary", {}).items():
        if (
            counts.get("PASS") != 1
            or counts.get("FAIL") != 0
            or counts.get("BLOCKED") != 0
            or counts.get("NOT RUN") != 0
        ):
            fail(f"audio_review_report category {category!r} is not fully PASS")
    if audio_payload.get("review_input_sha256") != audio_inputs[0].get("content_sha256"):
        fail("audio_review_report review_input_sha256 does not match the exact input file bytes")


def execute_module(
    request: dict[str, Any],
    adapter_command: list[str],
    output_dir: Path,
    repo_root: Path = ROOT,
    timeout_seconds: int = 900,
) -> dict[str, Any]:
    _validate_request(request)
    if (
        not isinstance(adapter_command, list)
        or not adapter_command
        or not all(isinstance(part, str) and part for part in adapter_command)
    ):
        raise ValueError("adapter command must be a non-empty string array")
    if output_dir.exists():
        raise ValueError(f"output directory already exists: {output_dir}")
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be positive")

    engine = WorkflowEngine(root=repo_root)
    module = engine.modules[request["module_id"]]
    skill_path = repo_root / "skills" / module["slug"] / "SKILL.md"
    if not skill_path.is_file():
        raise ModuleExecutionError(f"canonical skill file missing: {skill_path}")
    inputs = _load_inputs(request, repo_root)

    adapter_payload = {
        "protocol_version": "1.0.0",
        "request": request,
        "contract_version": engine.catalog["contract_version"],
        "envelope_schema": json.loads((repo_root / "contracts" / "module-envelope.schema.json").read_text(encoding="utf-8")),
        "module": {
            "module_id": module["module_id"],
            "slug": module["slug"],
            "name": module["name"],
            "declared_outputs": module["produces"],
        },
        "skill": {
            "path": str(skill_path.relative_to(repo_root)),
            "instructions": skill_path.read_text(encoding="utf-8"),
        },
        "input_artifacts": inputs,
        "output_protocol": {
            "stdout_json": {
                "envelope": "Complete module exchange envelope object",
                "artifact_payloads": "Object keyed by artifact_id; each value is the JSON payload for that output artifact",
            },
            "content_ref_rule": "The executor replaces artifact content_ref with artifacts/<artifact_id>.json and computes sha256.",
        },
    }

    try:
        result = subprocess.run(
            adapter_command,
            input=json.dumps(adapter_payload, ensure_ascii=False),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
            cwd=repo_root,
        )
    except FileNotFoundError as exc:
        raise ModuleExecutionError(f"adapter executable not found: {adapter_command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ModuleExecutionError(f"adapter timed out after {timeout_seconds} seconds") from exc
    if result.returncode != 0:
        raise ModuleExecutionError(
            f"adapter exited with code {result.returncode}; stderr: {result.stderr[-2000:]}"
        )
    try:
        adapter_result = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ModuleExecutionError("adapter stdout must be one JSON object") from exc
    if not isinstance(adapter_result, dict) or not isinstance(adapter_result.get("envelope"), dict):
        raise ModuleExecutionError("adapter response must contain an envelope object")
    envelope = adapter_result["envelope"]
    payloads = adapter_result.get("artifact_payloads")
    if not isinstance(payloads, dict):
        raise ModuleExecutionError("adapter response must contain artifact_payloads object")

    for key in ("project_id", "task_id", "module_id"):
        if envelope.get(key) != request[key]:
            raise ModuleExecutionError(f"adapter envelope {key} does not match execution request")
    if envelope.get("input_artifacts") != request["input_artifacts"]:
        raise ModuleExecutionError("adapter envelope input_artifacts differ from the execution request")
    if envelope.get("module_version") != request["module_version"]:
        raise ModuleExecutionError("adapter envelope module_version does not match execution request")
    if envelope.get("contract_version") != engine.catalog["contract_version"]:
        raise ModuleExecutionError("adapter envelope contract_version does not match module catalog")

    artifacts = envelope.get("artifacts", [])
    artifact_ids = [item.get("artifact_id") for item in artifacts]
    if len(artifact_ids) != len(set(artifact_ids)):
        raise ModuleExecutionError("adapter returned duplicate artifact IDs")
    if set(payloads) != set(artifact_ids):
        raise ModuleExecutionError("artifact_payloads keys must exactly match envelope artifact IDs")
    for artifact in artifacts:
        artifact_id = artifact["artifact_id"]
        if not SAFE_ARTIFACT_ID.fullmatch(artifact_id):
            raise ModuleExecutionError(f"unsafe artifact_id: {artifact_id!r}")
        artifact["content_ref"] = f"artifacts/{artifact_id}.json"
        artifact["media_type"] = "application/json"

    # Enforce the existing creative-artifact contracts for the M04/M05
    # production handoff before any output is persisted. Other modules retain
    # their existing specialized validation gates until their schemas/policies
    # are explicitly mapped and covered by fixtures.
    handoff_schema_types = {
        "M04": {"cross_shot_continuity_sequence", "video_generation_requests"},
        "M05": {"shot_audio_context"},
    }.get(request.get("module_id"), set())
    for artifact in artifacts:
        artifact_type = artifact.get("artifact_type")
        if artifact_type not in handoff_schema_types:
            continue
        payload = payloads.get(artifact.get("artifact_id"))
        if not isinstance(payload, dict):
            raise ModuleExecutionError(f"{artifact_type} payload must be a JSON object")
        payload_errors = validate_artifact(artifact_type, payload)
        if payload_errors:
            raise ModuleExecutionError(
                f"{artifact_type} contract invalid: " + "; ".join(payload_errors)
            )

    envelope_errors = engine.validate_envelope(envelope)
    if envelope_errors:
        raise ModuleExecutionError("module envelope rejected: " + "; ".join(envelope_errors))
    _validate_m06_media_delivery(envelope, payloads, request, repo_root)
    _run_trusted_m07_release_gate(envelope, payloads, request, inputs, repo_root)
    _validate_m07_pass_claim(envelope, payloads, request, inputs)
    for artifact in artifacts:
        if artifact["source_task_id"] != request["task_id"]:
            raise ModuleExecutionError(
                f"artifact {artifact['artifact_id']} source_task_id does not match request task_id"
            )

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="module-exec-", dir=output_dir.parent) as temp_name:
        staging = Path(temp_name)
        artifact_dir = staging / "artifacts"
        artifact_dir.mkdir()
        for artifact in artifacts:
            artifact_id = artifact["artifact_id"]
            payload_path = artifact_dir / f"{artifact_id}.json"
            payload_path.write_text(
                json.dumps(payloads[artifact_id], ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            artifact["sha256"] = sha256_file(payload_path)
        final_errors = engine.validate_envelope(envelope)
        if final_errors:
            raise ModuleExecutionError("persisted envelope rejected: " + "; ".join(final_errors))
        envelope_path = staging / "module-envelope.json"
        envelope_path.write_text(json.dumps(envelope, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        record = {
            "execution_version": "1.0.0",
            "project_id": request["project_id"],
            "task_id": request["task_id"],
            "module_id": request["module_id"],
            "adapter_executable": Path(adapter_command[0]).name,
            "adapter_metadata": adapter_result.get("adapter_metadata", {}) if isinstance(adapter_result.get("adapter_metadata", {}), dict) else {},
            "executed_at_utc": datetime.now(timezone.utc).isoformat(),
            "adapter_exit_code": result.returncode,
            "status": envelope["status"],
            "artifact_count": len(artifacts),
            "envelope_sha256": sha256_file(envelope_path),
            "scope": "External adapter process execution. Model/provider identity and service-side execution are only as trustworthy as the configured adapter.",
        }
        (staging / "execution-record.json").write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        staging.rename(output_dir)

    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--adapter-command", required=True, type=Path, help="JSON file containing argv array; no shell is used")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--timeout-seconds", type=int, default=900)
    args = parser.parse_args()
    try:
        request = json.loads(args.request.read_text(encoding="utf-8"))
        command = json.loads(args.adapter_command.read_text(encoding="utf-8"))
        record = execute_module(request, command, args.output_dir, timeout_seconds=args.timeout_seconds)
    except (OSError, json.JSONDecodeError, ValueError, ModuleExecutionError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps(record, ensure_ascii=False, indent=2))
    if record["status"] == "PASS":
        return 0
    if record["status"] == "FAIL":
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
