"""Query one existing Kling async task by exact ID; never creates or retries tasks."""
from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from tools.m04_submit_task import MAX_RESPONSE_BYTES, NoRedirectHandler
from tools.m04_task_result import TaskResultError, parse_task_query_response


API_BASE = "https://api-singapore.klingai.com"


class KlingTaskQueryError(RuntimeError):
    pass


def fetch_kling_task_response(task_id: str, api_key: str, timeout_seconds: int = 30) -> tuple[int, bytes]:
    if not isinstance(task_id, str) or not task_id.strip():
        raise KlingTaskQueryError("task_id must be a non-empty exact Kling task ID")
    if not isinstance(api_key, str) or not api_key.strip():
        raise KlingTaskQueryError("KLING_API_KEY is not configured")
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or not 1 <= timeout_seconds <= 300:
        raise KlingTaskQueryError("timeout_seconds must be an integer from 1 through 300")
    query = urllib.parse.urlencode({"task_ids": task_id})
    url = f"{API_BASE}/tasks?{query}"
    request = urllib.request.Request(
        url,
        headers={
            "Authorization": "Bearer " + api_key.strip(),
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="GET",
    )
    opener = urllib.request.build_opener(NoRedirectHandler())
    try:
        with opener.open(request, timeout=timeout_seconds) as response:
            status = int(response.status)
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        status = int(exc.code)
        raw = exc.read(MAX_RESPONSE_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise KlingTaskQueryError(f"task query transport failed; no task was created: {exc}") from exc
    if len(raw) > MAX_RESPONSE_BYTES:
        raise KlingTaskQueryError("Kling task query response exceeded 1 MiB safety limit")
    return status, raw


def parse_kling_task_response(raw_response: bytes, expected_task_id: str) -> dict[str, Any]:
    try:
        response = json.loads(raw_response.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise KlingTaskQueryError("Kling task query response is not valid UTF-8 JSON") from exc
    if not isinstance(response, dict):
        raise KlingTaskQueryError("Kling task query response root must be an object")
    try:
        return parse_task_query_response(response, expected_task_id=expected_task_id)
    except TaskResultError as exc:
        raise KlingTaskQueryError(str(exc)) from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--raw-response", required=True, type=Path)
    parser.add_argument("--output-report", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.raw_response.resolve() == args.output_report.resolve():
            raise KlingTaskQueryError("raw response and parsed report paths must differ")
        if args.raw_response.exists() or args.output_report.exists():
            raise KlingTaskQueryError("raw response or report already exists; choose new paths to preserve evidence")
        api_key = os.environ.get("KLING_API_KEY", "")
        status, raw = fetch_kling_task_response(args.task_id, api_key)
        args.raw_response.parent.mkdir(parents=True, exist_ok=True)
        args.raw_response.write_bytes(raw)
        if not 200 <= status < 300:
            raise KlingTaskQueryError(f"Kling task query returned HTTP {status}; raw response was preserved")
        report = parse_kling_task_response(raw, args.task_id)
        errors = __import__("tools.validate_artifact", fromlist=["validate"]).validate("kling_task_result", report)
        if errors:
            raise KlingTaskQueryError("task result report schema invalid: " + "; ".join(errors))
        args.output_report.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output_report.with_name(args.output_report.name + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output_report)
    except (OSError, KlingTaskQueryError, ValueError) as exc:
        print(json.dumps({"status": "BLOCKED", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "task_id": report["task_id"],
        "task_status": report["task_status"],
        "generation_status": report["generation_status"],
        "video_output_count": len(report["video_outputs"]),
        "raw_response": str(args.raw_response),
        "report": str(args.output_report),
    }, ensure_ascii=False, indent=2))
    return 0 if report["generation_status"] == "GENERATED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
