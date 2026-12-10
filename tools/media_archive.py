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

SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
ALLOWED_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm"}
MAX_BYTES = 2 * 1024 * 1024 * 1024


class MediaArchiveError(RuntimeError):
    pass


def archive_video(
    source: Path,
    archive_root: Path,
    project_id: str,
    shot_id: str,
    platform: str,
    provider_task_id: str | None = None,
) -> dict[str, Any]:
    for label, value in (("project_id", project_id), ("shot_id", shot_id), ("platform", platform)):
        if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
            raise MediaArchiveError(f"{label} must be a safe filesystem identifier")
    if source.is_symlink():
        raise MediaArchiveError("source must be an existing regular file, not a symlink")
    source = source.resolve()
    if not source.is_file():
        raise MediaArchiveError("source must be an existing regular file, not a symlink")
    if source.suffix.lower() not in ALLOWED_SUFFIXES:
        raise MediaArchiveError("unsupported video file extension")
    size = source.stat().st_size
    if size <= 0 or size > MAX_BYTES:
        raise MediaArchiveError("video must be non-empty and no larger than 2 GiB")
    try:
        media = probe(source)
    except MediaQCError as exc:
        raise MediaArchiveError(f"source is not a probeable video: {exc}") from exc

    destination_dir = archive_root / project_id / shot_id
    destination_dir.mkdir(parents=True, exist_ok=True)
    video_path = destination_dir / ("source" + source.suffix.lower())
    manifest_path = destination_dir / "media-manifest.json"
    if video_path.exists() or manifest_path.exists():
        raise MediaArchiveError("archive destination already contains a video or manifest")

    fd, temp_name = tempfile.mkstemp(prefix="video-", suffix=source.suffix.lower(), dir=destination_dir)
    digest = hashlib.sha256()
    copied = 0
    try:
        with source.open("rb") as src, os.fdopen(fd, "wb") as dst:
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
        temp_video = Path(temp_name)
        if copied != size:
            raise MediaArchiveError("source file changed while it was being archived")
        sha = digest.hexdigest()
        temp_video.replace(video_path)
        manifest = {
            "manifest_version": "1.0.0",
            "project_id": project_id,
            "shot_id": shot_id,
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
            "size_bytes": copied, "sha256": sha, "media": media}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--archive-root", required=True, type=Path)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--shot-id", required=True)
    parser.add_argument("--platform", required=True)
    parser.add_argument("--provider-task-id")
    args = parser.parse_args()
    try:
        result = archive_video(args.video, args.archive_root, args.project_id, args.shot_id,
                               args.platform, args.provider_task_id)
    except (OSError, MediaArchiveError, ValueError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"status": "ARCHIVED", **result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
