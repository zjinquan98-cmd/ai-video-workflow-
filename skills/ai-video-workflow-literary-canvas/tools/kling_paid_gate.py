"""Kling 4.0 paid-submission gate for Literary Canvas.

This is deliberately separate from the frozen original Kling adapter and
from the Krea adapter. It uses the official published unit tariff, a fresh
human account-balance attestation, the read-only account package endpoint,
an exact second confirmation, a durable cross-process ledger, and a
deterministic external_task_id for reconciliation.

The provider documents external_task_id as a unique account-scoped query
identifier, not as an idempotency guarantee. Therefore unknown outcomes
are queried by that identifier and are never automatically resubmitted.
"""
from __future__ import annotations

import base64
try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX host
    fcntl = None
import hashlib
import importlib.util
import json
import os
import re
import secrets
import stat
import struct
import time
from copy import deepcopy
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[3]
SKILL_DIR = Path(__file__).resolve().parents[1]
PROVIDER = "kling-ai"
MODEL_ID = "kling-4.0"
TARIFF_VERSION = "kling-video-api-tariff-2026-12-13"
TARIFF_SOURCE = "https://kling.ai/document-api/pricing/base/video"
ACCOUNT_USAGE_SOURCE = "https://kling.ai/document-api/api/assets/account-usage"
CONFIRMATION_PHRASE = "确认提交Kling 4.0"
MAX_ATTESTATION_AGE_SECONDS = 900
MAX_IMAGE_BYTES = 30 * 1024 * 1024
MAX_LEDGER_BYTES = 16 * 1024 * 1024
PROVIDER_TASK_STATES = {"submitted", "processing", "succeeded", "failed"}
PERIOD_RE = re.compile(r"^\d{4}-\d{2}$")


class KlingGateError(RuntimeError):
    pass


def _load_sibling(name: str):
    path = SKILL_DIR / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"literary_canvas_kling_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_adapter():
    path = ROOT / "adapters" / "kling_video.py"
    spec = importlib.util.spec_from_file_location("literary_canvas_frozen_kling_adapter", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load frozen Kling adapter from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ENGINE = _load_sibling("engine")
ROUTING = _load_sibling("routing")
CLI = _load_sibling("cli")
VALIDATE = _load_sibling("validate")
ADAPTER = _load_adapter()


def _decimal(value: Any, name: str) -> Decimal:
    if isinstance(value, bool):
        raise KlingGateError(f"{name} must be a finite non-negative number")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise KlingGateError(f"{name} must be a finite non-negative number") from exc
    if not number.is_finite() or number < 0:
        raise KlingGateError(f"{name} must be a finite non-negative number")
    return number.quantize(Decimal("0.01"))


def _canonical_hash(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True,
                   separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()


def _period_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _valid_period(value: str) -> bool:
    if not isinstance(value, str) or not PERIOD_RE.fullmatch(value):
        return False
    try:
        datetime.strptime(value, "%Y-%m")
        return True
    except ValueError:
        return False


def _parse_fresh_timestamp(value: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise KlingGateError("a fresh account-balance attestation timestamp is required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise KlingGateError("account attestation timestamp must be ISO-8601") from exc
    if parsed.tzinfo is None:
        raise KlingGateError("account attestation timestamp must include a timezone")
    age = (datetime.now(timezone.utc) - parsed.astimezone(timezone.utc)).total_seconds()
    if age < 0 or age > MAX_ATTESTATION_AGE_SECONDS:
        raise KlingGateError("account-balance attestation must be no older than 15 minutes")
    return parsed.astimezone(timezone.utc)


def estimate_units(options: dict[str, Any] | None = None) -> Decimal:
    """Estimate no-video-input Kling 4.0 units from the published tariff."""
    options = options or {}
    if "duration" not in options:
        raise KlingGateError("an explicit settings.duration is mandatory; prompt-inferred duration is not accepted for paid estimates")
    if "resolution" not in options:
        raise KlingGateError("an explicit settings.resolution is mandatory for paid estimates")
    if "generate_audio" in options:
        raise KlingGateError("audio-mode overrides are not supported by this paid gate; retain the Kling 4.0 API default")
    try:
        settings = ADAPTER._build_settings(options)
    except Exception as exc:
        raise KlingGateError(str(exc)) from exc
    duration = options["duration"]
    if not isinstance(duration, int) or isinstance(duration, bool) or not 3 <= duration <= 30:
        raise KlingGateError("Kling 4.0 duration must be an integer from 3 to 30 seconds")
    resolution = options["resolution"]
    dynamic_range = options.get("dynamic_range", "sdr")
    rates = {"720p": Decimal("1.0"), "1080p": Decimal("1.5"), "4k": Decimal("3.5")}
    hdr_rates = {"1080p": Decimal("0.3"), "4k": Decimal("0.5")}
    if resolution not in rates:
        raise KlingGateError("unsupported Kling 4.0 resolution")
    if dynamic_range == "hdr":
        if resolution not in hdr_rates:
            raise KlingGateError("Kling HDR is only supported at 1080p or 4k")
        rates[resolution] += hdr_rates[resolution]
    if "audio" in settings:
        raise KlingGateError("audio-mode overrides are not supported by this paid gate")
    return (rates[resolution] * Decimal(duration)).quantize(Decimal("0.01"))


def _validate_first_frame_image(raw: bytes) -> tuple[int, int]:
    width = height = 0
    if raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) >= 24 and raw[12:16] == b"IHDR":
        width, height = struct.unpack(">II", raw[16:24])
    elif raw.startswith(b"\xff\xd8"):
        offset = 2
        sof_markers = {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}
        while offset + 4 <= len(raw):
            if raw[offset] != 0xFF:
                offset += 1
                continue
            while offset < len(raw) and raw[offset] == 0xFF:
                offset += 1
            if offset >= len(raw):
                break
            marker = raw[offset]
            offset += 1
            if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7:
                continue
            if offset + 2 > len(raw):
                break
            segment_length = int.from_bytes(raw[offset:offset + 2], "big")
            if segment_length < 2 or offset + segment_length > len(raw):
                break
            if marker in sof_markers and segment_length >= 7:
                height = int.from_bytes(raw[offset + 3:offset + 5], "big")
                width = int.from_bytes(raw[offset + 5:offset + 7], "big")
                break
            offset += segment_length
    if width < 300 or height < 300:
        raise KlingGateError("Kling 4.0 first-frame images must be PNG/JPEG and at least 300x300 pixels")
    ratio = width / height
    if ratio < 0.4 or ratio > 2.5:
        raise KlingGateError("Kling 4.0 first-frame aspect ratio must be between 2:5 and 5:2")
    return width, height


def build_request(prompt: str, options: dict[str, Any] | None = None,
                  first_frame_path: Path | None = None) -> dict[str, Any]:
    if not isinstance(prompt, str) or not prompt.strip():
        raise KlingGateError("prompt must be a non-empty string")
    ADAPTER._validate_prompt_length(prompt)
    settings = ADAPTER._build_settings(options)
    estimate = estimate_units(options)
    frame_path = None
    frame_sha256 = None
    if first_frame_path is not None:
        if "aspect_ratio" in settings:
            raise KlingGateError("Kling 4.0 image-to-video inherits aspect ratio from the first frame; settings.aspect_ratio is unsupported")
        path = Path(first_frame_path)
        if path.is_symlink() or not path.is_file():
            raise KlingGateError("first frame must be a regular non-symlink file")
        if path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            raise KlingGateError("first frame must be a JPEG or PNG image")
        size = path.stat().st_size
        if size <= 0 or size > MAX_IMAGE_BYTES:
            raise KlingGateError("first frame must be non-empty and no larger than 30 MiB")
        raw = path.read_bytes()
        _validate_first_frame_image(raw)
        frame_sha256 = hashlib.sha256(raw).hexdigest()
        frame_path = str(path.resolve())
    material = {
        "provider": PROVIDER, "model_id": MODEL_ID,
        "prompt": prompt.strip(), "settings": settings,
        "first_frame_sha256": frame_sha256,
        "tariff_version": TARIFF_VERSION,
    }
    return {**material, "first_frame_path": frame_path,
            "request_digest": _canonical_hash(material),
            "estimated_units": str(estimate)}


def approval_digest(plan_hash: str, shot_id: str, request: dict[str, Any],
                    plan_budget_cap_units: Any,
                    account_budget_cap_units: Any,
                    budget_period: str,
                    account_units_attested: Any,
                    account_attestation_timestamp: str) -> str:
    _validate_plan_hash(plan_hash)
    if not isinstance(shot_id, str) or not shot_id:
        raise KlingGateError("shot_id is required")
    if not _valid_period(budget_period) or budget_period != _period_now():
        raise KlingGateError("budget_period must be the current UTC YYYY-MM month")
    _parse_fresh_timestamp(account_attestation_timestamp)
    return _canonical_hash({
        "provider": PROVIDER, "model_id": MODEL_ID,
        "plan_hash": plan_hash, "shot_id": shot_id,
        "request_digest": request["request_digest"],
        "estimated_units": request["estimated_units"],
        "plan_budget_cap_units": str(_decimal(plan_budget_cap_units, "plan_budget_cap_units")),
        "account_budget_cap_units": str(_decimal(account_budget_cap_units, "account_budget_cap_units")),
        "budget_period": budget_period,
        "account_units_attested": str(_decimal(account_units_attested, "account_units_attested")),
        "account_attestation_timestamp": account_attestation_timestamp,
        "tariff_version": TARIFF_VERSION, "tariff_source": TARIFF_SOURCE,
    })


def _validate_plan_hash(plan_hash: str) -> None:
    if (not isinstance(plan_hash, str) or len(plan_hash) != 64
            or any(ch not in "0123456789abcdef" for ch in plan_hash)):
        raise KlingGateError("plan_hash must be a lowercase SHA-256 hex digest")


def _secure_open_directory(path: Path, create: bool) -> int:
    absolute = Path(os.path.abspath(os.fspath(path)))
    if ".." in absolute.parts:
        raise KlingGateError("ledger path contains parent traversal")
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    if not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        raise KlingGateError("secure ledger requires POSIX dir_fd and O_NOFOLLOW support")
    fd = os.open(absolute.anchor, flags)
    try:
        for component in absolute.parts[1:]:
            if component in {"", ".", ".."}:
                raise KlingGateError("invalid ledger directory component")
            try:
                next_fd = os.open(component, flags, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(component, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                next_fd = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        directory_info = os.fstat(fd)
        if directory_info.st_uid != os.getuid() or directory_info.st_mode & 0o077:
            raise KlingGateError("ledger directory must be private and owned by the current user")
        return fd
    except Exception:
        os.close(fd)
        raise


class Ledger:
    """One private account ledger; all plan reservations share the same lock."""
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else ROOT / "runs" / "literary-canvas" / "provider-ledger" / "kling-account.json"

    def _locked(self):
        class Lock:
            def __init__(self, ledger):
                self.ledger = ledger
                self.dir_fd = None
                self.lock_fd = None
            def __enter__(self):
                self.dir_fd = _secure_open_directory(self.ledger.path.parent, True)
                name = self.ledger.path.name + ".lock"
                flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
                try:
                    self.lock_fd = os.open(name, flags, 0o600, dir_fd=self.dir_fd)
                    info = os.fstat(self.lock_fd)
                    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                        raise KlingGateError("ledger lock must be a private regular file owned by the current user")
                    fcntl.flock(self.lock_fd, fcntl.LOCK_EX)
                    return self
                except Exception:
                    if self.lock_fd is not None:
                        os.close(self.lock_fd)
                        self.lock_fd = None
                    if self.dir_fd is not None:
                        os.close(self.dir_fd)
                        self.dir_fd = None
                    raise
            def __exit__(self, exc_type, exc, tb):
                if self.lock_fd is not None:
                    fcntl.flock(self.lock_fd, fcntl.LOCK_UN)
                    os.close(self.lock_fd)
                if self.dir_fd is not None:
                    os.close(self.dir_fd)
                return False
        return Lock(self)

    def _read(self, dir_fd: int) -> dict[str, Any]:
        try:
            fd = os.open(self.path.name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0),
                         dir_fd=dir_fd)
        except FileNotFoundError:
            return {"schema": "kling-paid-ledger/2", "entries": []}
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise KlingGateError("ledger must be a private regular file owned by the current user")
            chunks, total = [], 0
            while True:
                chunk = os.read(fd, 1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_LEDGER_BYTES:
                    raise KlingGateError("Kling ledger exceeds 16 MiB")
                chunks.append(chunk)
            data = json.loads(b"".join(chunks).decode("utf-8"),
                              object_pairs_hook=self._unique_pairs,
                              parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
        finally:
            os.close(fd)
        if not isinstance(data, dict) or data.get("schema") != "kling-paid-ledger/2" or not isinstance(data.get("entries"), list):
            raise KlingGateError("unsupported or malformed Kling ledger")
        seen = set()
        for entry in data["entries"]:
            if not isinstance(entry, dict):
                raise KlingGateError("Kling ledger contains a non-object entry")
            _validate_plan_hash(entry.get("plan_hash"))
            shot_id = entry.get("shot_id")
            request_digest = entry.get("request_digest")
            if (not isinstance(shot_id, str) or not shot_id
                    or not isinstance(request_digest, str)
                    or not re.fullmatch(r"[0-9a-f]{64}", request_digest)):
                raise KlingGateError("Kling ledger entry identity is malformed")
            expected_key = _canonical_hash({
                "plan_hash": entry["plan_hash"], "shot_id": shot_id,
                "request_digest": request_digest, "model_id": MODEL_ID,
                "estimated_units": str(entry.get("estimated_units")),
                "budget_period": entry.get("budget_period"),
                "plan_budget_cap_units": str(entry.get("plan_budget_cap_units")),
                "account_budget_cap_units": str(entry.get("account_budget_cap_units")),
                "account_units_attested": str(entry.get("account_units_attested")),
                "account_attestation_timestamp": entry.get("account_attestation_timestamp"),
                "approval_hash": entry.get("approval_hash"),
            })
            if (entry.get("idempotency_key") != expected_key
                    or entry.get("external_task_id") != expected_key
                    or expected_key in seen):
                raise KlingGateError("Kling ledger idempotency evidence is invalid or duplicated")
            seen.add(expected_key)
            if entry.get("provider") != PROVIDER or entry.get("model_id") != MODEL_ID:
                raise KlingGateError("Kling ledger provider/model identity is invalid")
            if entry.get("status") not in PROVIDER_TASK_STATES | {"submitting", "unknown"}:
                raise KlingGateError("Kling ledger task status is invalid")
            try:
                amount = Decimal(str(entry.get("estimated_units")))
            except InvalidOperation as exc:
                raise KlingGateError("Kling ledger estimated units are invalid") from exc
            if not amount.is_finite() or amount < 0:
                raise KlingGateError("Kling ledger estimated units are invalid")
            if not _valid_period(entry.get("budget_period")):
                raise KlingGateError("Kling ledger budget period is invalid")
            for field in ("plan_budget_cap_units", "account_budget_cap_units", "account_units_attested"):
                try:
                    amount = Decimal(str(entry.get(field)))
                except InvalidOperation as exc:
                    raise KlingGateError(f"Kling ledger {field} is invalid") from exc
                if not amount.is_finite() or amount < 0:
                    raise KlingGateError(f"Kling ledger {field} is invalid")
            if (Decimal(str(entry["plan_budget_cap_units"])) > Decimal(str(entry["account_budget_cap_units"]))
                    or Decimal(str(entry["plan_budget_cap_units"])) > Decimal(str(entry["account_units_attested"]))):
                raise KlingGateError("Kling ledger budget hierarchy is invalid")
            if not isinstance(entry.get("approval_hash"), str) or not re.fullmatch(r"[0-9a-f]{64}", entry["approval_hash"]):
                raise KlingGateError("Kling ledger paid-approval hash is invalid")
            expected_approval = _canonical_hash({
                "provider": PROVIDER, "model_id": MODEL_ID,
                "plan_hash": entry["plan_hash"], "shot_id": shot_id,
                "request_digest": request_digest,
                "estimated_units": str(entry["estimated_units"]),
                "plan_budget_cap_units": str(Decimal(str(entry["plan_budget_cap_units"])).quantize(Decimal("0.01"))),
                "account_budget_cap_units": str(Decimal(str(entry["account_budget_cap_units"])).quantize(Decimal("0.01"))),
                "budget_period": entry["budget_period"],
                "account_units_attested": str(Decimal(str(entry["account_units_attested"])).quantize(Decimal("0.01"))),
                "account_attestation_timestamp": entry["account_attestation_timestamp"],
                "tariff_version": entry.get("tariff_version"),
                "tariff_source": entry.get("tariff_source"),
            })
            if (not isinstance(entry.get("tariff_version"), str)
                    or not isinstance(entry.get("tariff_source"), str)
                    or entry["approval_hash"] != expected_approval):
                raise KlingGateError("Kling ledger paid-approval evidence does not match its budget fields")
            created_at = entry.get("created_at_utc")
            try:
                created = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
                attested_at = datetime.fromisoformat(
                    str(entry.get("account_attestation_timestamp")).replace("Z", "+00:00"))
            except ValueError as exc:
                raise KlingGateError("Kling ledger timestamp is invalid") from exc
            if created.tzinfo is None or attested_at.tzinfo is None:
                raise KlingGateError("Kling ledger timestamps must include a timezone")
            if created.astimezone(timezone.utc) < attested_at.astimezone(timezone.utc):
                raise KlingGateError("Kling ledger creation predates its balance attestation")
            if created.astimezone(timezone.utc) > datetime.now(timezone.utc) + timedelta(seconds=60):
                raise KlingGateError("Kling ledger creation timestamp is in the future")
        return data

    @staticmethod
    def _unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate ledger key: {key}")
            result[key] = value
        return result

    def _write(self, dir_fd: int, data: dict[str, Any]) -> None:
        payload = json.dumps(data, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode("utf-8")
        if len(payload) > MAX_LEDGER_BYTES:
            raise KlingGateError("Kling ledger would exceed 16 MiB")
        temp = ".kling-ledger-" + secrets.token_hex(12) + ".tmp"
        fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=dir_fd)
        try:
            view = memoryview(payload)
            while view:
                written = os.write(fd, view)
                view = view[written:]
            os.fsync(fd)
        finally:
            os.close(fd)
        try:
            os.rename(temp, self.path.name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
            os.fsync(dir_fd)
        finally:
            try:
                os.unlink(temp, dir_fd=dir_fd)
            except FileNotFoundError:
                pass

    def reserve(self, key: str, entry: dict[str, Any], *,
                plan_budget_cap_units: Decimal,
                account_budget_cap_units: Decimal,
                budget_period: str,
                account_units_attested: Decimal,
                account_attestation_timestamp: str) -> dict[str, Any]:
        with self._locked() as lock:
            data = self._read(lock.dir_fd)
            for existing in data["entries"]:
                same_request = (
                    existing.get("plan_hash") == entry.get("plan_hash")
                    and existing.get("shot_id") == entry.get("shot_id")
                    and existing.get("request_digest") == entry.get("request_digest")
                    and existing.get("model_id") == entry.get("model_id")
                )
                if existing.get("idempotency_key") == key or same_request:
                    if existing.get("status") in {"submitting", "unknown"}:
                        raise PermissionError("Kling submission is already in-flight or outcome-unknown; reconcile by external_task_id, never retry")
                    return deepcopy(existing)
            estimate = Decimal(entry["estimated_units"])
            plan_reserved = sum((Decimal(item["estimated_units"]) for item in data["entries"]
                                 if item.get("plan_hash") == entry["plan_hash"]), Decimal("0"))
            account_reserved = sum((Decimal(item["estimated_units"]) for item in data["entries"]
                                    if item.get("budget_period") == budget_period), Decimal("0"))
            attested_at = _parse_fresh_timestamp(account_attestation_timestamp)
            reserved_since_attestation = Decimal("0")
            for item in data["entries"]:
                created_at = datetime.fromisoformat(
                    item["created_at_utc"].replace("Z", "+00:00"))
                if created_at.astimezone(timezone.utc) >= attested_at:
                    reserved_since_attestation += Decimal(item["estimated_units"])
            if reserved_since_attestation + estimate > account_units_attested:
                raise PermissionError("aggregate Kling submissions since the balance attestation exceed the attested available units")
            if plan_reserved + estimate > plan_budget_cap_units:
                raise PermissionError("aggregate Kling plan budget cap would be exceeded")
            if account_reserved + estimate > account_budget_cap_units:
                raise PermissionError("aggregate Kling account-period budget cap would be exceeded")
            stored = deepcopy(entry)
            stored["idempotency_key"] = key
            data["entries"].append(stored)
            self._write(lock.dir_fd, data)
            return deepcopy(stored)

    def update(self, key: str, **changes) -> dict[str, Any]:
        with self._locked() as lock:
            data = self._read(lock.dir_fd)
            for entry in data["entries"]:
                if entry.get("idempotency_key") == key:
                    entry.update(deepcopy(changes))
                    self._write(lock.dir_fd, data)
                    return deepcopy(entry)
        raise KlingGateError("Kling ledger entry does not exist")

    def update_if_matches(self, key: str, expected: dict[str, Any], **changes) -> dict[str, Any]:
        """Atomically compare-and-update one ledger entry under the ledger lock."""
        if not isinstance(expected, dict) or not expected:
            raise KlingGateError("ledger compare-and-update requires expected fields")
        with self._locked() as lock:
            data = self._read(lock.dir_fd)
            for entry in data["entries"]:
                if entry.get("idempotency_key") == key:
                    mismatches = [field for field, value in expected.items()
                                  if entry.get(field) != value]
                    if mismatches:
                        raise KlingGateError(
                            "Kling ledger changed during release validation: "
                            + ", ".join(sorted(mismatches)))
                    entry.update(deepcopy(changes))
                    self._write(lock.dir_fd, data)
                    return deepcopy(entry)
        raise KlingGateError("Kling ledger entry does not exist")

    def get(self, key: str) -> dict[str, Any] | None:
        with self._locked() as lock:
            data = self._read(lock.dir_fd)
            entry = next((item for item in data["entries"] if item.get("idempotency_key") == key), None)
            return deepcopy(entry) if entry else None


class KlingAPITransport:
    """Official Kling API transport. Instantiate only at explicit submit time."""
    def __init__(self, environ: dict[str, str] | None = None):
        self.environ = environ
        self.config = ADAPTER.load_config(environ)
        if self.config["model"] != MODEL_ID:
            raise KlingGateError("Kling Literary Canvas gate only permits KLING_VIDEO_MODEL=kling-4.0")

    def preflight(self, estimated_units: Decimal) -> dict[str, Any]:
        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
        query = urlencode({"start_time": now_ms - 86400000, "end_time": now_ms})
        # The provider documents QPS <= 1 for this account endpoint. Reuse
        # the account-ledger lock across processes and hold it for >1s.
        with Ledger()._locked():
            try:
                response = ADAPTER._request(
                    "GET", self.config["base_url"] + "/account/costs?" + query,
                    self.config)
            finally:
                time.sleep(1.05)
        data = response.get("data")
        if (not isinstance(data, dict) or data.get("code", 0) != 0
                or not isinstance(data.get("resource_pack_subscribe_infos"), list)):
            raise KlingGateError("Kling account preflight returned no resource-pack inventory")
        eligible = []
        for pack in data["resource_pack_subscribe_infos"]:
            if not isinstance(pack, dict):
                continue
            models = str(pack.get("resource_pack_applicable_models", ""))
            try:
                remaining = Decimal(str(pack.get("remaining_quantity", "0")))
            except InvalidOperation:
                continue
            if (remaining.is_finite() and remaining >= 0
                    and pack.get("status") == "online"
                    and "Kling 4.0" in models and remaining >= estimated_units):
                eligible.append({"resource_pack_id": pack.get("resource_pack_id"),
                                 "remaining_quantity": str(remaining),
                                 "resource_pack_name": pack.get("resource_pack_name")})
        if not eligible:
            raise PermissionError("Kling account preflight found no online Kling 4.0 package with sufficient reported units")
        return {"status": "PASS", "source": ACCOUNT_USAGE_SOURCE,
                "remaining_quantity_is_delayed": True, "eligible_packages": eligible,
                "checked_at_utc": datetime.now(timezone.utc).isoformat()}

    def submit(self, request: dict[str, Any], *, external_task_id: str) -> dict[str, Any]:
        if not re.fullmatch(r"[0-9a-f]{64}", external_task_id):
            raise KlingGateError("external_task_id must be a deterministic SHA-256 identifier")
        settings = deepcopy(request["settings"])
        if request.get("first_frame_path"):
            path = Path(request["first_frame_path"])
            if path.is_symlink() or not path.is_file():
                raise KlingGateError("first frame changed or is no longer a regular file")
            size = path.stat().st_size
            if size <= 0 or size > MAX_IMAGE_BYTES:
                raise KlingGateError("first frame changed or exceeds the 30 MiB limit")
            raw = path.read_bytes()
            _validate_first_frame_image(raw)
            if hashlib.sha256(raw).hexdigest() != request["first_frame_sha256"]:
                raise KlingGateError("first frame content changed after approval")
            body = {"contents": [{"type": "prompt", "text": request["prompt"]},
                                 {"type": "first_frame", "url": base64.b64encode(raw).decode("ascii"),
                                  "id": "first_frame"}],
                    "settings": settings,
                    "options": {"external_task_id": external_task_id,
                                "watermark_info": {"enabled": False}}}
            endpoint = "/image-to-video/" + MODEL_ID
        else:
            body = {"prompt": request["prompt"], "settings": settings,
                    "options": {"external_task_id": external_task_id,
                                "watermark_info": {"enabled": False}}}
            endpoint = "/text-to-video/" + MODEL_ID
        response = ADAPTER._request("POST", self.config["base_url"] + endpoint, self.config, body)
        data = response.get("data")
        if not isinstance(data, dict) or not isinstance(data.get("id"), str) or not data["id"]:
            raise KlingGateError("Kling response did not contain a provider task ID")
        return {"job_id": data["id"], "external_task_id": external_task_id,
                "status": str(data.get("status") or "submitted"),
                "request_id": response.get("request_id")}

    def get_job(self, external_task_id: str) -> dict[str, Any] | None:
        if not re.fullmatch(r"[0-9a-f]{64}", external_task_id):
            raise KlingGateError("external_task_id is invalid")
        raw = ADAPTER._request("GET", self.config["base_url"] + "/tasks?" +
                               urlencode({"external_task_ids": external_task_id}), self.config)
        data = raw.get("data")
        if isinstance(data, dict):
            items = data.get("result", [])
        else:
            items = data
        if not isinstance(items, list):
            raise KlingGateError("Kling external task query returned an invalid result")
        task = next((item for item in items if isinstance(item, dict)
                     and item.get("external_id") == external_task_id), None)
        if task is None or not isinstance(task.get("id"), str):
            return None
        # The external-ID lookup recovers the provider task ID; use the
        # canonical task query for final outputs, usage and billing details.
        detail = ADAPTER.query_video(task["id"], self.environ)
        return {
            "job_id": detail.get("provider_task_id"),
            "external_task_id": external_task_id,
            "status": str(detail.get("provider_status") or "unknown").lower(),
            "video_url": detail.get("video_url"),
            "watermark_url": detail.get("watermark_url"),
            "duration": detail.get("duration"),
            "usage": detail.get("usage", {}),
            "billing": detail.get("billing", []),
            "error": detail.get("error"),
        }


def submit(report: dict[str, Any], *, phase_b_phrase: str, plan_hash: str,
           shot_id: str, request: dict[str, Any],
           provider_confirmation: str, approval_hash: str,
           plan_budget_cap_units: Any, account_budget_cap_units: Any,
           budget_period: str, account_units_attested: Any,
           account_attestation_timestamp: str,
           transport, ledger: Ledger | None = None) -> dict[str, Any]:
    """Submit one exact audited shot. The caller must explicitly inject transport."""
    _validate_plan_hash(plan_hash)
    if provider_confirmation != CONFIRMATION_PHRASE:
        raise PermissionError("separate exact Kling 4.0 paid-submission confirmation required")
    expected_request_fields = {
        "provider", "model_id", "prompt", "settings", "first_frame_sha256",
        "tariff_version", "first_frame_path", "request_digest", "estimated_units",
    }
    if not isinstance(request, dict) or set(request) != expected_request_fields:
        raise KlingGateError("request fields do not match the exact Kling 4.0 gate schema")
    if request.get("provider") != PROVIDER or request.get("model_id") != MODEL_ID:
        raise KlingGateError("request must be a Kling 4.0 request built by this gate")
    settings = request.get("settings")
    if not isinstance(settings, dict):
        raise KlingGateError("Kling settings must be an object")
    options = {}
    for field in ("aspect_ratio", "duration", "resolution", "dynamic_range"):
        if field in settings:
            options[field] = settings[field]
    if "audio" in settings:
        raise KlingGateError("Kling 4.0 paid gate does not accept audio-mode overrides")
    frame_path = request.get("first_frame_path")
    frame_digest = request.get("first_frame_sha256")
    if frame_path is not None and "aspect_ratio" in settings:
        raise KlingGateError("Kling 4.0 image-to-video inherits aspect ratio from the first frame")
    try:
        canonical_settings = ADAPTER._build_settings(options)
    except Exception as exc:
        raise KlingGateError(str(exc)) from exc
    if canonical_settings != settings:
        raise KlingGateError("Kling settings contain unsupported or non-canonical fields")
    if (frame_path is None) != (frame_digest is None):
        raise KlingGateError("first-frame path and content digest must be supplied together")
    if "audio" in settings:
        raise KlingGateError("Kling 4.0 paid gate does not accept audio-mode overrides")
    if frame_path is not None and (not isinstance(frame_path, str) or not frame_path):
        raise KlingGateError("first-frame path must be a non-empty string")
    if frame_digest is not None and (
            not isinstance(frame_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", frame_digest)):
        raise KlingGateError("first-frame digest must be a lowercase SHA-256")
    material = {key: request[key] for key in (
        "provider", "model_id", "prompt", "settings", "first_frame_sha256", "tariff_version"
    )}
    if request.get("request_digest") != _canonical_hash(material):
        raise KlingGateError("Kling request digest does not match its approved fields")
    tariff_estimate = estimate_units({
        "duration": request["settings"]["duration"],
        "resolution": request["settings"]["resolution"],
        "dynamic_range": request["settings"].get("dynamic_range", "sdr"),
    })
    if request.get("estimated_units") != str(tariff_estimate):
        raise KlingGateError("Kling unit estimate is not in canonical tariff format")
    estimated = _decimal(request.get("estimated_units"), "estimated_units")
    plan_cap = _decimal(plan_budget_cap_units, "plan_budget_cap_units")
    account_cap = _decimal(account_budget_cap_units, "account_budget_cap_units")
    attested_units = _decimal(account_units_attested, "account_units_attested")
    _parse_fresh_timestamp(account_attestation_timestamp)
    if plan_cap > account_cap:
        raise PermissionError("plan budget cap cannot exceed the monthly account budget cap")
    if plan_cap > attested_units:
        raise PermissionError("plan budget cap cannot exceed the user-attested available balance")
    if estimated > plan_cap or estimated > account_cap or estimated > attested_units:
        raise PermissionError("estimated Kling units exceed the approved cap or user-attested available balance")
    if not _valid_period(budget_period) or budget_period != _period_now():
        raise KlingGateError("budget_period must be the current UTC YYYY-MM month")

    current_routing_text = CLI.read_text_secure(ROUTING.DEFAULT_ROUTING_PATH)
    current_routing = VALIDATE.strict_loads(current_routing_text)
    queue = ENGINE.dispatch(report, phase_b_phrase, plan_hash,
                            current_routing=current_routing)
    node = next((item for item in report["plan"]["nodes"] if item.get("shot_id") == shot_id), None)
    job = next((item for item in queue["jobs"] if item.get("shot_id") == shot_id), None)
    if node is None or job is None:
        raise KlingGateError("shot_id is not present in the audited and dispatched plan")
    candidate = node.get("active_candidate") or {}
    approved_prompt = candidate.get("visual_prompt")
    if not isinstance(approved_prompt, str) or request["prompt"] != approved_prompt:
        raise PermissionError("Kling prompt must exactly match the audited active_candidate.visual_prompt")
    if request.get("tariff_version") != TARIFF_VERSION:
        raise KlingGateError("Kling tariff snapshot changed; regenerate approval")

    expected_approval = approval_digest(
        plan_hash, shot_id, request, plan_cap, account_cap, budget_period,
        attested_units, account_attestation_timestamp)
    if approval_hash != expected_approval:
        raise PermissionError("Kling paid-approval digest does not match request, plan, tariff, and budget")

    key = _canonical_hash({"plan_hash": plan_hash, "shot_id": shot_id,
                           "request_digest": request["request_digest"],
                           "model_id": MODEL_ID,
                           "estimated_units": str(estimated),
                           "budget_period": budget_period,
                           "plan_budget_cap_units": str(plan_cap),
                           "account_budget_cap_units": str(account_cap),
                           "account_units_attested": str(attested_units),
                           "account_attestation_timestamp": account_attestation_timestamp,
                           "approval_hash": approval_hash})
    external_task_id = key
    ledger = ledger or Ledger()
    existing = ledger.get(key)
    if existing:
        if existing.get("status") in {"submitting", "unknown"}:
            raise PermissionError("Kling submission outcome is unresolved; query by external_task_id and never blind-retry")
        return {**existing, "idempotent_replay": True}

    preflight = transport.preflight(estimated)
    if not isinstance(preflight, dict) or preflight.get("status") != "PASS":
        raise PermissionError("Kling account/package preflight did not PASS")
    entry = {
        "idempotency_key": key, "external_task_id": external_task_id,
        "plan_hash": plan_hash, "shot_id": shot_id, "provider": PROVIDER,
        "model_id": MODEL_ID, "request_digest": request["request_digest"],
        "estimated_units": str(estimated), "plan_budget_cap_units": str(plan_cap),
        "account_budget_cap_units": str(account_cap), "budget_period": budget_period,
        "tariff_version": TARIFF_VERSION, "tariff_source": TARIFF_SOURCE,
        "approval_hash": approval_hash,
        "account_units_attested": str(attested_units),
        "account_attestation_timestamp": account_attestation_timestamp,
        "preflight": VALIDATE.redact(preflight), "status": "submitting",
        "job_id": None, "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    reserved = ledger.reserve(
        key, entry, plan_budget_cap_units=plan_cap,
        account_budget_cap_units=account_cap, budget_period=budget_period,
        account_units_attested=attested_units,
        account_attestation_timestamp=account_attestation_timestamp)
    if reserved.get("status") != "submitting":
        return {**reserved, "idempotent_replay": True}
    reserved_state = {
        "status": "submitting",
        "external_task_id": external_task_id,
        "request_digest": request["request_digest"],
        "approval_hash": approval_hash,
    }
    def reconciled_advanced_state():
        latest = ledger.get(key)
        if (latest and latest.get("external_task_id") == external_task_id
                and latest.get("status") in PROVIDER_TASK_STATES
                and latest.get("job_id")):
            return latest
        return None
    try:
        response = transport.submit(deepcopy(request), external_task_id=external_task_id)
    except Exception as exc:
        try:
            ledger.update_if_matches(
                key, reserved_state, status="unknown",
                error=f"{type(exc).__name__}: {exc}",
                outcome_resolution="query external_task_id; no retry")
        except KlingGateError:
            # A concurrent reconciliation may already have recorded a newer state.
            latest = reconciled_advanced_state()
            if latest is not None:
                return latest
        raise PermissionError("Kling submit outcome is unknown; reconcile by external_task_id, never retry") from exc
    if not isinstance(response, dict) or not response.get("job_id"):
        try:
            ledger.update_if_matches(
                key, reserved_state, status="unknown",
                error="provider response omitted task ID",
                outcome_resolution="query external_task_id; no retry")
        except KlingGateError:
            latest = reconciled_advanced_state()
            if latest is not None:
                return latest
        raise PermissionError("Kling response has no task ID; outcome unknown and retry blocked")
    provider_status = str(response.get("status") or "submitted").lower()
    if provider_status not in PROVIDER_TASK_STATES:
        try:
            ledger.update_if_matches(
                key, reserved_state, status="unknown",
                job_id=str(response["job_id"]),
                error="provider returned an unrecognized task status",
                outcome_resolution="query external_task_id; no retry")
        except KlingGateError:
            latest = reconciled_advanced_state()
            if latest is not None:
                return latest
        raise PermissionError("Kling returned an unrecognized task status; outcome requires reconciliation")
    try:
        return ledger.update_if_matches(
            key, reserved_state, status=provider_status,
            job_id=str(response["job_id"]),
            provider_request_id=response.get("request_id"),
            external_task_id=external_task_id)
    except KlingGateError:
        # A poll/reconciliation may have advanced the task while POST was in flight.
        latest = ledger.get(key)
        if latest and latest.get("external_task_id") == external_task_id:
            return latest
        raise


def poll_task(key: str, *, transport, ledger: Ledger | None = None) -> dict[str, Any]:
    """Read provider state and billing for an existing task; never submits.

    Hold the account ledger lock across the provider read and durable update.
    This serializes concurrent pollers so an older response cannot overwrite a
    newer response. Terminal provider states cannot change, but same-state polls may refresh delayed
    output URLs and billing metadata. Status rank cannot move backwards if the
    provider's read replica is briefly stale.
    """
    ledger = ledger or Ledger()
    with ledger._locked() as lock:
        data = ledger._read(lock.dir_fd)
        entry = next((item for item in data["entries"]
                      if item.get("idempotency_key") == key), None)
        if entry is None:
            raise KlingGateError("unknown Kling idempotency key")
        validate_ledger_entry(key, entry)
        current_status = entry.get("status")
        result = transport.get_job(entry["external_task_id"])
        if (not isinstance(result, dict) or not result.get("job_id")
                or result.get("external_task_id") != entry["external_task_id"]):
            raise PermissionError("Kling has not returned a matching external_task_id; retain ledger state and resolve manually")
        if entry.get("job_id") and str(result["job_id"]) != str(entry["job_id"]):
            raise KlingGateError("Kling task ID changed for the same external_task_id")
        provider_status = str(result.get("status") or "unknown").lower()
        if provider_status not in PROVIDER_TASK_STATES:
            raise PermissionError("Kling returned an unrecognized task status; retain blocked state")
        rank = {"submitting": 0, "unknown": 0, "submitted": 1,
                "processing": 2, "succeeded": 3, "failed": 3}
        if (current_status in {"succeeded", "failed"} and provider_status != current_status
                or rank[provider_status] < rank.get(current_status, 0)):
            return deepcopy(entry)
        entry.update(
            status=provider_status, job_id=str(result["job_id"]),
            video_url=result.get("video_url"),
            watermark_url=result.get("watermark_url"),
            actual_duration=result.get("duration"),
            usage=result.get("usage", {}),
            billing=result.get("billing", []),
            provider_error=result.get("error"),
            last_polled_at_utc=datetime.now(timezone.utc).isoformat(),
        )
        ledger._write(lock.dir_fd, data)
        return deepcopy(entry)


def reconcile_unknown(key: str, *, transport, ledger: Ledger | None = None) -> dict[str, Any]:
    ledger = ledger or Ledger()
    entry = ledger.get(key)
    if not entry:
        raise KlingGateError("unknown Kling idempotency key")
    if entry.get("status") not in {"unknown", "submitting"}:
        return entry
    return poll_task(key, transport=transport, ledger=ledger)


def validate_ledger_entry(key: str, entry: dict[str, Any]) -> dict[str, Any]:
    """Validate provider/model and immutable approval identity before local use."""
    if not isinstance(entry, dict) or entry.get("provider") != PROVIDER or entry.get("model_id") != MODEL_ID:
        raise KlingGateError("Kling ledger entry provider/model mismatch")
    _validate_plan_hash(entry.get("plan_hash"))
    expected_key = _canonical_hash({
        "plan_hash": entry["plan_hash"], "shot_id": entry.get("shot_id"),
        "request_digest": entry.get("request_digest"), "model_id": MODEL_ID,
        "estimated_units": str(entry.get("estimated_units")),
        "budget_period": entry.get("budget_period"),
        "plan_budget_cap_units": str(entry.get("plan_budget_cap_units")),
        "account_budget_cap_units": str(entry.get("account_budget_cap_units")),
        "account_units_attested": str(entry.get("account_units_attested")),
        "account_attestation_timestamp": entry.get("account_attestation_timestamp"),
        "approval_hash": entry.get("approval_hash"),
    })
    if (key != expected_key or entry.get("idempotency_key") != expected_key
            or entry.get("external_task_id") != expected_key):
        raise KlingGateError("Kling ledger idempotency evidence does not match its fields")
    return entry


def write_back(queue: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    validate_ledger_entry(entry.get("idempotency_key"), entry)
    if queue.get("plan_hash") != entry.get("plan_hash"):
        raise KlingGateError("Kling ledger plan hash does not match queue")
    if entry.get("status") not in PROVIDER_TASK_STATES or not entry.get("job_id"):
        raise KlingGateError("cannot write back an unresolved or unrecognized Kling task")
    updated = deepcopy(queue)
    for job in updated.get("jobs", []):
        if job.get("shot_id") == entry.get("shot_id"):
            job["provider_submission"] = True
            job["provider"] = PROVIDER
            job["provider_model_id"] = MODEL_ID
            job["provider_job_id"] = entry["job_id"]
            job["provider_external_task_id"] = entry["external_task_id"]
            job["provider_status"] = entry["status"]
            job["execution"] = "PROVIDER_SUBMITTED"
            return updated
    raise KlingGateError("Kling ledger shot is not present in queue")
