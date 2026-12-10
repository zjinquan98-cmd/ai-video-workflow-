"""Build dense temporal and edit-boundary frame evidence for human motion review."""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import math
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.media_frame_sampler import extract_frame, probe_frame, probe_video, FrameSamplerError
from tools.media_hash import sha256_file
from tools.timeline_asset_provenance import _time_scale
from tools.validate_artifact import validate as validate_artifact

SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class TemporalReviewEvidenceError(RuntimeError):
    pass


def _frame_id(kind: str, timestamp: float) -> str:
    return f"{kind}_{int(round(timestamp * 1000)):012d}"


def _write_html(manifest: dict[str, Any], frame_dir: Path, output: Path) -> None:
    cards = []
    for item in manifest["frames"]:
        data = base64.b64encode((frame_dir / item["image_file"]).read_bytes()).decode("ascii")
        cards.append(
            f'<article><h2>{html.escape(item["purpose"])} · {item["timestamp_seconds"]:.3f}s</h2>'
            f'<p>{html.escape(item["clip_id"])} · source {item["source_timestamp_seconds"]:.3f}s</p>'
            f'<img loading="lazy" src="data:image/jpeg;base64,{data}" alt="review frame">'
            f'<p class="hash">{item["sha256"]}</p></article>'
        )
    document = (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>连续运动与转场人工复核</title><style>'
        'body{font-family:system-ui,sans-serif;margin:16px;background:#f4f4f4;color:#222}'
        'main{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px}'
        'article{background:white;padding:12px;border-radius:8px}img{width:100%;height:auto}'
        '.hash{font:10px monospace;overflow-wrap:anywhere}'
        '</style><h1>连续运动与转场人工复核</h1>'
        '<p>按时间顺序查看连续抽帧。证据不自动判断动作自然度、镜头运动、转场质量或叙事正确性。</p>'
        f'<p>共 {len(manifest["frames"])} 帧；普通运动采样与剪辑边界加密采样。</p>'
        '<main>' + "".join(cards) + '</main></html>'
    )
    output.write_text(document, encoding="utf-8")


def build_temporal_review_evidence(
    video_path: Path,
    timeline_path: Path,
    output_dir: Path,
    motion_interval_seconds: float = 0.5,
    boundary_window_seconds: float = 0.5,
    boundary_interval_seconds: float = 0.1,
    max_frames: int = 5000,
) -> dict[str, Any]:
    for label, path in (("video", video_path), ("timeline", timeline_path)):
        if path.is_symlink() or not path.is_file():
            raise TemporalReviewEvidenceError(f"{label} must be a regular non-symlink file")
    if output_dir.exists() or output_dir.is_symlink():
        raise TemporalReviewEvidenceError("temporal evidence output directory must not already exist")
    if not (0 < motion_interval_seconds <= 10):
        raise TemporalReviewEvidenceError("motion interval must be greater than 0 and at most 10 seconds")
    if not (0 < boundary_window_seconds <= 5):
        raise TemporalReviewEvidenceError("boundary window must be greater than 0 and at most 5 seconds")
    if not (0 < boundary_interval_seconds <= 0.5):
        raise TemporalReviewEvidenceError("boundary interval must be greater than 0 and at most 0.5 seconds")
    if not (1 <= max_frames <= 10000):
        raise TemporalReviewEvidenceError("max_frames must be between 1 and 10000")
    try:
        timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TemporalReviewEvidenceError(f"cannot read timeline: {exc}") from exc
    errors = validate_artifact("edit_timeline", timeline)
    if errors:
        raise TemporalReviewEvidenceError("timeline contract invalid: " + "; ".join(errors))
    media = probe_video(video_path)
    duration = media.get("duration_seconds")
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise TemporalReviewEvidenceError("render duration unavailable")
    scale = _time_scale(timeline["timebase"])
    clips = []
    for track in timeline["tracks"]:
        if track["track_type"] != "video":
            continue
        for clip in track["clips"]:
            clip_id, shot_id = clip["clip_id"], clip.get("shot_id", "unassigned")
            if not SAFE_ID.fullmatch(clip_id) or not SAFE_ID.fullmatch(shot_id):
                raise TemporalReviewEvidenceError(f"unsafe clip or shot identifier: {clip_id!r}/{shot_id!r}")
            start = float(clip["timeline_start"]) * scale
            end = float(clip["timeline_end"]) * scale
            if end <= start or end > float(duration) + 0.05:
                raise TemporalReviewEvidenceError(f"clip {clip_id} timeline range is invalid for rendered duration")
            clips.append({
                "clip_id": clip_id, "shot_id": shot_id,
                "start": start, "end": end,
                "source_start": float(clip["source_in"]) * scale,
                "source_end": float(clip["source_out"]) * scale,
                "track_id": track["track_id"],
            })
    if not clips:
        raise TemporalReviewEvidenceError("timeline has no video clips")
    clips.sort(key=lambda item: (item["start"], item["end"], item["clip_id"]))
    # Timeline clips may overlap on separate tracks. Assign each sample to the
    # latest-starting active clip; retain the track and clip identity explicitly.
    sample_map: dict[int, dict[str, Any]] = {}
    def add(timestamp: float, purpose: str, boundary_id: str | None = None) -> None:
        timestamp = round(timestamp, 6)
        if timestamp < 0 or timestamp >= float(duration):
            return
        active = [clip for clip in clips if clip["start"] <= timestamp < clip["end"]]
        if not active:
            return
        clip = active[-1]
        fraction = (timestamp - clip["start"]) / (clip["end"] - clip["start"])
        source_time = clip["source_start"] + (clip["source_end"] - clip["source_start"]) * fraction
        key = int(round(timestamp * 1_000_000))
        existing = sample_map.get(key)
        if existing is None or purpose == "cut_boundary":
            sample_map[key] = {
                "timestamp_seconds": timestamp, "purpose": purpose,
                "clip_id": clip["clip_id"], "shot_id": clip["shot_id"],
                "track_id": clip["track_id"],
                "source_timestamp_seconds": round(source_time, 6),
                "boundary_id": boundary_id,
            }
    for clip in clips:
        count = int(math.ceil((clip["end"] - clip["start"]) / motion_interval_seconds))
        for index in range(count):
            add(clip["start"] + index * motion_interval_seconds, "motion_sequence")
    # Densely sample both sides of adjacent cuts. Gaps and overlaps are not
    # silently interpreted as hard cuts.
    for left, right in zip(clips, clips[1:]):
        if left["track_id"] != right["track_id"] or abs(left["end"] - right["start"]) > 0.001:
            continue
        boundary = (left["end"] + right["start"]) / 2
        boundary_id = f'{left["clip_id"]}_to_{right["clip_id"]}'
        steps = int(round(boundary_window_seconds / boundary_interval_seconds))
        for index in range(-steps, steps + 1):
            timestamp = boundary + index * boundary_interval_seconds
            if timestamp < boundary:
                add(timestamp, "cut_boundary", boundary_id)
            else:
                # Exact cut belongs to the incoming clip.
                add(timestamp, "cut_boundary", boundary_id)
    samples = [sample_map[key] for key in sorted(sample_map)]
    if len(samples) > max_frames:
        raise TemporalReviewEvidenceError(
            f"planned {len(samples)} frames exceeds max_frames={max_frames}; "
            "increase motion interval or reduce boundary density explicitly"
        )
    output_dir.mkdir(parents=True)
    frames = []
    try:
        for index, sample in enumerate(samples):
            image_name = f"frame_{index:06d}.jpg"
            image_path = output_dir / image_name
            try:
                extract_frame(video_path, sample["timestamp_seconds"], image_path)
                dimensions = probe_frame(image_path)
            except FrameSamplerError as exc:
                raise TemporalReviewEvidenceError(
                    f"cannot extract/decode temporal frame at {sample['timestamp_seconds']:.3f}s: {exc}"
                ) from exc
            frames.append({
                "frame_id": image_name[:-4],
                "image_file": image_name,
                **sample,
                "sha256": sha256_file(image_path),
                "file_size_bytes": image_path.stat().st_size,
                "width": dimensions["width"],
                "height": dimensions["height"],
            })
        manifest = {
            "manifest_version": "1.0.0",
            "project_id": timeline["project_id"],
            "timeline_id": timeline["timeline_id"],
            "timeline_version": timeline["timeline_version"],
            "timeline_sha256": sha256_file(timeline_path),
            "rendered_video_file_name": video_path.name,
            "rendered_video_sha256": sha256_file(video_path),
            "rendered_duration_seconds": float(duration),
            "motion_interval_seconds": motion_interval_seconds,
            "boundary_window_seconds": boundary_window_seconds,
            "boundary_interval_seconds": boundary_interval_seconds,
            "frame_count": len(frames),
            "frames": frames,
            "review_status": "READY_FOR_HUMAN_REVIEW",
            "review_boundary": (
                "Dense temporal frame evidence only. No automated motion, continuity, transition, "
                "camera, or creative-quality verdict is produced."
            ),
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        errors = validate_artifact("temporal_review_evidence", manifest)
        if errors:
            raise TemporalReviewEvidenceError("temporal manifest invalid: " + "; ".join(errors))
        html_path = output_dir / "temporal-motion-review.html"
        _write_html(manifest, output_dir, html_path)
        manifest["review_html"] = {
            "file_name": html_path.name,
            "sha256": sha256_file(html_path),
            "file_size_bytes": html_path.stat().st_size,
        }
        errors = validate_artifact("temporal_review_evidence", manifest)
        if errors:
            raise TemporalReviewEvidenceError("temporal manifest invalid: " + "; ".join(errors))
        (output_dir / "temporal-review-evidence.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return manifest
    except Exception:
        raise


def verify_temporal_review_evidence(
    manifest_path: Path, video_path: Path, timeline_path: Path
) -> dict[str, Any]:
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise TemporalReviewEvidenceError("temporal evidence manifest missing or unsafe")
    try:
        submitted = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TemporalReviewEvidenceError(f"cannot read temporal evidence manifest: {exc}") from exc
    errors = validate_artifact("temporal_review_evidence", submitted)
    if errors:
        raise TemporalReviewEvidenceError("temporal evidence contract invalid: " + "; ".join(errors))
    if submitted["rendered_video_file_name"] != video_path.name:
        raise TemporalReviewEvidenceError("temporal evidence references a different video")
    output_dir = manifest_path.parent
    html_path = output_dir / "temporal-motion-review.html"
    if output_dir.is_symlink() or html_path.is_symlink() or not html_path.is_file():
        raise TemporalReviewEvidenceError("temporal review HTML missing or unsafe")
    html_meta = submitted["review_html"]
    if sha256_file(html_path) != html_meta["sha256"] or html_path.stat().st_size != html_meta["file_size_bytes"]:
        raise TemporalReviewEvidenceError("temporal review HTML bytes changed")
    for frame in submitted["frames"]:
        image_path = output_dir / frame["image_file"]
        if image_path.is_symlink() or not image_path.is_file():
            raise TemporalReviewEvidenceError(f"temporal frame missing or unsafe: {frame['image_file']}")
        if sha256_file(image_path) != frame["sha256"] or image_path.stat().st_size != frame["file_size_bytes"]:
            raise TemporalReviewEvidenceError(f"temporal frame bytes changed: {frame['frame_id']}")
        if probe_frame(image_path) != {"width": frame["width"], "height": frame["height"]}:
            raise TemporalReviewEvidenceError(f"temporal frame dimensions changed: {frame['frame_id']}")
    with tempfile.TemporaryDirectory(prefix="temporal-evidence-rebuild-") as temporary:
        rebuilt = build_temporal_review_evidence(
            video_path, timeline_path, Path(temporary) / "rebuilt",
            submitted["motion_interval_seconds"], submitted["boundary_window_seconds"],
            submitted["boundary_interval_seconds"], max(1, submitted["frame_count"]),
        )
    stable = (
        "project_id", "timeline_id", "timeline_version", "timeline_sha256",
        "rendered_video_file_name", "rendered_video_sha256", "rendered_duration_seconds",
        "motion_interval_seconds", "boundary_window_seconds", "boundary_interval_seconds",
        "frame_count", "frames",
    )
    changed = [key for key in stable if submitted.get(key) != rebuilt.get(key)]
    if changed:
        raise TemporalReviewEvidenceError("temporal evidence is stale or non-reproducible: " + ", ".join(changed))
    return {"status": "PASS", "frame_count": len(rebuilt["frames"]),
            "video_sha256": rebuilt["rendered_video_sha256"],
            "timeline_sha256": rebuilt["timeline_sha256"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--timeline", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--motion-interval", type=float, default=0.5)
    parser.add_argument("--boundary-window", type=float, default=0.5)
    parser.add_argument("--boundary-interval", type=float, default=0.1)
    parser.add_argument("--max-frames", type=int, default=5000)
    args = parser.parse_args()
    try:
        manifest = build_temporal_review_evidence(
            args.video, args.timeline, args.output_dir,
            args.motion_interval, args.boundary_window,
            args.boundary_interval, args.max_frames,
        )
    except (OSError, ValueError, KeyError, TypeError, TemporalReviewEvidenceError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"status": manifest["review_status"], "frame_count": manifest["frame_count"],
                      "manifest": str(args.output_dir / "temporal-review-evidence.json"),
                      "review_html": str(args.output_dir / "temporal-motion-review.html")},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
