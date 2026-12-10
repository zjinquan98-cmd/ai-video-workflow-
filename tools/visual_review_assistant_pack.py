#!/usr/bin/env python3
"""Compile an evidence-linked, human-supervised multimodal visual-review packet."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

from tools.validate_artifact import validate as validate_artifact
from tools.continuity_engine import ContinuityEngine

SAFE_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}\\.jpg$")
CATEGORIES = (
    "character_identity", "wardrobe", "prop_continuity", "screen_direction",
    "eyeline", "spatial_continuity", "lighting_continuity", "camera_continuity",
)


class VisualReviewPackError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path: Path, label: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise VisualReviewPackError(f"{label} must be a regular non-symlink file")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VisualReviewPackError(f"cannot read {label}: {exc}") from exc
    if not isinstance(payload, dict):
        raise VisualReviewPackError(f"{label} root must be a JSON object")
    return payload


def build_packet(manifest_path: Path, continuity_path: Path) -> dict[str, Any]:
    manifest = _read_json(manifest_path, "frame manifest")
    continuity = _read_json(continuity_path, "continuity sequence")
    errors = validate_artifact("media_frame_evidence", manifest)
    if errors:
        raise VisualReviewPackError("frame manifest contract invalid: " + "; ".join(errors))
    errors = ContinuityEngine().validate_sequence(continuity)
    if errors:
        raise VisualReviewPackError("continuity sequence invalid: " + "; ".join(errors))
    if manifest["project_id"] != continuity["project_id"]:
        raise VisualReviewPackError("project_id mismatch between frame manifest and continuity sequence")

    frame_root = manifest_path.parent.resolve()
    frames = []
    seen_samples: set[str] = set()
    shot_ids = set(continuity["shot_order"])
    states_by_shot: dict[str, list[dict[str, Any]]] = {}
    for state in continuity.get("states", []):
        shot_id = state.get("shot_id")
        if shot_id in shot_ids:
            states_by_shot.setdefault(shot_id, []).append(state)
    specs_by_shot = {item["shot_id"]: item for item in continuity.get("shot_specs", []) if item.get("shot_id") in shot_ids}
    contexts_by_shot = {item["shot_id"]: item for item in continuity.get("shot_contexts", []) if item.get("shot_id") in shot_ids}
    events_by_shot: dict[str, list[dict[str, Any]]] = {}
    for event in continuity.get("events", []):
        if event.get("shot_id") in shot_ids:
            events_by_shot.setdefault(event["shot_id"], []).append(event)

    for sample in manifest["samples"]:
        sample_id = sample["sample_id"]
        if sample_id in seen_samples:
            raise VisualReviewPackError(f"duplicate sample_id: {sample_id}")
        seen_samples.add(sample_id)
        filename = sample["image_file"]
        if not SAFE_FILE.fullmatch(filename):
            raise VisualReviewPackError(f"unsafe frame filename: {filename}")
        candidate = frame_root / filename
        if candidate.is_symlink() or not candidate.is_file():
            raise VisualReviewPackError(f"frame must be a regular non-symlink file: {filename}")
        resolved = candidate.resolve()
        if resolved.parent != frame_root:
            raise VisualReviewPackError(f"frame path escapes manifest directory: {filename}")
        if candidate.stat().st_size != sample["file_size_bytes"]:
            raise VisualReviewPackError(f"frame file size mismatch: {sample_id}")
        if _sha256(candidate) != sample["sha256"]:
            raise VisualReviewPackError(f"frame SHA-256 mismatch: {sample_id}")
        shot_id = sample["shot_id"]
        if shot_id not in shot_ids:
            raise VisualReviewPackError(f"frame references shot outside approved sequence: {shot_id}")
        frames.append({
            "sample_id": sample_id,
            "shot_id": shot_id,
            "timestamp_seconds": sample["timestamp_seconds"],
            "purpose": sample["purpose"],
            "image_file": filename,
            "image_path": str(resolved),
            "sha256": sample["sha256"],
            "file_size_bytes": sample["file_size_bytes"],
            "width": sample["width"],
            "height": sample["height"],
            "expected_continuity": {
                "character_and_prop_states": states_by_shot.get(shot_id, []),
                "shot_spec": specs_by_shot.get(shot_id),
                "shot_context": contexts_by_shot.get(shot_id),
                "planned_events": events_by_shot.get(shot_id, []),
            },
        })

    response_schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["findings", "unobservable_categories"],
        "properties": {
            "findings": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["sample_id", "category", "observation", "evidence_detail", "confidence", "human_confirmation_required"],
                    "properties": {
                        "sample_id": {"type": "string"},
                        "category": {"enum": list(CATEGORIES)},
                        "observation": {"type": "string", "minLength": 1},
                        "evidence_detail": {"type": "string", "minLength": 1},
                        "confidence": {"enum": ["low", "medium", "high"]},
                        "human_confirmation_required": {"const": True},
                    },
                },
            },
            "unobservable_categories": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["sample_id", "category", "reason"],
                    "properties": {
                        "sample_id": {"type": "string"},
                        "category": {"enum": list(CATEGORIES)},
                        "reason": {"type": "string", "minLength": 1},
                    },
                },
            },
        },
    }
    return {
        "packet_version": "1.0.0",
        "project_id": manifest["project_id"],
        "video_asset_id": manifest["video_asset_id"],
        "frame_manifest_sha256": _sha256(manifest_path),
        "continuity_sequence_sha256": _sha256(continuity_path),
        "frame_count": len(frames),
        "frames": frames,
        "review_categories": list(CATEGORIES),
        "model_instructions": (
            "Inspect the actual attached frame images, not filenames or metadata alone. Compare each image only with its supplied "
            "approved continuity context. Return observable discrepancies as candidate findings with exact sample_id and visible evidence. "
            "Do not infer identity from sensitive traits. Do not guess occluded or off-screen details. Use unobservable_categories when the "
            "frame cannot support a judgment. Compare frames within a shot only when useful; do not assume a still frame proves motion, "
            "event timing, or audio synchronization. Never emit PASS, FAIL, release approval, or a final acceptance decision. "
            "Every candidate finding requires human confirmation. Attach the original image for every sample_id before analysis."
        ),
        "candidate_response_schema": response_schema,
        "acceptance_boundary": (
            "This is a context/evidence packet compiler only. It does not call a vision model, inspect image semantics, create reviewer-authored "
            "statuses, or authorize release. Candidate findings must be reviewed by a human and entered into visual-review-input.json."
        ),
    }


def write_packet(packet: dict[str, Any], output: Path, overwrite: bool = False) -> None:
    if output.is_symlink():
        raise VisualReviewPackError("output must not be a symlink")
    if output.exists() and not overwrite:
        raise VisualReviewPackError(f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=output.name + ".", suffix=".tmp", dir=output.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(packet, ensure_ascii=False, indent=2) + "\\n")
        if output.exists() and not overwrite:
            raise VisualReviewPackError(f"output appeared during write: {output}")
        Path(temp_name).replace(output)
    finally:
        if Path(temp_name).exists():
            Path(temp_name).unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--continuity-sequence", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        output = args.output.resolve()
        if output in {args.manifest.resolve(), args.continuity_sequence.resolve()}:
            raise VisualReviewPackError("output must differ from input files")
        packet = build_packet(args.manifest, args.continuity_sequence)
        write_packet(packet, args.output, args.overwrite)
    except (OSError, ValueError, KeyError, TypeError, VisualReviewPackError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": "READY_FOR_MULTIMODAL_REVIEW",
        "frame_count": packet["frame_count"],
        "output": str(args.output),
        "vision_model_called": False,
        "release_decision_made": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
