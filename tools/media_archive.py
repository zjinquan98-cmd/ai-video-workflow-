#!/usr/bin/env python3
"""Archive a generated video without re-encoding and bind its identity to metadata."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.media_qc_analyzer import probe, MediaQCError
from tools.validate_artifact import validate as validate_artifact

SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
ALLOWED_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm"}
MAX_BYTES = 2 * 1024 * 1024 * 1024


class MediaArchiveError(RuntimeError):
    pass


def _reject_symlink_components(path: Path, label: str) -> None:
    """Reject symlinks in every existing component of a filesystem path."""
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if current.is_symlink():
            raise MediaArchiveError(f"{label} must not traverse symlinks: {current}")


def _file_signature(stat_result: os.stat_result) -> tuple[int, int, int, int, int]:
    return (
        stat_result.st_dev,
        stat_result.st_ino,
        stat_result.st_size,
        stat_result.st_mtime_ns,
        stat_result.st_ctime_ns,
    )


def archive_video(
    source: Path,
    archive_root: Path,
    project_id: str,
    shot_id: str,
    platform: str,
    provider_task_id: str | None = None,
    *,
    asset_id: str = "source",
    asset_version: str = "1",
    asset_role: str = "source",
    parent_asset_id: str | None = None,
) -> dict[str, Any]:
    for label, value in (("project_id", project_id), ("shot_id", shot_id),
                         ("platform", platform), ("asset_id", asset_id),
                         ("asset_version", asset_version)):
        if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
            raise MediaArchiveError(f"{label} must be a safe filesystem identifier")
    if asset_role not in {"source", "derivative", "render"}:
        raise MediaArchiveError("asset_role must be source, derivative, or render")
    if (asset_role == "source") != (asset_id == "source"):
        raise MediaArchiveError("asset_id 'source' is reserved for the source asset; source role must use asset_id 'source'")
    if asset_role == "source" and parent_asset_id is not None:
        raise MediaArchiveError("source assets cannot declare a parent_asset_id")
    if asset_role == "derivative" and not parent_asset_id:
        raise MediaArchiveError("derivative assets require parent_asset_id")
    if parent_asset_id is not None and (
        not isinstance(parent_asset_id, str) or not SAFE_ID.fullmatch(parent_asset_id)
    ):
        raise MediaArchiveError("parent_asset_id must be a safe filesystem identifier")
    if parent_asset_id == asset_id:
        raise MediaArchiveError("asset cannot be its own parent")
    _reject_symlink_components(source, "source path")
    if source.is_symlink():
        raise MediaArchiveError("source must be an existing regular file, not a symlink")
    source = source.resolve()
    if not source.is_file():
        raise MediaArchiveError("source must be an existing regular file, not a symlink")
    if source.suffix.lower() not in ALLOWED_SUFFIXES:
        raise MediaArchiveError("unsupported video file extension")
    source_stat = source.stat()
    source_signature = _file_signature(source_stat)
    size = source_stat.st_size
    if size <= 0 or size > MAX_BYTES:
        raise MediaArchiveError("video must be non-empty and no larger than 2 GiB")
    try:
        media = probe(source)
    except MediaQCError as exc:
        raise MediaArchiveError(f"source is not a probeable video: {exc}") from exc
    if _file_signature(source.stat()) != source_signature:
        raise MediaArchiveError("source file changed while it was being probed")

    shot_dir = archive_root / project_id / shot_id
    _reject_symlink_components(shot_dir, "archive destination")
    parent_asset_sha256 = None
    if parent_asset_id is not None:
        parent_dir = shot_dir if parent_asset_id == "source" else shot_dir / "assets" / parent_asset_id
        parent_manifest_path = parent_dir / "media-manifest.json"
        _reject_symlink_components(parent_manifest_path, "parent archive path")
        if (not parent_manifest_path.is_file()):
            raise MediaArchiveError(f"parent asset {parent_asset_id!r} is not archived with a valid manifest")
        try:
            parent_manifest = json.loads(parent_manifest_path.read_text(encoding="utf-8"))
            parent_errors = validate_artifact("media_archive_manifest", parent_manifest)
            if parent_errors:
                raise ValueError("parent manifest does not conform to media archive contract")
            parent_name = parent_manifest["file_name"]
            if not isinstance(parent_name, str) or Path(parent_name).name != parent_name:
                raise ValueError("unsafe parent file name")
            parent_file = parent_dir / parent_name
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            raise MediaArchiveError(f"parent asset {parent_asset_id!r} is not archived with a valid manifest") from exc
        if (parent_manifest.get("project_id") != project_id
                or parent_manifest.get("shot_id") != shot_id
                or parent_manifest.get("asset_id") != parent_asset_id
                or not parent_file.is_file()
                or parent_file.is_symlink()):
            raise MediaArchiveError("parent asset identity or archived file does not match this project/shot")
        parent_digest = hashlib.sha256()
        with parent_file.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                parent_digest.update(chunk)
        parent_asset_sha256 = parent_digest.hexdigest()
        if parent_asset_sha256 != parent_manifest.get("sha256"):
            raise MediaArchiveError("parent asset SHA-256 does not match its manifest")
    destination_dir = shot_dir if asset_id == "source" else shot_dir / "assets" / asset_id
    _reject_symlink_components(destination_dir, "archive destination")
    destination_dir.mkdir(parents=True, exist_ok=True)
    _reject_symlink_components(destination_dir, "archive destination")
    video_path = destination_dir / ("source" + source.suffix.lower())
    manifest_path = destination_dir / "media-manifest.json"
    if video_path.exists() or manifest_path.exists():
        raise MediaArchiveError("archive destination already contains a video or manifest")

    fd, temp_name = tempfile.mkstemp(prefix="video-", suffix=source.suffix.lower(), dir=destination_dir)
    digest = hashlib.sha256()
    copied = 0
    try:
        with source.open("rb") as src:
            if _file_signature(os.fstat(src.fileno())) != source_signature:
                raise MediaArchiveError("source file changed before archive copy began")
            with os.fdopen(fd, "wb") as dst:
                while True:
                    chunk = src.read(1024 * 1024)
                    if not chunk:
                        break
                    copied += len(chunk)
                    if copied > MAX_BYTES:
                        raise MediaArchiveError("video exceeds 2 GiB archive limit")
                    digest.update(chunk)
                    dst.write(chunk)
                dst.flush()
                os.fsync(dst.fileno())
            if _file_signature(os.fstat(src.fileno())) != source_signature:
                raise MediaArchiveError("source file changed while it was being archived")
        if _file_signature(source.stat()) != source_signature or copied != size:
            raise MediaArchiveError("source file changed while it was being archived")
        temp_video = Path(temp_name)
        sha = digest.hexdigest()
        temp_video.replace(video_path)
        manifest = {
            "manifest_version": "1.0.0",
            "project_id": project_id,
            "shot_id": shot_id,
            "asset_id": asset_id,
            "asset_version": asset_version,
            "asset_role": asset_role,
            "parent_asset_id": parent_asset_id,
            "parent_asset_sha256": parent_asset_sha256,
            "platform": platform,
            "provider_task_id": provider_task_id,
            "archived_at_utc": datetime.now(timezone.utc).isoformat(),
            "file_name": video_path.name,
            "size_bytes": copied,
            "sha256": sha,
            "media": media,
            "source_file_name": source.name,
            "reencoded": False,
        }
        manifest_errors = validate_artifact("media_archive_manifest", manifest)
        if manifest_errors:
            if video_path.exists():
                video_path.unlink()
            raise MediaArchiveError("archive manifest validation failed: " + "; ".join(manifest_errors))
        temp_manifest = manifest_path.with_name(manifest_path.name + ".tmp")
        try:
            temp_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            temp_manifest.replace(manifest_path)
        except Exception:
            if video_path.exists():
                video_path.unlink()
            raise
    finally:
        if Path(temp_name).exists():
            Path(temp_name).unlink()

    return {"video_path": str(video_path), "manifest_path": str(manifest_path),
            "asset_id": asset_id, "asset_version": asset_version, "asset_role": asset_role,
            "parent_asset_id": parent_asset_id, "parent_asset_sha256": parent_asset_sha256,
            "size_bytes": copied, "sha256": sha, "media": media}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--archive-root", required=True, type=Path)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--shot-id", required=True)
    parser.add_argument("--platform", required=True)
    parser.add_argument("--provider-task-id")
    parser.add_argument("--asset-id", default="source", help="Unique media version ID within the shot (default: source)")
    parser.add_argument("--asset-version", default="1", help="Version identifier referenced by M06 timeline source_asset_version")
    parser.add_argument("--asset-role", choices=["source", "derivative", "render"], default="source")
    parser.add_argument("--parent-asset-id", help="Required for derivative assets, e.g. source")
    args = parser.parse_args()
    try:
        result = archive_video(args.video, args.archive_root, args.project_id, args.shot_id,
                               args.platform, args.provider_task_id,
                               asset_id=args.asset_id, asset_version=args.asset_version,
                               asset_role=args.asset_role,
                               parent_asset_id=args.parent_asset_id)
    except (OSError, MediaArchiveError, ValueError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"status": "ARCHIVED", **result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
