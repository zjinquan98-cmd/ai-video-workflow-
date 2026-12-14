"""Fail-closed Kling result download and local asset verification.

This module never calls the Kling API. It downloads only a URL already
recorded by a successful paid-gate task, rejects unsafe redirects and
non-public destinations, verifies the media with ffprobe, and create-only
publishes a video plus a provenance sidecar without overwriting files. The
sidecar is linked and directory-synced before the video, so a crash in the
publication window can leave only an unpaired sidecar, never an unproven MP4.
"""
from __future__ import annotations

import hashlib
import fcntl
import http.client
import ipaddress
import json
import math
import os
import secrets
import socket
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

MAX_VIDEO_BYTES = 500 * 1024 * 1024
MAX_REDIRECTS = 3
_ALLOWED_CONTENT_TYPES = {"application/octet-stream", "application/mp4", "binary/octet-stream"}


class AssetRecoveryError(RuntimeError):
    pass


def _validated_https_target(url: str) -> tuple[str, tuple[str, ...]]:
    try:
        parsed = urlsplit(url)
        if (parsed.scheme.lower() != "https" or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or parsed.fragment or parsed.port not in (None, 443)):
            raise AssetRecoveryError("provider media URL must be credential-free HTTPS on port 443")
        host = parsed.hostname.rstrip(".").lower()
        if host in {"localhost"} or host.endswith((".localhost", ".local", ".internal", ".test", ".invalid")):
            raise AssetRecoveryError("provider media URL resolves to a non-public hostname")
        try:
            literal = ipaddress.ip_address(host)
        except ValueError:
            literal = None
        if literal is not None:
            if not literal.is_global:
                raise AssetRecoveryError("provider media URL must not target a private or reserved IP")
            addresses = (literal.compressed,)
        else:
            records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
            addresses = tuple(sorted({item[4][0].split("%", 1)[0] for item in records}))
            if not addresses or any(not ipaddress.ip_address(value).is_global for value in addresses):
                raise AssetRecoveryError("provider media hostname must resolve only to public IP addresses")
        return host, addresses
    except AssetRecoveryError:
        raise
    except (ValueError, OSError) as exc:
        raise AssetRecoveryError("provider media URL failed public HTTPS validation") from exc


def _validate_public_https_url(url: str) -> str:
    return _validated_https_target(url)[0]


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS connection pinned to validated public IPs while preserving TLS SNI."""

    def __init__(self, host: str, addresses: tuple[str, ...], **kwargs):
        self._pinned_addresses = tuple(addresses)
        super().__init__(host, **kwargs)

    def connect(self):
        last_error = None
        raw_socket = None
        for address in self._pinned_addresses:
            try:
                raw_socket = socket.create_connection(
                    (address, self.port), self.timeout, self.source_address)
                break
            except OSError as exc:
                last_error = exc
        if raw_socket is None:
            raise AssetRecoveryError("could not connect to any validated public media IP") from last_error
        try:
            if self._tunnel_host:
                self.sock = raw_socket
                self._tunnel()
                raw_socket = self.sock
            self.sock = self._context.wrap_socket(raw_socket, server_hostname=self.host)
        except Exception:
            raw_socket.close()
            raise


class _PinnedHTTPSHandler(HTTPSHandler):
    """Resolve once per request, then connect only to one of those validated IPs."""

    def https_open(self, req):
        _host, addresses = _validated_https_target(req.full_url)

        def pinned_connection(host, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, **kwargs):
            return _PinnedHTTPSConnection(host, addresses, timeout=timeout, **kwargs)

        return self.do_open(pinned_connection, req, context=self._context)


class _SafeRedirectHandler(HTTPRedirectHandler):
    max_redirections = MAX_REDIRECTS
    max_repeats = MAX_REDIRECTS

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_public_https_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_output_directory(path: Path) -> int:
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        raise AssetRecoveryError("secure asset publication requires POSIX dir_fd and O_NOFOLLOW support")
    absolute = Path(os.path.abspath(os.fspath(path)))
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    fd = os.open("/", flags)
    try:
        for component in absolute.parts[1:]:
            if component in {"", ".", ".."}:
                raise AssetRecoveryError("invalid output directory component")
            try:
                next_fd = os.open(component, flags, dir_fd=fd)
            except FileNotFoundError:
                try:
                    os.mkdir(component, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                next_fd = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        return fd
    except Exception:
        os.close(fd)
        raise


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        count = os.write(fd, view)
        if count <= 0:
            raise AssetRecoveryError("short write while saving Kling media")
        view = view[count:]


def _probe(file_fd: int, ffprobe: str) -> dict:
    try:
        descriptor_path = f"/dev/fd/{file_fd}"
        if not os.path.exists("/dev/fd"):
            raise AssetRecoveryError("secure ffprobe validation requires /dev/fd support")
        result = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries",
             "format=format_name,duration:stream=codec_type,width,height,duration",
             "-of", "json", descriptor_path],
            check=True, capture_output=True, text=True, timeout=45,
            pass_fds=(file_fd,),
        )
        payload = json.loads(result.stdout)
        streams = payload.get("streams")
        fmt = payload.get("format")
        if not isinstance(streams, list) or not isinstance(fmt, dict):
            raise ValueError("missing ffprobe streams or format")
        video = next((item for item in streams if isinstance(item, dict)
                      and item.get("codec_type") == "video"), None)
        if video is None:
            raise ValueError("no video stream")
        width, height = int(video.get("width", 0)), int(video.get("height", 0))
        duration = float(fmt.get("duration") or video.get("duration") or 0)
        if width < 1 or height < 1 or not math.isfinite(duration) or duration <= 0:
            raise ValueError("invalid video dimensions or duration")
        names = str(fmt.get("format_name") or "").lower().split(",")
        if not any(name in {"mov", "mp4"} for name in names):
            raise ValueError("download is not an MP4/MOV container")
        return {"format_name": fmt.get("format_name"), "duration_seconds": duration,
                "width": width, "height": height}
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, json.JSONDecodeError) as exc:
        raise AssetRecoveryError(f"ffprobe media verification failed: {type(exc).__name__}") from exc


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _hash_regular_at(directory_fd: int, name: str) -> str:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0), dir_fd=directory_fd)
    try:
        info = os.fstat(fd)
        if not __import__("stat").S_ISREG(info.st_mode):
            raise AssetRecoveryError("transaction recovery encountered a non-regular asset")
        digest = hashlib.sha256()
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
        return digest.hexdigest()
    finally:
        os.close(fd)


def _recover_publication(directory_fd: int, video_name: str) -> None:
    journal_name = "." + video_name + ".txn.json"
    try:
        fd = os.open(journal_name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0), dir_fd=directory_fd)
    except FileNotFoundError:
        return
    try:
        info = os.fstat(fd)
        if (not __import__("stat").S_ISREG(info.st_mode) or info.st_size > 16384
                or info.st_uid != os.geteuid() or info.st_mode & 0o077):
            raise AssetRecoveryError("publication journal ownership, mode, type, or size is unsafe")
        raw = os.read(fd, 16385)
    finally:
        os.close(fd)
    try:
        record = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object)
    except Exception as exc:
        raise AssetRecoveryError("publication journal is malformed") from exc
    required = {"schema_version", "video_name", "manifest_name", "token", "video_temp", "manifest_temp", "video_sha256", "manifest_sha256"}
    token = record.get("token") if isinstance(record, dict) else None
    if (not isinstance(record, dict) or set(record) != required or record.get("schema_version") != 1
            or record.get("video_name") != video_name or record.get("manifest_name") != video_name + ".asset.json"
            or not isinstance(token, str) or not __import__("re").fullmatch(r"[0-9a-f]{24}", token)
            or record.get("video_temp") != "." + video_name + "." + token + ".part"
            or record.get("manifest_temp") != "." + video_name + ".mp4.asset.json." + token + ".part"
            or any(not isinstance(record.get(k), str) or not __import__("re").fullmatch(r"[0-9a-f]{64}", record[k]) for k in ("video_sha256", "manifest_sha256"))):
        raise AssetRecoveryError("publication journal schema or filename binding is invalid")
    try:
        video_hash = _hash_regular_at(directory_fd, video_name)
        video_exists = True
    except FileNotFoundError:
        video_hash, video_exists = None, False
    try:
        manifest_hash = _hash_regular_at(directory_fd, record["manifest_name"])
        manifest_exists = True
    except FileNotFoundError:
        manifest_hash, manifest_exists = None, False
    if video_exists and (not manifest_exists or video_hash != record["video_sha256"] or manifest_hash != record["manifest_sha256"]):
        raise AssetRecoveryError("publication journal does not match the existing video/sidecar pair")
    if manifest_exists and manifest_hash != record["manifest_sha256"]:
        raise AssetRecoveryError("publication journal sidecar hash mismatch; recovery refused")
    for name in (record["video_temp"], record["manifest_temp"]):
        try:
            os.unlink(name, dir_fd=directory_fd)
        except FileNotFoundError:
            pass
    if manifest_exists and not video_exists:
        os.unlink(record["manifest_name"], dir_fd=directory_fd)
    os.unlink(journal_name, dir_fd=directory_fd)
    os.fsync(directory_fd)

def download_verified_video(
    video_url: str,
    destination: Path,
    *,
    provenance: dict,
    ffprobe: str = "ffprobe",
    timeout: float = 60.0,
) -> dict:
    """Download a provider result and publish verified MP4 + provenance JSON.

    The destination and sidecar are create-only. Existing files and symlinked
    output directories are rejected. No API credential is sent to the media
    host. The provider URL is treated as untrusted network input.
    """
    _validate_public_https_url(video_url)
    destination = Path(destination)
    if destination.suffix.lower() != ".mp4" or destination.name in {"", ".", ".."}:
        raise AssetRecoveryError("output filename must end in .mp4")
    if not isinstance(provenance, dict):
        raise AssetRecoveryError("asset provenance must be an object")
    directory_fd = _open_output_directory(destination.parent)
    fcntl.flock(directory_fd, fcntl.LOCK_EX)
    video_name = destination.name
    manifest_name = video_name + ".asset.json"
    token = secrets.token_hex(12)
    video_temp = f".{video_name}.{token}.part"
    manifest_temp = f".{video_name}.mp4.asset.json.{token}.part"
    journal_name = "." + video_name + ".txn.json"
    journal_temp = "." + journal_name + "." + token + ".part"
    journal_published = False
    video_fd = manifest_fd = None
    video_published = manifest_published = False
    try:
        _recover_publication(directory_fd, video_name)
        for name in (video_name, manifest_name, journal_name):
            try:
                os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise AssetRecoveryError(f"asset destination already exists: {name}")
        video_fd = os.open(video_temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600,
                           dir_fd=directory_fd)
        opener = build_opener(ProxyHandler({}), _SafeRedirectHandler(), _PinnedHTTPSHandler())
        request = Request(video_url, headers={"User-Agent": "LiteraryCanvas-KlingAssetRecovery/1.0"})
        digest = hashlib.sha256()
        total = 0
        declared_size = None
        try:
            with opener.open(request, timeout=timeout) as response:
                _validate_public_https_url(response.geturl())
                content_type = (response.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
                if not (content_type.startswith("video/") or content_type in _ALLOWED_CONTENT_TYPES):
                    raise AssetRecoveryError("provider response is not a recognized video media type")
                declared = response.headers.get("Content-Length")
                if declared is not None:
                    try:
                        declared_size = int(declared)
                    except ValueError as exc:
                        raise AssetRecoveryError("provider returned an invalid Content-Length") from exc
                    if declared_size < 1 or declared_size > MAX_VIDEO_BYTES:
                        raise AssetRecoveryError("provider video exceeds the 500 MiB limit or is empty")
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_VIDEO_BYTES:
                        raise AssetRecoveryError("provider video exceeds the 500 MiB download limit")
                    digest.update(chunk)
                    _write_all(video_fd, chunk)
        except (HTTPError, URLError, TimeoutError) as exc:
            raise AssetRecoveryError(f"Kling media download failed: {type(exc).__name__}") from exc
        if total == 0:
            raise AssetRecoveryError("provider returned an empty video")
        if declared_size is not None and total != declared_size:
            raise AssetRecoveryError("downloaded byte count does not match provider Content-Length")
        os.fsync(video_fd)
        os.close(video_fd)
        video_fd = None
        probe_fd = os.open(video_temp, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=directory_fd)
        try:
            probe = _probe(probe_fd, ffprobe)
        finally:
            os.close(probe_fd)
        expected_duration = provenance.get("actual_duration")
        if expected_duration not in (None, ""):
            try:
                expected_seconds = float(expected_duration)
            except (TypeError, ValueError) as exc:
                raise AssetRecoveryError("provider-reported output duration is invalid") from exc
            if (not math.isfinite(expected_seconds) or expected_seconds <= 0
                    or abs(probe["duration_seconds"] - expected_seconds) > max(0.5, expected_seconds * 0.02)):
                raise AssetRecoveryError("downloaded media duration does not match provider task metadata")
        sidecar = {
            "schema_version": 1,
            "provider": "kling",
            "model_id": "kling-4.0",
            "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_url_sha256": hashlib.sha256(video_url.encode("utf-8")).hexdigest(),
            "file_name": video_name,
            "size_bytes": total,
            "sha256": digest.hexdigest(),
            "media": probe,
            "provenance": provenance,
        }
        manifest_bytes = (json.dumps(sidecar, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
        manifest_fd = os.open(manifest_temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600,
                              dir_fd=directory_fd)
        _write_all(manifest_fd, manifest_bytes)
        os.fsync(manifest_fd)
        os.close(manifest_fd)
        manifest_fd = None
        journal = {"schema_version": 1, "video_name": video_name, "manifest_name": manifest_name,
                   "token": token, "video_temp": video_temp, "manifest_temp": manifest_temp,
                   "video_sha256": digest.hexdigest(), "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest()}
        journal_bytes = (json.dumps(journal, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        journal_fd = os.open(journal_temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=directory_fd)
        try:
            _write_all(journal_fd, journal_bytes)
            os.fsync(journal_fd)
        finally:
            os.close(journal_fd)
        os.link(journal_temp, journal_name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd, follow_symlinks=False)
        journal_published = True
        os.unlink(journal_temp, dir_fd=directory_fd)
        os.fsync(directory_fd)
        os.link(manifest_temp, manifest_name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd, follow_symlinks=False)
        manifest_published = True
        os.fsync(directory_fd)
        os.link(video_temp, video_name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd, follow_symlinks=False)
        video_published = True
        os.fsync(directory_fd)
        os.unlink(video_temp, dir_fd=directory_fd)
        os.unlink(manifest_temp, dir_fd=directory_fd)
        os.unlink(journal_name, dir_fd=directory_fd)
        os.fsync(directory_fd)
        return {"path": str(destination), "manifest_path": str(destination.parent / manifest_name),
                "size_bytes": total, "sha256": digest.hexdigest(), "media": probe,
                "manifest": sidecar}
    except Exception:
        rollback_complete = True
        if manifest_published and not video_published:
            try:
                os.unlink(manifest_name, dir_fd=directory_fd)
                os.fsync(directory_fd)
            except FileNotFoundError:
                pass
            except OSError:
                rollback_complete = False
        if journal_published and rollback_complete:
            try:
                os.unlink(journal_name, dir_fd=directory_fd)
                os.fsync(directory_fd)
            except OSError:
                pass
        for name in (video_temp, manifest_temp, journal_temp):
            try:
                os.unlink(name, dir_fd=directory_fd)
            except FileNotFoundError:
                pass
        raise
    finally:
        if video_fd is not None:
            os.close(video_fd)
        if manifest_fd is not None:
            os.close(manifest_fd)
        os.close(directory_fd)
