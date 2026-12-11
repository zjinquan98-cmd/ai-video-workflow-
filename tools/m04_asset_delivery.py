#!/usr/bin/env python3
"""Verify that a public HTTPS asset URL serves the exact bytes inspected locally."""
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

from tools.validate_artifact import validate as validate_artifact


class AssetDeliveryError(RuntimeError):
    pass


def _resolve_public_address(host: str) -> str:
    try:
        answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise AssetDeliveryError(f"DNS resolution failed for asset host: {exc}") from exc
    addresses = []
    for answer in answers:
        address = answer[4][0].split("%", 1)[0]
        try:
            parsed = ipaddress.ip_address(address)
        except ValueError:
            continue
        if not parsed.is_global:
            raise AssetDeliveryError("asset host resolves to a non-public IP address; blocked")
        if address not in addresses:
            addresses.append(address)
    if not addresses:
        raise AssetDeliveryError("asset host has no public A/AAAA address")
    return addresses[0]


def _parse_content_type(headers: str) -> str | None:
    value = None
    for line in headers.splitlines():
        if line.lower().startswith("content-type:"):
            value = line.split(":", 1)[1].strip().split(";", 1)[0].lower()
    return value


def verify_remote_asset(preflight: dict[str, Any], url: str) -> dict[str, Any]:
    """GET the complete remote object and compare its byte hash with local preflight."""
    errors = validate_artifact("kling_asset_preflight", preflight)
    if errors:
        raise AssetDeliveryError("invalid local preflight report: " + "; ".join(errors))
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise AssetDeliveryError("remote asset URL must be HTTPS and must not contain embedded credentials")
    if parsed.port not in (None, 443) or parsed.fragment:
        raise AssetDeliveryError("remote asset URL must use port 443 and must not contain a fragment")
    try:
        ipaddress.ip_address(parsed.hostname)
    except ValueError:
        pass
    else:
        raise AssetDeliveryError("asset URL must use a DNS hostname, not an IP literal")
    host = parsed.hostname.encode("idna").decode("ascii")
    pinned_ip = _resolve_public_address(host)
    resolve_value = f"{host}:443:{'[' + pinned_ip + ']' if ':' in pinned_ip else pinned_ip}"
    expected_size = preflight["metadata"]["size_bytes"]
    expected_mime = preflight["mime_type"].lower()
    max_seconds = 900 if preflight["asset_kind"] == "video" else 180

    with tempfile.TemporaryDirectory(prefix="m04-asset-delivery-") as directory:
        root = Path(directory)
        body_path = root / "remote.bin"
        headers_path = root / "headers.txt"
        command = [
            "curl", "--silent", "--show-error", "--fail",
            "--proto", "=https", "--noproxy", "*", "--max-redirs", "0",
            "--connect-timeout", "20", "--max-time", str(max_seconds),
            "--max-filesize", str(expected_size),
            "--resolve", resolve_value,
            "--dump-header", str(headers_path),
            "--output", str(body_path),
            "--write-out", "%{http_code}",
            url,
        ]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=max_seconds + 15, check=False)
        except FileNotFoundError as exc:
            raise AssetDeliveryError("curl executable is required for pinned HTTPS byte verification") from exc
        except subprocess.TimeoutExpired as exc:
            raise AssetDeliveryError("remote asset download timed out") from exc
        if result.returncode != 0:
            raise AssetDeliveryError(f"remote asset GET failed (curl exit {result.returncode}): {result.stderr.strip()}")
        status = result.stdout.strip()
        if status != "200":
            raise AssetDeliveryError(f"remote asset must return HTTP 200 without redirects; got {status!r}")
        if not body_path.is_file():
            raise AssetDeliveryError("remote GET returned no body")
        actual_size = body_path.stat().st_size
        if actual_size != expected_size:
            raise AssetDeliveryError(f"remote byte length mismatch: expected {expected_size}, received {actual_size}")
        headers = headers_path.read_text(encoding="utf-8", errors="replace") if headers_path.exists() else ""
        remote_mime = _parse_content_type(headers)
        if remote_mime != expected_mime:
            raise AssetDeliveryError(f"remote Content-Type mismatch: expected {expected_mime!r}, received {remote_mime!r}")
        digest = hashlib.sha256()
        with body_path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        remote_sha256 = digest.hexdigest()

    if remote_sha256 != preflight["sha256"]:
        raise AssetDeliveryError("remote SHA-256 does not match the locally preflighted source bytes")
    report = {
        "delivery_version": "1.0.0",
        "asset_id": preflight["asset_id"],
        "asset_kind": preflight["asset_kind"],
        "source_sha256": preflight["sha256"],
        "remote_url": url,
        "remote_sha256": remote_sha256,
        "remote_size_bytes": expected_size,
        "remote_content_type": expected_mime,
        "http_status": 200,
        "verified_at_utc": datetime.now(timezone.utc).isoformat(),
        "verification_method": "HTTPS_GET_SHA256_PINNED_PUBLIC_DNS",
        "provider_acceptance_status": "NOT_VERIFIED",
        "review_boundary": "Exact remote bytes were fetched and matched local SHA-256. This does not prove Kling has ingested or accepted the asset.",
    }
    errors = validate_artifact("kling_asset_delivery", report)
    if errors:
        raise AssetDeliveryError("delivery report schema validation failed: " + "; ".join(errors))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight-report", required=True, type=Path)
    parser.add_argument("--url", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        preflight = json.loads(args.preflight_report.read_text(encoding="utf-8"))
        report = verify_remote_asset(preflight, args.url)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)
    except (OSError, ValueError, AssetDeliveryError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "BLOCKED", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": "REMOTE_BYTES_VERIFIED",
        "asset_id": report["asset_id"],
        "sha256": report["remote_sha256"],
        "provider_acceptance_status": report["provider_acceptance_status"],
        "output": str(args.output),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
