"""Parse a real Kling async task query response into a strict evidence report."""
from __future__ import annotations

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
    if status not in {"submitted", "processing", "succeeded", "failed"}:
        raise TaskResultError(f"unknown Kling task status: {status!r}")
    message = task.get("message", "")
    if not isinstance(message, str):
        raise TaskResultError("task message must be a string")
    outputs = task.get("outputs", [])
    if not isinstance(outputs, list):
        raise TaskResultError("task outputs must be an array")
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
