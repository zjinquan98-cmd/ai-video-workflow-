#!/usr/bin/env python3
"""Create and verify a hash-bound post-render receipt for a final video."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.media_hash import sha256_file
from tools.media_qc_analyzer import probe, MediaQCError
from tools.timeline_asset_provenance import verify_timeline_assets, TimelineAssetProvenanceError
from tools.validate_artifact import validate as validate_artifact


class RenderProvenanceError(RuntimeError):
    pass


def _read_json(path: Path, label: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise RenderProvenanceError(f"{label} must be an existing regular non-symlink file")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RenderProvenanceError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise RenderProvenanceError(f"{label} must be a JSON object")
    return value


def _time_scale(timeline: dict[str, Any]) -> float:
    timebase = timeline["timebase"]
    unit = timebase["unit"]
    if unit == "seconds":
        return 1.0
    if unit == "milliseconds":
        return 0.001
    if unit == "frames":
        return 1.0 / float(timebase["frame_rate_fps"])
    raise RenderProvenanceError(f"unsupported timeline timebase: {unit!r}")


def _expected_timeline_duration(timeline: dict[str, Any]) -> float:
    scale = _time_scale(timeline)
    ends = [
        float(clip["timeline_end"]) * scale
        for track in timeline["tracks"] if track["track_type"] == "video"
        for clip in track["clips"]
    ]
    if not ends:
        raise RenderProvenanceError("timeline has no video clips")
    return max(ends)


def _validate_delivery_profile(timeline: dict[str, Any], media: dict[str, Any]) -> dict[str, Any]:
    delivery = timeline.get("delivery")
    if not isinstance(delivery, dict):
        raise RenderProvenanceError("timeline must declare a delivery profile before a render receipt can be created")
    required = ("container", "video_codec", "resolution", "frame_rate_fps")
    missing = [key for key in required if key not in delivery]
    if missing:
        raise RenderProvenanceError("timeline delivery profile is missing required fields: " + ", ".join(missing))

    actual_video = media.get("video") or {}
    actual_audio = media.get("audio")
    checks: list[dict[str, Any]] = []

    def add(field: str, expected: Any, actual: Any, passed: bool, detail: str) -> None:
        checks.append({"field": field, "expected": expected, "actual": actual, "status": "PASS" if passed else "FAIL", "details": detail})

    expected_container = str(delivery["container"]).lower()
    actual_container = str(media.get("container_format") or "").lower()
    container_aliases = {
        "mp4": ("mp4", "mov"),
        "mov": ("mov", "mp4"),
        "mkv": ("matroska",),
        "matroska": ("matroska",),
        "webm": ("webm",),
    }
    accepted = container_aliases.get(expected_container, (expected_container,))
    add("container", expected_container, actual_container,
        any(token in actual_container.split(",") for token in accepted),
        "Container format reported by ffprobe.")

    expected_codec = str(delivery["video_codec"]).lower()
    actual_codec = str(actual_video.get("codec") or "").lower()
    codec_aliases = {"h.264": "h264", "avc": "h264", "h.265": "hevc", "h265": "hevc"}
    expected_codec = codec_aliases.get(expected_codec, expected_codec)
    add("video_codec", expected_codec, actual_codec, actual_codec == expected_codec,
        "Video codec reported by ffprobe.")

    expected_resolution = str(delivery["resolution"]).lower().replace(" ", "")
    actual_resolution = f"{actual_video.get('width')}x{actual_video.get('height')}".lower()
    add("resolution", expected_resolution, actual_resolution, actual_resolution == expected_resolution,
        "Decoded stream dimensions reported by ffprobe.")

    rate_raw = actual_video.get("frame_rate")
    try:
        numerator, denominator = str(rate_raw).split("/", 1)
        actual_rate = float(numerator) / float(denominator)
    except (ValueError, ZeroDivisionError):
        actual_rate = None
    expected_rate = float(delivery["frame_rate_fps"])
    rate_ok = actual_rate is not None and abs(actual_rate - expected_rate) <= 0.01
    add("frame_rate_fps", expected_rate, actual_rate, rate_ok,
        "Average frame rate reported by ffprobe; tolerance is 0.01 fps.")

    for field, actual_key in (("audio_codec", "codec"), ("audio_sample_rate_hz", "sample_rate_hz"),
                              ("channel_count", "channel_count")):
        if field not in delivery:
            continue
        expected = delivery[field]
        actual = None if actual_audio is None else actual_audio.get(actual_key)
        if field == "audio_codec":
            expected = str(expected).lower()
            actual = None if actual is None else str(actual).lower()
        add(field, expected, actual, actual == expected,
            "Audio stream metadata reported by ffprobe.")

    failures = [item["field"] for item in checks if item["status"] != "PASS"]
    if failures:
        raise RenderProvenanceError("rendered output does not match timeline delivery profile: " + ", ".join(failures))
    return {"status": "PASS", "checks": checks}


def create_render_receipt(
    video_path: Path,
    timeline_path: Path,
    archive_root: Path,
    renderer_name: str,
    renderer_version: str,
) -> dict[str, Any]:
    for label, path in (("rendered video", video_path), ("timeline", timeline_path)):
        if path.is_symlink() or not path.is_file():
            raise RenderProvenanceError(f"{label} must be an existing regular non-symlink file")
    if not isinstance(renderer_name, str) or not renderer_name.strip():
        raise RenderProvenanceError("renderer_name must be non-empty")
    if not isinstance(renderer_version, str) or not renderer_version.strip():
        raise RenderProvenanceError("renderer_version must be non-empty")
    timeline = _read_json(timeline_path, "edit timeline")
    try:
        source_report = verify_timeline_assets(timeline, archive_root)
        media = probe(video_path)
    except (OSError, ValueError, KeyError, TypeError, MediaQCError, TimelineAssetProvenanceError) as exc:
        raise RenderProvenanceError(f"render receipt preflight failed: {exc}") from exc
    size = video_path.stat().st_size
    if size <= 0:
        raise RenderProvenanceError("rendered video is empty")
    delivery_validation = _validate_delivery_profile(timeline, media)
    expected_duration = _expected_timeline_duration(timeline)
    actual_duration = media.get("duration_seconds")
    if not isinstance(actual_duration, (int, float)) or abs(float(actual_duration) - expected_duration) > 0.05:
        raise RenderProvenanceError(
            f"rendered duration {actual_duration!r}s does not match timeline end {expected_duration:.6f}s"
        )
    receipt = {
        "receipt_version": "1.0.0",
        "project_id": timeline["project_id"],
        "timeline_id": timeline["timeline_id"],
        "timeline_version": timeline["timeline_version"],
        "timeline_sha256": sha256_file(timeline_path),
        "timeline_snapshot": timeline,
        "timeline_duration_seconds": round(expected_duration, 6),
        "rendered_video": {
            "file_name": video_path.name,
            "size_bytes": size,
            "sha256": sha256_file(video_path),
            "duration_seconds": media.get("duration_seconds"),
            "media": media,
        },
        "renderer": {"name": renderer_name.strip(), "version": renderer_version.strip()},
        "delivery_validation": delivery_validation,
        "source_assets": source_report["clips"],
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "attestation_mode": "post_render_operator_record",
        "scope_boundary": (
            "Binds the exact final-video bytes to the exact timeline bytes and freshly verified source-asset "
            "hashes at receipt creation. Renderer identity is operator-declared. This receipt does not "
            "independently prove that the renderer consumed the declared timeline or that output frames "
            "visually implement its edit decisions."
        ),
    }
    errors = validate_artifact("render_provenance_receipt", receipt)
    if errors:
        raise RenderProvenanceError("receipt contract invalid: " + "; ".join(errors))
    return receipt


def verify_render_receipt(
    receipt: dict[str, Any],
    video_path: Path,
    timeline_path: Path,
    archive_root: Path,
) -> dict[str, Any]:
    errors = validate_artifact("render_provenance_receipt", receipt)
    if errors:
        raise RenderProvenanceError("receipt contract invalid: " + "; ".join(errors))
    for label, path in (("rendered video", video_path), ("timeline", timeline_path)):
        if path.is_symlink() or not path.is_file():
            raise RenderProvenanceError(f"{label} is missing or unsafe")
    timeline = _read_json(timeline_path, "edit timeline")
    if (receipt["timeline_snapshot"] != timeline
            or receipt["project_id"] != timeline["project_id"]
            or receipt["timeline_id"] != timeline["timeline_id"]
            or receipt["timeline_version"] != timeline["timeline_version"]
            or receipt["timeline_sha256"] != sha256_file(timeline_path)):
        raise RenderProvenanceError("receipt timeline identity or SHA-256 is stale")
    rendered = receipt["rendered_video"]
    if (rendered["file_name"] != video_path.name
            or rendered["size_bytes"] != video_path.stat().st_size
            or rendered["sha256"] != sha256_file(video_path)):
        raise RenderProvenanceError("final video identity, size, or SHA-256 differs from receipt")
    try:
        current_sources = verify_timeline_assets(timeline, archive_root)
        current_media = probe(video_path)
        current_delivery_validation = _validate_delivery_profile(timeline, current_media)
    except (OSError, ValueError, KeyError, TypeError, MediaQCError, TimelineAssetProvenanceError) as exc:
        raise RenderProvenanceError(f"release-time provenance revalidation failed: {exc}") from exc
    if receipt["source_assets"] != current_sources["clips"]:
        raise RenderProvenanceError("source asset identities or hashes differ from the receipt")
    if receipt.get("delivery_validation") != current_delivery_validation:
        raise RenderProvenanceError("final video delivery metadata differs from the receipt or approved timeline profile")
    recorded_duration = rendered.get("duration_seconds")
    actual_duration = current_media.get("duration_seconds")
    expected_duration = _expected_timeline_duration(timeline)
    if (not isinstance(recorded_duration, (int, float))
            or not isinstance(actual_duration, (int, float))
            or abs(float(recorded_duration) - float(actual_duration)) > 0.001
            or abs(float(actual_duration) - expected_duration) > 0.05
            or abs(float(receipt["timeline_duration_seconds"]) - expected_duration) > 0.001):
        raise RenderProvenanceError("final video measured duration differs from the receipt or timeline")
    return {
        "status": "PASS",
        "project_id": timeline["project_id"],
        "timeline_id": timeline["timeline_id"],
        "timeline_sha256": receipt["timeline_sha256"],
        "video_sha256": rendered["sha256"],
        "verified_source_clip_count": len(current_sources["clips"]),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--timeline", required=True, type=Path)
    parser.add_argument("--archive-root", required=True, type=Path)
    parser.add_argument("--renderer", required=True)
    parser.add_argument("--renderer-version", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.output.exists() or args.output.is_symlink():
            raise RenderProvenanceError("receipt output already exists")
        receipt = create_render_receipt(
            args.video, args.timeline, args.archive_root, args.renderer, args.renderer_version
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, RenderProvenanceError) as exc:
        print(json.dumps({"status": "BLOCKED", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"status": "PASS", "output": str(args.output), "video_sha256": receipt["rendered_video"]["sha256"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
