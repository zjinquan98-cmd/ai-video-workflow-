#!/usr/bin/env python3
"""Validate reviewer-authored visual findings against extracted frame evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from tools.validate_artifact import validate as validate_artifact
from tools.evidence_snapshot import read_file_snapshot, sha256_bytes

ROOT = Path(__file__).resolve().parents[1]
REVIEW_SCHEMA = ROOT / "contracts/visual-review-input.schema.json"
CATEGORIES = (
    "character_identity",
    "wardrobe",
    "prop_continuity",
    "screen_direction",
    "eyeline",
    "spatial_continuity",
    "lighting_continuity",
    "camera_continuity",
)
HASH_RE = re.compile(r"^[a-f0-9]{64}$")


class VisualReviewError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_schema(schema_path: Path, payload: dict[str, Any], label: str) -> None:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = list(Draft202012Validator(schema).iter_errors(payload))
    if errors:
        raise ValueError(label + " schema validation failed: " + "; ".join(
            f"{'/'.join(map(str, error.absolute_path)) or '/'}: {error.message}"
            for error in errors
        ))


def validate_visual_review(
    manifest_path: Path,
    review_path: Path,
    *,
    manifest_bytes: bytes | None = None,
    review_bytes: bytes | None = None,
) -> dict[str, Any]:
    manifest_bytes = manifest_bytes if manifest_bytes is not None else read_file_snapshot(manifest_path)
    review_bytes = review_bytes if review_bytes is not None else read_file_snapshot(review_path)
    manifest = json.loads(manifest_bytes)
    review = json.loads(review_bytes)
    manifest_errors = validate_artifact("media_frame_evidence", manifest)
    if manifest_errors:
        raise ValueError("frame manifest is invalid: " + "; ".join(manifest_errors))
    _validate_schema(REVIEW_SCHEMA, review, "visual review input")

    for key in ("project_id", "video_asset_id", "video_sha256"):
        if review[key] != manifest[key]:
            raise ValueError(f"{key} mismatch between frame manifest and review input")

    frame_entries = manifest["samples"]
    frame_ids = [entry["sample_id"] for entry in frame_entries]
    review_entries = review["assessments"]
    review_ids = [entry["sample_id"] for entry in review_entries]
    if len(frame_ids) != len(set(frame_ids)):
        raise ValueError("frame manifest contains duplicate sample_id values")
    if len(review_ids) != len(set(review_ids)):
        raise ValueError("visual review contains duplicate sample_id values")
    missing = sorted(set(frame_ids) - set(review_ids))
    extra = sorted(set(review_ids) - set(frame_ids))
    if missing or extra:
        raise ValueError(f"review must cover each frame exactly once; missing={missing}, extra={extra}")

    frames_by_id = {entry["sample_id"]: entry for entry in frame_entries}
    for assessment in review_entries:
        sample_id = assessment["sample_id"]
        frame = frames_by_id[sample_id]
        if assessment["sha256"] != frame["sha256"]:
            raise ValueError(f"frame hash mismatch for sample_id {sample_id}")
        if not HASH_RE.fullmatch(assessment["sha256"]):
            raise ValueError(f"invalid SHA-256 for sample_id {sample_id}")
        image_relative = Path(frame["image_file"])
        if image_relative.is_absolute() or ".." in image_relative.parts or not image_relative.parts:
            raise ValueError(f"frame path escapes manifest directory for sample_id {sample_id}")
        image_path = manifest_path.parent / image_relative
        try:
            image_bytes = read_file_snapshot(image_path)
        except OSError as exc:
            raise ValueError(f"frame evidence file missing or unsafe for sample_id {sample_id}: {exc}") from exc
        if sha256_bytes(image_bytes) != frame["sha256"]:
            raise ValueError(f"on-disk frame hash mismatch for sample_id {sample_id}")

    counts = {
        category: {status: 0 for status in ("PASS", "FAIL", "BLOCKED", "NOT RUN", "NOT APPLICABLE")}
        for category in CATEGORIES
    }
    failed_assessments = []
    for assessment in review_entries:
        for category in CATEGORIES:
            item = assessment["categories"][category]
            status = item["status"]
            counts[category][status] += 1
            if status == "FAIL":
                failed_assessments.append({
                    "sample_id": assessment["sample_id"],
                    "category": category,
                    "notes": item.get("notes", ""),
                })

    statuses = [item["status"] for row in review_entries for item in row["categories"].values()]
    if "FAIL" in statuses:
        overall = "FAIL"
    elif "BLOCKED" in statuses:
        overall = "BLOCKED"
    elif "NOT RUN" in statuses:
        overall = "NOT RUN"
    elif "PASS" in statuses:
        overall = "PASS"
    else:
        # An all-N/A review has no applicable positive finding and cannot pass vacuously.
        overall = "BLOCKED"

    return {
        "report_version": "1.0.0",
        "project_id": manifest["project_id"],
        "video_asset_id": manifest["video_asset_id"],
        "video_sha256": manifest["video_sha256"],
        "reviewer_ref": review["reviewer_ref"],
        "reviewed_at_utc": review["reviewed_at_utc"],
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "frame_manifest_sha256": sha256_bytes(manifest_bytes),
        "review_input_sha256": sha256_bytes(review_bytes),
        "sample_count": len(frame_entries),
        "assessment_count": len(review_entries),
        "category_summary": counts,
        "failed_assessments": failed_assessments,
        "status": overall,
        "acceptance_boundary": "This report validates human-authored findings and frame evidence integrity; it does not perform automated visual recognition.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--review", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        output = args.output.resolve()
        if output in {args.manifest.resolve(), args.review.resolve()}:
            raise ValueError("output must differ from manifest and review inputs")
        if output.exists() and not args.overwrite:
            raise ValueError(f"output already exists (use --overwrite): {output}")
        report = validate_visual_review(args.manifest, args.review)
        errors = validate_artifact("visual_review_report", report)
        if errors:
            raise ValueError("visual review report validation failed: " + "; ".join(errors))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)
    except (OSError, json.JSONDecodeError, ValueError, VisualReviewError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": report["status"],
        "sample_count": report["sample_count"],
        "failed_assessment_count": len(report["failed_assessments"]),
        "output": str(args.output),
    }, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
