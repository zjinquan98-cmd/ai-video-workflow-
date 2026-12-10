#!/usr/bin/env python3
"""Extract hash-addressed review frames from a real video using ffmpeg."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from tools.validate_artifact import validate as validate_artifact
from tools.media_hash import sha256_file

ROOT = Path(__file__).resolve().parents[1]
PLAN_SCHEMA = ROOT / "contracts/frame-sample-plan.schema.json"
SAMPLE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class FrameSamplerError(RuntimeError):
    pass


def _run(command: list[str], timeout: int = 300) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except FileNotFoundError as exc:
        raise FrameSamplerError(f"required executable not found: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise FrameSamplerError(f"command timed out: {command[0]}") from exc


def _schema_validate(schema_path: Path, payload: dict[str, Any]) -> None:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = list(Draft202012Validator(schema).iter_errors(payload))
    if errors:
        raise ValueError("; ".join(
            f"{'/'.join(map(str, error.absolute_path)) or '/'}: {error.message}"
            for error in errors
        ))


def validate_plan(plan: dict[str, Any]) -> None:
    _schema_validate(PLAN_SCHEMA, plan)
    ids = [sample["sample_id"] for sample in plan["samples"]]
    if len(ids) != len(set(ids)):
        raise ValueError("sample_id values must be unique")
    for sample in plan["samples"]:
        if not SAMPLE_ID_PATTERN.fullmatch(sample["sample_id"]):
            raise ValueError(f"unsafe sample_id: {sample['sample_id']!r}")


def probe_video(video_path: Path) -> dict[str, Any]:
    result = _run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height,avg_frame_rate,time_base,duration:format=format_name,duration",
        "-of", "json", str(video_path),
    ])
    if result.returncode != 0:
        raise FrameSamplerError(f"ffprobe failed: {result.stderr.strip()}")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise FrameSamplerError("ffprobe returned invalid JSON") from exc
    streams = payload.get("streams", [])
    if not streams:
        raise FrameSamplerError("input has no video stream")
    stream = streams[0]
    raw_duration = stream.get("duration") or payload.get("format", {}).get("duration")
    duration = float(raw_duration) if raw_duration not in (None, "N/A", "") else None
    version = _run(["ffmpeg", "-version"])
    return {
        "tool_versions": {
            "ffmpeg": version.stdout.splitlines()[0] if version.stdout else "unknown",
            "ffprobe": _run(["ffprobe", "-version"]).stdout.splitlines()[0],
        },
        "container_format": payload.get("format", {}).get("format_name"),
        "duration_seconds": duration,
        "codec": stream.get("codec_name"),
        "width": stream.get("width"),
        "height": stream.get("height"),
        "frame_rate": stream.get("avg_frame_rate"),
        "time_base": stream.get("time_base"),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def extract_frame(video_path: Path, timestamp: float, output_path: Path) -> None:
    result = _run([
        "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(video_path),
        "-ss", f"{timestamp:.6f}", "-map", "0:v:0", "-frames:v", "1",
        "-q:v", "2", "-f", "image2", str(output_path),
    ])
    if result.returncode != 0:
        raise FrameSamplerError(f"frame extraction failed at {timestamp:.3f}s: {result.stderr.strip()}")
    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise FrameSamplerError(f"ffmpeg produced no frame at {timestamp:.3f}s")


def sample_frames(video_path: Path, plan: dict[str, Any], output_dir: Path, overwrite: bool = False) -> dict[str, Any]:
    validate_plan(plan)
    if not video_path.is_file():
        raise FrameSamplerError(f"video file does not exist: {video_path}")
    if output_dir.resolve() == video_path.resolve():
        raise ValueError("output directory must differ from the video file")
    manifest_path = output_dir / "frame-evidence-manifest.json"
    if output_dir.exists() and any(output_dir.iterdir()) and not overwrite:
        raise ValueError(f"output directory is not empty (use --overwrite): {output_dir}")

    media = probe_video(video_path)
    duration = media["duration_seconds"]
    if duration is None:
        raise FrameSamplerError("video duration is unavailable; cannot validate sample timestamps")
    for sample in plan["samples"]:
        if sample["timestamp_seconds"] >= duration:
            raise ValueError(
                f"sample {sample['sample_id']} timestamp {sample['timestamp_seconds']} "
                f"is outside video duration {duration}"
            )

    output_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for sample in plan["samples"]:
        sample_id = sample["sample_id"]
        final_path = output_dir / f"{sample_id}.jpg"
        with tempfile.TemporaryDirectory(prefix="frame-sample-", dir=output_dir) as temp_dir:
            temporary_path = Path(temp_dir) / f"{sample_id}.jpg"
            extract_frame(video_path, sample["timestamp_seconds"], temporary_path)
            frame_info = probe_frame(temporary_path)
            temporary_path.replace(final_path)
        entries.append({
            "sample_id": sample_id,
            "shot_id": sample["shot_id"],
            "timestamp_seconds": sample["timestamp_seconds"],
            "purpose": sample["purpose"],
            "image_file": final_path.name,
            "sha256": _sha256(final_path),
            "file_size_bytes": final_path.stat().st_size,
            "width": frame_info["width"],
            "height": frame_info["height"],
        })

    manifest = {
        "manifest_version": "1.0.0",
        "project_id": plan["project_id"],
        "video_asset_id": plan["video_asset_id"],
        "video_file_name": video_path.name,
        "video_sha256": sha256_file(video_path),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "media": media,
        "sample_count": len(entries),
        "samples": entries,
        "review_boundary": "Frames are extracted evidence for human/vision review; extraction does not assert visual continuity PASS.",
    }
    errors = validate_artifact("media_frame_evidence", manifest)
    if errors:
        raise ValueError("frame evidence manifest validation failed: " + "; ".join(errors))
    temporary_manifest = manifest_path.with_name(manifest_path.name + ".tmp")
    temporary_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary_manifest.replace(manifest_path)
    return manifest


def probe_frame(frame_path: Path) -> dict[str, int]:
    """Require a decodable JPEG and return dimensions measured from its actual bytes."""
    result = _run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height", "-of", "json", str(frame_path),
    ])
    if result.returncode != 0:
        raise FrameSamplerError(f"cannot inspect extracted frame: {result.stderr.strip()}")
    try:
        payload = json.loads(result.stdout)
        streams = payload.get("streams", [])
        if not streams:
            raise FrameSamplerError("frame image has no decodable video stream")
        stream = streams[0]
        if stream.get("codec_name") != "mjpeg":
            raise FrameSamplerError("frame evidence must contain JPEG image data (MJPEG codec)")
        width, height = int(stream["width"]), int(stream["height"])
        if width <= 0 or height <= 0:
            raise FrameSamplerError("frame image dimensions must be positive")
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, FrameSamplerError):
            raise
        raise FrameSamplerError(f"ffprobe returned invalid frame metadata: {exc}") from exc

    decoded = _run([
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(frame_path),
        "-map", "0:v:0", "-f", "null", "-",
    ])
    if decoded.returncode != 0:
        raise FrameSamplerError(f"frame image failed full JPEG decode: {decoded.stderr.strip()}")
    return {"width": width, "height": height}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--plan", required=True, type=Path, help="Frame sample plan JSON")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        manifest = sample_frames(args.video, plan, args.output_dir, args.overwrite)
    except (OSError, json.JSONDecodeError, ValueError, FrameSamplerError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": "PASS",
        "sample_count": manifest["sample_count"],
        "output_dir": str(args.output_dir),
        "manifest": str(args.output_dir / "frame-evidence-manifest.json"),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
