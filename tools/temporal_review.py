#!/usr/bin/env python3
"""Build temporal frame-sequence evidence and validate human video-quality review."""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.media_frame_sampler import extract_frame, probe_frame, probe_video, FrameSamplerError
from tools.media_hash import sha256_file
from tools.timeline_asset_provenance import verify_timeline_assets, _time_scale, TimelineAssetProvenanceError
from tools.validate_artifact import validate as validate_artifact

POSITIONS = (("10%", 0.10), ("30%", 0.30), ("50%", 0.50), ("70%", 0.70), ("90%", 0.90))
CATEGORIES = (
    "motion_coherence", "physical_plausibility", "temporal_stability",
    "anatomy_geometry_stability", "prompt_adherence", "style_fidelity",
)
SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class TemporalReviewError(RuntimeError):
    pass


def _read_json(path: Path, label: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise TemporalReviewError(f"{label} must be an existing regular non-symlink file")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TemporalReviewError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise TemporalReviewError(f"{label} must be a JSON object")
    return value


def _sequence_sha256(frames: list[dict[str, Any]]) -> str:
    payload = "\n".join(
        f'{frame["position"]}|{frame["timestamp_seconds"]:.6f}|{frame["sha256"]}'
        for frame in frames
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _write_html(
    sequences: list[dict[str, Any]], temporal_samples: list[dict[str, Any]],
    cut_boundaries: list[dict[str, Any]], output: Path, root: Path,
) -> None:
    sections = []
    for sequence in sequences:
        cards = []
        for frame in sequence["frames"]:
            data = base64.b64encode((root / frame["image_file"]).read_bytes()).decode("ascii")
            cards.append(
                f'<figure><figcaption>{html.escape(frame["position"])} · '
                f'{frame["timestamp_seconds"]:.3f}s</figcaption>'
                f'<img src="data:image/jpeg;base64,{data}" alt="temporal review frame"></figure>'
            )
        sections.append(
            f'<section><h2>{html.escape(sequence["shot_id"])} · {html.escape(sequence["clip_id"])}</h2>'
            f'<p>Timeline {sequence["timeline_start_seconds"]:.3f}s – '
            f'{sequence["timeline_end_seconds"]:.3f}s</p><div class="frames">{"".join(cards)}</div></section>'
        )
    def temporal_cards(items: list[dict[str, Any]]) -> str:
        cards = []
        for frame in items:
            data = base64.b64encode((root / frame["image_file"]).read_bytes()).decode("ascii")
            cards.append(
                f'<figure><figcaption>{html.escape(frame["purpose"])} · {html.escape(frame["clip_id"])} · '
                f'{frame["timestamp_seconds"]:.3f}s · source {frame["source_timestamp_seconds"]:.3f}s'
                f'{(" · " + html.escape(frame["boundary_id"])) if frame["boundary_id"] else ""}'
                f' · {html.escape(frame["image_file"])}</figcaption>'
                f'<img loading="lazy" src="data:image/jpeg;base64,{data}" alt="dense temporal review frame"></figure>'
            )
        return "".join(cards)
    motion_html = temporal_cards([item for item in temporal_samples if item["purpose"] == "motion_sequence"])
    boundary_html = temporal_cards([item for item in temporal_samples if item["purpose"] == "cut_boundary"])
    page = (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>视频时间连续性审查</title><style>'
        'body{font-family:system-ui,sans-serif;margin:18px;background:#f4f4f4;color:#222}'
        'section{background:#fff;padding:14px;margin:0 0 16px;border-radius:10px}'
        '.frames{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px}'
        '.dense{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:8px}'
        'figure{margin:0;min-width:0}img{width:100%;height:auto;display:block}'
        'figcaption{font-size:12px;font-weight:600;margin:5px 0}'
        '@media(max-width:700px){.frames{grid-template-columns:repeat(2,minmax(0,1fr))}.dense{grid-template-columns:repeat(2,minmax(0,1fr))}}'
        '</style><h1>视频时间连续性审查</h1>'
        '<p>五点镜头摘要之外，增加每 0.5 秒连续采样及剪辑边界前后每 0.1 秒加密采样。请结合原视频播放人工判断。</p>'
        + "".join(sections)
        + '<section><h2>连续运动序列</h2><div class="dense">' + motion_html + '</div></section>'
        + '<section><h2>剪辑边界加密序列</h2><div class="dense">' + boundary_html + '</div></section></html>'
    )
    output.write_text(page, encoding="utf-8")


def build_temporal_evidence(
    video_path: Path, timeline_path: Path, archive_root: Path, output_dir: Path,
    motion_interval_seconds: float = 0.5,
    boundary_window_seconds: float = 0.5,
    boundary_interval_seconds: float = 0.1,
    max_temporal_frames: int = 5000,
) -> dict[str, Any]:
    for label, path in (("video", video_path), ("timeline", timeline_path)):
        if path.is_symlink() or not path.is_file():
            raise TemporalReviewError(f"{label} must be an existing regular non-symlink file")
    if archive_root.is_symlink() or not archive_root.is_dir():
        raise TemporalReviewError("archive root must be an existing non-symlink directory")
    if output_dir.exists() or output_dir.is_symlink():
        raise TemporalReviewError("temporal evidence output directory must not already exist")
    if not (0 < motion_interval_seconds <= 10):
        raise TemporalReviewError("motion interval must be greater than 0 and at most 10 seconds")
    if not (0 < boundary_window_seconds <= 5):
        raise TemporalReviewError("boundary window must be greater than 0 and at most 5 seconds")
    if not (0 < boundary_interval_seconds <= 0.5):
        raise TemporalReviewError("boundary interval must be greater than 0 and at most 0.5 seconds")
    if boundary_window_seconds < boundary_interval_seconds:
        raise TemporalReviewError("boundary window must be at least one boundary sampling interval")
    if not (1 <= max_temporal_frames <= 10000):
        raise TemporalReviewError("max temporal frames must be between 1 and 10000")
    timeline = _read_json(timeline_path, "edit timeline")
    errors = validate_artifact("edit_timeline", timeline)
    if errors:
        raise TemporalReviewError("timeline contract invalid: " + "; ".join(errors))
    try:
        source_report = verify_timeline_assets(timeline, archive_root)
        media = probe_video(video_path)
    except (OSError, ValueError, KeyError, TypeError, FrameSamplerError, TimelineAssetProvenanceError) as exc:
        raise TemporalReviewError(f"temporal review preflight failed: {exc}") from exc
    duration = media.get("duration_seconds")
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise TemporalReviewError("final video duration is unavailable")
    scale = _time_scale(timeline["timebase"])
    verified = {item["clip_id"]: item for item in source_report["clips"]}
    clips = [
        {**clip, "track_id": track["track_id"],
         "start_seconds": float(clip["timeline_start"]) * scale,
         "end_seconds": float(clip["timeline_end"]) * scale,
         "source_start_seconds": float(clip["source_in"]) * scale,
         "source_end_seconds": float(clip["source_out"]) * scale}
        for track in timeline["tracks"] if track["track_type"] == "video"
        for clip in track["clips"]
    ]
    if not clips or len(verified) != len(clips):
        raise TemporalReviewError("timeline video clips are empty or clip IDs are not unique")
    output_dir.mkdir(parents=True)
    sequences = []
    frame_count = 0
    for clip in clips:
        clip_id, shot_id = clip["clip_id"], clip.get("shot_id", "")
        if not SAFE_ID.fullmatch(clip_id) or not SAFE_ID.fullmatch(shot_id):
            raise TemporalReviewError(f"unsafe clip/shot ID: {clip_id!r}/{shot_id!r}")
        start, end = clip["start_seconds"], clip["end_seconds"]
        if end <= start or end > float(duration) + 0.001:
            raise TemporalReviewError(f"clip {clip_id} timeline interval is outside final video duration")
        frames = []
        for label, fraction in POSITIONS:
            timestamp = round(start + (end - start) * fraction, 6)
            image_name = f"{clip_id}_{label.replace('%','pct')}.jpg"
            image_path = output_dir / image_name
            try:
                extract_frame(video_path, timestamp, image_path)
                dimensions = probe_frame(image_path)
            except FrameSamplerError as exc:
                raise TemporalReviewError(f"cannot extract summary frame for {clip_id}: {exc}") from exc
            frames.append({
                "position": label, "timestamp_seconds": timestamp,
                "image_file": image_name, "sha256": sha256_file(image_path),
                "file_size_bytes": image_path.stat().st_size, **dimensions,
            })
        source = verified[clip_id]
        sequences.append({
            "clip_id": clip_id, "shot_id": shot_id,
            "asset_id": source["asset_id"], "asset_version": source["asset_version"],
            "source_asset_sha256": source["sha256"],
            "timeline_start_seconds": round(start, 6),
            "timeline_end_seconds": round(end, 6),
            "sequence_sha256": _sequence_sha256(frames), "frames": frames,
        })
        frame_count += len(frames)

    temporal_plan: dict[int, dict[str, Any]] = {}
    def add_temporal_sample(timestamp: float, purpose: str, boundary_id: str | None = None) -> None:
        timestamp = round(timestamp, 6)
        if timestamp < 0 or timestamp >= float(duration):
            return
        active = [clip for clip in clips if clip["start_seconds"] <= timestamp < clip["end_seconds"]]
        if not active:
            return
        active.sort(key=lambda item: (item["start_seconds"], item["track_id"], item["clip_id"]))
        clip = active[-1]
        fraction = (timestamp - clip["start_seconds"]) / (clip["end_seconds"] - clip["start_seconds"])
        source_timestamp = clip["source_start_seconds"] + (
            clip["source_end_seconds"] - clip["source_start_seconds"]
        ) * fraction
        key = int(round(timestamp * 1_000_000))
        previous = temporal_plan.get(key)
        if previous is None or purpose == "cut_boundary":
            temporal_plan[key] = {
                "clip_id": clip["clip_id"], "shot_id": clip["shot_id"],
                "track_id": clip["track_id"], "purpose": purpose,
                "timestamp_seconds": timestamp,
                "source_timestamp_seconds": round(source_timestamp, 6),
                "boundary_id": boundary_id,
            }
    for clip in clips:
        count = int((clip["end_seconds"] - clip["start_seconds"]) // motion_interval_seconds) + 1
        for index in range(count):
            add_temporal_sample(clip["start_seconds"] + index * motion_interval_seconds, "motion_sequence")
    boundaries = []
    by_track: dict[str, list[dict[str, Any]]] = {}
    for clip in clips:
        by_track.setdefault(clip["track_id"], []).append(clip)
    for track_clips in by_track.values():
        track_clips.sort(key=lambda item: (item["start_seconds"], item["end_seconds"], item["clip_id"]))
        for outgoing, incoming in zip(track_clips, track_clips[1:]):
            if abs(outgoing["end_seconds"] - incoming["start_seconds"]) > 0.001:
                continue
            boundary = (outgoing["end_seconds"] + incoming["start_seconds"]) / 2
            boundary_id = f'{outgoing["clip_id"]}_to_{incoming["clip_id"]}'
            steps = int(round(boundary_window_seconds / boundary_interval_seconds))
            before_count = len(temporal_plan)
            for index in range(-steps, steps + 1):
                add_temporal_sample(
                    boundary + index * boundary_interval_seconds,
                    "cut_boundary", boundary_id,
                )
            boundary_frames = sum(1 for item in temporal_plan.values() if item["boundary_id"] == boundary_id)
            if boundary_frames < 2:
                raise TemporalReviewError(
                    f"cut boundary {boundary_id} produced fewer than two distinct review frames"
                )
            boundaries.append({
                "boundary_id": boundary_id,
                "outgoing_clip_id": outgoing["clip_id"],
                "incoming_clip_id": incoming["clip_id"],
                "boundary_seconds": round(boundary, 6),
                "frame_count": boundary_frames,
            })
    temporal_items = [temporal_plan[key] for key in sorted(temporal_plan)]
    if len(temporal_items) > max_temporal_frames:
        raise TemporalReviewError(
            f"temporal sample plan contains {len(temporal_items)} frames, exceeding "
            f"max_temporal_frames={max_temporal_frames}; increase interval or reduce boundary density"
        )
    temporal_samples = []
    for index, item in enumerate(temporal_items):
        image_name = f"temporal_{index:06d}.jpg"
        image_path = output_dir / image_name
        try:
            extract_frame(video_path, item["timestamp_seconds"], image_path)
            dimensions = probe_frame(image_path)
        except FrameSamplerError as exc:
            raise TemporalReviewError(
                f"cannot extract/decode temporal frame at {item['timestamp_seconds']:.3f}s: {exc}"
            ) from exc
        temporal_samples.append({
            **item, "image_file": image_name, "sha256": sha256_file(image_path),
            "file_size_bytes": image_path.stat().st_size, **dimensions,
        })
    html_path = output_dir / "temporal-review.html"
    _write_html(sequences, temporal_samples, boundaries, html_path, output_dir)
    manifest = {
        "manifest_version": "1.0.0",
        "project_id": timeline["project_id"],
        "timeline_id": timeline["timeline_id"],
        "timeline_version": timeline["timeline_version"],
        "timeline_sha256": sha256_file(timeline_path),
        "video_file_name": video_path.name,
        "video_sha256": sha256_file(video_path),
        "clip_count": len(clips),
        "sequence_count": len(sequences),
        "frame_count": frame_count,
        "temporal_sample_count": len(temporal_samples),
        "cut_boundary_frame_count": sum(1 for item in temporal_samples if item["purpose"] == "cut_boundary"),
        "motion_interval_seconds": motion_interval_seconds,
        "boundary_window_seconds": boundary_window_seconds,
        "boundary_interval_seconds": boundary_interval_seconds,
        "temporal_samples": temporal_samples,
        "cut_boundaries": boundaries,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "review_html": {
            "file_name": html_path.name, "sha256": sha256_file(html_path),
            "file_size_bytes": html_path.stat().st_size,
        },
        "sequences": sequences,
        "review_boundary": (
            "Five ordered summary frames per clip plus dense temporal and cut-boundary samples "
            "provide evidence for human review only. They do not prove complete motion, physical "
            "correctness, prompt adherence, camera quality, or visual equivalence."
        ),
    }
    errors = validate_artifact("temporal_review_manifest", manifest)
    if errors:
        raise TemporalReviewError("temporal manifest contract invalid: " + "; ".join(errors))
    (output_dir / "temporal-review-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def _verify_image_evidence(root: Path, frame: dict[str, Any]) -> None:
    name = frame["image_file"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}\.jpg", name):
        raise TemporalReviewError(f"unsafe temporal frame filename: {name}")
    image = root / name
    if image.is_symlink() or not image.is_file() or image.resolve().parent != root:
        raise TemporalReviewError(f"temporal frame missing or unsafe: {name}")
    if image.stat().st_size != frame["file_size_bytes"] or sha256_file(image) != frame["sha256"]:
        raise TemporalReviewError(f"temporal frame bytes changed: {name}")
    if probe_frame(image) != {"width": frame["width"], "height": frame["height"]}:
        raise TemporalReviewError(f"temporal frame decode dimensions changed: {name}")


def validate_temporal_review(
    manifest_path: Path, review_path: Path
) -> dict[str, Any]:
    manifest = _read_json(manifest_path, "temporal review manifest")
    review = _read_json(review_path, "temporal review input")
    if isinstance(review.get("assessments"), list) and not review["assessments"]:
        raise TemporalReviewError("temporal review input contract invalid: review assessments must cover every clip exactly once")
    errors = validate_artifact("temporal_review_manifest", manifest)
    if errors:
        raise TemporalReviewError("temporal manifest contract invalid: " + "; ".join(errors))
    errors = validate_artifact("temporal_review_input", review)
    if errors:
        raise TemporalReviewError("temporal review input contract invalid: " + "; ".join(errors))
    root = manifest_path.parent.resolve()
    html_path = root / manifest["review_html"]["file_name"]
    if html_path.is_symlink() or not html_path.is_file() or html_path.stat().st_size != manifest["review_html"]["file_size_bytes"] or sha256_file(html_path) != manifest["review_html"]["sha256"]:
        raise TemporalReviewError("temporal HTML review artifact is missing or has changed")
    expected = {
        "project_id": manifest["project_id"], "timeline_id": manifest["timeline_id"],
        "timeline_version": manifest["timeline_version"], "timeline_sha256": manifest["timeline_sha256"],
        "video_sha256": manifest["video_sha256"], "manifest_sha256": sha256_file(manifest_path),
    }
    for key, value in expected.items():
        if review[key] != value:
            raise TemporalReviewError(f"review {key} does not match the evidence manifest")
    for frame in manifest["temporal_samples"]:
        _verify_image_evidence(root, frame)
    sequences = {item["clip_id"]: item for item in manifest["sequences"]}
    assessments = review["assessments"]
    by_clip = {item["clip_id"]: item for item in assessments}
    if len(by_clip) != len(assessments) or set(by_clip) != set(sequences):
        raise TemporalReviewError("review assessments must cover every clip exactly once")
    summaries = {category: {status: 0 for status in ("PASS", "FAIL", "BLOCKED", "NOT RUN")} for category in CATEGORIES}
    failed = []
    for clip_id, sequence in sequences.items():
        assessment = by_clip[clip_id]
        if assessment["shot_id"] != sequence["shot_id"] or assessment["sequence_sha256"] != sequence["sequence_sha256"]:
            raise TemporalReviewError(f"review identity or sequence hash mismatch for clip {clip_id}")
        for frame in sequence["frames"]:
            _verify_image_evidence(root, frame)
        for category in CATEGORIES:
            item = assessment["categories"][category]
            status = item["status"]
            summaries[category][status] += 1
            if status != "PASS":
                failed.append({
                    "clip_id": clip_id, "shot_id": sequence["shot_id"],
                    "category": category, "status": status, "notes": item.get("notes", ""),
                })
    statuses = [item["status"] for assessment in assessments for item in assessment["categories"].values()]
    overall = "FAIL" if "FAIL" in statuses else "BLOCKED" if "BLOCKED" in statuses else "NOT RUN" if "NOT RUN" in statuses else "PASS"
    report = {
        "report_version": "1.0.0",
        "project_id": manifest["project_id"],
        "timeline_id": manifest["timeline_id"],
        "timeline_version": manifest["timeline_version"],
        "video_sha256": manifest["video_sha256"],
        "manifest_sha256": expected["manifest_sha256"],
        "review_input_sha256": sha256_file(review_path),
        "reviewer_ref": review["reviewer_ref"],
        "reviewed_at_utc": review["reviewed_at_utc"],
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "clip_count": len(sequences),
        "assessment_count": len(assessments),
        "category_summary": summaries,
        "failed_assessments": failed,
        "status": overall,
        "acceptance_boundary": (
            "PASS means the human reviewer marked all six temporal-quality categories PASS for every clip. "
            "The validator checks evidence identity and completeness; it does not independently judge the reviewer."
        ),
    }
    errors = validate_artifact("temporal_review_report", report)
    if errors:
        raise TemporalReviewError("temporal review report contract invalid: " + "; ".join(errors))
    return report


def verify_temporal_evidence(
    manifest_path: Path, video_path: Path, timeline_path: Path, archive_root: Path
) -> dict[str, Any]:
    submitted = _read_json(manifest_path, "temporal review manifest")
    errors = validate_artifact("temporal_review_manifest", submitted)
    if errors:
        raise TemporalReviewError("temporal manifest contract invalid: " + "; ".join(errors))
    if submitted["video_sha256"] != sha256_file(video_path) or submitted["timeline_sha256"] != sha256_file(timeline_path):
        raise TemporalReviewError("temporal evidence is bound to a different video or timeline")
    root = manifest_path.parent.resolve()
    html_evidence = submitted["review_html"]
    html_path = root / html_evidence["file_name"]
    if (html_path.is_symlink() or not html_path.is_file()
            or html_path.stat().st_size != html_evidence["file_size_bytes"]
            or sha256_file(html_path) != html_evidence["sha256"]):
        raise TemporalReviewError("temporal HTML review artifact is missing or has changed")
    for sequence in submitted["sequences"]:
        for frame in sequence["frames"]:
            _verify_image_evidence(root, frame)
    for frame in submitted["temporal_samples"]:
        _verify_image_evidence(root, frame)
    with tempfile.TemporaryDirectory(prefix="temporal-review-recheck-") as temporary:
        rebuilt = build_temporal_evidence(
            video_path, timeline_path, archive_root, Path(temporary) / "rebuilt",
            submitted["motion_interval_seconds"],
            submitted["boundary_window_seconds"],
            submitted["boundary_interval_seconds"],
            max(1, submitted["temporal_sample_count"]),
        )
    comparable, rebuilt_comparable = dict(submitted), dict(rebuilt)
    comparable.pop("generated_at_utc", None)
    rebuilt_comparable.pop("generated_at_utc", None)
    if comparable != rebuilt_comparable:
        raise TemporalReviewError("temporal frame evidence does not reproduce from current video, timeline and source archive")
    return {"status": "PASS", "clip_count": rebuilt["clip_count"], "frame_count": rebuilt["frame_count"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("build")
    build.add_argument("--video", required=True, type=Path)
    build.add_argument("--timeline", required=True, type=Path)
    build.add_argument("--archive-root", required=True, type=Path)
    build.add_argument("--output-dir", required=True, type=Path)
    build.add_argument("--motion-interval", type=float, default=0.5, help="seconds between motion samples")
    build.add_argument("--boundary-window", type=float, default=0.5, help="seconds on each side of adjacent cuts")
    build.add_argument("--boundary-interval", type=float, default=0.1, help="seconds between cut-boundary samples")
    build.add_argument("--max-temporal-frames", type=int, default=5000)
    validate = sub.add_parser("validate")
    validate.add_argument("--manifest", required=True, type=Path)
    validate.add_argument("--review", required=True, type=Path)
    validate.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "build":
            manifest = build_temporal_evidence(
                args.video, args.timeline, args.archive_root, args.output_dir,
                args.motion_interval, args.boundary_window,
                args.boundary_interval, args.max_temporal_frames,
            )
            result = {
                "status": "READY_FOR_HUMAN_TEMPORAL_REVIEW",
                "clip_count": manifest["clip_count"],
                "summary_frame_count": manifest["frame_count"],
                "temporal_sample_count": manifest["temporal_sample_count"],
                "cut_boundary_frame_count": manifest["cut_boundary_frame_count"],
            }
        else:
            report = validate_temporal_review(args.manifest, args.review)
            if args.output.exists() or args.output.is_symlink():
                raise TemporalReviewError("report output already exists")
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            result = {"status": report["status"], "clip_count": report["clip_count"], "output": str(args.output)}
    except (OSError, ValueError, KeyError, TypeError, FrameSamplerError, TimelineAssetProvenanceError, TemporalReviewError) as exc:
        print(json.dumps({"status": "BLOCKED", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] in {"READY_FOR_HUMAN_TEMPORAL_REVIEW", "PASS"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
