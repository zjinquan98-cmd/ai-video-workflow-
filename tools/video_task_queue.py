#!/usr/bin/env python3
"""Persistent, provider-neutral per-shot video task queue.

This queue is a state ledger. It never submits paid provider requests itself.
Use video_generation_router.py only after explicitly deciding to make a live call.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.video_generation_router import validate_request, VideoRoutingError

QUEUE_VERSION = "1.0.0"
STATES = {"PENDING", "SUBMITTING", "SUBMITTED", "RUNNING", "MANUAL_HANDOFF", "SUCCEEDED", "FAILED"}
TRANSITIONS = {
    "PENDING": {"SUBMITTING"},
    "SUBMITTING": {"SUBMITTED", "MANUAL_HANDOFF", "FAILED"},
    "SUBMITTED": {"RUNNING", "SUCCEEDED", "FAILED"},
    "RUNNING": {"SUCCEEDED", "FAILED"},
    "MANUAL_HANDOFF": {"SUCCEEDED", "FAILED"},
    "FAILED": {"PENDING"},
    "SUCCEEDED": set(),
}


class QueueError(RuntimeError):
    pass


def _path_has_symlink_component(path: Path) -> bool:
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if current.is_symlink():
            return True
    return False


def _ensure_safe_queue_path(path: Path, label: str = "queue path") -> None:
    if _path_has_symlink_component(path):
        raise QueueError(f"{label} must not be a symlink or traverse symlinked parents: {path}")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()



@contextmanager
def _queue_lock(path: Path):
    """Acquire a short-lived inter-process lock; stale locks require operator reconciliation."""
    _ensure_safe_queue_path(path)
    lock_path = path.with_name(path.name + ".lock")
    _ensure_safe_queue_path(lock_path, "queue lock path")
    deadline = time.monotonic() + 2.0
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    while True:
        try:
            fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | nofollow, 0o600)
            lock_identity = os.fstat(fd)
            break
        except FileExistsError as exc:
            if time.monotonic() >= deadline:
                raise QueueError(
                    f"queue is locked by another operation: {lock_path}; "
                    "inspect and reconcile any stale lock before removing it"
                ) from exc
            time.sleep(0.01)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"pid": os.getpid(), "created_at_utc": _now()}, handle)
            handle.write("\\n")
        yield
    finally:
        try:
            current = lock_path.lstat()
            if (current.st_dev, current.st_ino) == (lock_identity.st_dev, lock_identity.st_ino):
                lock_path.unlink()
        except FileNotFoundError:
            pass

def _read(path: Path) -> dict[str, Any]:
    _ensure_safe_queue_path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise QueueError(f"cannot read queue file: {type(exc).__name__}") from exc
    if not isinstance(data, dict):
        raise QueueError("unsupported or malformed queue file")
    if data.get("queue_version") != QUEUE_VERSION or not isinstance(data.get("tasks"), list):
        raise QueueError("unsupported or malformed queue file")
    if (not isinstance(data.get("task_count"), int) or isinstance(data.get("task_count"), bool)
            or data["task_count"] != len(data["tasks"])):
        raise QueueError("malformed queue file: task_count does not match tasks")
    if not isinstance(data.get("created_at_utc"), str) or not isinstance(data.get("updated_at_utc"), str):
        raise QueueError("malformed queue file: missing queue timestamps")
    seen_task_ids: set[str] = set()
    required_task_fields = {
        "task_id", "project_id", "shot_id", "platform", "status", "attempts",
        "max_attempts", "retryable", "request", "provider_task_id",
        "result_path", "error", "history",
    }
    for index, task in enumerate(data["tasks"], start=1):
        if not isinstance(task, dict) or not required_task_fields.issubset(task):
            raise QueueError(f"malformed queue task #{index}: expected a task object with required fields")
        task_id = task["task_id"]
        if not isinstance(task_id, str) or not task_id or task_id in seen_task_ids:
            raise QueueError(f"malformed queue task #{index}: task_id must be a unique non-empty string")
        seen_task_ids.add(task_id)
        if (not isinstance(task["project_id"], str) or not task["project_id"]
                or not isinstance(task["shot_id"], str) or not task["shot_id"]
                or not isinstance(task["platform"], str) or not isinstance(task["status"], str)
                or task["status"] not in STATES
                or task_id != f"{task['project_id']}::{task['shot_id']}"
                or not isinstance(task["attempts"], int) or isinstance(task["attempts"], bool)
                or task["attempts"] < 0
                or not isinstance(task["max_attempts"], int) or isinstance(task["max_attempts"], bool)
                or task["max_attempts"] < 1 or task["attempts"] > task["max_attempts"]
                or not isinstance(task["retryable"], bool)
                or not isinstance(task["request"], dict)
                or not isinstance(task["history"], list)
                or (task["provider_task_id"] is not None and
                    (not isinstance(task["provider_task_id"], str) or not task["provider_task_id"]))
                or (task["result_path"] is not None and not isinstance(task["result_path"], str))
                or (task["error"] is not None and not isinstance(task["error"], str))
                or ("dispatch_record_path" in task and task["dispatch_record_path"] is not None
                    and not isinstance(task["dispatch_record_path"], str))):
            raise QueueError(f"malformed queue task #{index}: invalid task field types or values")
        try:
            validate_request(task["request"])
        except VideoRoutingError as exc:
            raise QueueError(f"malformed queue task #{index}: invalid embedded request: {exc}") from exc
        request = task["request"]
        if (request["project_id"] != task["project_id"] or request["shot_id"] != task["shot_id"]
                or request["platform"] != task["platform"]):
            raise QueueError(f"malformed queue task #{index}: request identity does not match task identity")
        if task["retryable"] and (task["status"] != "FAILED" or task["provider_task_id"] is not None):
            raise QueueError(f"malformed queue task #{index}: retryable failure has an ambiguous provider state")
        if task["status"] in {"SUBMITTED", "RUNNING"} and not task["provider_task_id"]:
            raise QueueError(f"malformed queue task #{index}: provider task ID is required in {task['status']}")
        if not task["history"]:
            raise QueueError(f"malformed queue task #{index}: history must not be empty")
        history_statuses: list[str] = []
        for history_index, event in enumerate(task["history"], start=1):
            if (not isinstance(event, dict) or not isinstance(event.get("status"), str)
                    or event["status"] not in STATES or not isinstance(event.get("at_utc"), str)
                    or not isinstance(event.get("note"), str)):
                raise QueueError(
                    f"malformed queue task #{index}: invalid history event #{history_index}"
                )
            history_statuses.append(event["status"])
        if history_statuses[0] != "PENDING" or history_statuses[-1] != task["status"]:
            raise QueueError(f"malformed queue task #{index}: history does not match task status")
        for previous, current in zip(history_statuses, history_statuses[1:]):
            if current not in TRANSITIONS[previous]:
                raise QueueError(f"malformed queue task #{index}: impossible history transition {previous} -> {current}")
    return data


def _write(path: Path, data: dict[str, Any]) -> None:
    _ensure_safe_queue_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _ensure_safe_queue_path(path)
    fd, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        Path(name).replace(path)
    finally:
        if Path(name).exists():
            Path(name).unlink()


def create_queue(path: Path, requests: list[dict[str, Any]], max_attempts: int = 2) -> dict[str, Any]:
    # Serialize first-time creation too: checking exists() before taking the lock
    # allowed two creators to race and the later atomic replace to overwrite the queue.
    with _queue_lock(path):
        _ensure_safe_queue_path(path)
        if path.exists():
            raise QueueError(f"queue already exists: {path}")
        if not requests:
            raise QueueError("at least one shot request is required")
        if not isinstance(max_attempts, int) or isinstance(max_attempts, bool) or max_attempts < 1 or max_attempts > 10:
            raise QueueError("max_attempts must be an integer from 1 to 10")
        tasks = []
        seen: set[tuple[str, str]] = set()
        for request in requests:
            try:
                validate_request(request)
            except VideoRoutingError as exc:
                raise QueueError(f"invalid shot request: {exc}") from exc
            key = (request["project_id"], request["shot_id"])
            if key in seen:
                raise QueueError(f"duplicate project/shot pair: {key[0]}/{key[1]}")
            seen.add(key)
            tasks.append({
                "task_id": f"{request['project_id']}::{request['shot_id']}",
                "project_id": request["project_id"],
                "shot_id": request["shot_id"],
                "platform": request["platform"],
                "status": "PENDING",
                "attempts": 0,
                "max_attempts": max_attempts,
                "retryable": False,
                "request": request,
                "provider_task_id": None,
                "result_path": None,
                "error": None,
                "history": [{"status": "PENDING", "at_utc": _now(), "note": "Queued; no provider call made."}],
            })
        data = {"queue_version": QUEUE_VERSION, "created_at_utc": _now(), "updated_at_utc": _now(),
                "task_count": len(tasks), "tasks": tasks}
        _write(path, data)
        return data

def transition_task(
    path: Path, task_id: str, new_status: str, *, note: str = "",
    provider_task_id: str | None = None, result_path: str | None = None,
    retryable: bool = False, dispatch_record_path: str | None = None,
    expected_status: str | None = None,
) -> dict[str, Any]:
    with _queue_lock(path):
        data = _read(path)
        task = next((item for item in data["tasks"] if item["task_id"] == task_id), None)
        if task is None:
            raise QueueError(f"unknown task_id: {task_id}")
        old = task["status"]
        if expected_status is not None and old != expected_status:
            raise QueueError(f"task claim conflict: expected {expected_status}, found {old}")
        if new_status not in TRANSITIONS.get(old, set()):
            raise QueueError(f"invalid task transition: {old} -> {new_status}")
        if old == "PENDING" and new_status == "SUBMITTING":
            if task["attempts"] >= task["max_attempts"]:
                raise QueueError("maximum attempts reached")
            task["attempts"] += 1
        if new_status == "SUBMITTED" and not provider_task_id:
            raise QueueError("SUBMITTED requires a provider_task_id")
        if new_status == "SUCCEEDED":
            if not result_path:
                raise QueueError("SUCCEEDED requires a verified result_path")
            result_file = Path(result_path)
            if not result_file.is_file() or result_file.is_symlink():
                raise QueueError("SUCCEEDED result_path must point to an existing regular media file")
        if new_status == "FAILED" and retryable and old != "SUBMITTING":
            raise QueueError("retryable may only be asserted for a failure before provider submission")
        task.update({"status": new_status, "retryable": bool(retryable) if new_status == "FAILED" else False,
                     "provider_task_id": provider_task_id or task.get("provider_task_id"),
                     "result_path": result_path or task.get("result_path"),
                     "dispatch_record_path": dispatch_record_path or task.get("dispatch_record_path"),
                     "error": note if new_status == "FAILED" else None})
        task["history"].append({"status": new_status, "at_utc": _now(), "note": note})
        data["updated_at_utc"] = _now()
        _write(path, data)
        return task


def retry_task(path: Path, task_id: str, *, confirm_no_provider_task: bool = False) -> dict[str, Any]:
    if confirm_no_provider_task is not True:
        raise QueueError("retry requires explicit confirmation that no provider task was created")
    with _queue_lock(path):
        data = _read(path)
        task = next((item for item in data["tasks"] if item["task_id"] == task_id), None)
        if task is None:
            raise QueueError(f"unknown task_id: {task_id}")
        if task["status"] != "FAILED" or not task["retryable"]:
            raise QueueError("only confirmed pre-submission failures may be retried")
        if task["attempts"] >= task["max_attempts"]:
            raise QueueError("maximum attempts reached")
        task["status"] = "PENDING"
        task["retryable"] = False
        task["error"] = None
        task["history"].append({"status": "PENDING", "at_utc": _now(),
                                "note": "Explicit retry after confirming no provider task exists."})
        data["updated_at_utc"] = _now()
        _write(path, data)
        return task


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("--requests", required=True, type=Path)
    create.add_argument("--queue", required=True, type=Path)
    create.add_argument("--max-attempts", type=int, default=2)
    show = sub.add_parser("show")
    show.add_argument("--queue", required=True, type=Path)
    transition = sub.add_parser("transition")
    transition.add_argument("--queue", required=True, type=Path)
    transition.add_argument("--task-id", required=True)
    transition.add_argument("--status", required=True, choices=sorted(STATES))
    transition.add_argument("--note", default="")
    transition.add_argument("--provider-task-id")
    transition.add_argument("--result-path")
    transition.add_argument("--retryable", action="store_true")
    retry = sub.add_parser("retry")
    retry.add_argument("--queue", required=True, type=Path)
    retry.add_argument("--task-id", required=True)
    retry.add_argument("--confirm-no-provider-task", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "create":
            requests = json.loads(args.requests.read_text(encoding="utf-8"))
            if not isinstance(requests, list):
                raise QueueError("requests file must contain a JSON array")
            data = create_queue(args.queue, requests, args.max_attempts)
        elif args.command == "show":
            data = _read(args.queue)
        elif args.command == "transition":
            task = transition_task(args.queue, args.task_id, args.status, note=args.note,
                                   provider_task_id=args.provider_task_id, result_path=args.result_path,
                                   retryable=args.retryable)
            data = {"updated_task": task}
        else:
            task = retry_task(args.queue, args.task_id,
                              confirm_no_provider_task=args.confirm_no_provider_task)
            data = {"updated_task": task}
    except (QueueError, OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
