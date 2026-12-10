#!/usr/bin/env python3
"""Validate a human listening review against the exact final video bytes."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from tools.media_hash import sha256_file
from tools.media_sync_analyzer import probe_media, MediaToolError
from tools.validate_artifact import validate as validate_artifact

ROOT = Path(__file__).resolve().parents[1]
INPUT_SCHEMA = ROOT / "contracts/audio-review-input.schema.json"
CATEGORIES = (
    "dialogue_accuracy",
    "speaker_attribution",
    "intelligibility_pronunciation",
    "voice_consistency",
    "foley_effects_realism_timing",
    "ambience_continuity",
    "music_balance",
    "clipping_distortion_noise",
    "stereo_channel_integrity",
    "audio_video_sync_perceived",
)


class AudioReviewError(RuntimeError):
    pass


def validate_audio_review(video_path: Path, review_path: Path) -> dict[str, Any]:
    for label, path in (("video", video_path), ("review input", review_path)):
        if path.is_symlink() or not path.is_file():
            raise AudioReviewError(f"{label} must be an existing regular non-symlink file")
    try:
        review = json.loads(review_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AudioReviewError(f"cannot read audio review input: {exc}") from exc
    if not isinstance(review, dict):
        raise AudioReviewError("audio review input root must be an object")
    schema = json.loads(INPUT_SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = list(Draft202012Validator(schema).iter_errors(review))
    if errors:
        raise AudioReviewError("audio review input schema validation failed: " + "; ".join(
            f"{'/'.join(map(str, error.absolute_path)) or '/'}: {error.message}"
            for error in errors
        ))

    try:
        media = probe_media(video_path)
    except (OSError, ValueError, KeyError, TypeError, MediaToolError) as exc:
        raise AudioReviewError(f"final video audio preflight failed: {exc}") from exc
    actual_hash = sha256_file(video_path)
    if review["video_sha256"] != actual_hash:
        raise AudioReviewError("review video SHA-256 does not match the current final video")
    if review["video_file_name"] != video_path.name:
        raise AudioReviewError("review video filename does not match the current final video")
    if review["audio_stream_ordinal"] != 0:
        raise AudioReviewError("this validator currently accepts only the first audio stream (ordinal 0)")
    duration = media.get("duration_seconds")
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise AudioReviewError("final video duration is unavailable")
    if abs(float(review["reviewed_duration_seconds"]) - float(duration)) > 0.1:
        raise AudioReviewError("reviewed duration differs from the final video duration by more than 100 ms")

    summary = {
        category: {status: 0 for status in ("PASS", "FAIL", "BLOCKED", "NOT RUN")}
        for category in CATEGORIES
    }
    failed = []
    statuses = []
    for category in CATEGORIES:
        item = review["assessments"][category]
        status = item["status"]
        summary[category][status] += 1
        statuses.append(status)
        if status != "PASS":
            failed.append({
                "category": category,
                "status": status,
                "notes": item.get("notes", ""),
            })
    if "FAIL" in statuses:
        overall = "FAIL"
    elif "BLOCKED" in statuses:
        overall = "BLOCKED"
    elif "NOT RUN" in statuses:
        overall = "NOT RUN"
    else:
        overall = "PASS"

    report = {
        "report_version": "1.0.0",
        "project_id": review["project_id"],
        "video_asset_id": review["video_asset_id"],
        "video_file_name": video_path.name,
        "video_sha256": actual_hash,
        "audio_stream_ordinal": 0,
        "reviewer_ref": review["reviewer_ref"],
        "reviewed_at_utc": review["reviewed_at_utc"],
        "playback_completed": True,
        "reviewed_duration_seconds": float(review["reviewed_duration_seconds"]),
        "playback_method": review["playback_method"],
        "review_input_sha256": sha256_file(review_path),
        "assessment_count": len(CATEGORIES),
        "category_summary": summary,
        "failed_assessments": failed,
        "status": overall,
        "acceptance_boundary": (
            "This report validates a human-authored full-duration listening checklist against the exact final video SHA-256. "
            "It does not independently verify reviewer honesty or replace objective loudness, clipping, stream-integrity, "
            "or measured A/V synchronization checks."
        ),
    }
    report_errors = validate_artifact("audio_review_report", report)
    if report_errors:
        raise AudioReviewError("audio review report contract invalid: " + "; ".join(report_errors))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--review", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        output = args.output.resolve()
        if output in {args.video.resolve(), args.review.resolve()}:
            raise ValueError("output must differ from video and review input")
        if output.exists() and not args.overwrite:
            raise ValueError(f"output already exists (use --overwrite): {output}")
        report = validate_audio_review(args.video, args.review)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)
    except (OSError, json.JSONDecodeError, ValueError, AudioReviewError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": report["status"],
        "assessment_count": report["assessment_count"],
        "failed_assessment_count": len(report["failed_assessments"]),
        "output": str(args.output),
    }, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
