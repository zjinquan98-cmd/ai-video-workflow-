#!/usr/bin/env python3
"""Require explicit human decisions before AI visual-review suggestions enter the review workflow."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from tools.validate_artifact import validate as validate_artifact

ROOT = Path(__file__).resolve().parents[1]
DECISION_SCHEMA = ROOT / "contracts/visual-review-human-decisions.schema.json"
CATEGORIES = (
    "character_identity", "wardrobe", "prop_continuity", "screen_direction",
    "eyeline", "spatial_continuity", "lighting_continuity", "camera_continuity",
)
STATUSES = {"PASS", "FAIL", "BLOCKED", "NOT RUN"}


class HumanConfirmationError(ValueError):
    """Raised when human confirmation or evidence lineage is incomplete."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path: Path, label: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise HumanConfirmationError(f"{label} must be a regular non-symlink file")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HumanConfirmationError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise HumanConfirmationError(f"{label} root must be a JSON object")
    return value


def _validate(schema: dict[str, Any], value: dict[str, Any], label: str) -> None:
    Draft202012Validator.check_schema(schema)
    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(value))
    if errors:
        details = "; ".join(
            f"{'/'.join(map(str, error.absolute_path)) or '/'}: {error.message}"
            for error in errors
        )
        raise HumanConfirmationError(f"{label} schema validation failed: {details}")



def build_decision_template(packet_path: Path, candidates_path: Path) -> dict[str, Any]:
    packet = _read_json(packet_path, "review packet")
    candidates = _read_json(candidates_path, "AI candidate response")
    response_schema = packet.get("candidate_response_schema")
    if not isinstance(response_schema, dict):
        raise HumanConfirmationError("review packet has no candidate response schema")
    _validate(response_schema, candidates, "AI candidate response")
    frames = packet.get("frames")
    if not isinstance(frames, list) or not frames:
        raise HumanConfirmationError("review packet must contain at least one frame")
    sample_ids = [frame.get("sample_id") for frame in frames]
    if any(not isinstance(item, str) for item in sample_ids) or len(sample_ids) != len(set(sample_ids)):
        raise HumanConfirmationError("review packet has missing or duplicate sample_id")
    for item in candidates["findings"] + candidates["unobservable_categories"]:
        if item["sample_id"] not in set(sample_ids):
            raise HumanConfirmationError(f"candidate references sample outside packet: {item['sample_id']}")
    return {
        "project_id": packet["project_id"],
        "video_asset_id": packet["video_asset_id"],
        "packet_sha256": sha256_file(packet_path),
        "reviewer_ref": "REPLACE_WITH_HUMAN_REVIEWER_REFERENCE",
        "reviewed_at_utc": "REPLACE_WITH_UTC_TIMESTAMP",
        "candidate_findings": [
            {
                "finding_index": index,
                "disposition": "REQUIRES_HUMAN_DECISION",
                "reviewer_notes": ""
            }
            for index, _ in enumerate(candidates["findings"])
        ],
        "unobservable_acknowledgements": [
            {
                "unobservable_index": index,
                "disposition": "REQUIRES_HUMAN_ACKNOWLEDGEMENT",
                "reviewer_notes": ""
            }
            for index, _ in enumerate(candidates["unobservable_categories"])
        ],
        "assessments": [
            {
                "sample_id": frame["sample_id"],
                "sha256": frame["sha256"],
                "categories": {
                    category: {"status": "REQUIRES_HUMAN_ASSESSMENT", "notes": ""}
                    for category in CATEGORIES
                }
            }
            for frame in frames
        ],
        "_instructions": (
            "Replace every REQUIRES_* placeholder with an explicit human decision. "
            "Do not treat AI suggestions as accepted facts. A confirmed discrepancy must be FAIL; "
            "NEEDS_RECHECK must be BLOCKED or NOT RUN. Remove this _instructions property before submission."
        )
    }


def compile_human_review(
    packet_path: Path,
    candidates_path: Path,
    decisions_path: Path,
    manifest_path: Path,
) -> dict[str, Any]:
    packet = _read_json(packet_path, "review packet")
    candidates = _read_json(candidates_path, "AI candidate response")
    decisions = _read_json(decisions_path, "human decisions")
    manifest = _read_json(manifest_path, "frame manifest")

    manifest_errors = validate_artifact("media_frame_evidence", manifest)
    if manifest_errors:
        raise HumanConfirmationError("frame manifest invalid: " + "; ".join(manifest_errors))
    if packet.get("project_id") != manifest.get("project_id"):
        raise HumanConfirmationError("packet/frame manifest project_id mismatch")
    if packet.get("video_asset_id") != manifest.get("video_asset_id"):
        raise HumanConfirmationError("packet/frame manifest video_asset_id mismatch")
    if packet.get("frame_manifest_sha256") != sha256_file(manifest_path):
        raise HumanConfirmationError("frame manifest changed since review packet compilation")
    if decisions.get("packet_sha256") != sha256_file(packet_path):
        raise HumanConfirmationError("human decisions refer to a different review packet")

    manifest_samples = {item["sample_id"]: item for item in manifest["samples"]}
    manifest_root = manifest_path.parent.resolve()
    packet_frames = packet.get("frames")
    if not isinstance(packet_frames, list) or not packet_frames:
        raise HumanConfirmationError("review packet must contain at least one frame")
    frame_by_id: dict[str, dict[str, Any]] = {}
    for frame in packet_frames:
        sample_id = frame.get("sample_id")
        if not isinstance(sample_id, str) or sample_id in frame_by_id:
            raise HumanConfirmationError("review packet has missing or duplicate sample_id")
        if sample_id not in manifest_samples:
            raise HumanConfirmationError(f"packet frame is absent from manifest: {sample_id}")
        source = manifest_samples[sample_id]
        if frame.get("image_file") != source["image_file"] or frame.get("sha256") != source["sha256"]:
            raise HumanConfirmationError(f"packet frame metadata differs from manifest: {sample_id}")
        image_path = manifest_root / source["image_file"]
        if image_path.is_symlink() or not image_path.is_file() or image_path.resolve().parent != manifest_root:
            raise HumanConfirmationError(f"unsafe or missing frame evidence: {sample_id}")
        if image_path.stat().st_size != source["file_size_bytes"]:
            raise HumanConfirmationError(f"frame file size changed since packet compilation: {sample_id}")
        if sha256_file(image_path) != source["sha256"]:
            raise HumanConfirmationError(f"frame bytes changed since packet compilation: {sample_id}")
        frame_by_id[sample_id] = frame
    if set(frame_by_id) != set(manifest_samples):
        raise HumanConfirmationError("packet must cover every frame manifest sample exactly once")

    response_schema = packet.get("candidate_response_schema")
    if not isinstance(response_schema, dict):
        raise HumanConfirmationError("review packet has no candidate response schema")
    _validate(response_schema, candidates, "AI candidate response")

    for finding in candidates["findings"]:
        if finding["sample_id"] not in frame_by_id:
            raise HumanConfirmationError(
                f"AI finding references sample outside packet: {finding['sample_id']}"
            )
    for item in candidates["unobservable_categories"]:
        if item["sample_id"] not in frame_by_id:
            raise HumanConfirmationError(
                f"AI unobservable item references sample outside packet: {item['sample_id']}"
            )

    decision_schema = json.loads(DECISION_SCHEMA.read_text(encoding="utf-8"))
    _validate(decision_schema, decisions, "human decision record")
    for key in ("project_id", "video_asset_id"):
        if decisions[key] != packet[key]:
            raise HumanConfirmationError(f"human decision {key} does not match packet")

    expected_packet_hash = sha256_file(packet_path)
    if decisions["packet_sha256"] != expected_packet_hash:
        raise HumanConfirmationError("packet SHA-256 mismatch")

    finding_indices = [item["finding_index"] for item in decisions["candidate_findings"]]
    expected_finding_indices = list(range(len(candidates["findings"])))
    if sorted(finding_indices) != expected_finding_indices:
        raise HumanConfirmationError(
            "every AI candidate finding must receive exactly one human disposition"
        )
    unobservable_indices = [
        item["unobservable_index"] for item in decisions["unobservable_acknowledgements"]
    ]
    expected_unobservable_indices = list(range(len(candidates["unobservable_categories"])))
    if sorted(unobservable_indices) != expected_unobservable_indices:
        raise HumanConfirmationError(
            "every AI unobservable item must receive exactly one human acknowledgement"
        )

    assessments = decisions["assessments"]
    assessment_ids = [item["sample_id"] for item in assessments]
    if len(assessment_ids) != len(set(assessment_ids)):
        raise HumanConfirmationError("human assessments contain duplicate sample_id values")
    if set(assessment_ids) != set(frame_by_id):
        raise HumanConfirmationError("human assessments must cover every packet frame exactly once")
    assessments_by_id = {item["sample_id"]: item for item in assessments}

    for sample_id, frame in frame_by_id.items():
        assessment = assessments_by_id[sample_id]
        if assessment["sha256"] != frame["sha256"]:
            raise HumanConfirmationError(f"human assessment hash does not match packet frame {sample_id}")
        categories = assessment["categories"]
        if set(categories) != set(CATEGORIES):
            raise HumanConfirmationError(f"all eight categories must be explicitly assessed for {sample_id}")
        for category, item in categories.items():
            if item["status"] not in STATUSES:
                raise HumanConfirmationError(f"invalid human status for {sample_id}/{category}")
            if item["status"] != "PASS" and not item.get("notes", "").strip():
                raise HumanConfirmationError(
                    f"human notes are required for {item['status']} at {sample_id}/{category}"
                )

    for item in decisions["candidate_findings"]:
        finding = candidates["findings"][item["finding_index"]]
        if item["disposition"] == "NEEDS_RECHECK":
            status = assessments_by_id[finding["sample_id"]]["categories"][finding["category"]]["status"]
            if status not in {"BLOCKED", "NOT RUN"}:
                raise HumanConfirmationError(
                    "NEEDS_RECHECK requires BLOCKED or NOT RUN for the corresponding category"
                )
        if item["disposition"] == "CONFIRMED":
            status = assessments_by_id[finding["sample_id"]]["categories"][finding["category"]]["status"]
            if status != "FAIL":
                raise HumanConfirmationError(
                    "a CONFIRMED discrepancy requires FAIL for its corresponding category"
                )

    for item in decisions["unobservable_acknowledgements"]:
        observation = candidates["unobservable_categories"][item["unobservable_index"]]
        if item["disposition"] == "ACKNOWLEDGED":
            status = assessments_by_id[observation["sample_id"]]["categories"][observation["category"]]["status"]
            if status not in {"BLOCKED", "NOT RUN"}:
                raise HumanConfirmationError(
                    "ACKNOWLEDGED unobservable evidence requires BLOCKED or NOT RUN"
                )

    return {
        "project_id": packet["project_id"],
        "video_asset_id": packet["video_asset_id"],
        "reviewer_ref": decisions["reviewer_ref"],
        "reviewed_at_utc": decisions["reviewed_at_utc"],
        "assessments": [
            {
                "sample_id": sample_id,
                "sha256": frame_by_id[sample_id]["sha256"],
                "categories": assessments_by_id[sample_id]["categories"],
            }
            for sample_id in [frame["sample_id"] for frame in packet_frames]
        ],
    }


def write_review_input(payload: dict[str, Any], output: Path, overwrite: bool = False) -> None:
    if output.is_symlink():
        raise HumanConfirmationError("output must not be a symlink")
    if output.exists() and not overwrite:
        raise HumanConfirmationError(f"output already exists: {output}")
    input_schema = json.loads((ROOT / "contracts/visual-review-input.schema.json").read_text(encoding="utf-8"))
    _validate(input_schema, payload, "compiled review input")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=output.name + ".", suffix=".tmp", dir=output.parent
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\\n")
        if output.exists() and not overwrite:
            raise HumanConfirmationError(f"output appeared during write: {output}")
        Path(temporary_name).replace(output)
    finally:
        if Path(temporary_name).exists():
            Path(temporary_name).unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", required=True, type=Path)
    parser.add_argument("--candidates", required=True, type=Path)
    parser.add_argument("--decisions", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--create-template", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        resolved_output = args.output.resolve()
        inputs = {args.packet.resolve(), args.candidates.resolve()}
        if args.create_template:
            if args.decisions or args.manifest:
                raise HumanConfirmationError("--create-template does not accept --decisions or --manifest")
            if resolved_output in inputs:
                raise HumanConfirmationError("output must differ from packet and candidates")
            payload = build_decision_template(args.packet, args.candidates)
            if args.output.is_symlink() or (args.output.exists() and not args.overwrite):
                raise HumanConfirmationError(f"template output exists or is a symlink: {args.output}")
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
            print(json.dumps({
                "status": "HUMAN_DECISION_TEMPLATE_CREATED",
                "sample_count": len(payload["assessments"]),
                "candidate_findings": len(payload["candidate_findings"]),
                "output": str(args.output),
                "ready_for_validation": False
            }, ensure_ascii=False, indent=2))
            return 0
        if not args.decisions or not args.manifest:
            raise HumanConfirmationError("--decisions and --manifest are required unless --create-template is used")
        inputs.update({args.decisions.resolve(), args.manifest.resolve()})
        if resolved_output in inputs:
            raise HumanConfirmationError("output must differ from all input files")
        payload = compile_human_review(args.packet, args.candidates, args.decisions, args.manifest)
        write_review_input(payload, args.output, args.overwrite)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": "HUMAN_REVIEW_INPUT_COMPILED",
        "sample_count": len(payload["assessments"]),
        "reviewer_ref": payload["reviewer_ref"],
        "output": str(args.output),
        "ai_verdict_used": False,
        "human_decisions_required": True,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
