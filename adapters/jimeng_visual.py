#!/usr/bin/env python3
"""Official Volcengine Visual SDK adapter for 即梦 asynchronous video tasks.

Uses AK/SK signing through the official volcengine-python-sdk. This is separate
from the Ark Bearer-token adapter in volcengine_video.py.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable

DEFAULT_REQ_KEY = ""
ASPECT_RATIOS = {"16:9", "4:3", "1:1", "3:4", "9:16", "21:9"}


class JimengAdapterError(RuntimeError):
    pass


def load_config(environ: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ if environ is None else environ
    ak = env.get("VOLCENGINE_ACCESS_KEY", "").strip()
    sk = env.get("VOLCENGINE_SECRET_KEY", "").strip()
    req_key = env.get("JIMENG_VIDEO_REQ_KEY", DEFAULT_REQ_KEY).strip()
    if not ak or ak.lower() in {"replace-with-your-access-key", "your-ak"}:
        raise JimengAdapterError("VOLCENGINE_ACCESS_KEY is missing or still a placeholder")
    if not sk or sk.lower() in {"replace-with-your-secret-key", "your-sk"}:
        raise JimengAdapterError("VOLCENGINE_SECRET_KEY is missing or still a placeholder")
    if not req_key or req_key.lower() in {"replace-with-enabled-req-key", "your-req-key"}:
        raise JimengAdapterError("JIMENG_VIDEO_REQ_KEY must explicitly match a currently enabled product in the Volcengine console")
    return {"ak": ak, "sk": sk, "req_key": req_key}


def sanitized_config(environ: dict[str, str] | None = None) -> dict[str, Any]:
    cfg = load_config(environ)
    return {
        "provider": "volcengine-visual-jimeng",
        "access_key_present": True,
        "access_key_display": "REDACTED",
        "secret_key_present": True,
        "secret_key_display": "REDACTED",
        "req_key": cfg["req_key"],
        "region": "cn-north-1",
        "service": "cv",
        "network_request_performed": False,
    }


def _service_factory(config: dict[str, str]):
    try:
        from volcengine.visual.VisualService import VisualService
    except ImportError as exc:
        raise JimengAdapterError(
            "official SDK missing; install requirements-video.txt"
        ) from exc
    service = VisualService()
    service.set_ak(config["ak"])
    service.set_sk(config["sk"])
    return service


def _parse_response(response: Any) -> dict[str, Any]:
    if isinstance(response, str):
        try:
            response = json.loads(response)
        except json.JSONDecodeError as exc:
            raise JimengAdapterError("Visual API returned invalid JSON") from exc
    if not isinstance(response, dict):
        raise JimengAdapterError("Visual API response must be a JSON object")
    code = response.get("code")
    if code != 10000:
        # Keep provider request ID for support; do not echo request headers/secrets.
        raise JimengAdapterError(
            f"Visual API rejected request (code={code}, request_id={response.get('request_id', 'unknown')})"
        )
    data = response.get("data")
    if not isinstance(data, dict):
        raise JimengAdapterError("Visual API response did not include a data object")
    return data


def _image_b64(image_path: Path) -> str:
    if image_path.is_symlink() or not image_path.is_file():
        raise JimengAdapterError(f"reference image not found: {image_path}")
    raw = image_path.read_bytes()
    if not raw or len(raw) > int(4.7 * 1024 * 1024):
        raise JimengAdapterError("reference image must be non-empty and no larger than 4.7 MiB")
    if not (raw.startswith(b"\xff\xd8\xff") or raw.startswith(b"\x89PNG\r\n\x1a\n")):
        raise JimengAdapterError("reference image must be JPEG or PNG")
    return base64.b64encode(raw).decode("ascii")


def submit_video(
    prompt: str,
    aspect_ratio: str = "16:9",
    seed: int = -1,
    image_path: Path | None = None,
    environ: dict[str, str] | None = None,
    service_factory: Callable[[dict[str, str]], Any] | None = None,
    allow_live_submit: bool = False,
) -> dict[str, Any]:
    if not allow_live_submit:
        raise JimengAdapterError("paid video submission is disabled; explicitly pass allow_live_submit=True after confirming model access and cost")
    if not isinstance(prompt, str) or not prompt.strip():
        raise JimengAdapterError("prompt must be non-empty")
    if len(prompt) > 800:
        raise JimengAdapterError("prompt exceeds the documented 800-character limit")
    if not isinstance(aspect_ratio, str) or aspect_ratio not in ASPECT_RATIOS:
        raise JimengAdapterError("unsupported aspect_ratio")
    if not isinstance(seed, int) or isinstance(seed, bool) or seed < -1 or seed > (2**64 - 1):
        raise JimengAdapterError("seed must be -1 or an unsigned 64-bit integer")
    cfg = load_config(environ)
    form: dict[str, Any] = {
        "req_key": cfg["req_key"],
        "prompt": prompt.strip(),
        "aspect_ratio": aspect_ratio,
        "seed": seed,
    }
    if image_path is not None:
        form["binary_data_base64"] = [_image_b64(image_path)]
    service = (service_factory or _service_factory)(cfg)
    data = _parse_response(service.cv_sync2async_submit_task(form))
    task_id = data.get("task_id")
    if not isinstance(task_id, str) or not task_id:
        raise JimengAdapterError("submit response did not include data.task_id")
    return {
        "platform": "jimeng-volcengine-visual",
        "provider_task_id": task_id,
        "status": "SUBMITTED",
        "req_key": cfg["req_key"],
        "request_id": None,
        "warning": "Submission only creates an async task; query its result before treating generation as complete.",
    }


def query_video(
    task_id: str,
    environ: dict[str, str] | None = None,
    service_factory: Callable[[dict[str, str]], Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(task_id, str) or not task_id or len(task_id) > 200 or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for c in task_id):
        raise JimengAdapterError("task_id contains unsupported characters")
    cfg = load_config(environ)
    service = (service_factory or _service_factory)(cfg)
    data = _parse_response(service.cv_sync2async_get_result({
        "req_key": cfg["req_key"], "task_id": task_id,
    }))
    provider_status = str(data.get("status", "unknown")).lower()
    status_map = {
        "in_queue": "QUEUED", "generating": "RUNNING", "done": "SUCCEEDED",
        "not_found": "UNKNOWN", "expired": "FAILED", "failed": "FAILED",
    }
    video_url = data.get("video_url")
    if provider_status == "done" and not video_url:
        raise JimengAdapterError("provider reports done but no video_url was returned")
    return {
        "platform": "jimeng-volcengine-visual",
        "provider_task_id": task_id,
        "status": status_map.get(provider_status, "UNKNOWN"),
        "provider_status": provider_status,
        "video_url": video_url,
        "request_id": data.get("request_id"),
        "provider_data": data,
    }


def wait_video(
    task_id: str,
    poll_interval_seconds: float = 10.0,
    max_wait_seconds: float = 900.0,
    environ: dict[str, str] | None = None,
    service_factory: Callable[[dict[str, str]], Any] | None = None,
) -> dict[str, Any]:
    if poll_interval_seconds <= 0 or max_wait_seconds <= 0:
        raise JimengAdapterError("poll interval and max wait must be positive")
    deadline = time.monotonic() + max_wait_seconds
    while True:
        result = query_video(task_id, environ, service_factory)
        if result["status"] in {"SUCCEEDED", "FAILED"}:
            return result
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            result["wait_timed_out"] = True
            result["warning"] = "Local polling deadline reached; provider task may still be running."
            return result
        time.sleep(min(poll_interval_seconds, remaining))


def download_video(video_url: str, destination: Path, timeout: int = 60) -> dict[str, Any]:
    from urllib.error import HTTPError, URLError
    from urllib.parse import urlparse
    from urllib.request import Request, urlopen
    import hashlib

    parsed = urlparse(video_url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise JimengAdapterError("video_url must be an absolute HTTPS URL")
    if destination.exists():
        raise JimengAdapterError(f"destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_name(destination.name + ".part")
    digest = hashlib.sha256()
    total = 0
    temp_created = False
    try:
        with urlopen(Request(video_url), timeout=timeout) as response:
            with temp.open("xb") as handle:
                temp_created = True
                declared = response.headers.get("Content-Length")
                if declared and int(declared) > 500 * 1024 * 1024:
                    raise JimengAdapterError("video exceeds 500 MiB download limit")
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > 500 * 1024 * 1024:
                        raise JimengAdapterError("video exceeds 500 MiB download limit")
                    digest.update(chunk)
                    handle.write(chunk)
        if total == 0:
            raise JimengAdapterError("downloaded video is empty")
        temp.replace(destination)
    except (HTTPError, URLError, TimeoutError) as exc:
        raise JimengAdapterError(f"video download failed: {type(exc).__name__}") from exc
    finally:
        if temp_created and temp.exists():
            temp.unlink()
    return {"path": str(destination), "size_bytes": total, "sha256": digest.hexdigest()}

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check-config")
    submit = sub.add_parser("submit")
    submit.add_argument("--prompt-file", required=True, type=Path)
    submit.add_argument("--aspect-ratio", default="16:9")
    submit.add_argument("--seed", type=int, default=-1)
    submit.add_argument("--image", type=Path)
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
            result = submit_video(args.prompt_file.read_text(encoding="utf-8"), args.aspect_ratio, args.seed, args.image, allow_live_submit=args.allow_live_submit)
        elif args.command == "status":
            result = query_video(args.task_id)
        elif args.command == "wait":
            result = wait_video(args.task_id, args.poll_interval, args.max_wait)
        else:
            result = download_video(args.video_url, args.output)
    except (OSError, JimengAdapterError, ValueError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
