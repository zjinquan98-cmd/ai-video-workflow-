"""Offline quality gate for recovered Kling video assets.

This module never contacts a provider. It verifies the downloaded file against
its SHA-256 provenance sidecar, inspects the same pinned file descriptor with
ffprobe/ffmpeg, and returns explicit PASS/FAIL findings.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
import stat
import statistics
from fractions import Fraction
from pathlib import Path


_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_BLACK_RE = re.compile(r"black_start:\s*([0-9.]+)\s+black_end:\s*([0-9.]+)\s+black_duration:\s*([0-9.]+)")
_FREEZE_RE = re.compile(r"freeze_start:\s*([0-9.]+)\s+freeze_duration:\s*([0-9.]+)\s+freeze_end:\s*([0-9.]+)")
_FREEZE_START_RE = re.compile(r"freeze_start:\s*([0-9.]+)")
_SILENCE_RE = re.compile(r"silence_start:\s*([0-9.]+)")
_SILENCE_END_RE = re.compile(r"silence_end:\s*([0-9.]+)\s+\|\s+silence_duration:\s*([0-9.]+)")


class AssetQualityError(RuntimeError):
    pass


def _unique_json_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_json_constant(value):
    raise ValueError(f"non-finite JSON constant: {value}")


def _run(command: list[str], fd: int, timeout: float) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(command, check=True, capture_output=True, text=True,
                              timeout=timeout, pass_fds=(fd,))
    except (OSError, subprocess.SubprocessError) as exc:
        raise AssetQualityError(f"media quality tool failed: {type(exc).__name__}") from exc


def _rate(value: str | None) -> float | None:
    if not value or value in {"0/0", "N/A"}:
        return None
    try:
        result = float(Fraction(value))
    except (ValueError, ZeroDivisionError, TypeError, OverflowError):
        return None
    return result if math.isfinite(result) and result > 0 else None


def _frame_rate_profile(frames: list) -> dict:
    """Classify frame cadence from presentation timestamps, not nominal rate labels."""
    if not isinstance(frames, list):
        raise AssetQualityError("ffprobe returned no frame timing list")
    timestamps = []
    for frame in frames:
        if not isinstance(frame, dict) or frame.get("media_type") != "video":
            continue
        raw = frame.get("best_effort_timestamp_time") or frame.get("pts_time")
        if raw in (None, "", "N/A"):
            raise AssetQualityError("video frame presentation timestamp is missing")
        try:
            timestamp = float(raw)
        except (TypeError, ValueError, OverflowError) as exc:
            raise AssetQualityError("video frame presentation timestamp is invalid") from exc
        if not math.isfinite(timestamp):
            raise AssetQualityError("video frame presentation timestamp is non-finite")
        timestamps.append(timestamp)
    if len(timestamps) < 2:
        raise AssetQualityError("at least two video frame timestamps are required")
    intervals = [right - left for left, right in zip(timestamps, timestamps[1:])]
    if any(not math.isfinite(value) or value <= 0 for value in intervals):
        raise AssetQualityError("video frame presentation timestamps are not strictly increasing")
    median_interval = statistics.median(intervals)
    tolerance = max(0.0001, median_interval * 0.01)
    variable = any(abs(value - median_interval) > tolerance for value in intervals)
    return {
        "frame_rate_mode": "VFR" if variable else "CFR",
        "min_frame_interval_seconds": min(intervals),
        "max_frame_interval_seconds": max(intervals),
        "median_frame_interval_seconds": median_interval,
        "frame_interval_tolerance_seconds": tolerance,
        "video_frame_count": len(timestamps),
    }


def _open_parent_directory(path: Path) -> tuple[int, str]:
    """Open every parent component without following symlinks; return pinned dirfd and basename."""
    absolute = Path(os.path.abspath(os.fspath(path)))
    if absolute.name in {"", ".", ".."}:
        raise AssetQualityError("media path must name a file")
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        raise AssetQualityError("secure quality verification requires POSIX dir_fd and O_NOFOLLOW")
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    fd = os.open("/", flags)
    try:
        for component in absolute.parts[1:-1]:
            if component in {"", ".", ".."}:
                raise AssetQualityError("invalid media directory component")
            next_fd = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        return fd, absolute.name
    except Exception:
        os.close(fd)
        raise


def _load_manifest(directory_fd: int, name: str) -> dict:
    fd = None
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0),
                     dir_fd=directory_fd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 1024 * 1024:
            raise AssetQualityError("asset provenance sidecar must be a regular file no larger than 1 MiB")
        chunks = []
        remaining = info.st_size
        while remaining:
            chunk = os.read(fd, min(remaining, 65536))
            if not chunk:
                raise AssetQualityError("asset provenance sidecar changed while being read")
            chunks.append(chunk)
            remaining -= len(chunk)
        payload = json.loads(b"".join(chunks).decode("utf-8"),
                             object_pairs_hook=_unique_json_pairs,
                             parse_constant=_reject_json_constant)
    except AssetQualityError:
        raise
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise AssetQualityError("asset provenance sidecar is missing, symlinked, or invalid JSON") from exc
    finally:
        if fd is not None:
            os.close(fd)
    if not isinstance(payload, dict) or type(payload.get("schema_version")) is not int or payload.get("schema_version") != 1:
        raise AssetQualityError("unsupported asset provenance schema")
    if payload.get("provider") != "kling" or payload.get("model_id") != "kling-4.0":
        raise AssetQualityError("asset provenance provider/model mismatch")
    provenance = payload.get("provenance")
    if not isinstance(provenance, dict) or not all(
        isinstance(provenance.get(key), str) and provenance[key]
        for key in ("job_id", "shot_id", "plan_hash", "approval_hash")
    ):
        raise AssetQualityError("asset provenance identity is incomplete")
    if not _HASH_RE.fullmatch(str(payload.get("sha256", ""))):
        raise AssetQualityError("asset provenance SHA-256 is invalid")
    return payload


def _hash_fd(fd: int) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    os.lseek(fd, 0, os.SEEK_SET)
    while True:
        chunk = os.read(fd, 1024 * 1024)
        if not chunk:
            break
        digest.update(chunk)
        total += len(chunk)
    os.lseek(fd, 0, os.SEEK_SET)
    return digest.hexdigest(), total


def _probe(fd: int, ffprobe: str) -> dict:
    if not os.path.exists("/dev/fd"):
        raise AssetQualityError("quality verification requires /dev/fd support")
    os.lseek(fd, 0, os.SEEK_SET)
    result = _run([
        ffprobe, "-v", "error", "-show_entries",
        "format=format_name,duration,size:stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate,duration,duration_ts,time_base,nb_frames,sample_rate,channels:frame=media_type,best_effort_timestamp_time,pts_time",
        "-show_frames", "-of", "json", f"/dev/fd/{fd}",
    ], fd, 45)
    try:
        payload = json.loads(result.stdout)
        fmt = payload["format"]
        streams = payload["streams"]
        if not isinstance(fmt, dict) or not isinstance(streams, list):
            raise ValueError("invalid ffprobe schema")
        video = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio = [s for s in streams if s.get("codec_type") == "audio"]
        if video is None:
            raise ValueError("video stream missing")
        # Never substitute container duration for a missing video-stream duration:
        # a longer audio stream can otherwise hide a truncated video track.
        raw_video_duration = video.get("duration")
        if raw_video_duration not in (None, "", "N/A"):
            video_duration = float(raw_video_duration)
        else:
            duration_ts = video.get("duration_ts")
            time_base = video.get("time_base")
            if duration_ts in (None, "", "N/A") or time_base in (None, "", "N/A"):
                raise ValueError("video stream duration is unavailable")
            video_duration = float(Fraction(str(duration_ts)) * Fraction(str(time_base)))
        raw_container_duration = fmt.get("duration")
        duration = (float(raw_container_duration)
                    if raw_container_duration not in (None, "", "N/A")
                    else video_duration)
        width, height = int(video.get("width") or 0), int(video.get("height") or 0)
        # avg_frame_rate is the measured average cadence; r_frame_rate is only
        # the stream's base/nominal rate and can misrepresent variable-frame-rate media.
        avg_fps = _rate(video.get("avg_frame_rate"))
        nominal_fps = _rate(video.get("r_frame_rate"))
        if (not math.isfinite(duration) or duration <= 0
                or not math.isfinite(video_duration) or video_duration <= 0
                or width <= 0 or height <= 0 or avg_fps is None):
            raise ValueError("invalid duration, dimensions, or average frame rate")
        frame_profile = _frame_rate_profile(payload.get("frames"))
        return {
            "format_name": fmt.get("format_name"),
            "duration_seconds": duration,
            "video_duration_seconds": video_duration,
            "width": width, "height": height, "fps": avg_fps,
            "avg_frame_rate": avg_fps, "nominal_frame_rate": nominal_fps,
            **frame_profile,
            "video_codec": video.get("codec_name"),
            "audio_streams": len(audio),
            "audio_codecs": [s.get("codec_name") for s in audio],
            "audio_channels": [s.get("channels") for s in audio],
            "sample_rates": [s.get("sample_rate") for s in audio],
            "audio_duration_seconds": [
                (float(s["duration"]) if s.get("duration") not in (None, "", "N/A") else None)
                for s in audio
            ],
        }
    except (KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError,
            json.JSONDecodeError) as exc:
        raise AssetQualityError("ffprobe returned invalid media metadata") from exc


def _parse_intervals(stderr: str, media_duration: float) -> dict:
    black = [{"start": float(a), "end": float(b), "duration": float(c)}
             for a, b, c in _BLACK_RE.findall(stderr)]
    freeze_starts = [float(x) for x in _FREEZE_START_RE.findall(stderr)]
    freezes = [{"start": float(a), "duration": float(b), "end": float(c)}
               for a, b, c in _FREEZE_RE.findall(stderr)]
    # freezedetect emits only freeze_start when a freeze continues to EOF.
    # Treat that open interval as extending to the measured video-stream end.
    for start in freeze_starts[len(freezes):]:
        freezes.append({"start": start, "end": media_duration,
                        "duration": max(0.0, media_duration - start)})
    silence_starts = [float(x) for x in _SILENCE_RE.findall(stderr)]
    silence_ends = [{"end": float(end), "duration": float(duration)}
                    for end, duration in _SILENCE_END_RE.findall(stderr)]
    silences = [
        {"start": silence_starts[index], **interval}
        for index, interval in enumerate(silence_ends)
        if index < len(silence_starts)
    ]
    for start in silence_starts[len(silences):]:
        silences.append({"start": start, "end": None, "duration": None})
    return {"black_intervals": black, "freeze_intervals": freezes,
            "silence_intervals": silences}


def _run_content_scan(fd: int, ffmpeg: str, has_audio: bool, media_duration: float) -> dict:
    if not os.path.exists("/dev/fd"):
        raise AssetQualityError("content scan requires /dev/fd support")
    vf = "blackdetect=d=0.10:pix_th=0.10,freezedetect=n=-50dB:d=0.50"
    command = [ffmpeg, "-hide_banner", "-nostats", "-v", "info", "-xerror", "-i",
               f"/dev/fd/{fd}", "-vf", vf]
    if has_audio:
        command += ["-af", "silencedetect=n=-50dB:d=0.50"]
    command += ["-f", "null", "-"]
    os.lseek(fd, 0, os.SEEK_SET)
    result = _run(command, fd, 180)
    return _parse_intervals(result.stderr, media_duration)


def evaluate_asset(
    media_path: Path,
    *,
    manifest_path: Path | None = None,
    expected_duration: float | None = None,
    expected_width: int | None = None,
    expected_height: int | None = None,
    expected_fps: float | None = None,
    expected_resolution: str | None = None,
    expected_aspect_ratio: str | None = None,
    audio_policy: str = "any",
    expected_provenance: dict | None = None,
    max_black_seconds: float = 1.0,
    max_freeze_seconds: float = 1.5,
    max_silence_seconds: float = 2.0,
    ffprobe: str = "ffprobe",
    ffmpeg: str = "ffmpeg",
) -> dict:
    """Run deterministic media checks and return a machine-readable verdict."""
    if audio_policy not in {"any", "required", "forbidden"}:
        raise AssetQualityError("audio_policy must be any, required, or forbidden")
    if expected_provenance is not None and not isinstance(expected_provenance, dict):
        raise AssetQualityError("expected provenance must be an object")
    thresholds = (max_black_seconds, max_freeze_seconds, max_silence_seconds)
    if any(not math.isfinite(float(x)) or float(x) < 0 for x in thresholds):
        raise AssetQualityError("quality thresholds must be finite and non-negative")
    if expected_duration is not None and (not math.isfinite(float(expected_duration)) or float(expected_duration) <= 0):
        raise AssetQualityError("expected duration must be finite and positive")
    if expected_fps is not None and (not math.isfinite(float(expected_fps)) or float(expected_fps) <= 0):
        raise AssetQualityError("expected fps must be finite and positive")
    if expected_resolution not in {None, "720p", "1080p", "4k"}:
        raise AssetQualityError("expected resolution must be 720p, 1080p, or 4k")
    if expected_aspect_ratio not in {None, "21:9", "16:9", "9:16", "1:1", "4:3", "3:4"}:
        raise AssetQualityError("expected aspect ratio is unsupported")
    if expected_width is not None and expected_width <= 0 or expected_height is not None and expected_height <= 0:
        raise AssetQualityError("expected dimensions must be positive")
    media_path = Path(os.path.abspath(os.fspath(media_path)))
    manifest_path = (Path(os.path.abspath(os.fspath(manifest_path))) if manifest_path
                     else Path(str(media_path) + ".asset.json"))
    if manifest_path.parent != media_path.parent:
        raise AssetQualityError("media and provenance sidecar must be in the same pinned directory")
    directory_fd = None
    fd = None
    try:
        directory_fd, media_name = _open_parent_directory(media_path)
        flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(media_name, flags, dir_fd=directory_fd)
    except (OSError, AssetQualityError) as exc:
        if directory_fd is not None:
            os.close(directory_fd)
        raise AssetQualityError("media file or parent directory cannot be opened without following symlinks") from exc
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size <= 0:
            raise AssetQualityError("media file is empty or not a regular file")
        manifest = _load_manifest(directory_fd, manifest_path.name)
        if manifest.get("file_name") != media_name:
            raise AssetQualityError("media filename does not match the provenance sidecar")
        if expected_provenance is not None:
            recorded = manifest["provenance"]
            mismatches = [key for key, value in expected_provenance.items()
                          if recorded.get(key) != value]
            if mismatches:
                raise AssetQualityError(
                    "provenance sidecar does not match the protected Kling ledger: "
                    + ", ".join(sorted(mismatches)))
        digest, size = _hash_fd(fd)
        if digest != manifest["sha256"] or size != manifest.get("size_bytes"):
            raise AssetQualityError("media bytes do not match the provenance sidecar")
        media = _probe(fd, ffprobe)
        recorded_media = manifest.get("media")
        if not isinstance(recorded_media, dict):
            raise AssetQualityError("provenance sidecar has no verified media metadata")
        for field in ("format_name", "width", "height"):
            if recorded_media.get(field) != media.get(field):
                raise AssetQualityError(f"provenance sidecar media metadata mismatch: {field}")
        try:
            recorded_duration = float(recorded_media.get("duration_seconds"))
        except (TypeError, ValueError) as exc:
            raise AssetQualityError("provenance sidecar duration metadata is invalid") from exc
        if not math.isfinite(recorded_duration) or abs(recorded_duration - media["duration_seconds"]) > 0.05:
            raise AssetQualityError("provenance sidecar media metadata mismatch: duration_seconds")
        if media["format_name"] is None or not any(
            item in {"mp4", "mov"} for item in str(media["format_name"]).lower().split(",")
        ):
            raise AssetQualityError("media container is not MP4/MOV")
        if audio_policy == "required" and media["audio_streams"] < 1:
            raise AssetQualityError("audio is required but no audio stream exists")
        if audio_policy == "forbidden" and media["audio_streams"] > 0:
            raise AssetQualityError("audio is forbidden but an audio stream exists")
        # The current FFmpeg filter graph analyzes the default audio stream only.
        # Refuse multi-track assets rather than silently accepting uninspected tracks.
        if media["audio_streams"] > 1:
            raise AssetQualityError(
                "multi-track audio is not supported by this quality scanner; refusing partial audio coverage")
        scan = _run_content_scan(
            fd, ffmpeg, media["audio_streams"] > 0,
            media["video_duration_seconds"],
        )
        after = os.fstat(fd)
        digest_after, size_after = _hash_fd(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
        ) or digest_after != digest or size_after != size:
            raise AssetQualityError("media file changed during quality verification")
        findings = []
        def add(code: str, passed: bool, observed, expected, message: str):
            findings.append({"code": code, "status": "PASS" if passed else "FAIL",
                             "observed": observed, "expected": expected, "message": message})
        add("sha256", digest == manifest["sha256"], digest, manifest["sha256"],
            "Media bytes match the provenance sidecar.")
        add("duration", expected_duration is None or abs(media["video_duration_seconds"] - float(expected_duration))
            <= max(0.5, float(expected_duration) * 0.02), media["video_duration_seconds"], expected_duration,
            "Duration matches the planned duration within 0.5 seconds or 2%.")
        add("resolution", (expected_width is None or media["width"] == expected_width)
            and (expected_height is None or media["height"] == expected_height),
            [media["width"], media["height"]], [expected_width, expected_height],
            "Resolution matches the explicitly requested output dimensions.")
        short_side = min(media["width"], media["height"])
        min_short_side = {"720p": 720, "1080p": 1080, "4k": 2160}.get(expected_resolution)
        add("resolution_tier", min_short_side is None or short_side >= min_short_side,
            short_side, {"tier": expected_resolution, "minimum_short_side_pixels": min_short_side},
            "The shorter output dimension meets or exceeds the approved Kling resolution tier.")
        ratio_targets = {"21:9": 21 / 9, "16:9": 16 / 9, "9:16": 9 / 16,
                         "1:1": 1.0, "4:3": 4 / 3, "3:4": 3 / 4}
        expected_ratio = ratio_targets.get(expected_aspect_ratio)
        actual_ratio = media["width"] / media["height"]
        ratio_pass = expected_ratio is None or abs(actual_ratio - expected_ratio) <= expected_ratio * 0.02
        add("aspect_ratio", ratio_pass, actual_ratio, expected_aspect_ratio,
            "Output aspect ratio matches the approved request within 2%; adaptive/first-frame ratios are not inferred.")
        add("frame_rate_mode", expected_fps is None or media["frame_rate_mode"] == "CFR",
            media["frame_rate_mode"], "CFR when an exact FPS target is requested",
            "Frame timestamp intervals are classified as constant or variable; an exact-FPS request requires CFR.")
        add("fps", expected_fps is None or (
                abs(media["fps"] - float(expected_fps)) <= 0.05
                and media["frame_rate_mode"] == "CFR"),
            media["fps"], expected_fps,
            "Average frame rate matches the requested target and frame cadence is constant.")
        max_black = max((x["duration"] for x in scan["black_intervals"]), default=0.0)
        max_freeze = max((x["duration"] for x in scan["freeze_intervals"]), default=0.0)
        audio_duration = (media["audio_duration_seconds"][0]
                          if media["audio_streams"] and media["audio_duration_seconds"] else None)
        silence_scan_duration = (float(audio_duration) if audio_duration is not None
                                 else media["video_duration_seconds"])
        max_silence = max((x["duration"] if x["duration"] is not None else
                            max(0.0, silence_scan_duration - x["start"])
                            for x in scan["silence_intervals"]), default=0.0)
        add("black_frames", max_black <= max_black_seconds, max_black, max_black_seconds,
            "Longest detected black interval is within the configured limit.")
        add("frozen_frames", max_freeze <= max_freeze_seconds, max_freeze, max_freeze_seconds,
            "Longest detected frozen interval is within the configured limit.")
        add("audio_silence", media["audio_streams"] == 0 or max_silence <= max_silence_seconds,
            max_silence if media["audio_streams"] else None,
            max_silence_seconds if media["audio_streams"] else None,
            "Longest detected silence is within the configured limit.")
        audio_durations = media["audio_duration_seconds"]
        video_duration = media["video_duration_seconds"]
        audio_deltas = [abs(value - video_duration)
                        for value in audio_durations if value is not None]
        sync_tolerance = max(0.5, video_duration * 0.02)
        sync_pass = (media["audio_streams"] == 0 or
                     (len(audio_deltas) == media["audio_streams"]
                      and all(delta <= sync_tolerance for delta in audio_deltas)))
        add("audio_video_duration", sync_pass,
            audio_deltas if media["audio_streams"] else None,
            sync_tolerance if media["audio_streams"] else None,
            "Every audio stream duration aligns with the video duration within tolerance.")
        failed = [item for item in findings if item["status"] == "FAIL"]
        return {
            "schema_version": 1,
            "status": "FAIL" if failed else "PASS",
            "media_path": str(media_path),
            "manifest_path": str(manifest_path),
            "sha256": digest,
            "size_bytes": size,
            "provenance": manifest["provenance"],
            "media": media,
            "scan": scan,
            "audio_policy": audio_policy,
            "findings": findings,
            "failed_checks": [item["code"] for item in failed],
        }
    finally:
        if fd is not None:
            os.close(fd)
        if directory_fd is not None:
            os.close(directory_fd)
