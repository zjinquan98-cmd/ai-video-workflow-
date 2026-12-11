#!/usr/bin/env python3
"""Measure audio-event onset against frame-reviewed visual event timestamps.

Requires ffprobe and ffmpeg on PATH. Visual timestamps are annotations supplied
by a reviewer; audio onset is measured from the extracted media audio track.
This is an onset/timing check, not automated lip-sync or semantic recognition.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import tempfile
import wave
from array import array
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from tools.validate_artifact import validate as validate_artifact
from tools.media_hash import sha256_file


ROOT = Path(__file__).resolve().parents[1]
MARKER_SCHEMA = ROOT / "contracts/sync-marker-set.schema.json"
WINDOW_MS = 10
EXTRACT_SAMPLE_RATE = 16_000


class MediaToolError(RuntimeError):
    pass


def _run(command: list[str], timeout: int = 300) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command, check=False, capture_output=True, text=True, timeout=timeout
        )
    except FileNotFoundError as exc:
        raise MediaToolError(f"required executable not found: {command[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaToolError(f"command timed out after {timeout}s: {command[0]}") from exc


def _fraction_seconds(value: Any, time_base: str | None) -> float | None:
    if value in (None, "N/A", "") or not time_base:
        return None
    try:
        return float(Fraction(str(value)) * Fraction(time_base))
    except (ValueError, ZeroDivisionError):
        return None


def _optional_float(value: Any) -> float | None:
    if value in (None, "N/A", ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _first_packet_timestamps(video_path: Path, selector: str) -> dict[str, Any]:
    result = _run([
        "ffprobe", "-v", "error", "-select_streams", selector,
        "-read_intervals", "%+#1", "-show_packets",
        "-show_entries", "packet=pts,dts,pts_time,dts_time,duration,duration_time",
        "-of", "json", str(video_path),
    ])
    if result.returncode != 0:
        raise MediaToolError(f"ffprobe packet timestamp probe failed for {selector}: {result.stderr.strip()}")
    try:
        packets = json.loads(result.stdout).get("packets", [])
    except json.JSONDecodeError as exc:
        raise MediaToolError(f"ffprobe returned invalid packet JSON for {selector}") from exc
    return packets[0] if packets else {}


def _stream_timeline(stream: dict[str, Any], first_packet: dict[str, Any]) -> dict[str, Any]:
    time_base = stream.get("time_base")
    stream_start_pts = stream.get("start_pts")
    stream_duration_ts = stream.get("duration_ts")
    packet_pts = first_packet.get("pts")
    packet_dts = first_packet.get("dts")
    packet_duration = first_packet.get("duration")
    start_seconds = _optional_float(stream.get("start_time"))
    if start_seconds is None:
        start_seconds = _fraction_seconds(stream_start_pts, time_base)
    duration_seconds = _optional_float(stream.get("duration"))
    if duration_seconds is None:
        duration_seconds = _fraction_seconds(stream_duration_ts, time_base)
    packet_pts_seconds = _optional_float(first_packet.get("pts_time"))
    if packet_pts_seconds is None:
        packet_pts_seconds = _fraction_seconds(packet_pts, time_base)
    packet_dts_seconds = _optional_float(first_packet.get("dts_time"))
    if packet_dts_seconds is None:
        packet_dts_seconds = _fraction_seconds(packet_dts, time_base)
    packet_duration_seconds = _optional_float(first_packet.get("duration_time"))
    if packet_duration_seconds is None:
        packet_duration_seconds = _fraction_seconds(packet_duration, time_base)
    return {
        "time_base": time_base,
        "stream_start_pts": int(stream_start_pts) if stream_start_pts not in (None, "N/A", "") else None,
        "stream_start_time_seconds": start_seconds,
        "first_packet_pts": int(packet_pts) if packet_pts not in (None, "N/A", "") else None,
        "first_packet_pts_seconds": packet_pts_seconds,
        "first_packet_dts": int(packet_dts) if packet_dts not in (None, "N/A", "") else None,
        "first_packet_dts_seconds": packet_dts_seconds,
        "first_packet_duration_ts": int(packet_duration) if packet_duration not in (None, "N/A", "") else None,
        "first_packet_duration_seconds": packet_duration_seconds,
        "stream_duration_ts": int(stream_duration_ts) if stream_duration_ts not in (None, "N/A", "") else None,
        "stream_duration_seconds": duration_seconds,
    }


def probe_media(video_path: Path, audio_path: Path | None = None) -> dict[str, Any]:
    video_result = _run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
        str(video_path),
    ])
    if video_result.returncode != 0:
        raise MediaToolError(f"ffprobe failed for video: {video_result.stderr.strip()}")
    try:
        video_payload = json.loads(video_result.stdout)
    except json.JSONDecodeError as exc:
        raise MediaToolError("ffprobe returned invalid video JSON") from exc

    video_streams = [
        item for item in video_payload.get("streams", [])
        if item.get("codec_type") == "video"
    ]
    if not video_streams:
        raise MediaToolError("video input has no video stream")
    video_stream = video_streams[0]
    video_fmt = video_payload.get("format", {})

    if audio_path is None:
        audio_payload = video_payload
        audio_fmt = video_fmt
        audio_streams = [
            item for item in video_payload.get("streams", [])
            if item.get("codec_type") == "audio"
        ]
        audio_source_path = video_path
    else:
        if not audio_path.is_file():
            raise MediaToolError(f"audio file does not exist: {audio_path}")
        audio_result = _run([
            "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
            str(audio_path),
        ])
        if audio_result.returncode != 0:
            raise MediaToolError(f"ffprobe failed for external audio: {audio_result.stderr.strip()}")
        try:
            audio_payload = json.loads(audio_result.stdout)
        except json.JSONDecodeError as exc:
            raise MediaToolError("ffprobe returned invalid external audio JSON") from exc
        audio_fmt = audio_payload.get("format", {})
        audio_streams = [
            item for item in audio_payload.get("streams", [])
            if item.get("codec_type") == "audio"
        ]
        audio_source_path = audio_path

    if not audio_streams:
        source_label = "audio input" if audio_path is not None else "video input"
        raise MediaToolError(f"{source_label} has no audio stream")
    audio_stream = audio_streams[0]

    video_timeline = _stream_timeline(
        video_stream, _first_packet_timestamps(video_path, "v:0")
    )
    audio_timeline = _stream_timeline(
        audio_stream, _first_packet_timestamps(audio_source_path, "a:0")
    )
    video_duration = video_timeline["stream_duration_seconds"]
    if video_duration is None:
        video_duration = _optional_float(video_fmt.get("duration"))
    audio_duration = audio_timeline["stream_duration_seconds"]
    if audio_duration is None:
        audio_duration = _optional_float(audio_fmt.get("duration"))
    video_start = video_timeline["stream_start_time_seconds"]
    audio_start = audio_timeline["stream_start_time_seconds"]
    ffmpeg_version = _run(["ffmpeg", "-version"])
    ffprobe_version = _run(["ffprobe", "-version"])
    return {
        "tool_versions": {
            "ffmpeg": ffmpeg_version.stdout.splitlines()[0] if ffmpeg_version.stdout else "unknown",
            "ffprobe": ffprobe_version.stdout.splitlines()[0] if ffprobe_version.stdout else "unknown",
        },
        "container_format": video_fmt.get("format_name"),
        "audio_source_mode": "external_audio_asset" if audio_path is not None else "embedded_video_stream",
        "duration_seconds": video_duration,
        "video": {
            "codec": video_stream.get("codec_name"),
            "width": video_stream.get("width"),
            "height": video_stream.get("height"),
            "frame_rate": video_stream.get("avg_frame_rate"),
            "time_base": video_stream.get("time_base"),
        },
        "audio": {
            "codec": audio_stream.get("codec_name"),
            "sample_rate_hz": int(audio_stream["sample_rate"])
            if audio_stream.get("sample_rate") else None,
            "channel_count": audio_stream.get("channels"),
            "time_base": audio_stream.get("time_base"),
        },
        "timeline": {
            "video": video_timeline,
            "audio": audio_timeline,
            "av_start_offset_seconds": (
                round(audio_start - video_start, 9)
                if audio_path is None and audio_start is not None and video_start is not None
                else None
            ),
            "av_duration_delta_seconds": (
                round(audio_duration - video_duration, 9)
                if audio_duration is not None and video_duration is not None else None
            ),
        },
    }


def extract_audio(audio_source_path: Path, wav_path: Path) -> None:
    result = _run([
        "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(audio_source_path),
        "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(EXTRACT_SAMPLE_RATE),
        "-c:a", "pcm_s16le", "-f", "wav", str(wav_path),
    ])
    if result.returncode != 0:
        raise MediaToolError(f"ffmpeg audio extraction failed: {result.stderr.strip()}")



def _dbfs(samples: array) -> float:
    if not samples:
        return float("-inf")
    mean_square = sum(int(value) * int(value) for value in samples) / len(samples)
    if mean_square <= 0:
        return float("-inf")
    return 20.0 * math.log10(math.sqrt(mean_square) / 32768.0)


def detect_audio_onset(
    wav_path: Path, marker: dict[str, Any], timeline_offset_seconds: float = 0.0
) -> dict[str, Any]:
    """Detect onset in WAV time and report it on the video-relative timeline.

    FFmpeg extraction rebases the selected audio stream to WAV time zero.
    This offset maps that local WAV clock back to the video presentation clock.
    """
    with wave.open(str(wav_path), "rb") as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
            raise MediaToolError("analysis WAV must be mono 16-bit PCM")
        sample_rate = wav.getframerate()
        total_frames = wav.getnframes()
        duration = total_frames / sample_rate
        visual_time = float(marker["visual_event_time_seconds"]) - timeline_offset_seconds
        start_time = max(0.0, visual_time - marker["search_before_ms"] / 1000.0)
        end_time = visual_time + marker["search_after_ms"] / 1000.0
        if end_time <= start_time:
            return {
                "detected": False,
                "reason": "search window ends before the selected audio stream timeline begins",
                "audio_duration_seconds": round(duration, 6),
            }
        if start_time >= duration:
            return {"detected": False, "reason": "search window starts after audio duration"}
        end_time = min(end_time, duration)
        start_frame = int(start_time * sample_rate)
        end_frame = min(total_frames, int(end_time * sample_rate))
        samples_per_window = max(1, int(sample_rate * WINDOW_MS / 1000))
        required_windows = max(1, math.ceil(marker["min_duration_ms"] / WINDOW_MS))
        threshold = float(marker["threshold_dbfs"])

        # Do not mistake a sound that was already active before the search
        # window for a newly occurring event at the window boundary.
        guard_frames = samples_per_window * required_windows
        if start_frame >= guard_frames and guard_frames:
            wav.setpos(start_frame - guard_frames)
            guard_bytes = wav.readframes(guard_frames)
            guard_samples = array("h")
            guard_samples.frombytes(guard_bytes)
            if sys.byteorder != "little":
                guard_samples.byteswap()
            if _dbfs(guard_samples) >= threshold:
                return {
                    "detected": False,
                    "reason": "audio already exceeds threshold before search window; onset cannot be localized",
                    "threshold_dbfs": threshold,
                    "window_ms": WINDOW_MS,
                    "audio_duration_seconds": round(duration, 6),
                }

        wav.setpos(start_frame)
        frames = wav.readframes(max(0, end_frame - start_frame))
        samples = array("h")
        samples.frombytes(frames)
        if sys.byteorder != "little":
            samples.byteswap()

    levels: list[float] = []
    for offset in range(0, len(samples), samples_per_window):
        levels.append(_dbfs(samples[offset:offset + samples_per_window]))

    run_start: int | None = None
    run_length = 0
    for index, level in enumerate(levels):
        if level >= threshold:
            if run_start is None:
                run_start = index
            run_length += 1
            if run_length >= required_windows:
                onset_seconds = start_time + run_start * WINDOW_MS / 1000.0
                return {
                    "detected": True,
                    "audio_onset_seconds": round(onset_seconds + timeline_offset_seconds, 6),
                    "peak_window_dbfs": round(max(levels[run_start:index + 1]), 2),
                    "threshold_dbfs": threshold,
                    "window_ms": WINDOW_MS,
                    "sustained_windows": required_windows,
                    "audio_duration_seconds": round(duration, 6),
                }
        else:
            run_start = None
            run_length = 0
    return {
        "detected": False,
        "reason": "no sustained audio window crossed the configured threshold",
        "threshold_dbfs": threshold,
        "window_ms": WINDOW_MS,
        "audio_duration_seconds": round(duration, 6),
    }


def evaluate_marker(marker: dict[str, Any], detection: dict[str, Any]) -> dict[str, Any]:
    result = {
        "event_id": marker["event_id"],
        "cue_id": marker["cue_id"],
        "visual_event_time_seconds": marker["visual_event_time_seconds"],
        "expected_offset_seconds": marker["expected_offset_seconds"],
        "tolerance_ms": marker["tolerance_ms"],
        "detection": detection,
    }
    if not detection.get("detected"):
        result.update({"status": "FAIL", "reason": detection.get("reason", "audio event not detected")})
        return result
    measured = detection["audio_onset_seconds"] - marker["visual_event_time_seconds"]
    delta_ms = (measured - marker["expected_offset_seconds"]) * 1000.0
    result.update({
        "measured_offset_seconds": round(measured, 6),
        "deviation_from_expected_ms": round(delta_ms, 3),
        "status": "PASS" if abs(delta_ms) <= marker["tolerance_ms"] else "FAIL",
    })
    return result


def _validate_json_schema(schema_path: Path, payload: dict[str, Any], label: str) -> None:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = sorted(
        Draft202012Validator(schema).iter_errors(payload),
        key=lambda item: list(map(str, item.absolute_path)),
    )
    if errors:
        details = "; ".join(
            f"{'/'.join(map(str, error.absolute_path)) or '/'}: {error.message}"
            for error in errors
        )
        raise ValueError(f"{label} schema validation failed: {details}")


def validate_markers(payload: dict[str, Any]) -> None:
    if not isinstance(payload, dict):
        raise ValueError("marker input root must be an object")
    _validate_json_schema(MARKER_SCHEMA, payload, "marker input")
    if not payload.get("project_id") or not payload.get("video_asset_id"):
        raise ValueError("project_id and video_asset_id are required")
    ids = [item.get("event_id") for item in payload["markers"]]
    if any(not item for item in ids) or len(ids) != len(set(ids)):
        raise ValueError("event_id values must be non-empty and unique")
    for index, marker in enumerate(payload["markers"]):
        required = (
            "event_id", "cue_id", "visual_event_time_seconds", "expected_offset_seconds",
            "tolerance_ms", "threshold_dbfs", "min_duration_ms",
            "search_before_ms", "search_after_ms",
        )
        missing = [key for key in required if key not in marker]
        if missing:
            raise ValueError(f"markers[{index}] missing fields: {', '.join(missing)}")
        if marker["visual_event_time_seconds"] < 0:
            raise ValueError(f"markers[{index}] visual timestamp must be non-negative")
        if marker["tolerance_ms"] < 0 or marker["min_duration_ms"] <= 0:
            raise ValueError(f"markers[{index}] tolerance must be non-negative and min_duration_ms positive")
        if not -100.0 <= marker["threshold_dbfs"] <= 0.0:
            raise ValueError(f"markers[{index}] threshold_dbfs must be between -100 and 0")
        if marker["search_before_ms"] < 0 or marker["search_after_ms"] < 0:
            raise ValueError(f"markers[{index}] search windows must be non-negative")



def _time_value_seconds(value: float, unit: str, frame_rate_fps: float | None) -> float:
    if unit == "seconds":
        return float(value)
    if unit == "milliseconds":
        return float(value) / 1000.0
    if unit == "frames":
        if frame_rate_fps is None or frame_rate_fps <= 0:
            raise ValueError("frame-based audio cue synchronization requires timebase.frame_rate_fps")
        return float(value) / float(frame_rate_fps)
    raise ValueError(f"unsupported audio cue time unit: {unit!r}")


def validate_marker_cue_sheet(
    marker_payload: dict[str, Any], cue_sheet_payload: dict[str, Any]
) -> dict[str, Any]:
    """Validate M06 reviewer markers against their M05 audio cue sheet.

    Cue synchronization offsets and tolerances use synchronization.measurement_unit
    when present, otherwise the cue's declared timebase unit.
    """
    cue_errors = validate_artifact("audio_cue_sheet", cue_sheet_payload)
    if cue_errors:
        raise ValueError("audio cue sheet validation failed: " + "; ".join(cue_errors))
    if cue_sheet_payload["project_id"] != marker_payload["project_id"]:
        raise ValueError(
            "audio cue sheet project_id does not match synchronization marker project_id"
        )

    cue_by_id: dict[str, dict[str, Any]] = {}
    duplicates: set[str] = set()
    for cue in cue_sheet_payload["cues"]:
        cue_id = cue["cue_id"]
        if cue.get("project_id") != cue_sheet_payload["project_id"]:
            raise ValueError(f"audio cue {cue_id!r} project_id does not match its cue sheet")
        if cue_id in cue_by_id:
            duplicates.add(cue_id)
        else:
            cue_by_id[cue_id] = cue
    if duplicates:
        raise ValueError("audio cue sheet contains duplicate cue_id values: " + ", ".join(sorted(duplicates)))

    for marker in marker_payload["markers"]:
        cue_id = marker["cue_id"]
        cue = cue_by_id.get(cue_id)
        if cue is None:
            raise ValueError(f"sync marker {marker['event_id']!r} references unknown audio cue_id {cue_id!r}")
        visual_event_id = cue.get("visual_event_id")
        if visual_event_id and visual_event_id != marker["event_id"]:
            raise ValueError(
                f"sync marker event_id {marker['event_id']!r} does not match "
                f"audio cue {cue_id!r} visual_event_id {visual_event_id!r}"
            )
        synchronization = cue.get("synchronization")
        if not synchronization:
            continue
        timebase = cue["timebase"]
        unit = synchronization.get("measurement_unit", timebase["unit"])
        frame_rate = timebase.get("frame_rate_fps")
        expected_seconds = None
        if "expected_offset" in synchronization:
            expected_seconds = _time_value_seconds(
                synchronization["expected_offset"], unit, frame_rate
            )
            if not math.isclose(
                float(marker["expected_offset_seconds"]), expected_seconds,
                rel_tol=0.0, abs_tol=1e-6
            ):
                raise ValueError(
                    f"sync marker {marker['event_id']!r} expected_offset_seconds "
                    f"does not match M05 cue {cue_id!r} after {unit} to seconds conversion"
                )
        if "tolerance" in synchronization:
            tolerance_ms = _time_value_seconds(
                synchronization["tolerance"], unit, frame_rate
            ) * 1000.0
            if not math.isclose(
                float(marker["tolerance_ms"]), tolerance_ms,
                rel_tol=0.0, abs_tol=1e-6
            ):
                raise ValueError(
                    f"sync marker {marker['event_id']!r} tolerance_ms does not match "
                    f"M05 cue {cue_id!r} after {unit} to milliseconds conversion"
                )
        relationship = synchronization.get("expected_relationship")
        if expected_seconds is not None and relationship == "audio_leads" and expected_seconds >= 0:
            raise ValueError(f"audio cue {cue_id!r} audio_leads requires a negative expected_offset")
        if expected_seconds is not None and relationship == "audio_follows" and expected_seconds <= 0:
            raise ValueError(f"audio cue {cue_id!r} audio_follows requires a positive expected_offset")
        if expected_seconds is not None and relationship == "simultaneous" and not math.isclose(expected_seconds, 0.0, abs_tol=1e-9):
            raise ValueError(f"audio cue {cue_id!r} simultaneous requires a zero expected_offset")

    return {
        "status": "PASS",
        "cue_sheet_id": cue_sheet_payload["cue_sheet_id"],
        "cue_sheet_version": cue_sheet_payload["version"],
        "matched_marker_count": len(marker_payload["markers"]),
    }


def validate_marker_sync_reference_set(
    marker_payload: dict[str, Any], reference_payload: dict[str, Any]
) -> dict[str, Any]:
    """Validate M06 markers against the authoritative M05 sync reference set."""
    reference_errors = validate_artifact("sync_reference_set", reference_payload)
    if reference_errors:
        raise ValueError("sync reference set validation failed: " + "; ".join(reference_errors))
    if reference_payload["project_id"] != marker_payload["project_id"]:
        raise ValueError(
            "sync reference set project_id does not match synchronization marker project_id"
        )
    references_by_cue: dict[str, dict[str, Any]] = {}
    for reference in reference_payload["references"]:
        cue_id = reference["cue_id"]
        if reference.get("project_id") != reference_payload["project_id"]:
            raise ValueError(f"sync reference {cue_id!r} project_id does not match its reference set")
        if cue_id in references_by_cue:
            raise ValueError(f"sync reference set contains duplicate cue_id {cue_id!r}")
        references_by_cue[cue_id] = reference

    seen_pairs: set[tuple[str, str]] = set()
    for marker in marker_payload["markers"]:
        cue_id = marker["cue_id"]
        reference = references_by_cue.get(cue_id)
        if reference is None:
            raise ValueError(f"sync marker {marker['event_id']!r} references unknown M05 cue_id {cue_id!r}")
        expected_event_id = reference["visual_event_id"]
        if marker["event_id"] != expected_event_id:
            raise ValueError(
                f"sync marker event_id {marker['event_id']!r} does not match "
                f"M05 cue {cue_id!r} visual_event_id {expected_event_id!r}"
            )
        pair = (marker["event_id"], cue_id)
        if pair in seen_pairs:
            raise ValueError(f"sync marker set repeats M05 event/cue pair {pair!r}")
        seen_pairs.add(pair)
        synchronization = reference["synchronization"]
        timebase = reference["timebase"]
        unit = synchronization.get("measurement_unit", timebase["unit"])
        frame_rate = timebase.get("frame_rate_fps")
        expected_seconds = _time_value_seconds(
            synchronization.get("expected_offset", 0.0), unit, frame_rate
        )
        tolerance_ms = _time_value_seconds(
            synchronization["tolerance"], unit, frame_rate
        ) * 1000.0
        if not math.isclose(
            float(marker["expected_offset_seconds"]), expected_seconds,
            rel_tol=0.0, abs_tol=1e-6
        ):
            raise ValueError(
                f"sync marker {marker['event_id']!r} expected_offset_seconds "
                f"does not match M05 sync reference for cue {cue_id!r}"
            )
        if not math.isclose(
            float(marker["tolerance_ms"]), tolerance_ms,
            rel_tol=0.0, abs_tol=1e-6
        ):
            raise ValueError(
                f"sync marker {marker['event_id']!r} tolerance_ms "
                f"does not match M05 sync reference for cue {cue_id!r}"
            )
        relationship = synchronization["expected_relationship"]
        if relationship == "audio_leads" and expected_seconds >= 0:
            raise ValueError(f"M05 cue {cue_id!r} audio_leads requires a negative expected_offset")
        if relationship == "audio_follows" and expected_seconds <= 0:
            raise ValueError(f"M05 cue {cue_id!r} audio_follows requires a positive expected_offset")
        if relationship == "simultaneous" and not math.isclose(expected_seconds, 0.0, abs_tol=1e-9):
            raise ValueError(f"M05 cue {cue_id!r} simultaneous requires a zero expected_offset")

    return {
        "status": "PASS",
        "reference_set_id": reference_payload["reference_set_id"],
        "version": reference_payload["version"],
        "matched_marker_count": len(marker_payload["markers"]),
    }


def validate_m05_audio_artifact_pair(
    cue_sheet_payload: dict[str, Any], reference_payload: dict[str, Any]
) -> None:
    """Ensure M05 cue and sync-reference artifacts describe the same event set."""
    if cue_sheet_payload["project_id"] != reference_payload["project_id"]:
        raise ValueError("M05 audio cue sheet and sync reference set project_id values differ")
    cue_ids = [cue["cue_id"] for cue in cue_sheet_payload["cues"]]
    reference_ids = [item["cue_id"] for item in reference_payload["references"]]
    if len(cue_ids) != len(set(cue_ids)):
        raise ValueError("M05 audio cue sheet contains duplicate cue_id values")
    if len(reference_ids) != len(set(reference_ids)):
        raise ValueError("M05 sync reference set contains duplicate cue_id values")
    if set(cue_ids) != set(reference_ids):
        missing = sorted(set(cue_ids) - set(reference_ids))
        extra = sorted(set(reference_ids) - set(cue_ids))
        raise ValueError(
            "M05 audio cue sheet and sync reference set cue IDs differ "
            f"(missing references: {missing}; extra references: {extra})"
        )
    references_by_cue = {item["cue_id"]: item for item in reference_payload["references"]}
    for cue in cue_sheet_payload["cues"]:
        cue_event_id = cue.get("visual_event_id")
        reference_event_id = references_by_cue[cue["cue_id"]]["visual_event_id"]
        if cue_event_id and cue_event_id != reference_event_id:
            raise ValueError(
                f"M05 cue {cue['cue_id']!r} visual_event_id differs between cue sheet and sync reference set"
            )

def analyze(
    video_path: Path,
    marker_payload: dict[str, Any],
    audio_cue_sheet_payload: dict[str, Any] | None = None,
    sync_reference_set_payload: dict[str, Any] | None = None,
    audio_path: Path | None = None,
    audio_offset_seconds: float | None = None,
    audio_asset_id: str | None = None,
) -> dict[str, Any]:
    validate_markers(marker_payload)
    cue_sheet_handoff = (
        validate_marker_cue_sheet(marker_payload, audio_cue_sheet_payload)
        if audio_cue_sheet_payload is not None
        else {
            "status": "NOT_PROVIDED", "cue_sheet_id": None,
            "cue_sheet_version": None, "matched_marker_count": 0,
        }
    )
    sync_reference_handoff = (
        validate_marker_sync_reference_set(marker_payload, sync_reference_set_payload)
        if sync_reference_set_payload is not None
        else {
            "status": "NOT_PROVIDED", "reference_set_id": None,
            "version": None, "matched_marker_count": 0,
        }
    )
    if audio_cue_sheet_payload is not None and sync_reference_set_payload is not None:
        validate_m05_audio_artifact_pair(audio_cue_sheet_payload, sync_reference_set_payload)
    if not video_path.is_file():
        raise MediaToolError(f"video file does not exist: {video_path}")
    if audio_path is not None:
        if audio_offset_seconds is None or not math.isfinite(audio_offset_seconds):
            raise MediaToolError(
                "external audio requires a finite --audio-offset-seconds value mapping "
                "the extracted audio clock to the video timeline"
            )
        if not audio_asset_id or not audio_asset_id.strip():
            raise MediaToolError("external audio requires a non-empty --audio-asset-id")
        media = probe_media(video_path, audio_path)
        audio_to_video_offset = float(audio_offset_seconds)
    else:
        if audio_offset_seconds is not None or audio_asset_id is not None:
            raise MediaToolError("--audio-offset-seconds and --audio-asset-id require --audio")
        media = probe_media(video_path)
        timeline = media["timeline"]
        video_start = timeline["video"]["stream_start_time_seconds"]
        audio_start = timeline["audio"]["stream_start_time_seconds"]
        if video_start is None or audio_start is None:
            raise MediaToolError(
                "cannot map extracted WAV samples to the video timeline: "
                "FFprobe did not provide reliable video and audio stream start times"
            )
        audio_to_video_offset = audio_start - video_start
    timeline = media["timeline"]
    timeline["audio_to_video_timeline_offset_seconds"] = round(audio_to_video_offset, 9)
    audio_source_path = audio_path or video_path
    with tempfile.TemporaryDirectory(prefix="ai-video-sync-") as directory:
        wav_path = Path(directory) / "extracted-audio.wav"
        extract_audio(audio_source_path, wav_path)
        results = [
            evaluate_marker(
                marker,
                detect_audio_onset(wav_path, marker, audio_to_video_offset),
            )
            for marker in marker_payload["markers"]
        ]
    statuses = [item["status"] for item in results]
    overall = "PASS" if all(value == "PASS" for value in statuses) else "FAIL"
    return {
        "report_version": "1.0.0",
        "project_id": marker_payload["project_id"],
        "video_asset_id": marker_payload["video_asset_id"],
        "video_file_name": video_path.name,
        "video_sha256": sha256_file(video_path),
        **({
            "audio_asset_id": audio_asset_id,
            "audio_file_name": audio_path.name,
            "audio_sha256": sha256_file(audio_path),
        } if audio_path is not None else {}),
        "measurement_method": "ffmpeg_pcm_rms_threshold_onset_vs_frame_review_marker",
        "measured_at_utc": datetime.now(timezone.utc).isoformat(),
        "media": media,
        "analysis_parameters": {
            "extracted_sample_rate_hz": EXTRACT_SAMPLE_RATE,
            "analysis_window_ms": WINDOW_MS,
            "visual_timestamp_source": "reviewer_supplied_frame_review_markers",
            "audio_cue_sheet_handoff": cue_sheet_handoff,
            "sync_reference_set_handoff": sync_reference_handoff,
            "limitations": [
                "Audio onset is detected by a configured RMS threshold; threshold choice affects onset time, and unrelated sounds can trigger the same threshold.",
                "Visual event timestamps are supplied by a reviewer and are not inferred from video frames.",
                "This tool does not perform speech recognition, phoneme alignment, or automated lip-sync analysis.",
            ],
        },
        "status": overall,
        "event_count": len(results),
        "pass_count": statuses.count("PASS"),
        "fail_count": statuses.count("FAIL"),
        "results": results,
    }



def build_edit_sync_report(
    media_report: dict[str, Any],
    marker_payload: dict[str, Any],
    sync_reference_set_payload: dict[str, Any],
    media_report_ref: str,
    marker_set_ref: str,
    sync_reference_set_ref: str,
) -> dict[str, Any]:
    """Adapt measured media evidence into the M06 edit-sync-report contract."""
    validate_marker_sync_reference_set(marker_payload, sync_reference_set_payload)
    if media_report.get("project_id") != marker_payload.get("project_id"):
        raise ValueError("media measurement project_id does not match the marker set")
    if media_report.get("video_asset_id") != marker_payload.get("video_asset_id"):
        raise ValueError("media measurement video_asset_id does not match the marker set")
    if not media_report.get("audio_asset_id") or not media_report.get("audio_sha256"):
        raise ValueError("M06 edit sync report requires a separately identified external audio asset")

    references = sync_reference_set_payload["references"]
    references_by_cue = {item["cue_id"]: (index, item) for index, item in enumerate(references)}
    marker_by_pair: dict[tuple[str, str], tuple[int, dict[str, Any]]] = {}
    marker_event_ids: set[str] = set()
    for index, marker in enumerate(marker_payload["markers"]):
        pair = (marker["event_id"], marker["cue_id"])
        if pair in marker_by_pair:
            raise ValueError(f"marker set repeats event/cue pair {pair!r}")
        if marker["event_id"] in marker_event_ids:
            raise ValueError(f"marker set repeats event_id {marker['event_id']!r}")
        marker_event_ids.add(marker["event_id"])
        marker_by_pair[pair] = (index, marker)

    marker_cue_ids = {cue_id for _, cue_id in marker_by_pair}
    reference_cue_ids = set(references_by_cue)
    if marker_cue_ids != reference_cue_ids:
        missing = sorted(reference_cue_ids - marker_cue_ids)
        extra = sorted(marker_cue_ids - reference_cue_ids)
        raise ValueError(
            "marker set and M05 sync reference set must cover the same cue IDs "
            f"(missing markers: {missing}; extra markers: {extra})"
        )

    media_results: dict[tuple[str, str], tuple[int, dict[str, Any]]] = {}
    for index, measured in enumerate(media_report.get("results", [])):
        pair = (measured.get("event_id"), measured.get("cue_id"))
        if pair in media_results:
            raise ValueError(f"media measurement report repeats event/cue pair {pair!r}")
        media_results[pair] = (index, measured)
    if set(media_results) != set(marker_by_pair):
        missing = sorted(set(marker_by_pair) - set(media_results))
        extra = sorted(set(media_results) - set(marker_by_pair))
        raise ValueError(
            "media measurement report and marker set must cover the same event/cue pairs "
            f"(missing measurements: {missing}; extra measurements: {extra})"
        )

    frame_rates = {
        float(reference["timebase"]["frame_rate_fps"])
        for reference in references
        if reference["synchronization"].get(
            "measurement_unit", reference["timebase"]["unit"]
        ) == "frames"
    }
    if len(frame_rates) > 1:
        raise ValueError("one M06 edit sync report cannot combine different frame rates")
    frame_rate = next(iter(frame_rates), None)

    results: list[dict[str, Any]] = []
    for pair, (marker_index, marker) in marker_by_pair.items():
        event_id, cue_id = pair
        reference_index, reference = references_by_cue[cue_id]
        media_result_index, measured = media_results[pair]
        synchronization = reference["synchronization"]
        measurement_unit = synchronization.get(
            "measurement_unit", reference["timebase"]["unit"]
        )
        detection = measured["detection"]
        detected = bool(detection.get("detected"))
        audio_event_time = detection.get("audio_onset_seconds")
        blocked_reason = None
        if not detected:
            verification_status = "BLOCKED"
            blocked_reason = detection.get("reason", "audio onset was not detected")
        elif audio_event_time is None or audio_event_time < 0:
            verification_status = "BLOCKED"
            blocked_reason = "detected audio event falls before video timeline zero and cannot be represented in the final edit timeline"
        else:
            verification_status = measured["status"]

        result: dict[str, Any] = {
            "event_id": event_id,
            "cue_id": cue_id,
            "description": marker.get("review_note") or f"Measured audiovisual event {event_id} / cue {cue_id}",
            "expected_relationship": synchronization["expected_relationship"],
            "expected_offset": synchronization.get("expected_offset", 0.0),
            "tolerance": synchronization["tolerance"],
            "measurement_unit": measurement_unit,
            "verification_status": verification_status,
            "evidence_refs": [
                f"{media_report_ref}#results/{media_result_index}",
                f"{marker_set_ref}#markers/{marker_index}",
                f"{sync_reference_set_ref}#references/{reference_index}",
            ],
            "visual_event_time": marker["visual_event_time_seconds"],
            "measurement_method": "waveform_analysis",
        }
        if verification_status == "BLOCKED":
            result["notes"] = blocked_reason or "Measurement was blocked."
        else:
            result["audio_event_time"] = float(audio_event_time)
            result["measured_offset"] = float(measured["measured_offset_seconds"])
        results.append(result)

    statuses = [item["verification_status"] for item in results]
    if any(status == "FAIL" for status in statuses):
        overall_status = "FAIL"
    elif any(status in {"BLOCKED", "NOT RUN"} for status in statuses):
        overall_status = "BLOCKED"
    else:
        overall_status = "PASS"

    report_id = (
        f"sync-{media_report['video_sha256'][:12]}-"
        f"{media_report['audio_sha256'][:12]}"
    )
    timebase: dict[str, Any] = {"unit": "seconds"}
    if frame_rate is not None:
        timebase["frame_rate_fps"] = frame_rate
    return {
        "project_id": media_report["project_id"],
        "report_id": report_id,
        "video_asset_id": media_report["video_asset_id"],
        "audio_asset_id": media_report["audio_asset_id"],
        "video_sha256": media_report["video_sha256"],
        "audio_sha256": media_report["audio_sha256"],
        "timebase": timebase,
        "measurement_method": "waveform_analysis",
        "measured_at": media_report["measured_at_utc"],
        "results": results,
        "overall_status": overall_status,
        "known_limitations": media_report["analysis_parameters"]["limitations"],
    }



def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path, help="Video file containing the visual stream")
    parser.add_argument("--audio", type=Path, help="Optional separate final audio asset; otherwise use the video's first audio stream")
    parser.add_argument("--audio-asset-id", help="M06 asset ID for a separate audio asset")
    parser.add_argument("--audio-offset-seconds", type=float, help="Explicit offset from extracted external-audio time zero to video timeline zero")
    parser.add_argument("--markers", required=True, type=Path, help="Reviewer-authored visual event marker JSON")
    parser.add_argument("--audio-cue-sheet", type=Path, help="Optional M05 audio cue sheet JSON for cross-module handoff validation")
    parser.add_argument("--sync-reference-set", type=Path, help="Optional authoritative M05 audiovisual sync reference set JSON")
    parser.add_argument("--output", required=True, type=Path, help="Destination detailed media measurement report JSON")
    parser.add_argument("--edit-sync-output", type=Path, help="Optional M06 edit-sync-report JSON output; requires --audio and --sync-reference-set")
    parser.add_argument("--overwrite", action="store_true", help="Allow replacing an existing report")
    args = parser.parse_args()
    try:
        payload = json.loads(args.markers.read_text(encoding="utf-8"))
        cue_sheet_payload = (
            json.loads(args.audio_cue_sheet.read_text(encoding="utf-8"))
            if args.audio_cue_sheet else None
        )
        sync_reference_payload = (
            json.loads(args.sync_reference_set.read_text(encoding="utf-8"))
            if args.sync_reference_set else None
        )
        output_path = args.output.resolve()
        edit_sync_output_path = args.edit_sync_output.resolve() if args.edit_sync_output else None
        input_paths = {args.video.resolve(), args.markers.resolve()}
        if args.audio:
            input_paths.add(args.audio.resolve())
        if args.audio_cue_sheet:
            input_paths.add(args.audio_cue_sheet.resolve())
        if args.sync_reference_set:
            input_paths.add(args.sync_reference_set.resolve())
        if edit_sync_output_path is not None:
            if edit_sync_output_path in input_paths:
                raise ValueError("edit sync output path must differ from all input paths")
            if edit_sync_output_path == output_path:
                raise ValueError("media sync and edit sync output paths must be different")
            if args.audio is None or args.sync_reference_set is None:
                raise ValueError("--edit-sync-output requires --audio and --sync-reference-set")
        if output_path in input_paths:
            raise ValueError("output path must differ from all input paths")
        if output_path.exists() and not args.overwrite:
            raise ValueError(f"output already exists (use --overwrite to replace): {output_path}")
        if edit_sync_output_path is not None and edit_sync_output_path.exists() and not args.overwrite:
            raise ValueError(f"edit sync output already exists (use --overwrite to replace): {edit_sync_output_path}")
        report = analyze(
            args.video, payload, cue_sheet_payload, sync_reference_payload,
            args.audio, args.audio_offset_seconds, args.audio_asset_id,
        )
        report_errors = validate_artifact("media_sync_report", report)
        if report_errors:
            raise ValueError("measurement report validation failed: " + "; ".join(report_errors))
        edit_sync_report = None
        if edit_sync_output_path is not None:
            edit_sync_report = build_edit_sync_report(
                report, payload, sync_reference_payload,
                args.output.name, args.markers.name, args.sync_reference_set.name,
            )
            edit_sync_errors = validate_artifact("sync_report", edit_sync_report)
            if edit_sync_errors:
                raise ValueError("M06 edit sync report validation failed: " + "; ".join(edit_sync_errors))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)
        if edit_sync_output_path is not None and edit_sync_report is not None:
            edit_sync_output_path.parent.mkdir(parents=True, exist_ok=True)
            edit_temporary = edit_sync_output_path.with_name(edit_sync_output_path.name + ".tmp")
            edit_temporary.write_text(
                json.dumps(edit_sync_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            edit_temporary.replace(edit_sync_output_path)
    except (OSError, json.JSONDecodeError, ValueError, MediaToolError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": report["status"],
        "event_count": report["event_count"],
        "pass_count": report["pass_count"],
        "fail_count": report["fail_count"],
        "output": str(args.output),
        "measurement_method": report["measurement_method"],
    }, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
