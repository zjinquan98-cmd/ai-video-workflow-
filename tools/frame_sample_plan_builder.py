#!/usr/bin/env python3
"""Build a deterministic frame-review plan from an approved M06 edit timeline."""
from __future__ import annotations

import argparse
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from tools.validate_artifact import validate as validate_artifact

SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
PURPOSES = (("start", "shot_start", 0.05), ("mid", "shot_midpoint", 0.5), ("end", "shot_end", 0.95))


class FramePlanBuildError(RuntimeError):
    pass


def build_frame_sample_plan(timeline: dict[str, Any], video_asset_id: str) -> dict[str, Any]:
    errors = validate_artifact("edit_timeline", timeline)
    if errors:
        raise FramePlanBuildError("edit timeline contract invalid: " + "; ".join(errors))
    if not isinstance(video_asset_id, str) or not video_asset_id.strip():
        raise FramePlanBuildError("video_asset_id must be a non-empty string")

    timebase = timeline["timebase"]
    unit = timebase["unit"]
    if unit == "seconds":
        scale = 1.0
    elif unit == "milliseconds":
        scale = 0.001
    else:
        fps = timebase.get("frame_rate_fps")
        if not isinstance(fps, (int, float)) or fps <= 0:
            raise FramePlanBuildError("frame-based timeline requires a positive frame_rate_fps")
        scale = 1.0 / float(fps)

    samples = []
    used_ids = set()
    video_tracks = [track for track in timeline["tracks"] if track["track_type"] == "video"]
    if not video_tracks:
        raise FramePlanBuildError("edit timeline has no video track")
    for track in video_tracks:
        for clip in track["clips"]:
            shot_id = clip.get("shot_id")
            clip_id = clip["clip_id"]
            if not isinstance(shot_id, str) or not SAFE_ID.fullmatch(shot_id):
                raise FramePlanBuildError(
                    f"video clip {clip_id!r} must declare a safe shot_id to create traceable review frames"
                )
            if not SAFE_ID.fullmatch(clip_id) or len(clip_id) > 58:
                raise FramePlanBuildError(f"video clip_id must be a safe identifier of at most 58 characters: {clip_id!r}")
            start = float(clip["timeline_start"]) * scale
            end = float(clip["timeline_end"]) * scale
            duration = end - start
            if duration <= 0:
                raise FramePlanBuildError(f"video clip {clip_id} has a non-positive timeline duration")
            for suffix, purpose, fraction in PURPOSES:
                sample_id = f"{clip_id}_{suffix}"
                if sample_id in used_ids:
                    raise FramePlanBuildError(f"duplicate generated sample_id: {sample_id}")
                used_ids.add(sample_id)
                timestamp = round(start + duration * fraction, 6)
                samples.append({
                    "sample_id": sample_id,
                    "shot_id": shot_id,
                    "timestamp_seconds": timestamp,
                    "purpose": purpose,
                    "review_note": (
                        f"Generated from M06 timeline {timeline['timeline_id']} "
                        f"track {track['track_id']} clip {clip_id}; shot {shot_id}."
                    ),
                })
    samples.sort(key=lambda item: (item["timestamp_seconds"], item["sample_id"]))
    plan = {
        "project_id": timeline["project_id"],
        "video_asset_id": video_asset_id,
        "samples": samples,
    }
    errors = validate_artifact("frame_sample_plan", plan)
    if errors:
        raise FramePlanBuildError("generated frame plan invalid: " + "; ".join(errors))
    return plan


def write_plan(plan: dict[str, Any], output: Path) -> None:
    if output.exists() or output.is_symlink():
        raise FramePlanBuildError(f"output already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="frame-plan-", suffix=".tmp", dir=output.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(plan, ensure_ascii=False, indent=2) + "\n")
        Path(name).replace(output)
    finally:
        if Path(name).exists():
            Path(name).unlink()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeline", required=True, type=Path)
    parser.add_argument("--video-asset-id", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        timeline = json.loads(args.timeline.read_text(encoding="utf-8"))
        plan = build_frame_sample_plan(timeline, args.video_asset_id)
        write_plan(plan, args.output)
    except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError, FramePlanBuildError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": "PASS",
        "sample_count": len(plan["samples"]),
        "output": str(args.output),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
