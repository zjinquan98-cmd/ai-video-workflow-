#!/usr/bin/env python3
"""Compile verified M04 shot prompts and M05 audio context into queue-ready requests."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from tools.video_generation_router import validate_request, VideoRoutingError

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_SCHEMA = ROOT / "contracts" / "video-generation-manifest.schema.json"
AUDIO_SCHEMA = ROOT / "contracts" / "shot-audio-context.schema.json"
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
CONTEXT_LABELS = {
    "character_identity_and_state": "CHARACTER IDENTITY AND STATE",
    "wardrobe_and_accessories": "WARDROBE AND ACCESSORIES",
    "props_and_ownership": "PROPS AND OWNERSHIP",
    "spatial_blocking": "SPATIAL BLOCKING AND SCREEN DIRECTION",
    "camera_and_lens": "CAMERA, LENS AND MOVEMENT",
    "lighting_and_exposure": "LIGHTING AND EXPOSURE",
    "audio_and_sync": "AUDIO AND SYNCHRONIZATION",
    "continuity_constraints": "MANDATORY CONTINUITY CONSTRAINTS",
}


class ShotBuildError(RuntimeError):
    pass


def _load_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ShotBuildError(f"cannot read JSON file {path}: {type(exc).__name__}") from exc
    if not isinstance(value, dict):
        raise ShotBuildError(f"expected a JSON object: {path}")
    return value


def _verified_module_payload(envelope_path: Path, module_id: str, artifact_type: str) -> tuple[dict[str, Any], dict[str, Any]]:
    envelope = _load_json(envelope_path)
    if envelope.get("module_id") != module_id:
        raise ShotBuildError(f"source envelope must belong to {module_id}")
    if envelope.get("status") != "PASS":
        raise ShotBuildError(f"{module_id} envelope must have PASS status before queue compilation")
    matches = [item for item in envelope.get("artifacts", []) if item.get("artifact_type") == artifact_type]
    if len(matches) != 1:
        raise ShotBuildError(f"{module_id} envelope must declare exactly one {artifact_type} artifact")
    artifact = matches[0]
    relative = Path(artifact.get("content_ref", ""))
    if relative.is_absolute():
        raise ShotBuildError(f"{module_id} artifact content_ref must be relative to its task output directory")
    task_root = envelope_path.parent.resolve()
    candidate_path = task_root / relative
    if candidate_path.is_symlink():
        raise ShotBuildError(f"{module_id} artifact payload must not be a symlink")
    payload_path = candidate_path.resolve()
    if task_root not in payload_path.parents or not payload_path.is_file():
        raise ShotBuildError(f"{module_id} artifact payload is missing or escapes its task output directory")
    expected_hash = artifact.get("sha256")
    actual_hash = hashlib.sha256(payload_path.read_bytes()).hexdigest()
    if not expected_hash or expected_hash.lower() != actual_hash:
        raise ShotBuildError(f"{module_id} artifact SHA-256 does not match the persisted payload")
    return envelope, _load_json(payload_path)


def _validate_manifest(payload: dict[str, Any]) -> None:
    schema = json.loads(MANIFEST_SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = list(Draft202012Validator(schema).iter_errors(payload))
    if errors:
        raise ShotBuildError("M04 video-generation manifest invalid: " + "; ".join(
            f"{'/'.join(map(str, error.absolute_path)) or '/'}: {error.message}"
            for error in errors
        ))
    shot_ids = [shot["shot_id"] for shot in payload["shots"]]
    if len(shot_ids) != len(set(shot_ids)):
        raise ShotBuildError("M04 manifest contains duplicate shot_id values")


def compile_m04_artifact(envelope_path: Path, audio_envelope_path: Path, output_path: Path) -> list[dict[str, Any]]:
    envelope, payload = _verified_module_payload(envelope_path, "M04", "video_generation_requests")
    audio_envelope, audio_payload = _verified_module_payload(audio_envelope_path, "M05", "shot_audio_context")
    project_id = envelope.get("project_id")
    if not isinstance(project_id, str) or not project_id:
        raise ShotBuildError("M04 envelope has no valid project_id")
    if audio_envelope.get("project_id") != project_id or audio_payload.get("project_id") != project_id:
        raise ShotBuildError("M04 and M05 project_id values must match exactly")

    _validate_manifest(payload)
    audio_schema = json.loads(AUDIO_SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(audio_schema)
    audio_errors = list(Draft202012Validator(audio_schema).iter_errors(audio_payload))
    if audio_errors:
        raise ShotBuildError("M05 shot audio context invalid: " + "; ".join(
            f"{'/'.join(map(str, error.absolute_path)) or '/'}: {error.message}" for error in audio_errors
        ))
    audio_ids = [item["shot_id"] for item in audio_payload["shots"]]
    shot_ids = [item["shot_id"] for item in payload["shots"]]
    if len(audio_ids) != len(set(audio_ids)) or audio_ids != shot_ids:
        raise ShotBuildError("M05 audio context shot IDs must match M04 exactly and preserve order, with no duplicates")
    audio_by_shot = {item["shot_id"]: item for item in audio_payload["shots"]}

    requests: list[dict[str, Any]] = []
    for shot in payload["shots"]:
        if not SAFE_ID.fullmatch(shot["shot_id"]):
            raise ShotBuildError(f"unsafe shot_id: {shot['shot_id']!r}")
        context = dict(shot["continuity_context"])
        audio = audio_by_shot[shot["shot_id"]]
        cue_ids = audio["cue_ids"]
        audio_detail = audio["audio_and_sync"]
        if audio.get("mix_notes"):
            audio_detail += "\nMix notes: " + audio["mix_notes"]
        audio_detail += "\nCue IDs: " + (", ".join(cue_ids) if cue_ids else "none (intentional silence)")
        context["audio_and_sync"] += "\n\nM05 APPROVED SHOT AUDIO PLAN:\n" + audio_detail
        context_block = "\n\n".join(
            f"[{CONTEXT_LABELS[key]}]\n{context[key]}"
            for key in CONTEXT_LABELS
        )
        prompt = shot["prompt"].rstrip() + "\n\n[SHOT-SPECIFIC CONTINUITY CONTRACT]\n" + context_block
        request: dict[str, Any] = {
            "schema_version": "1.0.0",
            "project_id": project_id,
            "shot_id": shot["shot_id"],
            "platform": shot["platform"],
            "prompt": prompt,
            "continuity_context": context,
            "audio_cue_ids": cue_ids,
        }
        request.update(shot.get("platform_options", {}))
        try:
            validate_request(request)
        except VideoRoutingError as exc:
            raise ShotBuildError(f"compiled request for {shot['shot_id']} is invalid: {exc}") from exc
        requests.append(request)

    if output_path.exists():
        raise ShotBuildError(f"output already exists: {output_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(output_path.name + ".tmp")
    try:
        temporary.write_text(json.dumps(requests, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(output_path)
    finally:
        if temporary.exists():
            temporary.unlink()
    return requests


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--m04-envelope", required=True, type=Path)
    parser.add_argument("--m05-envelope", required=True, type=Path, help="PASS M05 envelope with shot_audio_context artifact")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        requests = compile_m04_artifact(args.m04_envelope, args.m05_envelope, args.output)
    except (OSError, ValueError, ShotBuildError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps({"status": "PASS", "shot_count": len(requests), "requests_file": str(args.output)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
