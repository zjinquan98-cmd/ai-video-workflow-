"""Safely download one completed Kling video output and verify its media container."""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import socket
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from tools.m04_task_result import TaskResultError
from tools.validate_artifact import validate


class ResultDownloadError(RuntimeError):
    pass


def _public_ip(host: str) -> str:
    try:
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ResultDownloadError(f"result host DNS resolution failed: {exc}") from exc
    addresses = []
    for record in records:
        raw = record[4][0].split("%", 1)[0]
        try:
            address = ipaddress.ip_address(raw)
        except ValueError:
            continue
        if not address.is_global:
            raise ResultDownloadError("result host resolves to a non-public IP; blocked")
        if raw not in addresses:
            addresses.append(raw)
    if not addresses:
        raise ResultDownloadError("result host has no public A/AAAA record")
    return addresses[0]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_kling_video(result_report: dict[str, Any], output_path: Path, output_index: int = 0) -> dict[str, Any]:
    errors = validate("kling_task_result", result_report)
    if errors:
        raise ResultDownloadError("task result report invalid: " + "; ".join(errors))
    if result_report.get("task_status") != "succeeded" or result_report.get("generation_status") != "GENERATED":
        raise ResultDownloadError("only a provider-reported succeeded task can be downloaded")
    outputs = result_report.get("video_outputs", [])
    if isinstance(output_index, bool) or not isinstance(output_index, int) or not 0 <= output_index < len(outputs):
        raise ResultDownloadError("output_index is outside the available video outputs")
    output = outputs[output_index]
    parsed = urlsplit(output["url"])
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ResultDownloadError("result URL must be HTTPS and must not contain embedded credentials")
    if parsed.port not in (None, 443) or parsed.fragment:
        raise ResultDownloadError("result URL must use port 443 and must not contain a fragment")
    try:
        ipaddress.ip_address(parsed.hostname)
    except ValueError:
        pass
    else:
        raise ResultDownloadError("result URL must use a DNS hostname, not an IP literal")
    host = parsed.hostname.encode("idna").decode("ascii")
    address = _public_ip(host)
    resolve = f"{host}:443:{'[' + address + ']' if ':' in address else address}"
    destination = output_path.expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise ResultDownloadError(f"destination already exists; choose a new path: {destination}")
    with tempfile.TemporaryDirectory(prefix="kling-result-", dir=destination.parent) as folder:
        root = Path(folder)
        body = root / "result.mp4"
        headers_file = root / "headers.txt"
        command = [
            "curl", "--silent", "--show-error", "--fail", "--proto", "=https",
            "--noproxy", "*", "--max-redirs", "0", "--connect-timeout", "30",
            "--max-time", "1800", "--max-filesize", str(2 * 1024 * 1024 * 1024),
            "--resolve", resolve, "--dump-header", str(headers_file),
            "--output", str(body), "--write-out", "%{http_code}", output["url"],
        ]
        try:
            response = subprocess.run(command, capture_output=True, text=True, timeout=1815, check=False)
        except FileNotFoundError as exc:
            raise ResultDownloadError("curl executable is required") from exc
        except subprocess.TimeoutExpired as exc:
            raise ResultDownloadError("Kling result download timed out") from exc
        if response.returncode != 0:
            raise ResultDownloadError(f"result download failed (curl exit {response.returncode}): {response.stderr.strip()}")
        if response.stdout.strip() != "200":
            raise ResultDownloadError(f"result URL must return HTTP 200 without redirects; got {response.stdout.strip()!r}")
        if not body.is_file() or body.stat().st_size <= 0:
            raise ResultDownloadError("downloaded result is empty")
        headers = headers_file.read_text(encoding="utf-8", errors="replace")
        content_type = None
        for line in headers.splitlines():
            if line.lower().startswith("content-type:"):
                content_type = line.split(":", 1)[1].strip().split(";", 1)[0].lower()
        if content_type != "video/mp4":
            raise ResultDownloadError(f"expected video/mp4 Content-Type, received {content_type!r}")
        probe = subprocess.run([
            "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(body)
        ], capture_output=True, text=True, timeout=60, check=False)
        if probe.returncode != 0:
            raise ResultDownloadError(f"ffprobe rejected downloaded video: {probe.stderr.strip()}")
        try:
            media = json.loads(probe.stdout)
        except json.JSONDecodeError as exc:
            raise ResultDownloadError("ffprobe returned invalid JSON") from exc
        videos = [stream for stream in media.get("streams", []) if stream.get("codec_type") == "video"]
        if not videos:
            raise ResultDownloadError("downloaded file contains no video stream")
        fmt = media.get("format", {})
        size = body.stat().st_size
        digest = _sha256(body)
        temporary_destination = destination.with_name(destination.name + ".tmp")
        if temporary_destination.exists():
            raise ResultDownloadError(f"temporary destination already exists: {temporary_destination}")
        body.replace(temporary_destination)
        temporary_destination.replace(destination)
    report = {
        "download_version": "1.0.0",
        "provider": "Kling",
        "task_id": result_report["task_id"],
        "provider_video_id": output["provider_video_id"],
        "source_url": output["url"],
        "local_file_name": destination.name,
        "local_path": str(destination),
        "sha256": digest,
        "size_bytes": size,
        "content_type": content_type,
        "container_format": fmt.get("format_name", ""),
        "duration_seconds": float(fmt["duration"]) if fmt.get("duration") not in (None, "", "N/A") else None,
        "video_stream_count": len(videos),
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "download_status": "DOWNLOADED_AND_PROBED",
        "technical_qc_status": "NOT_RUN",
        "visual_continuity_review_status": "NOT_RUN",
        "review_boundary": "The provider output was downloaded and FFprobe confirmed at least one video stream. Technical QC and visual/continuity review remain separate steps.",
    }
    errors = validate("kling_video_download", report)
    if errors:
        raise ResultDownloadError("download evidence schema invalid: " + "; ".join(errors))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-result", required=True, type=Path)
    parser.add_argument("--output-video", required=True, type=Path)
    parser.add_argument("--output-index", type=int, default=0)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    try:
        result = json.loads(args.task_result.read_text(encoding="utf-8"))
        report = download_kling_video(result, args.output_video, args.output_index)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.report.with_name(args.report.name + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
        temporary.replace(args.report)
    except (OSError, json.JSONDecodeError, ResultDownloadError, TaskResultError, ValueError) as exc:
        print(json.dumps({"status": "BLOCKED", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": report["download_status"], "file": report["local_file_name"],
        "sha256": report["sha256"], "technical_qc_status": report["technical_qc_status"],
        "report": str(args.report),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
