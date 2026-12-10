#!/usr/bin/env python3
"""Safely dispatch queued shot tasks; live generation requires an explicit opt-in."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from tools.video_task_queue import QueueError, _read, transition_task
from tools.video_generation_router import dispatch_request
from tools.media_archive import archive_video
from tools.shot_media_acceptance import evaluate_shot_media, write_acceptance_report


class WorkerError(RuntimeError):
    pass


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
    if platform in {"jimeng_visual", "volcengine_ark"} and not allow_live_submit:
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
    return {"task": updated, "dispatch_record": str(record_path), "provider_call_allowed": platform in {"jimeng_visual", "volcengine_ark"}}



def poll_queued_task(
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
    else:
        raise WorkerError("only direct Jimeng and Ark provider tasks support API polling")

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
    archived = archive_video(
        downloaded, archive_root, task["project_id"], task["shot_id"],
        task["platform"], provider_task_id,
    )
    acceptance = evaluate_shot_media(task["request"], archived)
    acceptance_path = write_acceptance_report(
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


def complete_manual_task(
    queue_path: Path,
    task_id: str,
    video_path: Path,
    archive_root: Path,
) -> dict[str, Any]:
    """Archive a user-supplied Muse/LibTV result and close its manual queue item."""
    data = _read(queue_path)
    task = next((item for item in data["tasks"] if item["task_id"] == task_id), None)
    if task is None:
        raise WorkerError(f"unknown task_id: {task_id}")
    if task["status"] != "MANUAL_HANDOFF":
        raise WorkerError(f"task must be MANUAL_HANDOFF, not {task['status']}")
    if task["platform"] not in {"muse", "libtv"}:
        raise WorkerError("manual completion is only for Muse and LibTV handoff tasks")
    archived = archive_video(
        video_path, archive_root, task["project_id"], task["shot_id"], task["platform"], None
    )
    acceptance = evaluate_shot_media(task["request"], archived)
    acceptance_path = write_acceptance_report(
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



def complete_manual_batch(
    queue_path: Path,
    manifest_path: Path,
    media_root: Path,
    archive_root: Path,
) -> dict[str, Any]:
    """Preflight and archive a manifest of actual Muse/LibTV files, continuing per-shot after runtime errors."""
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise WorkerError("batch manifest must be an existing regular file, not a symlink")
    if media_root.is_symlink() or not media_root.is_dir():
        raise WorkerError("media_root must be an existing directory, not a symlink")
    root = media_root.resolve()
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise WorkerError(f"cannot read batch manifest: {type(exc).__name__}") from exc
    if not isinstance(manifest, dict) or manifest.get("schema_version") != "1.0.0":
        raise WorkerError("batch manifest schema_version must be 1.0.0")
    entries = manifest.get("entries")
    if not isinstance(entries, list) or not entries:
        raise WorkerError("batch manifest entries must be a non-empty array")

    queue = _read(queue_path)
    by_id = {item["task_id"]: item for item in queue["tasks"]}
    prepared: list[tuple[str, Path]] = []
    seen_tasks: set[str] = set()
    seen_files: set[Path] = set()
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict) or set(entry) != {"task_id", "video_file"}:
            raise WorkerError(f"entry #{index} must contain exactly task_id and video_file")
        task_id, video_file = entry["task_id"], entry["video_file"]
        if not isinstance(task_id, str) or not task_id or task_id in seen_tasks:
            raise WorkerError(f"entry #{index} has a missing or duplicate task_id")
        seen_tasks.add(task_id)
        task = by_id.get(task_id)
        if task is None:
            raise WorkerError(f"entry #{index} references unknown task_id: {task_id}")
        if task["status"] != "MANUAL_HANDOFF" or task["platform"] not in {"muse", "libtv"}:
            raise WorkerError(f"entry #{index} task must be a Muse/LibTV MANUAL_HANDOFF: {task_id}")
        if not isinstance(video_file, str) or not video_file:
            raise WorkerError(f"entry #{index} video_file must be a non-empty relative path")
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
            raise WorkerError(f"entry #{index} reuses a video file already assigned to another shot")
        seen_files.add(resolved)
        prepared.append((task_id, resolved))

    results = []
    for task_id, video_path in prepared:
        try:
            result = complete_manual_task(queue_path, task_id, video_path, archive_root)
            results.append({
                "task_id": task_id,
                "status": result["task"]["status"],
                "media_archived": result["media_archived"],
                "archive": result["archive"],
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
    complete = sub.add_parser("complete-manual", help="Archive an actual Muse/LibTV result file and mark the handoff complete")
    complete.add_argument("--queue", required=True, type=Path)
    complete.add_argument("--task-id", required=True)
    complete.add_argument("--video", required=True, type=Path)
    complete.add_argument("--archive-root", required=True, type=Path)
    batch = sub.add_parser("complete-manual-batch", help="Archive multiple actual Muse/LibTV result files from a mapping manifest")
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
