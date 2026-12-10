#!/usr/bin/env python3
"""Build hash-bound M06 edited_video and export_manifest payloads from a real MP4."""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any

from tools.media_hash import sha256_file
from tools.media_qc_analyzer import MediaQCError, probe
from tools.validate_artifact import validate as validate_artifact


class M06ExportEvidenceError(RuntimeError):
    pass


def _workspace_video(video_path: Path, workspace_root: Path) -> tuple[Path, str]:
    if workspace_root.is_symlink():
        raise M06ExportEvidenceError("workspace root must not be a symlink")
    try:
        root = workspace_root.resolve(strict=True)
    except OSError as exc:
        raise M06ExportEvidenceError(f"workspace root does not exist: {exc}") from exc
    if not root.is_dir():
        raise M06ExportEvidenceError("workspace root must be a directory")
    lexical_video_path = video_path if video_path.is_absolute() else Path.cwd() / video_path
    lexical_video_path = Path(os.path.abspath(lexical_video_path))
    try:
        lexical_relative = lexical_video_path.relative_to(root)
    except ValueError as exc:
        raise M06ExportEvidenceError("video path must be located inside the declared workspace") from exc
    cursor = root
    for part in lexical_relative.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise M06ExportEvidenceError("video path must not traverse symlinks")
    try:
        video = video_path.resolve(strict=True)
    except OSError as exc:
        raise M06ExportEvidenceError(f"video file cannot be resolved: {exc}") from exc
    if not video.is_file():
        raise M06ExportEvidenceError("video must be a regular file")
    try:
        relative = video.relative_to(root)
    except ValueError as exc:
        raise M06ExportEvidenceError("video must be located inside the declared workspace") from exc
    cursor = root
    for part in relative.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise M06ExportEvidenceError("video path must not traverse symlinks")
    if video.suffix.lower() != ".mp4":
        raise M06ExportEvidenceError("M06 edited_video contract currently accepts MP4 files only")
    return video, relative.as_posix()


def _positive_frame_rate(value: Any) -> float:
    if not isinstance(value, str) or not value:
        raise M06ExportEvidenceError("ffprobe did not return a video frame rate")
    try:
        rate = float(Fraction(value))
    except (ValueError, ZeroDivisionError) as exc:
        raise M06ExportEvidenceError(f"invalid video frame rate: {value!r}") from exc
    if rate <= 0:
        raise M06ExportEvidenceError(f"video frame rate must be positive: {value!r}")
    return rate


def _reject_output_symlink_components(path: Path) -> None:
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if current.is_symlink():
            raise M06ExportEvidenceError(f"output path must not traverse symlinks: {current}")


def _write_json_new(path: Path, payload: dict[str, Any]) -> None:
    _reject_output_symlink_components(path)
    if path.exists():
        raise M06ExportEvidenceError(f"output already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    _reject_output_symlink_components(path)
    if path.exists():
        raise M06ExportEvidenceError(f"output already exists: {path}")
    fd, temporary_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        _reject_output_symlink_components(path)
        if path.exists():
            raise M06ExportEvidenceError(f"output appeared during write: {path}")
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()


def build_m06_export_evidence(
    video_path: Path,
    workspace_root: Path,
    project_id: str,
    video_asset_id: str,
    edited_video_artifact_id: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    for label, value in (
        ("project_id", project_id),
        ("video_asset_id", video_asset_id),
        ("edited_video_artifact_id", edited_video_artifact_id),
    ):
        if not isinstance(value, str) or not value.strip():
            raise M06ExportEvidenceError(f"{label} must be a non-empty string")

    video, relative_path = _workspace_video(video_path, workspace_root)
    before = video.stat()
    digest_before = sha256_file(video)
    try:
        media = probe(video)
    except MediaQCError as exc:
        raise M06ExportEvidenceError(f"ffprobe could not inspect the MP4: {exc}") from exc
    digest_after = sha256_file(video)
    after = video.stat()
    if (before.st_size, before.st_mtime_ns, digest_before) != (
        after.st_size, after.st_mtime_ns, digest_after
    ):
        raise M06ExportEvidenceError("video changed while export evidence was being measured")
    if after.st_size <= 0:
        raise M06ExportEvidenceError("video file is empty")

    video_info = media.get("video") or {}
    duration = media.get("duration_seconds")
    width, height = video_info.get("width"), video_info.get("height")
    if not isinstance(duration, (int, float)) or duration <= 0:
        raise M06ExportEvidenceError("ffprobe did not return a positive video duration")
    if not isinstance(width, int) or width <= 0 or not isinstance(height, int) or height <= 0:
        raise M06ExportEvidenceError("ffprobe did not return valid video dimensions")

    edited_video = {
        "report_version": "1.0.0",
        "project_id": project_id,
        "video_asset_id": video_asset_id,
        "file_name": video.name,
        "file_path": relative_path,
        "media_type": "video/mp4",
        "size_bytes": after.st_size,
        "sha256": digest_after,
    }
    audio_info = media.get("audio")
    export_manifest = {
        "report_version": "1.0.0",
        "project_id": project_id,
        "video_asset_id": video_asset_id,
        "edited_video_artifact_id": edited_video_artifact_id,
        "file_name": video.name,
        "media_type": "video/mp4",
        "size_bytes": after.st_size,
        "sha256": digest_after,
        "exported_at_utc": datetime.now(timezone.utc).isoformat(),
        "delivery": {
            "container": media.get("container_format") or "unknown",
            "video_codec": video_info.get("codec") or "unknown",
            "audio_codec": (audio_info or {}).get("codec") or "none",
            "width": width,
            "height": height,
            "frame_rate_fps": _positive_frame_rate(video_info.get("frame_rate")),
            "duration_seconds": float(duration),
        },
    }
    for artifact_type, payload in (
        ("edited_video", edited_video),
        ("export_manifest", export_manifest),
    ):
        errors = validate_artifact(artifact_type, payload)
        if errors:
            raise M06ExportEvidenceError(
                f"{artifact_type} contract validation failed: " + "; ".join(errors)
            )
    return edited_video, export_manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--workspace-root", required=True, type=Path)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--video-asset-id", required=True)
    parser.add_argument("--edited-video-artifact-id", required=True)
    parser.add_argument("--edited-video-output", required=True, type=Path)
    parser.add_argument("--export-manifest-output", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.edited_video_output.resolve() == args.export_manifest_output.resolve():
            raise M06ExportEvidenceError("the two evidence outputs must use different paths")
        for output_path in (args.edited_video_output, args.export_manifest_output):
            if output_path.exists() or output_path.is_symlink():
                raise M06ExportEvidenceError(f"output already exists: {output_path}")
        edited_video, export_manifest = build_m06_export_evidence(
            args.video, args.workspace_root, args.project_id,
            args.video_asset_id, args.edited_video_artifact_id,
        )
        _write_json_new(args.edited_video_output, edited_video)
        _write_json_new(args.export_manifest_output, export_manifest)
    except (OSError, ValueError, TypeError, M06ExportEvidenceError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": "BUILT",
        "video_sha256": edited_video["sha256"],
        "size_bytes": edited_video["size_bytes"],
        "edited_video_output": str(args.edited_video_output),
        "export_manifest_output": str(args.export_manifest_output),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
