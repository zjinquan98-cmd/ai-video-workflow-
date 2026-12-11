#!/usr/bin/env python3
"""Render a strict cut-only M06 timeline with FFmpeg and emit a measured export manifest.

Scope: one contiguous video track, cut edits, verified local media inputs, and
simple unity-gain audio overlays. Unsupported transitions and advanced mix
processing fail closed rather than being silently approximated.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any

from tools.validate_artifact import validate


class RenderError(ValueError):
    pass


def _seconds(value: float, unit: str, frame_rate: float | None = None) -> float:
    if unit == "seconds":
        return float(value)
    if unit == "milliseconds":
        return float(value) / 1000.0
    if unit == "frames" and frame_rate:
        return float(value) / float(frame_rate)
    raise RenderError(f"cannot convert {unit!r} to seconds without a valid frame rate")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _probe(path: Path) -> dict[str, Any]:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-count_frames", "-show_format", "-show_streams",
            "-of", "json", str(path),
        ],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise RenderError(f"ffprobe failed for {path.name}: {result.stderr.strip()}")
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RenderError(f"ffprobe returned invalid JSON for {path.name}: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("streams"), list):
        raise RenderError(f"ffprobe returned an invalid media description for {path.name}")
    return payload


def _stream_start(stream: dict[str, Any]) -> float:
    try:
        return float(stream.get("start_time", 0.0) or 0.0)
    except (TypeError, ValueError):
        return 0.0


def _fraction(value: Any) -> float:
    try:
        return float(Fraction(str(value)))
    except (ValueError, ZeroDivisionError, TypeError):
        raise RenderError(f"ffprobe returned invalid frame rate {value!r}") from None


def _stream_duration(stream: dict[str, Any], probe: dict[str, Any]) -> float:
    """Return a usable stream duration, falling back to the container duration."""
    for value in (stream.get("duration"), probe.get("format", {}).get("duration")):
        try:
            duration = float(value)
        except (TypeError, ValueError):
            continue
        if duration > 0:
            return duration
    raise RenderError("ffprobe did not provide a positive stream or container duration")


def _validate_output_probe(
    probe: dict[str, Any], width: int, height: int, fps: float,
    sample_rate: int, channels: int, layout: str, duration: float,
) -> dict[str, Any]:
    """Fail closed unless FFprobe confirms the complete requested delivery profile."""
    format_info = probe.get("format", {})
    format_names = set(str(format_info.get("format_name", "")).split(","))
    if "mp4" not in format_names:
        raise RenderError("FFprobe output container is not identified as MP4")
    streams = probe.get("streams", [])
    video_streams = [item for item in streams if item.get("codec_type") == "video"]
    audio_streams = [item for item in streams if item.get("codec_type") == "audio"]
    if len(video_streams) != 1 or len(audio_streams) != 1:
        raise RenderError("rendered output must contain exactly one video stream and one audio stream")
    video_stream = video_streams[0]
    audio_stream = audio_streams[0]
    try:
        actual_duration = float(format_info.get("duration"))
        frame_count = int(video_stream.get("nb_read_frames", 0) or 0)
        actual_fps = _fraction(video_stream.get("avg_frame_rate", "0/0"))
        actual_width = int(video_stream.get("width", 0))
        actual_height = int(video_stream.get("height", 0))
        actual_sample_rate = int(audio_stream.get("sample_rate", 0))
        actual_channels = int(audio_stream.get("channels", 0))
        video_start = float(video_stream["start_time"])
        audio_start = float(audio_stream["start_time"])
    except (KeyError, TypeError, ValueError):
        raise RenderError("FFprobe output is missing required numeric stream or container metadata") from None
    actual_layout = audio_stream.get("channel_layout") or (
        "mono" if actual_channels == 1 else "stereo" if actual_channels == 2 else "other"
    )
    tolerance = max(1.0 / fps, 0.05)
    expected_frames = round(duration * fps)
    if video_stream.get("codec_name") != "h264" or audio_stream.get("codec_name") != "aac":
        raise RenderError("FFprobe output codec metadata does not match the requested H.264/AAC profile")
    if (actual_width, actual_height) != (width, height):
        raise RenderError("FFprobe output resolution does not match the requested profile")
    if video_stream.get("pix_fmt") != "yuv420p":
        raise RenderError("FFprobe output pixel format does not match the required yuv420p profile")
    if abs(actual_fps - fps) > 1e-3:
        raise RenderError("FFprobe output frame rate does not match the requested profile")
    if actual_duration <= 0 or abs(actual_duration - duration) > tolerance:
        raise RenderError("FFprobe output duration does not match the timeline duration")
    if abs(_stream_duration(video_stream, probe) - duration) > tolerance:
        raise RenderError("FFprobe video stream duration does not match the timeline duration")
    if abs(_stream_duration(audio_stream, probe) - duration) > tolerance:
        raise RenderError("FFprobe audio stream duration does not match the timeline duration")
    if abs(frame_count - expected_frames) > 1:
        raise RenderError("FFprobe output frame count does not match the timeline duration and frame rate")
    if actual_sample_rate != sample_rate or actual_channels != channels or actual_layout != layout:
        raise RenderError("FFprobe output audio sample rate or channel layout does not match the requested profile")
    av_start_offset = audio_start - video_start
    if abs(av_start_offset) > (1.0 / sample_rate) + 1e-6:
        raise RenderError("FFprobe output audio/video stream start offset exceeds one audio sample")
    return {
        "video_stream": video_stream,
        "audio_stream": audio_stream,
        "duration_seconds": actual_duration,
        "frame_count": frame_count,
        "frame_rate_fps": actual_fps,
        "channel_layout": actual_layout,
        "video_start_time_seconds": video_start,
        "audio_start_time_seconds": audio_start,
        "av_start_offset_seconds": av_start_offset,
    }


def _resolve_assets(
    asset_map: dict[str, Any], asset_root: Path
) -> tuple[dict[str, dict[str, Any]], dict[str, Path], dict[str, dict[str, Any]]]:
    root = asset_root.resolve()
    assets: dict[str, dict[str, Any]] = {}
    paths: dict[str, Path] = {}
    probes: dict[str, dict[str, Any]] = {}
    for item in asset_map["assets"]:
        asset_id = item["asset_id"]
        if asset_id in assets:
            raise RenderError(f"duplicate asset_id {asset_id!r} in render asset map")
        relative = Path(item["content_ref"])
        if relative.is_absolute() or not relative.parts or ".." in relative.parts:
            raise RenderError(f"asset {asset_id!r} has unsafe content_ref {item['content_ref']!r}")
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise RenderError(f"asset {asset_id!r} does not resolve to a file inside asset root")
        actual_hash = _sha256(path)
        if actual_hash.lower() != item["sha256"].lower():
            raise RenderError(f"asset {asset_id!r} SHA-256 does not match the mapped file bytes")
        assets[asset_id] = item
        paths[asset_id] = path
        probes[asset_id] = _probe(path)
    return assets, paths, probes


def _required_delivery(timeline: dict[str, Any]) -> tuple[int, int, float, int, int, str]:
    delivery = timeline.get("delivery") or {}
    required = (
        "container", "video_codec", "audio_codec", "resolution",
        "frame_rate_fps", "audio_sample_rate_hz", "channel_count",
    )
    missing = [key for key in required if key not in delivery]
    if missing:
        raise RenderError("timeline delivery profile is missing: " + ", ".join(missing))
    if delivery["container"].lower() != "mp4":
        raise RenderError("M06 renderer currently supports MP4 container only")
    if delivery["video_codec"].lower() not in {"h264", "libx264"}:
        raise RenderError("M06 renderer currently supports H.264 video only")
    if delivery["audio_codec"].lower() != "aac":
        raise RenderError("M06 renderer currently supports AAC audio only")
    try:
        width, height = (int(value) for value in delivery["resolution"].lower().split("x", 1))
    except (ValueError, AttributeError):
        raise RenderError("delivery resolution must use WIDTHxHEIGHT format") from None
    fps = float(delivery["frame_rate_fps"])
    sample_rate = int(delivery["audio_sample_rate_hz"])
    channels = int(delivery["channel_count"])
    if width < 16 or height < 16 or width % 2 or height % 2 or fps <= 0 or sample_rate < 8000 or channels not in {1, 2}:
        raise RenderError(
            "delivery profile requires even dimensions of at least 16 pixels, a positive frame rate, "
            "sample rate of at least 8000 Hz, and one or two channels"
        )
    layout = "mono" if channels == 1 else "stereo"
    return width, height, fps, sample_rate, channels, layout


def render_timeline(
    timeline: dict[str, Any],
    asset_map: dict[str, Any],
    asset_root: Path,
    output_path: Path,
    manifest_path: Path,
    evidence_path: Path,
) -> dict[str, Any]:
    timeline_errors = validate("edit_timeline", timeline)
    if timeline_errors:
        raise RenderError("edit timeline invalid: " + "; ".join(timeline_errors))
    asset_errors = validate("render_asset_map", asset_map)
    if asset_errors:
        raise RenderError("render asset map invalid: " + "; ".join(asset_errors))
    if timeline["project_id"] != asset_map["project_id"]:
        raise RenderError("timeline and render asset map project_id values differ")

    width, height, fps, sample_rate, channels, layout = _required_delivery(timeline)
    unit = timeline["timebase"]["unit"]
    timebase_fps = timeline["timebase"].get("frame_rate_fps")
    tracks = timeline["tracks"]
    track_ids = [track["track_id"] for track in tracks]
    if len(track_ids) != len(set(track_ids)):
        raise RenderError("timeline track_id values must be unique")
    clip_ids = [
        clip["clip_id"] for track in tracks for clip in track["clips"]
    ]
    if len(clip_ids) != len(set(clip_ids)):
        raise RenderError("timeline clip_id values must be globally unique")

    video_tracks = [track for track in tracks if track["track_type"] == "video"]
    if len(video_tracks) != 1:
        raise RenderError("M06 renderer requires exactly one video track")
    video_clips = sorted(
        video_tracks[0]["clips"],
        key=lambda clip: _seconds(clip["timeline_start"], unit, timebase_fps),
    )
    if not video_clips:
        raise RenderError("video track must contain at least one clip")

    duration = 0.0
    previous_end = 0.0
    for index, clip in enumerate(video_clips):
        source_in = _seconds(clip["source_in"], unit, timebase_fps)
        source_out = _seconds(clip["source_out"], unit, timebase_fps)
        start = _seconds(clip["timeline_start"], unit, timebase_fps)
        end = _seconds(clip["timeline_end"], unit, timebase_fps)
        if source_out <= source_in or end <= start:
            raise RenderError(f"video clip {clip['clip_id']} has a non-positive source or timeline interval")
        if abs((source_out - source_in) - (end - start)) > 1e-6:
            raise RenderError(f"video clip {clip['clip_id']} source duration differs from timeline duration")
        if clip.get("continuity_review_status") in {"FAIL", "BLOCKED", "NOT RUN"}:
            raise RenderError(
                f"video clip {clip['clip_id']} has continuity review status "
                f"{clip['continuity_review_status']!r}; render acceptance requires PASS when a status is supplied"
            )
        if index == 0 and abs(start) > 1e-6:
            raise RenderError("video timeline must start at zero; leading gaps are not supported")
        if abs(start - previous_end) > 1e-6:
            raise RenderError(f"video clip {clip['clip_id']} creates a gap or overlap; cut-only timeline must be contiguous")
        for transition_key in ("transition_in", "transition_out"):
            transition = clip.get(transition_key)
            if transition not in (None, "", "cut"):
                raise RenderError(f"video clip {clip['clip_id']} uses unsupported {transition_key}={transition!r}; only cuts are supported")
        previous_end = end
        duration = end

    audio_clips: list[dict[str, Any]] = []
    for track in tracks:
        if track["track_type"] == "video":
            continue
        for clip in track["clips"]:
            start = _seconds(clip["timeline_start"], unit, timebase_fps)
            end = _seconds(clip["timeline_end"], unit, timebase_fps)
            source_in = _seconds(clip["source_in"], unit, timebase_fps)
            source_out = _seconds(clip["source_out"], unit, timebase_fps)
            if source_out <= source_in or end <= start:
                raise RenderError(f"audio clip {clip['clip_id']} has a non-positive source or timeline interval")
            if abs((source_out - source_in) - (end - start)) > 1e-6:
                raise RenderError(f"audio clip {clip['clip_id']} source duration differs from timeline duration")
            if start < -1e-6 or end > duration + 1e-6:
                raise RenderError(f"audio clip {clip['clip_id']} extends outside the rendered video duration")
            for transition_key in ("transition_in", "transition_out"):
                transition = clip.get(transition_key)
                if transition not in (None, "", "cut"):
                    raise RenderError(
                        f"audio clip {clip['clip_id']} uses unsupported {transition_key}={transition!r}; "
                        "only cuts are supported"
                    )
            audio_clips.append({**clip, "_timeline_start_seconds": start, "_source_in_seconds": source_in,
                                "_source_out_seconds": source_out})

    assets, asset_paths, media_probes = _resolve_assets(asset_map, asset_root)
    used_ids = {clip["source_asset_id"] for clip in video_clips + audio_clips}
    for clip in video_clips + audio_clips:
        asset = assets.get(clip["source_asset_id"])
        if asset is None:
            raise RenderError(f"clip {clip['clip_id']} references missing asset {clip['source_asset_id']!r}")
        if asset["version"] != clip["source_asset_version"]:
            raise RenderError(f"clip {clip['clip_id']} source asset version does not match asset map")
        expected_type = "video_clip" if clip in video_clips else "audio_asset"
        allowed_types = {"video_clip"} if expected_type == "video_clip" else {"audio_asset", "audio_mix"}
        if asset["asset_type"] not in allowed_types:
            raise RenderError(f"clip {clip['clip_id']} requires {expected_type} media but asset type is {asset['asset_type']!r}")
        streams = media_probes[asset["asset_id"]].get("streams", [])
        required_stream = "video" if expected_type == "video_clip" else "audio"
        matching_streams = [stream for stream in streams if stream.get("codec_type") == required_stream]
        if not matching_streams:
            raise RenderError(f"asset {asset['asset_id']!r} has no {required_stream} stream")
        stream_duration = _stream_duration(
            matching_streams[0], media_probes[asset["asset_id"]]
        )
        source_out_seconds = _seconds(clip["source_out"], unit, timebase_fps)
        if source_out_seconds > stream_duration + 1e-6:
            raise RenderError(
                f"clip {clip['clip_id']} source_out {source_out_seconds:.6f}s exceeds "
                f"the {required_stream} stream duration {stream_duration:.6f}s"
            )
        if clip in video_clips and clip.get("transition_in") not in (None, "", "cut"):
            raise RenderError(f"video clip {clip['clip_id']} transition is not supported")

    input_clips = video_clips + audio_clips
    input_index_by_clip: dict[str, int] = {}
    command = ["ffmpeg", "-nostdin", "-v", "error", "-y"]
    for index, clip in enumerate(input_clips):
        input_index_by_clip[clip["clip_id"]] = index
        command.extend(["-i", str(asset_paths[clip["source_asset_id"]])])

    filters: list[str] = []
    video_labels: list[str] = []
    for index, clip in enumerate(video_clips):
        input_index = input_index_by_clip[clip["clip_id"]]
        stream = next(
            item for item in media_probes[clip["source_asset_id"]]["streams"]
            if item.get("codec_type") == "video"
        )
        start = clip["source_in"]
        end = clip["source_out"]
        stream_start = _stream_start(stream)
        start_seconds = _seconds(start, unit, timebase_fps) + stream_start
        end_seconds = _seconds(end, unit, timebase_fps) + stream_start
        label = f"v{index}"
        filters.append(
            f"[{input_index}:v:0]trim=start={start_seconds:.9f}:end={end_seconds:.9f},"
            f"setpts=PTS-STARTPTS,scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps:.6f},"
            f"format=yuv420p[{label}]"
        )
        video_labels.append(f"[{label}]")
    filters.append("".join(video_labels) + f"concat=n={len(video_clips)}:v=1:a=0[vout]")

    audio_labels: list[str] = []
    for index, clip in enumerate(audio_clips):
        input_index = input_index_by_clip[clip["clip_id"]]
        stream = next(
            item for item in media_probes[clip["source_asset_id"]]["streams"]
            if item.get("codec_type") == "audio"
        )
        start_seconds = clip["_source_in_seconds"] + _stream_start(stream)
        end_seconds = clip["_source_out_seconds"] + _stream_start(stream)
        delay_samples = max(0, int(round(clip["_timeline_start_seconds"] * sample_rate)))
        label = f"a{index}"
        filters.append(
            f"[{input_index}:a:0]atrim=start={start_seconds:.9f}:end={end_seconds:.9f},"
            f"asetpts=PTS-STARTPTS,aresample={sample_rate},"
            f"aformat=sample_fmts=fltp:channel_layouts={layout},"
            f"adelay={delay_samples}S:all=1[{label}]"
        )
        audio_labels.append(f"[{label}]")
    if audio_labels:
        filters.append(
            "".join(audio_labels)
            + f"amix=inputs={len(audio_labels)}:duration=longest:dropout_transition=0:normalize=0,"
            + f"apad=whole_dur={duration:.9f},atrim=duration={duration:.9f},asetpts=PTS-STARTPTS[aout]"
        )
    else:
        filters.append(
            f"anullsrc=r={sample_rate}:cl={layout},atrim=duration={duration:.9f},"
            "asetpts=PTS-STARTPTS[aout]"
        )

    output_path = Path(output_path).resolve()
    manifest_path = Path(manifest_path).resolve()
    evidence_path = Path(evidence_path).resolve()
    destination_paths = (output_path, manifest_path, evidence_path)
    if len(set(destination_paths)) != len(destination_paths):
        raise RenderError("output, manifest, and evidence destinations must be three distinct paths")
    source_paths = set(asset_paths.values())
    if any(path in source_paths for path in destination_paths):
        raise RenderError("output, manifest, and evidence destinations must not overwrite source assets")
    if output_path.suffix.lower() != ".mp4":
        raise RenderError("output path must end in .mp4")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    filter_graph = ";".join(filters)
    command.extend([
        "-filter_complex", filter_graph,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-r", f"{fps:.6f}", "-c:a", "aac", "-ar", str(sample_rate),
        "-ac", str(channels), "-movflags", "+faststart",
        "-t", f"{duration:.9f}", str(output_path),
    ])
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0 or not output_path.is_file():
        raise RenderError(f"ffmpeg render failed: {result.stderr.strip() or 'output file was not created'}")

    output_probe = _probe(output_path)
    measured = _validate_output_probe(
        output_probe, width, height, fps, sample_rate, channels, layout, duration
    )
    video_stream = measured["video_stream"]
    audio_stream = measured["audio_stream"]
    actual = {
        "file_name": output_path.name,
        "content_ref": output_path.name,
        "sha256": _sha256(output_path),
        "file_size_bytes": output_path.stat().st_size,
        "container": "mp4",
        "video_codec": video_stream.get("codec_name", ""),
        "audio_codec": audio_stream.get("codec_name", ""),
        "width": int(video_stream.get("width", 0)),
        "height": int(video_stream.get("height", 0)),
        "frame_rate_fps": measured["frame_rate_fps"],
        "duration_seconds": measured["duration_seconds"],
        "frame_count": measured["frame_count"],
        "audio_sample_rate_hz": int(audio_stream.get("sample_rate", 0)),
        "channel_layout": measured["channel_layout"],
    }
    asset_refs = [
        {
            "asset_id": asset_id,
            "asset_type": assets[asset_id]["asset_type"],
            "version": assets[asset_id]["version"],
            "sha256": assets[asset_id]["sha256"],
        }
        for asset_id in sorted(used_ids)
    ]
    timeline_hash = hashlib.sha256(
        json.dumps(timeline, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    asset_map_hash = hashlib.sha256(
        json.dumps(asset_map, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    evidence = {
        "evidence_type": "m06_ffmpeg_render",
        "render_job_id": str(uuid.uuid4()),
        "command": command,
        "timeline_sha256": timeline_hash,
        "asset_map_sha256": asset_map_hash,
        "source_asset_refs": asset_refs,
        "output_probe": output_probe,
        "output_timeline": {
            "video_start_time_seconds": measured["video_start_time_seconds"],
            "audio_start_time_seconds": measured["audio_start_time_seconds"],
            "av_start_offset_seconds": measured["av_start_offset_seconds"],
        },
        "output_sha256": actual["sha256"],
        "mixing_scope": "Unity-gain audio overlays only; no per-stem gain, pan, automation, bus processing, crossfades, or loudness normalization.",
        "ffmpeg_stderr": result.stderr,
    }
    evidence_path.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "project_id": timeline["project_id"],
        "manifest_id": f"export-{uuid.uuid4()}",
        "version": "1.0.0",
        "export_status": "PASS",
        "export_job_id": evidence["render_job_id"],
        "exported_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "source_asset_refs": asset_refs,
        "requested_profile": {
            "container": "mp4", "video_codec": "h264", "audio_codec": "aac",
            "resolution": f"{width}x{height}", "frame_rate_fps": fps,
            "audio_sample_rate_hz": sample_rate, "channel_layout": layout,
            "target_duration_seconds": duration,
        },
        "actual_output": actual,
        "validation_evidence_refs": [evidence_path.name],
    }
    manifest_errors = validate("export_manifest", manifest)
    if manifest_errors:
        raise RenderError("generated export manifest invalid: " + "; ".join(manifest_errors))
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeline", required=True, type=Path)
    parser.add_argument("--asset-map", required=True, type=Path)
    parser.add_argument("--asset-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--manifest-out", required=True, type=Path)
    parser.add_argument("--evidence-out", required=True, type=Path)
    args = parser.parse_args()
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        print(json.dumps({"status": "BLOCKED", "errors": ["ffmpeg and ffprobe must be installed and available on PATH"]}, indent=2))
        return 2
    try:
        timeline = json.loads(args.timeline.read_text(encoding="utf-8"))
        asset_map = json.loads(args.asset_map.read_text(encoding="utf-8"))
        manifest = render_timeline(
            timeline, asset_map, args.asset_root, args.output,
            args.manifest_out, args.evidence_out,
        )
    except (OSError, json.JSONDecodeError, RenderError, ValueError) as exc:
        print(json.dumps({"status": "FAIL", "errors": [str(exc)]}, indent=2))
        return 1
    print(json.dumps({
        "status": "PASS",
        "manifest_id": manifest["manifest_id"],
        "output": str(args.output),
        "sha256": manifest["actual_output"]["sha256"],
        "duration_seconds": manifest["actual_output"]["duration_seconds"],
        "frame_count": manifest["actual_output"]["frame_count"],
        "evidence": str(args.evidence_out),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
