#!/usr/bin/env python3
"""Run objective FFmpeg technical checks on an actual rendered video."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.validate_artifact import validate as validate_artifact
from tools.media_hash import sha256_file

BLACK_RE = re.compile(r"black_start:([0-9.]+)\s+black_end:([0-9.]+)\s+black_duration:([0-9.]+)")
FREEZE_START_RE = re.compile(r"freeze_start:\s*([0-9.]+)")
FREEZE_END_RE = re.compile(r"freeze_end:\s*([0-9.]+)")
FREEZE_DURATION_RE = re.compile(r"freeze_duration:\s*([0-9.]+)")
SILENCE_START_RE = re.compile(r"silence_start:\s*([0-9.]+)")
SILENCE_END_RE = re.compile(r"silence_end:\s*([0-9.]+)")
SILENCE_DURATION_RE = re.compile(r"silence_duration:\s*([0-9.]+)")
MEAN_VOLUME_RE = re.compile(r"mean_volume:\s*(-?inf|-?[0-9.]+)\s*dB")
MAX_VOLUME_RE = re.compile(r"max_volume:\s*(-?inf|-?[0-9.]+)\s*dB")


class MediaQCError(RuntimeError):
    pass


def _run(command: list[str], timeout: int = 600) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)
    except FileNotFoundError as exc:
        raise MediaQCError(f"required executable not found: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaQCError(f"command timed out: {command[0]}") from exc


def probe(video_path: Path) -> dict[str, Any]:
    result = _run([
        "ffprobe", "-v", "error", "-count_frames", "-show_streams", "-show_format", "-of", "json",
        str(video_path),
    ])
    if result.returncode != 0:
        raise MediaQCError(f"ffprobe failed: {result.stderr.strip()}")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise MediaQCError("ffprobe returned invalid JSON") from exc
    streams = payload.get("streams", [])
    videos = [stream for stream in streams if stream.get("codec_type") == "video"]
    audios = [stream for stream in streams if stream.get("codec_type") == "audio"]
    if not videos:
        raise MediaQCError("video stream is missing")
    fmt = payload.get("format", {})
    video = videos[0]
    duration_raw = video.get("duration") or fmt.get("duration")
    duration = float(duration_raw) if duration_raw not in (None, "N/A", "") else None
    ffmpeg_version = _run(["ffmpeg", "-version"])
    ffprobe_version = _run(["ffprobe", "-version"])
    return {
        "tool_versions": {
            "ffmpeg": ffmpeg_version.stdout.splitlines()[0] if ffmpeg_version.stdout else "unknown",
            "ffprobe": ffprobe_version.stdout.splitlines()[0] if ffprobe_version.stdout else "unknown",
        },
        "container_format": fmt.get("format_name"),
        "duration_seconds": duration,
        "video": {
            "codec": video.get("codec_name"),
            "width": video.get("width"),
            "height": video.get("height"),
            "frame_rate": video.get("avg_frame_rate"),
            "nominal_frame_rate": video.get("r_frame_rate"),
            "frame_count": int(video["nb_read_frames"]) if str(video.get("nb_read_frames", "")).isdigit() else None,
            "pixel_format": video.get("pix_fmt"),
            "profile": video.get("profile"),
        },
        "audio": None if not audios else {
            "codec": audios[0].get("codec_name"),
            "sample_rate_hz": int(audios[0]["sample_rate"]) if audios[0].get("sample_rate") else None,
            "channel_count": audios[0].get("channels"),
        },
    }


def parse_ffmpeg_diagnostics(log: str) -> dict[str, Any]:
    black = [
        {"start_seconds": float(a), "end_seconds": float(b), "duration_seconds": float(c)}
        for a, b, c in BLACK_RE.findall(log)
    ]
    freeze_starts = [float(value) for value in FREEZE_START_RE.findall(log)]
    freeze_ends = [float(value) for value in FREEZE_END_RE.findall(log)]
    freeze_durations = [float(value) for value in FREEZE_DURATION_RE.findall(log)]
    freezes = []
    for index, start in enumerate(freeze_starts):
        end = freeze_ends[index] if index < len(freeze_ends) else None
        duration = freeze_durations[index] if index < len(freeze_durations) else (
            end - start if end is not None else None
        )
        freezes.append({"start_seconds": start, "end_seconds": end, "duration_seconds": duration})
    silence_starts = [float(value) for value in SILENCE_START_RE.findall(log)]
    silence_ends = [float(value) for value in SILENCE_END_RE.findall(log)]
    silence_durations = [float(value) for value in SILENCE_DURATION_RE.findall(log)]
    silences = []
    for index, start in enumerate(silence_starts):
        end = silence_ends[index] if index < len(silence_ends) else None
        duration = silence_durations[index] if index < len(silence_durations) else (
            end - start if end is not None else None
        )
        silences.append({"start_seconds": start, "end_seconds": end, "duration_seconds": duration})
    mean_match = MEAN_VOLUME_RE.search(log)
    max_match = MAX_VOLUME_RE.search(log)
    return {
        "black_segments": black,
        "freeze_segments": freezes,
        "silence_segments": silences,
        "audio_levels": {
            "mean_volume_db": None if not mean_match or mean_match.group(1) == "-inf" else float(mean_match.group(1)),
            "sample_peak_db": None if not max_match or max_match.group(1) == "-inf" else float(max_match.group(1)),
        },
    }


def analyze(video_path: Path, project_id: str, video_asset_id: str, black_min_seconds: float, freeze_min_seconds: float, silence_min_seconds: float, silence_threshold_db: float) -> dict[str, Any]:
    if not video_path.is_file():
        raise MediaQCError(f"video file does not exist: {video_path}")
    media = probe(video_path)
    filters = (
        f"blackdetect=d={black_min_seconds}:pix_th=0.10,"
        f"freezedetect=n=-60dB:d={freeze_min_seconds}"
    )
    command = [
        "ffmpeg", "-nostdin", "-hide_banner", "-i", str(video_path),
        "-vf", filters,
    ]
    if media["audio"] is not None:
        audio_filters = f"silencedetect=n={silence_threshold_db}dB:d={silence_min_seconds},volumedetect"
        command.extend(["-af", audio_filters])
    command.extend(["-f", "null", "-"])
    result = _run(command)
    if result.returncode != 0:
        raise MediaQCError(f"ffmpeg technical analysis failed: {result.stderr.strip()}")
    findings = parse_ffmpeg_diagnostics(result.stderr)
    finding_count = (
        len(findings["black_segments"])
        + len(findings["freeze_segments"])
        + len(findings["silence_segments"])
    )
    return {
        "report_version": "1.0.0",
        "project_id": project_id,
        "video_asset_id": video_asset_id,
        "video_file_name": video_path.name,
        "video_sha256": sha256_file(video_path),
        "measured_at_utc": datetime.now(timezone.utc).isoformat(),
        "media": media,
        "parameters": {
            "black_min_duration_seconds": black_min_seconds,
            "freeze_min_duration_seconds": freeze_min_seconds,
            "silence_min_duration_seconds": silence_min_seconds,
            "silence_threshold_db": silence_threshold_db,
            "freeze_threshold_db": -60,
        },
        "findings": findings,
        "finding_count": finding_count,
        "status": "PASS" if finding_count == 0 else "REVIEW_REQUIRED",
        "interpretation": "Black, freeze, and silence intervals are objective detections, not automatically defects; intentional intervals require reviewer disposition.",
        "limitations": [
            "This report does not evaluate narrative, identity, wardrobe, prop, spatial, or camera continuity.",
            "Black, freeze, and silence detections can be intentional and require reviewer disposition.",
            "Sample peak is not true peak or loudness-standard compliance.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--video-asset-id", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--black-min-seconds", type=float, default=0.5)
    parser.add_argument("--freeze-min-seconds", type=float, default=1.0)
    parser.add_argument("--silence-min-seconds", type=float, default=0.5)
    parser.add_argument("--silence-threshold-db", type=float, default=-50.0)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        output = args.output.resolve()
        if output == args.video.resolve():
            raise ValueError("output report must differ from input video")
        if output.exists() and not args.overwrite:
            raise ValueError(f"output already exists (use --overwrite): {output}")
        if min(args.black_min_seconds, args.freeze_min_seconds, args.silence_min_seconds) <= 0:
            raise ValueError("minimum detection durations must be positive")
        if not -100 <= args.silence_threshold_db <= 0:
            raise ValueError("silence threshold must be between -100 and 0 dB")
        report = analyze(
            args.video, args.project_id, args.video_asset_id,
            args.black_min_seconds, args.freeze_min_seconds,
            args.silence_min_seconds, args.silence_threshold_db,
        )
        errors = validate_artifact("media_technical_qc_report", report)
        if errors:
            raise ValueError("QC report validation failed: " + "; ".join(errors))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)
    except (OSError, json.JSONDecodeError, ValueError, MediaQCError, TypeError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": report["status"],
        "finding_count": report["finding_count"],
        "output": str(args.output),
    }, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
