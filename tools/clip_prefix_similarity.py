#!/usr/bin/env python3
"""Detect highly similar aligned prefixes between two candidate video clips."""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.media_hash import sha256_file
from tools.validate_artifact import validate as validate_artifact


class ClipPrefixSimilarityError(RuntimeError):
    pass


def _probe(path: Path) -> dict[str, Any]:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration:stream=codec_type,width,height,avg_frame_rate",
            "-of", "json", str(path),
        ],
        capture_output=True, text=True, check=False,
    )
    if result.returncode != 0:
        raise ClipPrefixSimilarityError(f"ffprobe failed for {path.name}: {result.stderr.strip()}")
    try:
        payload = json.loads(result.stdout)
        duration = float(payload["format"]["duration"])
        video = next(stream for stream in payload["streams"] if stream.get("codec_type") == "video")
    except (KeyError, StopIteration, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ClipPrefixSimilarityError(f"cannot read video metadata for {path.name}") from exc
    if not math.isfinite(duration) or duration <= 0:
        raise ClipPrefixSimilarityError(f"video duration must be finite and positive: {path.name}")
    return {
        "duration_seconds": duration,
        "width": int(video["width"]),
        "height": int(video["height"]),
        "frame_rate": video.get("avg_frame_rate", "unknown"),
    }


def _ssim_scores(
    clip_a: Path, clip_b: Path, window_seconds: float, sample_fps: float
) -> list[float]:
    with tempfile.TemporaryDirectory(prefix="clip-prefix-ssim-") as temporary:
        stats_path = Path(temporary) / "ssim.log"
        filter_graph = (
            f"[0:v]trim=duration={window_seconds:.6f},setpts=PTS-STARTPTS,"
            f"fps={sample_fps:.6f},scale=320:180:force_original_aspect_ratio=decrease,"
            "pad=320:180:(ow-iw)/2:(oh-ih)/2,format=yuv420p[a];"
            f"[1:v]trim=duration={window_seconds:.6f},setpts=PTS-STARTPTS,"
            f"fps={sample_fps:.6f},scale=320:180:force_original_aspect_ratio=decrease,"
            "pad=320:180:(ow-iw)/2:(oh-ih)/2,format=yuv420p[b];"
            f"[a][b]ssim=stats_file={stats_path.as_posix()}"
        )
        result = subprocess.run(
            [
                "ffmpeg", "-nostdin", "-v", "error",
                "-i", str(clip_a), "-i", str(clip_b),
                "-filter_complex", filter_graph, "-an", "-f", "null", "-",
            ],
            capture_output=True, text=True, check=False,
        )
        if result.returncode != 0:
            raise ClipPrefixSimilarityError(
                "ffmpeg SSIM comparison failed: " + result.stderr.strip()
            )
        if not stats_path.is_file():
            raise ClipPrefixSimilarityError("ffmpeg did not produce SSIM frame statistics")
        scores = []
        for line in stats_path.read_text(encoding="utf-8").splitlines():
            match = re.search(r"(?:^|\s)All:([0-9]*\.?[0-9]+)", line)
            if match:
                scores.append(float(match.group(1)))
        if not scores:
            raise ClipPrefixSimilarityError("SSIM comparison produced no comparable frames")
        return scores


def analyze_clip_prefix_similarity(
    clip_a: Path,
    clip_b: Path,
    window_seconds: float | None = None,
    sample_fps: float = 6.0,
    threshold: float = 0.99,
) -> dict[str, Any]:
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        raise ClipPrefixSimilarityError("ffmpeg and ffprobe are required")
    for path in (clip_a, clip_b):
        if not path.is_file():
            raise ClipPrefixSimilarityError(f"clip does not exist: {path}")
    if clip_a.resolve() == clip_b.resolve():
        raise ClipPrefixSimilarityError("clip_a and clip_b must be different files")
    if not math.isfinite(sample_fps) or sample_fps <= 0 or sample_fps > 24:
        raise ClipPrefixSimilarityError("sample_fps must be finite, greater than 0, and no greater than 24")
    if not math.isfinite(threshold) or threshold < 0 or threshold > 1:
        raise ClipPrefixSimilarityError("threshold must be finite and between 0 and 1")

    meta_a, meta_b = _probe(clip_a), _probe(clip_b)
    maximum_window = min(meta_a["duration_seconds"], meta_b["duration_seconds"])
    window = maximum_window if window_seconds is None else window_seconds
    if not math.isfinite(window) or window <= 0 or window > maximum_window:
        raise ClipPrefixSimilarityError(
            f"window_seconds must be finite, greater than 0, and no greater than {maximum_window:.3f}"
        )

    scores = _ssim_scores(clip_a, clip_b, window, sample_fps)
    mean_score = sum(scores) / len(scores)
    possible_duplicate = mean_score >= threshold
    status = "REVIEW_REQUIRED" if possible_duplicate else "PASS"
    recommendation = (
        "The clips share a highly similar aligned opening. Review the source and edit timeline "
        "before using both; do not auto-delete or auto-trim either clip."
        if possible_duplicate
        else "No high-similarity aligned prefix was detected at the configured sample rate. "
             "Other time-offset overlaps and semantic duplicates were not tested."
    )
    return {
        "report_version": "1.0.0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "clip_a": {"file_name": clip_a.name, "sha256": sha256_file(clip_a), **meta_a},
        "clip_b": {"file_name": clip_b.name, "sha256": sha256_file(clip_b), **meta_b},
        "comparison_window_seconds": window,
        "sample_fps": sample_fps,
        "normalized_width": 320,
        "normalized_height": 180,
        "frame_count": len(scores),
        "mean_ssim": mean_score,
        "min_ssim": min(scores),
        "max_ssim": max(scores),
        "threshold": threshold,
        "status": status,
        "recommendation": recommendation,
        "scope_boundary": (
            "This report compares only aligned opening frames after resolution and frame-rate "
            "normalization. It does not detect arbitrary time-offset overlaps, semantic duplicates, "
            "or prove that repeated content is an editing defect."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clip-a", required=True, type=Path)
    parser.add_argument("--clip-b", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--window-seconds", type=float)
    parser.add_argument("--sample-fps", type=float, default=6.0)
    parser.add_argument("--threshold", type=float, default=0.99)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        inputs = [args.clip_a.resolve(), args.clip_b.resolve()]
        output = args.output.resolve()
        if output in inputs:
            raise ValueError("report output must differ from both input clips")
        if output.exists() and not args.overwrite:
            raise ValueError(f"output already exists (use --overwrite): {output}")
        report = analyze_clip_prefix_similarity(
            args.clip_a, args.clip_b, args.window_seconds, args.sample_fps, args.threshold
        )
        errors = validate_artifact("clip_prefix_similarity_report", report)
        if errors:
            raise ValueError("report validation failed: " + "; ".join(errors))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)
    except (OSError, ValueError, ClipPrefixSimilarityError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": report["status"],
        "mean_ssim": report["mean_ssim"],
        "frame_count": report["frame_count"],
        "output": str(args.output),
    }, ensure_ascii=False, indent=2))
    return 1 if report["status"] == "REVIEW_REQUIRED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
