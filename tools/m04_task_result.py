"""Parse a real Kling async task query response into a strict evidence report."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse

from tools.validate_artifact import validate


class TaskResultError(ValueError):
    pass


def parse_task_query_response(response: Mapping[str, Any], *, expected_task_id: str) -> dict[str, Any]:
    if not isinstance(expected_task_id, str) or not expected_task_id.strip():
        raise TaskResultError("expected_task_id must be a non-empty exact provider task ID")
    if response.get("code") != 0:
        raise TaskResultError(f"Kling query response code is not 0: {response.get('code')!r}")
    data = response.get("data")
    if not isinstance(data, list):
        raise TaskResultError("Kling GET /tasks response data must be an array")
    matches = [item for item in data if isinstance(item, Mapping) and item.get("id") == expected_task_id]
    if len(matches) != 1:
        raise TaskResultError(f"expected exactly one task matching {expected_task_id!r}; found {len(matches)}")
    task = matches[0]
    status = task.get("status")
    if not isinstance(status, str) or status not in {"submitted", "processing", "succeeded", "failed"}:
        raise TaskResultError(f"unknown Kling task status: {status!r}")
    message = task.get("message", "")
    if not isinstance(message, str):
        raise TaskResultError("task message must be a string")
    outputs = task.get("outputs", [])
    if not isinstance(outputs, list):
        raise TaskResultError("task outputs must be an array")
    usage_raw = task.get("usage")
    if usage_raw is not None and not isinstance(usage_raw, Mapping):
        raise TaskResultError("Kling task usage must be an object when present")
    billing_raw = task.get("billing", [])
    if not isinstance(billing_raw, list) or any(not isinstance(item, Mapping) for item in billing_raw):
        raise TaskResultError("Kling task billing must be an array of objects when present")
    video_outputs = [item for item in outputs if isinstance(item, Mapping) and item.get("type") == "video"]
    if status == "succeeded":
        if not video_outputs:
            raise TaskResultError("succeeded task has no video output")
        normalized_outputs = []
        for index, output in enumerate(video_outputs):
            output_id, url, duration = output.get("id"), output.get("url"), output.get("duration")
            if not isinstance(output_id, str) or not output_id.strip():
                raise TaskResultError(f"video output {index} has no provider video ID")
            if not isinstance(url, str) or urlparse(url).scheme != "https" or not urlparse(url).netloc:
                raise TaskResultError(f"video output {index} has no HTTPS result URL")
            if not isinstance(duration, str) or not duration.strip():
                raise TaskResultError(f"video output {index} has no actual duration string")
            normalized_outputs.append({
                "provider_video_id": output_id,
                "url": url,
                "duration_seconds": duration,
                "watermark_url": output.get("watermark_url"),
            })
    else:
        if video_outputs:
            raise TaskResultError(f"non-succeeded task status {status!r} must not be treated as a completed video")
        normalized_outputs = []
    report = {
        "result_version": "1.0.0",
        "provider": "Kling",
        "task_id": expected_task_id,
        "task_status": status,
        "task_message": message,
        "request_id": response.get("request_id"),
        "create_time_ms": task.get("create_time"),
        "update_time_ms": task.get("update_time"),
        "video_outputs": normalized_outputs,
        "usage": None if usage_raw is None else dict(usage_raw),
        "usage_status": "AVAILABLE" if usage_raw is not None else "NOT_RETURNED",
        "billing": [dict(item) for item in billing_raw],
        "billing_status": "AVAILABLE" if billing_raw else "NOT_RETURNED",
        "generation_status": {
            "submitted": "PENDING",
            "processing": "PENDING",
            "succeeded": "GENERATED",
            "failed": "FAILED",
        }[status],
        "media_technical_qc_status": "NOT_RUN",
        "visual_continuity_review_status": "NOT_RUN",
        "review_boundary": "Provider task status only. GENERATED means Kling reports success; it does not mean the downloaded file passed technical QC or visual/continuity review.",
    }
    errors = validate("kling_task_result", report)
    if errors:
        raise TaskResultError("task result schema validation failed: " + "; ".join(errors))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--response", required=True, type=Path, help="Saved raw JSON response from Kling GET /tasks")
    parser.add_argument("--task-id", required=True, help="Exact provider data.id returned when the task was created")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        response = json.loads(args.response.read_text(encoding="utf-8"))
        if not isinstance(response, dict):
            raise TaskResultError("Kling query response root must be an object")
        report = parse_task_query_response(response, expected_task_id=args.task_id)
        errors = validate("kling_task_result", report)
        if errors:
            raise TaskResultError("task result report validation failed: " + "; ".join(errors))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)
    except (OSError, json.JSONDecodeError, TaskResultError) as exc:
        print(json.dumps({"status": "BLOCKED", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": report["generation_status"],
        "task_id": report["task_id"],
        "video_output_count": len(report["video_outputs"]),
        "technical_qc": report["media_technical_qc_status"],
        "visual_continuity_review": report["visual_continuity_review_status"],
        "output": str(args.output),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
