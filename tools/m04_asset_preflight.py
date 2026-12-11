#!/usr/bin/env python3
"""Inspect real local image/video files and emit hash-addressed Kling 4.0 asset evidence."""
from __future__ import annotations

import argparse
import json
import mimetypes
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.media_hash import sha256_file
from tools.validate_artifact import validate as validate_artifact

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}
VIDEO_EXTENSIONS = {".mp4", ".mov"}


class AssetPreflightError(RuntimeError):
    pass


def _run(command: list[str], timeout: int = 120) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except FileNotFoundError as exc:
        raise AssetPreflightError(f"required executable not found: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise AssetPreflightError(f"command timed out: {command[0]}") from exc


def _probe(path: Path) -> dict[str, Any]:
    result = _run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format",
        "-of", "json", str(path),
    ])
    if result.returncode != 0:
        raise AssetPreflightError(f"ffprobe failed: {result.stderr.strip()}")
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise AssetPreflightError("ffprobe returned invalid JSON") from exc


def _rate(value: Any) -> float | None:
    if not isinstance(value, str) or "/" not in value:
        return None
    numerator, denominator = value.split("/", 1)
    try:
        den = float(denominator)
        return float(numerator) / den if den else None
    except ValueError:
        return None


def inspect_asset(path: Path, asset_id: str, asset_kind: str) -> dict[str, Any]:
    """Inspect file bytes locally. This does not upload or establish provider accessibility."""
    if not isinstance(asset_id, str) or not asset_id.strip():
        raise ValueError("asset_id must be a non-empty stable internal identifier")
    if asset_kind not in {"image", "video"}:
        raise ValueError("asset_kind must be image or video")
    path = path.expanduser().resolve()
    if not path.is_file():
        raise AssetPreflightError(f"asset file does not exist: {path}")
    extension = path.suffix.lower()
    allowed = IMAGE_EXTENSIONS if asset_kind == "image" else VIDEO_EXTENSIONS
    if extension not in allowed:
        raise AssetPreflightError(f"{asset_kind} extension {extension!r} is not supported; expected {sorted(allowed)}")
    size = path.stat().st_size
    maximum = 30 * 1024 * 1024 if asset_kind == "image" else 300 * 1024 * 1024
    if size <= 0 or size > maximum:
        raise AssetPreflightError(f"{asset_kind} file size must be between 1 byte and {maximum} bytes")
    probe = _probe(path)
    streams = probe.get("streams", [])
    video_streams = [stream for stream in streams if stream.get("codec_type") == "video"]
    if not video_streams:
        raise AssetPreflightError("file contains no decodable video/image stream")
    stream = video_streams[0]
    width, height = stream.get("width"), stream.get("height")
    if not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0:
        raise AssetPreflightError("ffprobe did not report valid pixel dimensions")
    ratio = width / height
    if not 0.4 <= ratio <= 2.5:
        raise AssetPreflightError("aspect ratio must be between 2:5 and 5:2")

    metadata: dict[str, Any] = {
        "width": width,
        "height": height,
        "size_bytes": size,
        "container_format": probe.get("format", {}).get("format_name"),
        "codec": stream.get("codec_name"),
    }
    if asset_kind == "image":
        if width < 300 or height < 300:
            raise AssetPreflightError("image width and height must each be at least 300 pixels")
        codec = stream.get("codec_name")
        expected = {".jpg": {"mjpeg"}, ".jpeg": {"mjpeg"}, ".png": {"png"}}
        if codec not in expected[extension]:
            raise AssetPreflightError(f"file extension {extension} does not match decoded image codec {codec!r}")
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    else:
        if width < 700 or height < 700 or width > 4553 or height > 4553 or width * height > 8294400:
            raise AssetPreflightError("video dimensions violate Kling limits (700–4553 px per side; <=8,294,400 pixels)")
        duration_raw = stream.get("duration") or probe.get("format", {}).get("duration")
        try:
            duration = float(duration_raw)
        except (TypeError, ValueError):
            raise AssetPreflightError("ffprobe did not report a usable video duration")
        if not 3 <= duration <= 30:
            raise AssetPreflightError("video duration must be 3–30 seconds")
        frame_rate = _rate(stream.get("avg_frame_rate")) or _rate(stream.get("r_frame_rate"))
        if frame_rate is None or not 24 <= frame_rate <= 60:
            raise AssetPreflightError("video frame rate must be 24–60 fps")
        codec = stream.get("codec_name")
        format_names = str(probe.get("format", {}).get("format_name", "")).split(",")
        if extension == ".mp4" and "mp4" not in format_names and "mov" not in format_names:
            raise AssetPreflightError("MP4 extension does not match detected container")
        if extension == ".mov" and "mov" not in format_names and "mp4" not in format_names:
            raise AssetPreflightError("MOV extension does not match detected container")
        metadata.update({"duration_seconds": duration, "frame_rate": frame_rate})
        mime = "video/mp4" if extension == ".mp4" else "video/quicktime"

    return {
        "preflight_version": "1.0.0",
        "asset_id": asset_id,
        "asset_kind": asset_kind,
        "file_name": path.name,
        "file_extension": extension,
        "mime_type": mime,
        "sha256": sha256_file(path),
        "metadata": metadata,
        "inspected_at_utc": datetime.now(timezone.utc).isoformat(),
        "provider_upload_status": "NOT_RUN",
        "provider_accessibility_status": "NOT_VERIFIED",
        "review_boundary": "Local byte inspection only. No upload, remote URL check, API request, or provider acceptance test was performed.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", required=True, type=Path)
    parser.add_argument("--asset-id", required=True)
    parser.add_argument("--kind", required=True, choices=("image", "video"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = inspect_asset(args.file, args.asset_id, args.kind)
        errors = validate_artifact("kling_asset_preflight", report)
        if errors:
            raise ValueError("asset preflight schema validation failed: " + "; ".join(errors))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
        temporary.replace(args.output)
    except (OSError, ValueError, AssetPreflightError) as exc:
        print(json.dumps({"status": "BLOCKED", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"status": "PREFLIGHTED", "asset_id": report["asset_id"], "sha256": report["sha256"], "output": str(args.output), "provider_upload_status": "NOT_RUN"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
