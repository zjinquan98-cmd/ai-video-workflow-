#!/usr/bin/env python3
"""Volcengine Ark asynchronous video-generation adapter (Seedance/即梦-compatible).

This adapter uses the documented Ark task API. It does not automate the consumer
即梦 website/app and does not claim compatibility with every Jimeng model SKU.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen
from typing import Any

DEFAULT_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"
TERMINAL = {"succeeded", "failed", "cancelled", "expired"}
SAFE_TASK_ID = re.compile(r"^[A-Za-z0-9._-]{1,200}$")


class VideoAdapterError(RuntimeError):
    pass


def load_config(environ: dict[str, str] | None = None) -> dict[str, Any]:
    env = os.environ if environ is None else environ
    key = env.get("VOLCENGINE_ARK_API_KEY", "").strip()
    model = env.get("VOLCENGINE_VIDEO_MODEL", "").strip()
    base = env.get("VOLCENGINE_ARK_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")
    if not key or key.lower() in {"replace-with-your-key", "your-api-key"}:
        raise VideoAdapterError("VOLCENGINE_ARK_API_KEY is missing or still a placeholder")
    if not model or model.lower() in {"replace-with-model-id", "your-model-id"}:
        raise VideoAdapterError("VOLCENGINE_VIDEO_MODEL is missing or still a placeholder")
    parsed = urlparse(base)
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"}
    ):
        raise VideoAdapterError("VOLCENGINE_ARK_BASE_URL must use HTTPS (HTTP only for localhost tests)")
    if not parsed.netloc:
        raise VideoAdapterError("VOLCENGINE_ARK_BASE_URL is invalid")
    try:
        timeout = int(env.get("VOLCENGINE_TIMEOUT_SECONDS", "60"))
    except ValueError as exc:
        raise VideoAdapterError("VOLCENGINE_TIMEOUT_SECONDS must be an integer") from exc
    if timeout <= 0:
        raise VideoAdapterError("VOLCENGINE_TIMEOUT_SECONDS must be positive")
    return {"api_key": key, "model": model, "base_url": base, "base_host": parsed.hostname, "timeout": timeout}


def sanitized_config(environ: dict[str, str] | None = None) -> dict[str, Any]:
    cfg = load_config(environ)
    return {
        "provider": "volcengine-ark",
        "api_key_present": True,
        "api_key_display": "REDACTED",
        "base_url": cfg["base_url"],
        "model": cfg["model"],
        "timeout_seconds": cfg["timeout"],
        "network_request_performed": False,
    }


def _request(method: str, url: str, config: dict[str, Any], body: dict[str, Any] | None = None) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {config['api_key']}", "Content-Type": "application/json"}
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=config["timeout"]) as response:
            raw = response.read()
    except HTTPError as exc:
        # Do not echo provider response bodies: they may contain sensitive diagnostics.
        raise VideoAdapterError(f"Volcengine Ark returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError) as exc:
        raise VideoAdapterError(f"Volcengine Ark {method} request failed: {type(exc).__name__}") from exc
    try:
        result = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VideoAdapterError("Volcengine Ark returned invalid JSON") from exc
    if not isinstance(result, dict):
        raise VideoAdapterError("Volcengine Ark response must be a JSON object")
    return result


def submit_video(prompt: str, options: dict[str, Any] | None = None, environ: dict[str, str] | None = None, *, allow_live_submit: bool = False) -> dict[str, Any]:
    if not allow_live_submit:
        raise VideoAdapterError("paid video submission is disabled; explicitly pass allow_live_submit=True after confirming model access and cost")
    if not isinstance(prompt, str) or not prompt.strip():
        raise VideoAdapterError("prompt must be a non-empty string")
    cfg = load_config(environ)
    body: dict[str, Any] = {
        "model": cfg["model"],
        "content": [{"type": "text", "text": prompt.strip()}],
    }
    if options is not None:
        if not isinstance(options, dict):
            raise VideoAdapterError("options must be a JSON object")
        allowed = {"ratio", "duration", "resolution", "generate_audio", "seed", "return_last_frame"}
        unknown = set(options) - allowed
        if unknown:
            raise VideoAdapterError("unsupported request option(s): " + ", ".join(sorted(unknown)))
        if "ratio" in options and (not isinstance(options["ratio"], str) or not options["ratio"].strip()):
            raise VideoAdapterError("ratio must be a non-empty string")
        if "duration" in options and (not isinstance(options["duration"], int) or isinstance(options["duration"], bool) or options["duration"] <= 0):
            raise VideoAdapterError("duration must be a positive integer")
        if "resolution" in options and (not isinstance(options["resolution"], str) or not options["resolution"].strip()):
            raise VideoAdapterError("resolution must be a non-empty string")
        if "generate_audio" in options and not isinstance(options["generate_audio"], bool):
            raise VideoAdapterError("generate_audio must be a boolean")
        if "seed" in options and (not isinstance(options["seed"], int) or isinstance(options["seed"], bool) or not -1 <= options["seed"] <= 2**64 - 1):
            raise VideoAdapterError("seed must be -1 or an unsigned 64-bit integer")
        if "return_last_frame" in options and not isinstance(options["return_last_frame"], bool):
            raise VideoAdapterError("return_last_frame must be a boolean")
        body.update(options)
    result = _request("POST", cfg["base_url"] + "/contents/generations/tasks", cfg, body)
    task_id = result.get("id")
    if not isinstance(task_id, str) or not task_id:
        raise VideoAdapterError("submit response did not include a task id")
    return {
        "platform": "volcengine-ark",
        "provider_task_id": task_id,
        "status": "SUBMITTED",
        "model": result.get("model", cfg["model"]),
        "provider_response": result,
        "warning": "Task submission is not proof of generation success; poll the task and inspect the downloaded media.",
    }


def query_video(task_id: str, environ: dict[str, str] | None = None) -> dict[str, Any]:
    if not isinstance(task_id, str) or not SAFE_TASK_ID.fullmatch(task_id):
        raise VideoAdapterError("task_id contains unsupported characters")
    cfg = load_config(environ)
    raw = _request("GET", cfg["base_url"] + "/contents/generations/tasks/" + quote(task_id, safe=""), cfg)
    status = str(raw.get("status", "unknown")).lower()
    mapping = {
        "queued": "QUEUED", "running": "RUNNING", "succeeded": "SUCCEEDED",
        "failed": "FAILED", "cancelled": "FAILED", "expired": "FAILED",
    }
    content = raw.get("content") if isinstance(raw.get("content"), dict) else {}
    return {
        "platform": "volcengine-ark",
        "provider_task_id": raw.get("id", task_id),
        "status": mapping.get(status, "UNKNOWN"),
        "provider_status": status,
        "model": raw.get("model", cfg["model"]),
        "video_url": content.get("video_url"),
        "last_frame_url": content.get("last_frame_url"),
        "duration": raw.get("duration"),
        "resolution": raw.get("resolution"),
        "ratio": raw.get("ratio"),
        "usage": raw.get("usage", {}),
        "error": raw.get("error"),
        "provider_response": raw,
    }


def wait_video(
    task_id: str,
    poll_interval_seconds: float = 10.0,
    max_wait_seconds: float = 900.0,
    environ: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Poll an asynchronous task until terminal status or local wait deadline."""
    if poll_interval_seconds <= 0 or max_wait_seconds <= 0:
        raise VideoAdapterError("poll interval and max wait must be positive")
    deadline = time.monotonic() + max_wait_seconds
    while True:
        result = query_video(task_id, environ)
        if result["status"] in {"SUCCEEDED", "FAILED"}:
            return result
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            result["wait_timed_out"] = True
            result["warning"] = "Local polling deadline reached; provider task may still be running."
            return result
        time.sleep(min(poll_interval_seconds, remaining))


def download_video(video_url: str, destination: Path, environ: dict[str, str] | None = None) -> dict[str, Any]:
    cfg = load_config(environ)
    parsed = urlparse(video_url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise VideoAdapterError("video_url must be an absolute HTTPS URL")
    if destination.exists():
        raise VideoAdapterError(f"destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    # The result URL is a provider-issued, time-limited URL. Never forward the
    # Ark bearer token to the media host (which may be a separate TOS domain).
    req = Request(video_url)
    temp = destination.with_name(destination.name + ".part")
    import hashlib
    digest = hashlib.sha256()
    total = 0
    max_bytes = 500 * 1024 * 1024
    try:
        with urlopen(req, timeout=cfg["timeout"]) as response, temp.open("xb") as handle:
            declared = response.headers.get("Content-Length")
            if declared and int(declared) > max_bytes:
                raise VideoAdapterError("video exceeds 500 MiB download limit")
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise VideoAdapterError("video exceeds 500 MiB download limit")
                digest.update(chunk)
                handle.write(chunk)
        if total == 0:
            raise VideoAdapterError("downloaded video is empty")
        # Atomic write; do not overwrite an existing destination.
        temp.replace(destination)
    except (HTTPError, URLError, TimeoutError) as exc:
        raise VideoAdapterError(f"video download failed: {type(exc).__name__}") from exc
    finally:
        if temp.exists():
            temp.unlink()
    return {"path": str(destination), "size_bytes": total, "sha256": digest.hexdigest()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check-config")
    submit = sub.add_parser("submit")
    submit.add_argument("--prompt-file", required=True, type=Path)
    submit.add_argument("--options-json", type=Path)
    submit.add_argument("--allow-live-submit", action="store_true", help="explicitly authorize a potentially billable provider submission")
    status = sub.add_parser("status")
    status.add_argument("--task-id", required=True)
    wait = sub.add_parser("wait")
    wait.add_argument("--task-id", required=True)
    wait.add_argument("--poll-interval", type=float, default=10.0)
    wait.add_argument("--max-wait", type=float, default=900.0)
    download = sub.add_parser("download")
    download.add_argument("--video-url", required=True)
    download.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        if args.command == "check-config":
            result = sanitized_config()
        elif args.command == "submit":
            options = json.loads(args.options_json.read_text(encoding="utf-8")) if args.options_json else None
            result = submit_video(args.prompt_file.read_text(encoding="utf-8"), options, allow_live_submit=args.allow_live_submit)
        elif args.command == "status":
            result = query_video(args.task_id)
        elif args.command == "wait":
            result = wait_video(args.task_id, args.poll_interval, args.max_wait)
        else:
            result = download_video(args.video_url, args.output)
    except (OSError, json.JSONDecodeError, VideoAdapterError, ValueError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
