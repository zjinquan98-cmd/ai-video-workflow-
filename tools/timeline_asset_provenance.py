#!/usr/bin/env python3
"""Verify M06 video-clip references against hash-verified archived source assets."""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any

from tools.media_hash import sha256_file
from tools.media_qc_analyzer import probe, MediaQCError
from tools.validate_artifact import validate as validate_artifact

SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class TimelineAssetProvenanceError(RuntimeError):
    pass


def _has_symlink_component(path: Path) -> bool:
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if current.is_symlink():
            return True
    return False


def _time_scale(timebase: dict[str, Any]) -> float:
    unit = timebase.get("unit")
    if unit == "seconds":
        return 1.0
    if unit == "milliseconds":
        return 0.001
    if unit == "frames":
        fps = timebase.get("frame_rate_fps")
        if not isinstance(fps, (int, float)) or fps <= 0:
            raise TimelineAssetProvenanceError("frame timebase requires positive frame_rate_fps")
        return 1.0 / float(fps)
    raise TimelineAssetProvenanceError(f"unsupported timeline timebase: {unit!r}")


def verify_timeline_assets(timeline: dict[str, Any], archive_root: Path) -> dict[str, Any]:
    errors = validate_artifact("edit_timeline", timeline)
    if errors:
        raise TimelineAssetProvenanceError("edit timeline contract invalid: " + "; ".join(errors))
    if _has_symlink_component(archive_root) or not archive_root.is_dir():
        raise TimelineAssetProvenanceError("asset archive root must be an existing directory without symlink traversal")
    root = archive_root.resolve()
    if not isinstance(timeline.get("project_id"), str) or not SAFE_ID.fullmatch(timeline["project_id"]):
        raise TimelineAssetProvenanceError("timeline project_id must be a safe filesystem identifier")
    scale = _time_scale(timeline["timebase"])
    clips = [
        clip
        for track in timeline["tracks"] if track["track_type"] == "video"
        for clip in track["clips"]
    ]
    if not clips:
        raise TimelineAssetProvenanceError("edit timeline contains no video clips")

    results = []
    for clip in clips:
        clip_id = clip["clip_id"]
        shot_id = clip.get("shot_id")
        asset_id = clip["source_asset_id"]
        asset_version = clip["source_asset_version"]
        if not isinstance(shot_id, str) or not SAFE_ID.fullmatch(shot_id):
            raise TimelineAssetProvenanceError(f"video clip {clip_id}: missing or unsafe shot_id")
        if not isinstance(asset_id, str) or not SAFE_ID.fullmatch(asset_id):
            raise TimelineAssetProvenanceError(f"video clip {clip_id}: unsafe source_asset_id")
        if not isinstance(asset_version, str) or not SAFE_ID.fullmatch(asset_version):
            raise TimelineAssetProvenanceError(f"video clip {clip_id}: unsafe source_asset_version")

        project_dir = root / timeline["project_id"]
        shot_dir = project_dir / shot_id
        asset_dir = shot_dir if asset_id == "source" else shot_dir / "assets" / asset_id
        manifest_path = asset_dir / "media-manifest.json"
        if (_has_symlink_component(manifest_path) or not manifest_path.is_file()
                or not project_dir.resolve().is_relative_to(root)
                or not shot_dir.resolve().is_relative_to(root)
                or not asset_dir.resolve().is_relative_to(root)):
            raise TimelineAssetProvenanceError(
                f"clip {clip_id}: archived manifest missing or unsafe for shot={shot_id}, asset={asset_id}"
            )
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise TimelineAssetProvenanceError(f"clip {clip_id}: cannot read asset manifest: {exc}") from exc
        manifest_errors = validate_artifact("media_archive_manifest", manifest)
        if manifest_errors:
            raise TimelineAssetProvenanceError(
                f"clip {clip_id}: invalid archive manifest: " + "; ".join(manifest_errors)
            )
        if (manifest.get("project_id") != timeline["project_id"]
                or manifest.get("shot_id") != shot_id
                or manifest.get("asset_id") != asset_id
                or manifest.get("asset_version") != asset_version):
            raise TimelineAssetProvenanceError(
                f"clip {clip_id}: project/shot/asset/version mismatch; "
                f"timeline={timeline['project_id']}/{shot_id}/{asset_id}/{asset_version}, "
                f"archive={manifest.get('project_id')}/{manifest.get('shot_id')}/"
                f"{manifest.get('asset_id')}/{manifest.get('asset_version')}"
            )
        # Revalidate the immediate parent of every derivative at timeline-check time.
        # The child manifest's parent digest is an immutable lineage claim, not a
        # substitute for checking that the archived parent still exists unchanged.
        parent_asset_id = manifest.get("parent_asset_id")
        parent_asset_sha256 = manifest.get("parent_asset_sha256")
        asset_role = manifest.get("asset_role")
        if asset_role == "source" and (parent_asset_id is not None or parent_asset_sha256 is not None):
            raise TimelineAssetProvenanceError(
                f"clip {clip_id}: source asset unexpectedly declares parent lineage"
            )
        if asset_role == "derivative" and parent_asset_id is None:
            raise TimelineAssetProvenanceError(
                f"clip {clip_id}: derivative is missing its required parent_asset_id"
            )
        if parent_asset_id is not None:
            if (not isinstance(parent_asset_id, str)
                    or not SAFE_ID.fullmatch(parent_asset_id)
                    or parent_asset_id == asset_id):
                raise TimelineAssetProvenanceError(
                    f"clip {clip_id}: asset has a missing or unsafe parent_asset_id"
                )
            if (not isinstance(parent_asset_sha256, str)
                    or not re.fullmatch(r"[a-f0-9]{64}", parent_asset_sha256)):
                raise TimelineAssetProvenanceError(
                    f"clip {clip_id}: asset has a missing or invalid parent_asset_sha256"
                )
            parent_dir = shot_dir if parent_asset_id == "source" else shot_dir / "assets" / parent_asset_id
            parent_manifest_path = parent_dir / "media-manifest.json"
            if (_has_symlink_component(parent_manifest_path)
                    or not parent_manifest_path.is_file()
                    or not parent_dir.resolve().is_relative_to(root)):
                raise TimelineAssetProvenanceError(
                    f"clip {clip_id}: parent asset manifest missing or unsafe for parent={parent_asset_id}"
                )
            try:
                parent_manifest = json.loads(parent_manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise TimelineAssetProvenanceError(
                    f"clip {clip_id}: cannot read parent asset manifest: {exc}"
                ) from exc
            parent_errors = validate_artifact("media_archive_manifest", parent_manifest)
            if parent_errors:
                raise TimelineAssetProvenanceError(
                    f"clip {clip_id}: invalid parent archive manifest: " + "; ".join(parent_errors)
                )
            if (parent_manifest.get("project_id") != timeline["project_id"]
                    or parent_manifest.get("shot_id") != shot_id
                    or parent_manifest.get("asset_id") != parent_asset_id):
                raise TimelineAssetProvenanceError(
                    f"clip {clip_id}: parent asset project/shot/asset identity mismatch"
                )
            parent_file_name = parent_manifest.get("file_name")
            if (not isinstance(parent_file_name, str)
                    or Path(parent_file_name).name != parent_file_name):
                raise TimelineAssetProvenanceError(
                    f"clip {clip_id}: unsafe parent archived media filename"
                )
            parent_media_path = parent_dir / parent_file_name
            if (_has_symlink_component(parent_media_path)
                    or not parent_media_path.is_file()
                    or parent_media_path.resolve().parent != parent_dir.resolve()):
                raise TimelineAssetProvenanceError(
                    f"clip {clip_id}: parent archived media file missing or unsafe"
                )
            parent_actual_size = parent_media_path.stat().st_size
            if parent_actual_size != parent_manifest.get("size_bytes"):
                raise TimelineAssetProvenanceError(
                    f"clip {clip_id}: parent archived media size differs from manifest"
                )
            parent_actual_hash = sha256_file(parent_media_path)
            if (parent_actual_hash != parent_manifest.get("sha256")
                    or parent_actual_hash != parent_asset_sha256):
                raise TimelineAssetProvenanceError(
                    f"clip {clip_id}: parent asset SHA-256 differs from child lineage or parent manifest"
                )
        elif parent_asset_sha256 is not None:
            raise TimelineAssetProvenanceError(
                f"clip {clip_id}: asset declares a parent hash without a parent_asset_id"
            )

        file_name = manifest.get("file_name")
        if not isinstance(file_name, str) or Path(file_name).name != file_name:
            raise TimelineAssetProvenanceError(f"clip {clip_id}: unsafe archived media filename")
        media_path = asset_dir / file_name
        if _has_symlink_component(media_path) or not media_path.is_file() or media_path.resolve().parent != asset_dir.resolve():
            raise TimelineAssetProvenanceError(f"clip {clip_id}: archived media file missing or unsafe")
        actual_size = media_path.stat().st_size
        if actual_size != manifest.get("size_bytes"):
            raise TimelineAssetProvenanceError(f"clip {clip_id}: archived media size differs from manifest")
        actual_hash = sha256_file(media_path)
        if actual_hash != manifest.get("sha256"):
            raise TimelineAssetProvenanceError(f"clip {clip_id}: archived media SHA-256 differs from manifest")
        try:
            actual_media = probe(media_path)
        except (MediaQCError, OSError, ValueError) as exc:
            raise TimelineAssetProvenanceError(f"clip {clip_id}: archived media cannot be probed: {exc}") from exc
        duration = actual_media.get("duration_seconds")
        if not isinstance(duration, (int, float)) or duration <= 0:
            raise TimelineAssetProvenanceError(f"clip {clip_id}: actual media duration is unavailable")
        source_in = float(clip["source_in"]) * scale
        source_out = float(clip["source_out"]) * scale
        timeline_duration = (float(clip["timeline_end"]) - float(clip["timeline_start"])) * scale
        source_duration = source_out - source_in
        if source_in < 0 or source_out <= source_in:
            raise TimelineAssetProvenanceError(f"clip {clip_id}: invalid source in/out interval")
        if source_out > float(duration) + 0.001:
            raise TimelineAssetProvenanceError(
                f"clip {clip_id}: source_out {source_out:.6f}s exceeds actual asset duration {float(duration):.6f}s"
            )
        if abs(source_duration - timeline_duration) > 0.001:
            raise TimelineAssetProvenanceError(
                f"clip {clip_id}: source interval ({source_duration:.6f}s) does not match "
                f"timeline interval ({timeline_duration:.6f}s); speed changes are not declared in this timeline contract"
            )
        results.append({
            "clip_id": clip_id, "shot_id": shot_id, "asset_id": asset_id,
            "asset_version": asset_version, "sha256": actual_hash,
            "source_in_seconds": round(source_in, 6),
            "source_out_seconds": round(source_out, 6),
            "asset_duration_seconds": round(float(duration), 6),
            "status": "PASS",
        })
    return {
        "report_version": "1.0.0",
        "project_id": timeline["project_id"],
        "timeline_id": timeline["timeline_id"],
        "timeline_version": timeline["timeline_version"],
        "status": "PASS",
        "clip_count": len(results),
        "verified_clip_count": len(results),
        "clips": results,
        "scope": "Video clip source identity, version, byte hash, measured duration, and declared source interval only; not visual content or edit intent.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timeline", required=True, type=Path)
    parser.add_argument("--archive-root", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.timeline.is_symlink() or not args.timeline.is_file():
            raise TimelineAssetProvenanceError("timeline must be an existing non-symlink file")
        timeline = json.loads(args.timeline.read_text(encoding="utf-8"))
        report = verify_timeline_assets(timeline, args.archive_root)
        if args.output.exists() or args.output.is_symlink():
            raise TimelineAssetProvenanceError("output already exists")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError, TimelineAssetProvenanceError) as exc:
        print(json.dumps({"status": "BLOCKED", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"status": report["status"], "verified_clip_count": report["verified_clip_count"], "output": str(args.output)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
