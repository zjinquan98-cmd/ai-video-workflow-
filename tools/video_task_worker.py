#!/usr/bin/env python3
"""Safely dispatch queued shot tasks; live generation requires an explicit opt-in."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

from tools.video_task_queue import QueueError, _queue_lock, _read, transition_task
from tools.video_generation_router import dispatch_request
from tools.media_archive import archive_video
from tools.shot_media_acceptance import evaluate_shot_media, write_acceptance_report
from tools.validate_artifact import validate as validate_artifact


class WorkerError(RuntimeError):
    pass


def _path_has_symlink_component(path: Path) -> bool:
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if current.is_symlink():
            return True
    return False


def dispatch_queued_task(
    queue_path: Path,
    task_id: str,
    output_dir: Path,
    *,
    allow_live_submit: bool = False,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    data = _read(queue_path)
    task = next((item for item in data["tasks"] if item["task_id"] == task_id), None)
    if task is None:
        raise WorkerError(f"unknown task_id: {task_id}")
    if task["status"] != "PENDING":
        raise WorkerError(f"task must be PENDING, not {task['status']}")
    platform = task["platform"]
    if platform in {"jimeng_visual", "volcengine_ark", "kling_api"} and not allow_live_submit:
        raise WorkerError(
            "live generation is disabled; pass --allow-live-submit only when you intend to incur provider usage"
        )

    token = hashlib.sha256(task_id.encode("utf-8")).hexdigest()[:16]
    record_path = output_dir / f"{token}.dispatch.json"
    if record_path.exists():
        raise WorkerError(f"dispatch record already exists: {record_path}")
    output_dir.mkdir(parents=True, exist_ok=True)
    transition_task(queue_path, task_id, "SUBMITTING", note="Dispatch started by explicit worker command.", expected_status="PENDING")
    try:
        record = dispatch_request(task["request"], record_path, repo_root=repo_root, allow_live_submit=allow_live_submit) if repo_root else dispatch_request(task["request"], record_path, allow_live_submit=allow_live_submit)
        result = record["result"]
        if result["status"] == "MANUAL_HANDOFF":
            updated = transition_task(
                queue_path, task_id, "MANUAL_HANDOFF",
                note="Prepared external agent handoff; no provider API task was submitted.",
                dispatch_record_path=str(record_path),
            )
        elif result["status"] == "SUBMITTED" and result.get("provider_task_id"):
            updated = transition_task(
                queue_path, task_id, "SUBMITTED",
                note="Provider accepted asynchronous task; generation is not yet complete.",
                provider_task_id=result["provider_task_id"],
                dispatch_record_path=str(record_path),
            )
        else:
            raise WorkerError("router returned an unsupported or unconfirmed dispatch result")
    except Exception as exc:
        # A transport error can occur after a provider accepted a request. Never
        # label it retryable automatically; reconcile the provider console first.
        current = _read(queue_path)
        current_task = next(item for item in current["tasks"] if item["task_id"] == task_id)
        if current_task["status"] == "SUBMITTING":
            transition_task(queue_path, task_id, "FAILED",
                            note=f"Dispatch outcome requires reconciliation: {type(exc).__name__}: {exc}",
                            retryable=False)
        raise
    return {"task": updated, "dispatch_record": str(record_path), "provider_call_allowed": platform in {"jimeng_visual", "volcengine_ark", "kling_api"}}



def _poll_queued_task_unlocked(
    queue_path: Path,
    task_id: str,
    download_dir: Path,
    archive_root: Path,
) -> dict[str, Any]:
    data = _read(queue_path)
    task = next((item for item in data["tasks"] if item["task_id"] == task_id), None)
    if task is None:
        raise WorkerError(f"unknown task_id: {task_id}")
    if task["status"] not in {"SUBMITTED", "RUNNING"}:
        raise WorkerError(f"task must be SUBMITTED or RUNNING, not {task['status']}")
    provider_task_id = task.get("provider_task_id")
    if not provider_task_id:
        raise WorkerError("provider_task_id is missing; manual handoff tasks cannot be polled here")

    if task["platform"] == "jimeng_visual":
        from adapters.jimeng_visual import query_video, download_video
        result = query_video(provider_task_id)
    elif task["platform"] == "volcengine_ark":
        from adapters.volcengine_video import query_video, download_video
        result = query_video(provider_task_id)
    elif task["platform"] == "kling_api":
        from adapters.kling_video import query_video, download_video
        result = query_video(provider_task_id)
    else:
        raise WorkerError("only direct Jimeng, Ark, and Kling provider tasks support API polling")

    provider_status = result.get("status")
    if provider_status == "QUEUED":
        return {"task": task, "provider_status": provider_status, "media_archived": False}
    if provider_status == "RUNNING":
        updated = task if task["status"] == "RUNNING" else transition_task(
            queue_path, task_id, "RUNNING", note="Provider reports generation in progress."
        )
        return {"task": updated, "provider_status": provider_status, "media_archived": False}
    if provider_status == "FAILED":
        updated = transition_task(
            queue_path, task_id, "FAILED",
            note=f"Provider reports terminal failure ({result.get('provider_status', 'failed')}).",
            retryable=False,
        )
        return {"task": updated, "provider_status": provider_status, "media_archived": False}
    if provider_status != "SUCCEEDED":
        return {"task": task, "provider_status": provider_status or "UNKNOWN", "media_archived": False}

    video_url = result.get("video_url")
    if not video_url:
        raise WorkerError("provider reports success but did not return a video URL")
    token = hashlib.sha256(task_id.encode("utf-8")).hexdigest()[:16]
    download_dir.mkdir(parents=True, exist_ok=True)
    downloaded = download_dir / f"{token}.provider.mp4"
    if not downloaded.exists():
        download_video(video_url, downloaded)
    archived = _archive_or_reuse_asset(
        downloaded, archive_root, task,
        {
            "asset_id": "source",
            "asset_version": "1",
            "asset_role": "source",
            "parent_asset_id": None,
            "provider_task_id": provider_task_id,
        },
    )
    acceptance = evaluate_shot_media(task["request"], archived)
    acceptance_path = _write_or_reuse_acceptance_report(
        acceptance, Path(archived["manifest_path"]).with_name("shot-acceptance.json")
    )
    updated = transition_task(
        queue_path, task_id, "SUCCEEDED",
        note="Provider completed; media downloaded, probed, hash-addressed, and archived. Metadata acceptance: " + acceptance["status"],
        result_path=archived["video_path"],
    )
    return {"task": updated, "provider_status": provider_status, "media_archived": True,
            "archive": archived, "acceptance": acceptance,
            "acceptance_report": str(acceptance_path)}


def poll_queued_task(
    queue_path: Path,
    task_id: str,
    download_dir: Path,
    archive_root: Path,
) -> dict[str, Any]:
    """Serialize provider polling and archival for one task."""
    token = hashlib.sha256(task_id.encode("utf-8")).hexdigest()[:16]
    lock_target = queue_path.with_name(queue_path.name + f".{token}.provider-poll")
    with _queue_lock(lock_target):
        return _poll_queued_task_unlocked(queue_path, task_id, download_dir, archive_root)


def _write_or_reuse_acceptance_report(report: dict[str, Any], destination: Path) -> Path:
    """Reuse an identical report after a crash between report creation and queue transition."""
    if destination.is_symlink():
        raise WorkerError(f"acceptance report path is unsafe: {destination}")
    if destination.exists():
        if not destination.is_file():
            raise WorkerError(f"existing acceptance report is not a regular file: {destination}")
        try:
            existing = json.loads(destination.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise WorkerError(f"cannot read existing acceptance report: {type(exc).__name__}") from exc
        if existing != report:
            raise WorkerError("existing acceptance report conflicts with the current media acceptance result")
        return destination
    return write_acceptance_report(report, destination)


def _complete_manual_task_unlocked(
    queue_path: Path,
    task_id: str,
    video_path: Path,
    archive_root: Path,
) -> dict[str, Any]:
    """Archive a user-supplied Muse/LibTV/Kling web-app result and close its manual queue item."""
    data = _read(queue_path)
    task = next((item for item in data["tasks"] if item["task_id"] == task_id), None)
    if task is None:
        raise WorkerError(f"unknown task_id: {task_id}")
    if task["status"] != "MANUAL_HANDOFF":
        raise WorkerError(f"task must be MANUAL_HANDOFF, not {task['status']}")
    if task["platform"] not in {"muse", "libtv", "kling"}:
        raise WorkerError("manual completion is only for Muse, LibTV, and Kling web-app handoff tasks")
    archived = _archive_or_reuse_asset(
        video_path,
        archive_root,
        task,
        {
            "asset_id": "source",
            "asset_version": "1",
            "asset_role": "source",
            "parent_asset_id": None,
        },
    )
    acceptance = evaluate_shot_media(task["request"], archived)
    acceptance_path = _write_or_reuse_acceptance_report(
        acceptance, Path(archived["manifest_path"]).with_name("shot-acceptance.json")
    )
    updated = transition_task(
        queue_path, task_id, "SUCCEEDED",
        note="User-supplied manual-handoff media was probed, hashed, and archived; metadata acceptance: " + acceptance["status"] + ". No provider API task ID was asserted.",
        result_path=archived["video_path"],
    )
    return {"task": updated, "media_archived": True, "archive": archived,
            "acceptance": acceptance, "acceptance_report": str(acceptance_path),
            "provider_task_id": None, "provider_api_call_performed": False}


def complete_manual_task(
    queue_path: Path,
    task_id: str,
    video_path: Path,
    archive_root: Path,
) -> dict[str, Any]:
    """Serialize archive and completion for one manual-handoff task."""
    token = hashlib.sha256(task_id.encode("utf-8")).hexdigest()[:16]
    lock_target = queue_path.with_name(queue_path.name + f".{token}.manual-import")
    with _queue_lock(lock_target):
        return _complete_manual_task_unlocked(queue_path, task_id, video_path, archive_root)


def _sha256_path(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _archive_or_reuse_asset(
    source: Path,
    archive_root: Path,
    task: dict[str, Any],
    asset: dict[str, Any],
) -> dict[str, Any]:
    asset_id = asset["asset_id"]
    destination_dir = (
        archive_root / task["project_id"] / task["shot_id"]
        if asset_id == "source"
        else archive_root / task["project_id"] / task["shot_id"] / "assets" / asset_id
    )
    manifest_path = destination_dir / "media-manifest.json"
    if _path_has_symlink_component(archive_root) or _path_has_symlink_component(destination_dir):
        raise WorkerError(f"asset archive path traverses a symlink: {destination_dir}")
    if manifest_path.exists() or manifest_path.is_symlink():
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise WorkerError(f"existing asset manifest is unsafe: {manifest_path}")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise WorkerError(f"cannot read existing asset manifest: {type(exc).__name__}") from exc
        errors = validate_artifact("media_archive_manifest", manifest)
        if errors:
            raise WorkerError("existing asset manifest is invalid: " + "; ".join(errors))
        file_name = manifest["file_name"]
        if not isinstance(file_name, str) or Path(file_name).name != file_name:
            raise WorkerError("existing asset manifest contains an unsafe file name")
        archived_path = destination_dir / file_name
        if archived_path.is_symlink() or not archived_path.is_file():
            raise WorkerError("existing asset manifest points to a missing or unsafe video")
        source_hash = _sha256_path(source)
        archived_hash = _sha256_path(archived_path)
        expected = {
            "project_id": task["project_id"],
            "shot_id": task["shot_id"],
            "asset_id": asset["asset_id"],
            "asset_version": asset["asset_version"],
            "asset_role": asset["asset_role"],
            "parent_asset_id": asset.get("parent_asset_id"),
            "platform": task["platform"],
            "provider_task_id": asset.get("provider_task_id"),
        }
        if any(manifest.get(key) != value for key, value in expected.items()):
            raise WorkerError("existing archived asset identity/role/version conflicts with import manifest")
        if source_hash != archived_hash or archived_hash != manifest["sha256"] or archived_path.stat().st_size != manifest["size_bytes"]:
            raise WorkerError("existing archived asset bytes differ from the incoming file or manifest")
        parent_asset_id = manifest.get("parent_asset_id")
        if parent_asset_id is not None:
            parent_dir = (
                archive_root / task["project_id"] / task["shot_id"]
                if parent_asset_id == "source"
                else archive_root / task["project_id"] / task["shot_id"] / "assets" / parent_asset_id
            )
            parent_manifest_path = parent_dir / "media-manifest.json"
            if (_path_has_symlink_component(parent_dir)
                    or _path_has_symlink_component(parent_manifest_path)
                    or parent_manifest_path.is_symlink() or not parent_manifest_path.is_file()):
                raise WorkerError("existing derivative parent manifest is missing or unsafe")
            parent_manifest = json.loads(parent_manifest_path.read_text(encoding="utf-8"))
            parent_errors = validate_artifact("media_archive_manifest", parent_manifest)
            if parent_errors:
                raise WorkerError("existing derivative parent manifest is invalid: " + "; ".join(parent_errors))
            if (parent_manifest.get("project_id") != task["project_id"]
                    or parent_manifest.get("shot_id") != task["shot_id"]
                    or parent_manifest.get("asset_id") != parent_asset_id):
                raise WorkerError("existing derivative parent identity does not match this task")
            parent_name = parent_manifest["file_name"]
            if not isinstance(parent_name, str) or Path(parent_name).name != parent_name:
                raise WorkerError("existing derivative parent manifest has an unsafe file name")
            parent_file = parent_dir / parent_name
            if (_path_has_symlink_component(parent_file) or parent_file.is_symlink() or not parent_file.is_file()):
                raise WorkerError("existing derivative parent file is missing or unsafe")
            parent_hash = _sha256_path(parent_file)
            if parent_hash != parent_manifest["sha256"] or parent_hash != manifest.get("parent_asset_sha256"):
                raise WorkerError("existing derivative parent SHA-256 no longer matches its lineage record")
        return {
            "video_path": str(archived_path),
            "manifest_path": str(manifest_path),
            "asset_id": manifest["asset_id"],
            "asset_version": manifest["asset_version"],
            "asset_role": manifest["asset_role"],
            "parent_asset_id": manifest.get("parent_asset_id"),
            "parent_asset_sha256": manifest.get("parent_asset_sha256"),
            "size_bytes": manifest["size_bytes"],
            "sha256": manifest["sha256"],
            "media": manifest["media"],
            "reused_existing": True,
            "provider_task_id": manifest.get("provider_task_id"),
        }
    if destination_dir.exists():
        expected_video = destination_dir / ("source" + source.suffix.lower())
        unexpected = [item.name for item in destination_dir.iterdir() if item != expected_video]
        if unexpected:
            raise WorkerError(
                f"asset destination contains unrecognized files: {destination_dir}: "
                + ", ".join(sorted(unexpected))
            )
    archived = archive_video(
        source, archive_root, task["project_id"], task["shot_id"], task["platform"],
        asset.get("provider_task_id"),
        asset_id=asset["asset_id"],
        asset_version=asset["asset_version"],
        asset_role=asset["asset_role"],
        parent_asset_id=asset.get("parent_asset_id"),
    )
    return {**archived, "reused_existing": False,
            "provider_task_id": asset.get("provider_task_id")}


def _complete_manual_task_assets_unlocked(
    queue_path: Path,
    task_id: str,
    assets: list[dict[str, Any]],
    archive_root: Path,
) -> dict[str, Any]:
    data = _read(queue_path)
    task = next((item for item in data["tasks"] if item["task_id"] == task_id), None)
    if task is None:
        raise WorkerError(f"unknown task_id: {task_id}")
    if task["status"] != "MANUAL_HANDOFF" or task["platform"] not in {"muse", "libtv", "kling"}:
        raise WorkerError("multi-asset completion requires a Muse/LibTV/Kling MANUAL_HANDOFF task")
    archived_assets = []
    source_archive = None
    for asset in assets:
        archived = _archive_or_reuse_asset(asset["path"], archive_root, task, asset)
        record = {
            "asset_id": archived["asset_id"],
            "asset_version": archived["asset_version"],
            "asset_role": archived["asset_role"],
            "parent_asset_id": archived.get("parent_asset_id"),
            "parent_asset_sha256": archived.get("parent_asset_sha256"),
            "video_path": archived["video_path"],
            "manifest_path": archived["manifest_path"],
            "sha256": archived["sha256"],
            "size_bytes": archived["size_bytes"],
            "media": archived["media"],
            "reused_existing": archived["reused_existing"],
            "acceptance_status": "NOT RUN",
        }
        if archived["asset_role"] == "source":
            source_archive = archived
            record["acceptance_status"] = "PENDING_SOURCE_ACCEPTANCE"
        archived_assets.append(record)
    if source_archive is None:
        raise WorkerError("multi-asset import must include one source asset")
    acceptance = evaluate_shot_media(task["request"], source_archive)
    acceptance_path = _write_or_reuse_acceptance_report(
        acceptance, Path(source_archive["manifest_path"]).with_name("shot-acceptance.json")
    )
    for record in archived_assets:
        if record["asset_role"] == "source":
            record["acceptance_status"] = acceptance["status"]
    updated = transition_task(
        queue_path, task_id, "SUCCEEDED",
        note=(
            f"User-supplied manual-handoff media imported as {len(archived_assets)} versioned assets; "
            f"source metadata acceptance: {acceptance['status']}. Derivative/render assets are "
            "archived with explicit lineage and are not treated as separate generation-task completions."
        ),
        result_path=source_archive["video_path"],
    )
    return {
        "task": updated,
        "media_archived": True,
        "archive": source_archive,
        "assets": archived_assets,
        "acceptance": acceptance,
        "acceptance_report": str(acceptance_path),
        "provider_task_id": None,
        "provider_api_call_performed": False,
    }


def _complete_manual_task_assets(
    queue_path: Path,
    task_id: str,
    assets: list[dict[str, Any]],
    archive_root: Path,
) -> dict[str, Any]:
    """Serialize multi-asset archive and completion for one manual-handoff task."""
    token = hashlib.sha256(task_id.encode("utf-8")).hexdigest()[:16]
    lock_target = queue_path.with_name(queue_path.name + f".{token}.manual-import")
    with _queue_lock(lock_target):
        return _complete_manual_task_assets_unlocked(queue_path, task_id, assets, archive_root)


def complete_manual_batch(
    queue_path: Path,
    manifest_path: Path,
    media_root: Path,
    archive_root: Path,
) -> dict[str, Any]:
    """Preflight and archive one or more versioned assets per actual Muse/LibTV/Kling task."""
    if _path_has_symlink_component(manifest_path) or not manifest_path.is_file():
        raise WorkerError("batch manifest must be a regular file and must not traverse symlinks")
    if _path_has_symlink_component(media_root) or not media_root.is_dir():
        raise WorkerError("media_root must be a directory and must not traverse symlinks")
    if _path_has_symlink_component(archive_root):
        raise WorkerError("archive_root must not traverse symlinks")
    root = media_root.resolve()
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise WorkerError(f"cannot read batch manifest: {type(exc).__name__}") from exc
    if not isinstance(manifest, dict) or manifest.get("schema_version") != "1.0.0":
        raise WorkerError("batch manifest schema_version must be 1.0.0")
    manifest_errors = validate_artifact("manual_media_import_manifest", manifest)
    if manifest_errors:
        raise WorkerError("batch manifest contract invalid: " + "; ".join(manifest_errors))
    entries = manifest.get("entries")
    if not isinstance(entries, list) or not entries:
        raise WorkerError("batch manifest entries must be a non-empty array")

    queue = _read(queue_path)
    by_id = {item["task_id"]: item for item in queue["tasks"]}
    prepared: list[tuple[str, list[dict[str, Any]]]] = []
    seen_tasks: set[str] = set()
    seen_files: set[Path] = set()
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict) or set(entry) not in ({"task_id", "video_file"}, {"task_id", "assets"}):
            raise WorkerError(f"entry #{index} must contain task_id and either video_file or assets")
        task_id = entry["task_id"]
        if not isinstance(task_id, str) or not task_id or task_id in seen_tasks:
            raise WorkerError(f"entry #{index} has a missing or duplicate task_id")
        seen_tasks.add(task_id)
        task = by_id.get(task_id)
        if task is None:
            raise WorkerError(f"entry #{index} references unknown task_id: {task_id}")
        if task["status"] != "MANUAL_HANDOFF" or task["platform"] not in {"muse", "libtv", "kling"}:
            raise WorkerError(f"entry #{index} task must be a Muse/LibTV/Kling MANUAL_HANDOFF: {task_id}")

        if "video_file" in entry:
            raw_assets = [{
                "video_file": entry["video_file"], "asset_id": "source",
                "asset_version": "1", "asset_role": "source",
            }]
        else:
            raw_assets = entry["assets"]
            if not isinstance(raw_assets, list) or len(raw_assets) < 2:
                raise WorkerError(f"entry #{index} assets must contain at least two versioned assets")
        prepared_assets = []
        seen_asset_ids: set[str] = set()
        source_count = 0
        for asset_index, raw in enumerate(raw_assets, start=1):
            allowed = {"video_file", "asset_id", "asset_role", "asset_version", "parent_asset_id"}
            if not isinstance(raw, dict) or not {"video_file", "asset_id", "asset_role"} <= set(raw) or set(raw) - allowed:
                raise WorkerError(f"entry #{index} asset #{asset_index} has invalid fields")
            asset_id = raw["asset_id"]
            asset_role = raw["asset_role"]
            asset_version = raw.get("asset_version", "1")
            parent_asset_id = raw.get("parent_asset_id")
            if not isinstance(asset_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", asset_id):
                raise WorkerError(f"entry #{index} asset #{asset_index} has an unsafe asset_id")
            if asset_id in seen_asset_ids:
                raise WorkerError(f"entry #{index} has duplicate asset_id: {asset_id}")
            seen_asset_ids.add(asset_id)
            if asset_role not in {"source", "derivative", "render"}:
                raise WorkerError(f"entry #{index} asset #{asset_index} has invalid asset_role")
            if not isinstance(asset_version, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", asset_version):
                raise WorkerError(f"entry #{index} asset #{asset_index} has invalid asset_version")
            if asset_role == "source":
                source_count += 1
                if asset_id != "source" or parent_asset_id is not None or asset_index != 1:
                    raise WorkerError("source asset must be first, use asset_id 'source', and have no parent")
            elif asset_id == "source":
                raise WorkerError("asset_id 'source' is reserved for the source role")
            if asset_role == "derivative" and not parent_asset_id:
                raise WorkerError("derivative assets require parent_asset_id")
            if parent_asset_id is not None:
                if not isinstance(parent_asset_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", parent_asset_id):
                    raise WorkerError(f"entry #{index} asset #{asset_index} has invalid parent_asset_id")
                if parent_asset_id == asset_id:
                    raise WorkerError(f"entry #{index} asset #{asset_index} cannot be its own parent")
                if parent_asset_id not in seen_asset_ids:
                    parent_dir = (
                        archive_root / task["project_id"] / task["shot_id"]
                        if parent_asset_id == "source"
                        else archive_root / task["project_id"] / task["shot_id"] / "assets" / parent_asset_id
                    )
                    parent_manifest = parent_dir / "media-manifest.json"
                    if parent_manifest.is_symlink() or not parent_manifest.is_file():
                        raise WorkerError(
                            f"entry #{index} asset #{asset_index} parent must be imported earlier or already archived"
                        )
            video_file = raw["video_file"]
            if not isinstance(video_file, str) or not video_file:
                raise WorkerError(f"entry #{index} asset #{asset_index} video_file must be a non-empty relative path")
            relative = Path(video_file)
            if relative.is_absolute() or ".." in relative.parts:
                raise WorkerError(f"entry #{index} video_file must stay inside media_root")
            candidate = root / relative
            cursor = root
            for part in relative.parts:
                cursor = cursor / part
                if cursor.is_symlink():
                    raise WorkerError(f"entry #{index} video_file contains a symlink")
            resolved = candidate.resolve()
            if not resolved.is_relative_to(root) or not resolved.is_file():
                raise WorkerError(f"entry #{index} video_file must resolve to a regular file inside media_root")
            if resolved in seen_files:
                raise WorkerError(f"entry #{index} reuses a video file already assigned to another asset")
            seen_files.add(resolved)
            prepared_assets.append({
                "path": resolved,
                "asset_id": asset_id,
                "asset_version": asset_version,
                "asset_role": asset_role,
                "parent_asset_id": parent_asset_id,
            })
        if source_count != 1:
            raise WorkerError(f"entry #{index} must contain exactly one source asset")
        prepared.append((task_id, prepared_assets))

    results = []
    for task_id, assets in prepared:
        try:
            # Batch and single-item imports must claim the same per-task lock.
            # Re-read task state only after acquiring it; the initial batch read is
            # preflight data and may be stale by the time this worker reaches import.
            token = hashlib.sha256(task_id.encode("utf-8")).hexdigest()[:16]
            lock_target = queue_path.with_name(queue_path.name + f".{token}.manual-import")
            with _queue_lock(lock_target):
                if len(assets) == 1:
                    result = _complete_manual_task_unlocked(
                        queue_path, task_id, assets[0]["path"], archive_root
                    )
                else:
                    result = _complete_manual_task_assets_unlocked(
                        queue_path, task_id, assets, archive_root
                    )
            results.append({
                "task_id": task_id,
                "status": result["task"]["status"],
                "media_archived": result["media_archived"],
                "archive": result["archive"],
                "assets": result.get("assets", [{
                    "asset_id": "source", "asset_role": "source",
                    "video_path": result["archive"]["video_path"],
                    "sha256": result["archive"]["sha256"],
                    "acceptance_status": result["acceptance"]["status"],
                }]),
                "acceptance_status": result["acceptance"]["status"],
                "acceptance_report": result["acceptance_report"],
                "provider_task_id": None,
            })
        except Exception as exc:
            results.append({
                "task_id": task_id,
                "status": "ERROR",
                "error": f"{type(exc).__name__}: {exc}",
            })
    succeeded = sum(item["status"] == "SUCCEEDED" for item in results)
    failed = len(results) - succeeded
    return {
        "status": "COMPLETED" if failed == 0 else ("PARTIAL" if succeeded else "ERROR"),
        "entry_count": len(results),
        "succeeded_count": succeeded,
        "failed_count": failed,
        "provider_api_calls_performed": False,
        "provider_task_ids_created": False,
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    dispatch = sub.add_parser("dispatch")
    dispatch.add_argument("--queue", required=True, type=Path)
    dispatch.add_argument("--task-id", required=True)
    dispatch.add_argument("--output-dir", required=True, type=Path)
    dispatch.add_argument("--allow-live-submit", action="store_true")
    poll = sub.add_parser("poll")
    poll.add_argument("--queue", required=True, type=Path)
    poll.add_argument("--task-id", required=True)
    poll.add_argument("--download-dir", required=True, type=Path)
    poll.add_argument("--archive-root", required=True, type=Path)
    complete = sub.add_parser("complete-manual", help="Archive an actual Muse/LibTV/Kling result file and mark the handoff complete")
    complete.add_argument("--queue", required=True, type=Path)
    complete.add_argument("--task-id", required=True)
    complete.add_argument("--video", required=True, type=Path)
    complete.add_argument("--archive-root", required=True, type=Path)
    batch = sub.add_parser("complete-manual-batch", help="Archive multiple actual Muse/LibTV/Kling result files from a mapping manifest")
    batch.add_argument("--queue", required=True, type=Path)
    batch.add_argument("--manifest", required=True, type=Path)
    batch.add_argument("--media-root", required=True, type=Path)
    batch.add_argument("--archive-root", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "dispatch":
            result = dispatch_queued_task(
                args.queue, args.task_id, args.output_dir,
                allow_live_submit=args.allow_live_submit,
            )
        elif args.command == "poll":
            result = poll_queued_task(args.queue, args.task_id, args.download_dir, args.archive_root)
        elif args.command == "complete-manual":
            result = complete_manual_task(args.queue, args.task_id, args.video, args.archive_root)
        else:
            result = complete_manual_batch(args.queue, args.manifest, args.media_root, args.archive_root)
    except Exception as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"status": result.get("task", {}).get("status", result.get("status")), **result}, ensure_ascii=False, indent=2))
    return 1 if result.get("status") in {"PARTIAL", "ERROR"} else 0


if __name__ == "__main__":
    raise SystemExit(main())
