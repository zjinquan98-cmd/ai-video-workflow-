#!/usr/bin/env python3
"""Extract paired source/output frames for human verification of timeline edits."""
from __future__ import annotations

import argparse
import base64
import html
import json
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.media_frame_sampler import extract_frame, probe_frame, FrameSamplerError
from tools.media_hash import sha256_file
from tools.timeline_asset_provenance import (
    TimelineAssetProvenanceError, _time_scale, verify_timeline_assets,
)
from tools.validate_artifact import validate as validate_artifact

SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
POSITIONS = (("start", "clip_start", 0.05), ("mid", "clip_midpoint", 0.5), ("end", "clip_end", 0.95))


class SourceRenderComparisonError(RuntimeError):
    pass


def _asset_path(archive_root: Path, project_id: str, shot_id: str, asset_id: str) -> Path:
    root = archive_root.resolve()
    project_dir = root / project_id
    shot_dir = project_dir / shot_id
    asset_dir = shot_dir if asset_id == "source" else shot_dir / "assets" / asset_id
    manifest_path = asset_dir / "media-manifest.json"
    if (project_dir.is_symlink() or shot_dir.is_symlink() or asset_dir.is_symlink()
            or manifest_path.is_symlink() or not manifest_path.is_file()
            or not project_dir.resolve().is_relative_to(root)
            or not shot_dir.resolve().is_relative_to(root)
            or not asset_dir.resolve().is_relative_to(root)):
        raise SourceRenderComparisonError(
            f"unsafe or missing archive location for {project_id}/{shot_id}/{asset_id}"
        )
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SourceRenderComparisonError(f"cannot read archived asset manifest: {exc}") from exc
    file_name = manifest.get("file_name")
    if not isinstance(file_name, str) or Path(file_name).name != file_name:
        raise SourceRenderComparisonError("archived asset manifest contains an unsafe filename")
    media_path = asset_dir / file_name
    if media_path.is_symlink() or not media_path.is_file() or media_path.resolve().parent != asset_dir.resolve():
        raise SourceRenderComparisonError("archived source media is missing or unsafe")
    if sha256_file(media_path) != manifest.get("sha256"):
        raise SourceRenderComparisonError("archived source media changed after provenance verification")
    return media_path


def _write_html(manifest: dict[str, Any], output_path: Path, frames_root: Path) -> None:
    cards = []
    for pair in manifest["pairs"]:
        source_path = frames_root / pair["source_frame"]["image_file"]
        render_path = frames_root / pair["render_frame"]["image_file"]
        source_data = base64.b64encode(source_path.read_bytes()).decode("ascii")
        render_data = base64.b64encode(render_path.read_bytes()).decode("ascii")
        title = html.escape(f'{pair["shot_id"]} · {pair["clip_id"]} · {pair["purpose"]}')
        details = html.escape(
            f'Source {pair["source_timestamp_seconds"]:.3f}s → Final {pair["render_timestamp_seconds"]:.3f}s'
        )
        cards.append(
            f'<section class="pair"><h2>{title}</h2><p>{details}</p>'
            f'<div class="images"><figure><figcaption>原素材画面</figcaption>'
            f'<img src="data:image/jpeg;base64,{source_data}" alt="source frame"></figure>'
            f'<figure><figcaption>最终成片画面</figcaption>'
            f'<img src="data:image/jpeg;base64,{render_data}" alt="rendered frame"></figure></div>'
            f'<p class="hash">Source SHA-256: {pair["source_frame"]["sha256"]}<br>'
            f'Final SHA-256: {pair["render_frame"]["sha256"]}</p></section>'
        )
    document = (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>原素材与最终成片逐镜头对照</title><style>'
        'body{font-family:system-ui,sans-serif;margin:20px;background:#f4f4f4;color:#222}'
        '.pair{background:white;padding:16px;margin:0 0 18px;border-radius:10px}'
        '.images{display:grid;grid-template-columns:1fr 1fr;gap:12px}'
        'figure{margin:0}img{width:100%;height:auto;display:block}figcaption{font-weight:600;margin:8px 0}'
        '.hash{font:11px monospace;overflow-wrap:anywhere;color:#555}'
        '@media(max-width:640px){.images{grid-template-columns:1fr}}'
        '</style><h1>原素材与最终成片逐镜头对照</h1>'
        '<p>本页只提供按时间线抽取的画面对照证据；不自动判定剪辑正确、画面相同或视觉质量通过。</p>'
        + "".join(cards) + "</html>"
    )
    output_path.write_text(document, encoding="utf-8")


def build_source_render_comparison(
    video_path: Path,
    timeline_path: Path,
    archive_root: Path,
    output_dir: Path,
) -> dict[str, Any]:
    for label, path in (("rendered video", video_path), ("timeline", timeline_path)):
        if path.is_symlink() or not path.is_file():
            raise SourceRenderComparisonError(f"{label} must be an existing regular non-symlink file")
    if archive_root.is_symlink() or not archive_root.is_dir():
        raise SourceRenderComparisonError("archive root must be an existing non-symlink directory")
    if output_dir.exists() or output_dir.is_symlink():
        raise SourceRenderComparisonError("comparison output directory must not already exist")
    try:
        timeline = json.loads(timeline_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SourceRenderComparisonError(f"cannot read timeline: {exc}") from exc
    source_report = verify_timeline_assets(timeline, archive_root)
    scale = _time_scale(timeline["timebase"])
    clip_lookup = {item["clip_id"]: item for item in source_report["clips"]}
    video_clips = [
        clip for track in timeline["tracks"] if track["track_type"] == "video"
        for clip in track["clips"]
    ]
    if len(clip_lookup) != len(video_clips):
        raise SourceRenderComparisonError("clip_id values must be unique across video tracks")
    output_dir.mkdir(parents=True)
    entries: list[dict[str, Any]] = []
    try:
        for clip in video_clips:
            clip_id = clip["clip_id"]
            shot_id = clip["shot_id"]
            if not SAFE_ID.fullmatch(clip_id) or not SAFE_ID.fullmatch(shot_id):
                raise SourceRenderComparisonError(f"unsafe clip or shot identifier: {clip_id!r}/{shot_id!r}")
            verified = clip_lookup[clip_id]
            source_path = _asset_path(
                archive_root, timeline["project_id"], shot_id, clip["source_asset_id"]
            )
            if sha256_file(source_path) != verified["sha256"]:
                raise SourceRenderComparisonError(f"source asset changed during comparison: {clip_id}")
            source_start = float(clip["source_in"]) * scale
            source_end = float(clip["source_out"]) * scale
            render_start = float(clip["timeline_start"]) * scale
            render_end = float(clip["timeline_end"]) * scale
            for suffix, purpose, fraction in POSITIONS:
                pair_id = f"{clip_id}_{suffix}"
                source_timestamp = round(source_start + (source_end - source_start) * fraction, 6)
                render_timestamp = round(render_start + (render_end - render_start) * fraction, 6)
                source_name = f"{pair_id}_source.jpg"
                render_name = f"{pair_id}_render.jpg"
                source_frame = output_dir / source_name
                render_frame = output_dir / render_name
                try:
                    extract_frame(source_path, source_timestamp, source_frame)
                    extract_frame(video_path, render_timestamp, render_frame)
                    source_dimensions = probe_frame(source_frame)
                    render_dimensions = probe_frame(render_frame)
                except FrameSamplerError as exc:
                    raise SourceRenderComparisonError(
                        f"cannot extract or decode paired frames for clip {clip_id}: {exc}"
                    ) from exc
                entries.append({
                    "pair_id": pair_id,
                    "clip_id": clip_id,
                    "shot_id": shot_id,
                    "asset_id": clip["source_asset_id"],
                    "asset_version": clip["source_asset_version"],
                    "source_asset_sha256": verified["sha256"],
                    "purpose": purpose,
                    "source_timestamp_seconds": source_timestamp,
                    "render_timestamp_seconds": render_timestamp,
                    "source_frame": {
                        "image_file": source_name, "sha256": sha256_file(source_frame),
                        "file_size_bytes": source_frame.stat().st_size,
                        **source_dimensions,
                    },
                    "render_frame": {
                        "image_file": render_name, "sha256": sha256_file(render_frame),
                        "file_size_bytes": render_frame.stat().st_size,
                        **render_dimensions,
                    },
                })
        manifest = {
            "manifest_version": "1.0.0",
            "project_id": timeline["project_id"],
            "timeline_id": timeline["timeline_id"],
            "timeline_version": timeline["timeline_version"],
            "timeline_sha256": sha256_file(timeline_path),
            "rendered_video_file_name": video_path.name,
            "rendered_video_sha256": sha256_file(video_path),
            "source_clip_count": len(video_clips),
            "pair_count": len(entries),
            "pairs": entries,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "review_boundary": (
                "Paired frames are timestamped evidence only. No pixel-similarity threshold, edit correctness, "
                "transition correctness, or human visual review is inferred."
            ),
        }
        html_path = output_dir / "source-render-frame-comparison.html"
        _write_html(manifest, html_path, output_dir)
        manifest["review_html"] = {
            "file_name": html_path.name,
            "sha256": sha256_file(html_path),
            "file_size_bytes": html_path.stat().st_size,
        }
        errors = validate_artifact("source_render_frame_comparison", manifest)
        if errors:
            raise SourceRenderComparisonError("comparison manifest invalid: " + "; ".join(errors))
        manifest_path = output_dir / "source-render-frame-comparison.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return manifest
    except Exception:
        # Keep extracted evidence for diagnosis; never silently delete partial user evidence.
        raise


def verify_source_render_comparison(
    manifest_path: Path,
    video_path: Path,
    timeline_path: Path,
    archive_root: Path,
) -> dict[str, Any]:
    """Rebuild paired frame evidence and compare it byte-for-byte with the submitted manifest."""
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise SourceRenderComparisonError("source-render comparison manifest is missing or unsafe")
    output_dir = manifest_path.parent
    html_path = output_dir / "source-render-frame-comparison.html"
    if output_dir.is_symlink() or html_path.is_symlink() or not html_path.is_file():
        raise SourceRenderComparisonError("source-render comparison HTML review artifact is missing or unsafe")
    try:
        submitted = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SourceRenderComparisonError(f"cannot read source-render comparison manifest: {exc}") from exc
    errors = validate_artifact("source_render_frame_comparison", submitted)
    if errors:
        raise SourceRenderComparisonError("comparison manifest contract invalid: " + "; ".join(errors))
    if submitted["rendered_video_sha256"] != sha256_file(video_path):
        raise SourceRenderComparisonError("comparison manifest is bound to a different final video")
    if submitted["timeline_sha256"] != sha256_file(timeline_path):
        raise SourceRenderComparisonError("comparison manifest is bound to a different timeline")
    for pair in submitted["pairs"]:
        for frame_key in ("source_frame", "render_frame"):
            frame = pair[frame_key]
            image_name = frame["image_file"]
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}\\.jpg", image_name):
                raise SourceRenderComparisonError("comparison manifest contains an unsafe frame filename")
            image_path = output_dir / image_name
            if image_path.is_symlink() or not image_path.is_file() or image_path.resolve().parent != output_dir.resolve():
                raise SourceRenderComparisonError(f"paired frame is missing or unsafe: {image_name}")
            if image_path.stat().st_size != frame["file_size_bytes"] or sha256_file(image_path) != frame["sha256"]:
                raise SourceRenderComparisonError(f"paired frame bytes changed: {image_name}")
            try:
                dimensions = probe_frame(image_path)
            except (OSError, ValueError, FrameSamplerError) as exc:
                raise SourceRenderComparisonError(f"paired frame cannot be decoded: {image_name}: {exc}") from exc
            if dimensions != {"width": frame["width"], "height": frame["height"]}:
                raise SourceRenderComparisonError(f"paired frame dimensions changed: {image_name}")
    if (html_path.stat().st_size != submitted["review_html"]["file_size_bytes"]
            or sha256_file(html_path) != submitted["review_html"]["sha256"]):
        raise SourceRenderComparisonError("paired-frame HTML review artifact changed")
    with tempfile.TemporaryDirectory(prefix="source-render-recheck-") as temporary:
        rebuilt = build_source_render_comparison(
            video_path, timeline_path, archive_root, Path(temporary) / "rebuilt"
        )
    comparable = dict(submitted)
    comparable.pop("generated_at_utc", None)
    rebuilt_comparable = dict(rebuilt)
    rebuilt_comparable.pop("generated_at_utc", None)
    if comparable != rebuilt_comparable:
        raise SourceRenderComparisonError(
            "paired source/render frame evidence is stale or does not reproduce from current media and timeline"
        )
    return {
        "status": "PASS",
        "source_clip_count": rebuilt["source_clip_count"],
        "pair_count": rebuilt["pair_count"],
        "timeline_sha256": rebuilt["timeline_sha256"],
        "video_sha256": rebuilt["rendered_video_sha256"],
    }


def verify_source_render_comparison(
    manifest_path: Path,
    video_path: Path,
    timeline_path: Path,
    archive_root: Path,
) -> dict[str, Any]:
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise SourceRenderComparisonError("comparison manifest must be an existing regular non-symlink file")
    try:
        recorded = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SourceRenderComparisonError(f"cannot read comparison manifest: {exc}") from exc
    errors = validate_artifact("source_render_frame_comparison", recorded)
    if errors:
        raise SourceRenderComparisonError("comparison manifest contract invalid: " + "; ".join(errors))
    if recorded["rendered_video_file_name"] != video_path.name:
        raise SourceRenderComparisonError("comparison manifest references a different final video filename")
    with tempfile.TemporaryDirectory(prefix="source-render-recheck-") as temporary:
        rebuilt = build_source_render_comparison(
            video_path, timeline_path, archive_root, Path(temporary) / "rebuilt"
        )
    stable_fields = (
        "project_id", "timeline_id", "timeline_version", "timeline_sha256",
        "rendered_video_file_name", "rendered_video_sha256",
        "source_clip_count", "pair_count", "pairs",
    )
    changed = [
        field for field in stable_fields
        if recorded.get(field) != rebuilt.get(field)
    ]
    if changed:
        raise SourceRenderComparisonError(
            "paired source/render evidence is stale or altered: " + ", ".join(changed)
        )
    return {
        "status": "PASS",
        "project_id": rebuilt["project_id"],
        "timeline_sha256": rebuilt["timeline_sha256"],
        "video_sha256": rebuilt["rendered_video_sha256"],
        "source_clip_count": rebuilt["source_clip_count"],
        "pair_count": rebuilt["pair_count"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--timeline", required=True, type=Path)
    parser.add_argument("--archive-root", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        manifest = build_source_render_comparison(
            args.video, args.timeline, args.archive_root, args.output_dir
        )
    except (OSError, ValueError, KeyError, TypeError, SourceRenderComparisonError,
            TimelineAssetProvenanceError) as exc:
        print(json.dumps({"status": "BLOCKED", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": "READY_FOR_HUMAN_REVIEW",
        "source_clip_count": manifest["source_clip_count"],
        "pair_count": manifest["pair_count"],
        "manifest": str(args.output_dir / "source-render-frame-comparison.json"),
        "html": str(args.output_dir / "source-render-frame-comparison.html"),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
