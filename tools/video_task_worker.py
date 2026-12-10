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
    transition_task(queue_path, task_id, "SUBMITTING", note="Dispatch started by explicit worker command.")
    try:
        record = dispatch_request(task["request"], record_path, repo_root=repo_root) if repo_root else dispatch_request(task["request"], record_path)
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    dispatch = sub.add_parser("dispatch")
    dispatch.add_argument("--queue", required=True, type=Path)
    dispatch.add_argument("--task-id", required=True)
    dispatch.add_argument("--output-dir", required=True, type=Path)
    dispatch.add_argument("--allow-live-submit", action="store_true")
    args = parser.parse_args()
    try:
        result = dispatch_queued_task(
            args.queue, args.task_id, args.output_dir,
            allow_live_submit=args.allow_live_submit,
        )
    except (OSError, ValueError, QueueError, WorkerError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({"status": result["task"]["status"], **result}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
