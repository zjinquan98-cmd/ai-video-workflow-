"""Krea provider adapter for Literary Canvas (gated, transport-injected).

Catalog status (2026-12-13, read-only via the connected Krea connector:
list_models + get_model_schema): the model IDs and input schemas below
exist in the Krea catalog.  That is CATALOG_VERIFIED only.  No live
generation has been run through this adapter, so nothing here is
LIVE_TESTED, and account entitlement / credit prices are UNVERIFIED.

Safety contract:
- The adapter never reads, stores, or logs credentials.  The caller
  injects a transport object with ``submit(request) -> dict`` and
  ``get_job(job_id) -> dict``; in production that transport is the
  already-authorized Krea connector, in tests it is a fake.
- Submission requires ALL of: audit PASS, no flagged_hold node, the
  exact Phase B confirmation phrase bound to the plan_hash, and a
  user-approved credits cap that covers the estimated cost.
- Idempotency: every submission carries a deterministic idempotency
  key (plan_hash + shot + model + request digest).  A ledger records
  submitted keys; replaying the same key returns the recorded job
  instead of submitting again.  If a submit outcome is unknown
  (transport raised after possibly starting a job), the ledger entry
  stays ``unknown`` and resubmission is refused until ``get_job``
  resolves it -- never blind-retry a possibly-charged job.
- HappyWan on Krea is a video model, not a text/style model.  The
  prompt_style route therefore records a purpose mismatch: storyboard
  wording/style can only be embedded in a video prompt.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import secrets
import stat
import fcntl
from datetime import datetime, timezone
from copy import deepcopy
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
LEDGER_ROOT = REPO_ROOT / "runs" / "literary-canvas" / "provider-ledger"


def ledger_path_for_plan(plan_hash: str) -> Path:
    if (not isinstance(plan_hash, str) or len(plan_hash) != 64
            or any(char not in "0123456789abcdef" for char in plan_hash)):
        raise ValueError("plan_hash must be a lowercase SHA-256 hex string")
    return LEDGER_ROOT / f"{plan_hash}.json"


def _load_sibling(name: str):
    path = SKILL_DIR / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(
        f"literary_canvas_krea_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


VALIDATE = _load_sibling("validate")
ENGINE = _load_sibling("engine")
ROUTING = _load_sibling("routing")
CLI = _load_sibling("cli")

PROVIDER = "krea"
PROVIDER_CONFIRMATION_PHRASE = "确认提交Krea"
CATALOG_VERIFIED_AT = "2026-12-13"

# model_id -> catalog facts from get_model_schema (2026-12-13).
CATALOG: dict[str, dict[str, Any]] = {
    "google/nano-banana-3": {
        "capability": "character_anchors", "category": "image",
        "display_model": "Nano Banana 3", "required": ["prompt"],
        "allowed": {"aspect_ratio", "background", "height", "image_urls",
                    "mask_url", "output_format", "prompt", "resolution",
                    "thinking_level", "width"},
        "enums": {"aspect_ratio": ["4:1", "21:9", "1:1", "4:3", "3:2",
                                   "2:3", "5:4", "4:5", "3:4", "16:9",
                                   "9:16", "1:4", "1:8"],
                  "resolution": ["1K", "2K", "4K", "8K"]},
    },
    "google/nano-banana-2.1": {
        "capability": "character_anchors", "category": "image",
        "display_model": "gemini-nano-banana-2.1", "required": ["prompt"],
        "allowed": {"aspect_ratio", "height", "image_urls", "prompt",
                    "resolution", "thinking_level", "width"},
        "enums": {"aspect_ratio": ["4:1", "21:9", "1:1", "4:3", "3:2",
                                   "2:3", "5:4", "4:5", "3:4", "16:9",
                                   "9:16", "1:4", "1:8"],
                  "resolution": ["1K", "2K", "4K"]},
    },
    "openai/gpt-image-2.5-flare": {
        "capability": "keyframes", "category": "image",
        "display_model": "GPT-Image-2.5 Flare 快版",
        "required": ["prompt", "aspect_ratio", "resolution"],
        "allowed": {"aspect_ratio", "background", "image_urls", "prompt",
                    "quality", "resolution"},
        "enums": {"aspect_ratio": ["16:9", "2:1", "3:2", "4:3", "1:1",
                                   "3:4", "2:3", "1:2", "9:16"],
                  "resolution": ["1K", "2K", "4K"],
                  "quality": ["low", "medium", "high", "xhigh", "max"]},
    },
    "openai/gpt-image-2.5-sunburst": {
        "capability": "keyframes", "category": "image",
        "display_model": "GPT-Image-2.5 Sunburst seedance5.5精修版",
        "required": ["prompt", "aspect_ratio", "resolution"],
        "allowed": {"aspect_ratio", "image_urls", "prompt", "quality",
                    "resolution"},
        "enums": {"aspect_ratio": ["16:9", "2:1", "3:2", "4:3", "1:1",
                                   "3:4", "2:3", "1:2", "9:16"],
                  "resolution": ["1K", "2K", "4K"],
                  "quality": ["low", "medium", "high", "xhigh", "max"]},
    },
    "openai/gpt-image-2.6-flare": {
        "capability": "keyframes", "category": "image",
        "display_model": "GPT Image 2.6",
        "required": ["prompt", "aspect_ratio", "resolution"],
        "allowed": {"aspect_ratio", "background", "frame_count",
                    "frame_duration_ms", "image_urls", "output_format",
                    "prompt", "quality", "resolution"},
        "enums": {"aspect_ratio": ["16:9", "2:1", "3:2", "4:3", "1:1",
                                   "3:4", "2:3", "1:2", "9:16"],
                  "resolution": ["1K", "2K", "4K"],
                  "quality": ["low", "medium", "high", "xhigh", "max"]},
    },
    "openai/gpt-image-2.6-sunburst": {
        "capability": "keyframes", "category": "image",
        "display_model": "GPT Image 2.6",
        "required": ["prompt", "aspect_ratio", "resolution"],
        "allowed": {"aspect_ratio", "frame_count", "frame_duration_ms",
                    "image_urls", "output_format", "prompt", "quality",
                    "resolution"},
        "enums": {"aspect_ratio": ["16:9", "2:1", "3:2", "4:3", "1:1",
                                   "3:4", "2:3", "1:2", "9:16"],
                  "resolution": ["1K", "2K", "4K"],
                  "quality": ["low", "medium", "high", "xhigh", "max"]},
    },
    "alibaba/happywan": {
        "capability": "prompt_style", "category": "video",
        "display_model": "HappyWan", "required": ["prompt"],
        "allowed": {"aspect_ratio", "duration", "end_image",
                    "extend_direction", "generate_audio", "prompt",
                    "reference_audios", "reference_images",
                    "reference_videos", "resolution", "start_image",
                    "task"},
        "enums": {"aspect_ratio": ["adaptive", "21:9", "16:9", "4:3",
                                   "1:1", "3:4", "9:16"],
                  "resolution": ["480p", "720p", "1080p"]},
        "purpose_mismatch": (
            "video model, not a text/style model; storyboard wording "
            "and style rules can only be embedded in the video prompt, "
            "no prompt_text output is produced"),
    },
    "alibaba/happywan-prime": {
        "capability": "prompt_style", "category": "video",
        "display_model": "HappyWan Prime", "required": ["prompt"],
        "allowed": {"aspect_ratio", "duration", "end_image",
                    "extend_direction", "generate_audio", "prompt",
                    "reference_audios", "reference_images",
                    "reference_videos", "resolution", "start_image",
                    "task"},
        "enums": {"aspect_ratio": ["adaptive", "21:9", "16:9", "4:3",
                                   "1:1", "3:4", "9:16"],
                  "resolution": ["480p", "720p", "1080p"]},
        "purpose_mismatch": (
            "video model, not a text/style model; storyboard wording "
            "and style rules can only be embedded in the video prompt, "
            "no prompt_text output is produced"),
    },
    "bytedance/seedance-2-5": {
        "capability": "video", "category": "video",
        "display_model": "Seedance 2.5", "required": ["prompt"],
        "allowed": {"aspect_ratio", "draft", "draft_job_id", "duration",
                    "effects", "end_image", "enhance_prompt",
                    "generate_audio", "output_format", "prompt",
                    "reference_audios", "reference_images",
                    "reference_videos", "resolution", "seed",
                    "start_image"},
        "enums": {"aspect_ratio": ["16:9", "4:3", "1:1", "3:4", "9:16",
                                   "21:9"],
                  "resolution": ["480p", "720p", "1080p", "4k"]},
    },
    "bytedance/seedance-2-5-flash": {
        "capability": "video", "category": "video",
        "display_model": "Seedance 2.5 Flash", "required": ["prompt"],
        "allowed": {"aspect_ratio", "duration", "effects", "end_image",
                    "enhance_prompt", "generate_audio", "output_format",
                    "prompt", "reference_audios", "reference_images",
                    "reference_videos", "resolution", "seed",
                    "start_image"},
        "enums": {"aspect_ratio": ["16:9", "4:3", "1:1", "3:4", "9:16",
                                   "21:9"],
                  "resolution": ["480p", "720p"]},
    },
    "bytedance/seedance-2": {
        "capability": "video", "category": "video",
        "display_model": "Seedance 2.0", "required": ["prompt"],
        "allowed": {"aspect_ratio", "duration", "effects", "end_image",
                    "enhance_prompt", "generate_audio", "prompt",
                    "reference_audios", "reference_images",
                    "reference_videos", "resolution", "seed",
                    "start_image", "upscale"},
        "enums": {"aspect_ratio": ["16:9", "4:3", "1:1", "3:4", "9:16",
                                   "21:9"],
                  "resolution": ["480p", "720p", "1080p", "4k"]},
    },
}

SECRET_HINTS = ("api_key", "apikey", "token", "password", "secret",
                "credential", "authorization")


def catalog_status() -> dict[str, Any]:
    return {
        "provider": PROVIDER,
        "verification": "CATALOG_VERIFIED",
        "catalog_verified_at": CATALOG_VERIFIED_AT,
        "live_tested": False,
        "models": sorted(CATALOG),
    }


def build_request(model_id: str, prompt: str,
                  params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate a generation request against the catalog schema facts."""
    entry = CATALOG.get(model_id)
    if entry is None:
        raise ValueError(f"model not in verified Krea catalog: {model_id}")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string")
    params = dict(params or {})
    if "prompt" in params:
        raise ValueError("pass prompt separately, not inside params")
    secret = [k for k in params
              if any(h in str(k).lower() for h in SECRET_HINTS)]
    if secret:
        raise ValueError(f"params must not contain secret fields {secret}")
    unknown = set(params) - entry["allowed"]
    if unknown:
        raise ValueError(
            f"{model_id}: unknown params {sorted(unknown)} "
            f"(allowed: {sorted(entry['allowed'])})")
    payload = {"prompt": prompt, **params}
    missing = [f for f in entry["required"] if f not in payload]
    if missing:
        raise ValueError(f"{model_id}: missing required params {missing}")
    for field, allowed_values in entry["enums"].items():
        if field in payload and payload[field] not in allowed_values:
            raise ValueError(
                f"{model_id}: {field}={payload[field]!r} not in "
                f"{allowed_values}")
    VALIDATE.check_json_value(payload)
    request = {
        "provider": PROVIDER,
        "model_id": model_id,
        "category": entry["category"],
        "capability": entry["capability"],
        "display_model": entry["display_model"],
        "verification": "CATALOG_VERIFIED",
        "input": VALIDATE.redact(deepcopy(payload)),
    }
    if entry.get("purpose_mismatch"):
        request["purpose_mismatch"] = entry["purpose_mismatch"]
    request["request_digest"] = VALIDATE.digest(request["input"])
    return request


def idempotency_key(plan_hash: str, shot_id: str, request: dict) -> str:
    material = "|".join([plan_hash, str(shot_id), request["model_id"],
                         request["request_digest"]])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()

def provider_approval_digest(plan_hash: str, shot_id: str, request: dict,
                             estimated_credits, credits_cap) -> str:
    """Hash the exact paid-generation request and the user's budget ceiling."""
    return VALIDATE.digest({
        "provider": PROVIDER,
        "plan_hash": plan_hash,
        "shot_id": shot_id,
        "model_id": request["model_id"],
        "request_digest": request["request_digest"],
        "estimated_credits": estimated_credits,
        "credits_cap": credits_cap,
    })


class Ledger:
    """Cross-process serialized, no-follow JSON ledger.

    A durable path is mandatory for submission. The lock and ledger are opened
    relative to a directory descriptor, so symlinked parent/final paths fail
    closed. Each reservation reloads under flock before checking the budget.
    """

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else None
        self.entries: dict[str, dict[str, Any]] = {}
        if self.path is not None:
            self._transaction(lambda entries: (None, False))

    def _open_parent(self):
        if self.path is None:
            raise PermissionError("provider submission requires a durable ledger path")
        path = Path(os.path.abspath(os.fspath(self.path)))
        if not path.name or path.name in {".", ".."}:
            raise ValueError("ledger path must name a file")
        required = (hasattr(os, "O_DIRECTORY") and hasattr(os, "O_NOFOLLOW")
                    and os.open in os.supports_dir_fd
                    and os.rename in os.supports_dir_fd
                    and os.unlink in os.supports_dir_fd)
        if not required:
            raise OSError("secure ledger requires POSIX dir_fd and no-follow support")
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        directory_fd = os.open(path.anchor, flags)
        try:
            for component in path.parent.parts[1:]:
                if component in {"", ".", ".."}:
                    raise ValueError("ledger path contains invalid directory component")
                try:
                    os.mkdir(component, mode=0o700, dir_fd=directory_fd)
                except FileExistsError:
                    pass
                next_fd = os.open(component, flags, dir_fd=directory_fd)
                os.close(directory_fd)
                directory_fd = next_fd
            parent_stat = os.fstat(directory_fd)
            if (hasattr(os, "getuid") and parent_stat.st_uid != os.getuid()) or (
                parent_stat.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
            ):
                raise PermissionError("ledger parent directory is not privately owned")
            return directory_fd, path.name
        except Exception:
            os.close(directory_fd)
            raise

    @staticmethod
    def _read_at(directory_fd: int, filename: str):
        try:
            fd = os.open(
                filename,
                os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0),
                dir_fd=directory_fd,
            )
        except FileNotFoundError:
            return {}
        try:
            file_stat = os.fstat(fd)
            if (not stat.S_ISREG(file_stat.st_mode)
                    or (hasattr(os, "getuid") and file_stat.st_uid != os.getuid())
                    or (file_stat.st_mode & 0o077)):
                raise PermissionError("ledger file must be a private owned regular file")
            chunks = []
            total = 0
            while True:
                chunk = os.read(fd, 1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > VALIDATE.MAX_FILE_BYTES:
                    raise ValueError("ledger file exceeds maximum size")
                chunks.append(chunk)
            data = VALIDATE.strict_loads(b"".join(chunks).decode("utf-8"))
        finally:
            os.close(fd)
        if not isinstance(data, dict) or data.get("kind") != "literary-canvas-krea-ledger":
            raise ValueError("ledger file is not a literary-canvas Krea ledger")
        entries = data.get("entries")
        if not isinstance(entries, dict) or any(
            not isinstance(key, str) or not isinstance(value, dict)
            for key, value in entries.items()
        ):
            raise ValueError("ledger entries must be an object of objects")
        return entries

    @staticmethod
    def _write_at(directory_fd: int, filename: str, entries: dict[str, Any]):
        payload = json.dumps(
            {"kind": "literary-canvas-krea-ledger", "entries": entries},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
        temp_name = f".{filename}.{secrets.token_hex(12)}.tmp"
        fd = os.open(
            temp_name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=directory_fd,
        )
        try:
            view = memoryview(payload)
            while view:
                written = os.write(fd, view)
                if written <= 0:
                    raise OSError("short write while saving Krea ledger")
                view = view[written:]
            os.fsync(fd)
        except Exception:
            os.close(fd)
            try:
                os.unlink(temp_name, dir_fd=directory_fd)
            except FileNotFoundError:
                pass
            raise
        os.close(fd)
        try:
            os.replace(
                temp_name, filename,
                src_dir_fd=directory_fd, dst_dir_fd=directory_fd,
            )
            os.fsync(directory_fd)
        except Exception:
            try:
                os.unlink(temp_name, dir_fd=directory_fd)
            except FileNotFoundError:
                pass
            raise

    def _transaction(self, operation):
        directory_fd, filename = self._open_parent()
        lock_fd = None
        try:
            lock_name = filename + ".lock"
            lock_fd = os.open(
                lock_name,
                os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW,
                0o600,
                dir_fd=directory_fd,
            )
            lock_stat = os.fstat(lock_fd)
            if (not stat.S_ISREG(lock_stat.st_mode)
                    or (hasattr(os, "getuid") and lock_stat.st_uid != os.getuid())
                    or lock_stat.st_nlink != 1
                    or (lock_stat.st_mode & 0o077)):
                raise PermissionError("ledger lock must be a private owned regular file")
            fcntl.flock(lock_fd, fcntl.LOCK_EX)
            entries = self._read_at(directory_fd, filename)
            result, changed = operation(entries)
            if changed:
                self._write_at(directory_fd, filename, entries)
            self.entries = deepcopy(entries)
            return result
        finally:
            if lock_fd is not None:
                try:
                    fcntl.flock(lock_fd, fcntl.LOCK_UN)
                finally:
                    os.close(lock_fd)
            os.close(directory_fd)

    def get(self, key: str):
        return self._transaction(
            lambda entries: (deepcopy(entries.get(key)), False)
        )

    def reserve(self, key: str, entry: dict[str, Any]):
        def operation(entries):
            existing = entries.get(key)
            if existing is not None:
                return deepcopy(existing), False
            plan_hash = entry["plan_hash"]
            cap = entry["credits_cap"]
            prior = [
                value for value in entries.values()
                if value.get("plan_hash") == plan_hash
            ]
            for value in prior:
                prior_cap = value.get("credits_cap")
                if (isinstance(prior_cap, bool)
                        or not isinstance(prior_cap, (int, float))
                        or not math.isfinite(prior_cap)
                        or float(prior_cap) != float(cap)):
                    raise PermissionError(
                        "all submissions for one plan must share one credits cap"
                    )
            reserved = sum(float(value.get("estimated_credits", 0))
                           for value in prior)
            if reserved + float(entry["estimated_credits"]) > float(cap):
                raise PermissionError(
                    "aggregate plan credits would exceed the user-approved cap"
                )
            entries[key] = VALIDATE.redact(deepcopy(entry))
            return None, True
        return self._transaction(operation)

    def put(self, key: str, entry: dict[str, Any]) -> None:
        def operation(entries):
            if key not in entries:
                raise ValueError(f"cannot update missing ledger reservation: {key}")
            entries[key] = VALIDATE.redact(deepcopy(entry))
            return None, True
        self._transaction(operation)

def _check_credits(estimated_credits, credits_cap) -> None:
    for name, value in (("estimated_credits", estimated_credits),
                        ("credits_cap", credits_cap)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value) or value < 0:
            raise PermissionError(
                f"{name} must be a finite non-negative number; "
                "submission requires a user-approved credits cap")
    if estimated_credits > credits_cap:
        raise PermissionError(
            f"estimated credits {estimated_credits} exceed the "
            f"user-approved cap {credits_cap}; not submitting")


def _validate_request_binding(request: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(request, dict):
        raise ValueError("provider request must be an object")
    model_id = request.get("model_id")
    payload = request.get("input")
    if not isinstance(payload, dict) or not isinstance(payload.get("prompt"), str):
        raise ValueError("provider request input must contain a prompt")
    params = {key: value for key, value in payload.items() if key != "prompt"}
    expected = build_request(model_id, payload["prompt"], params)
    if VALIDATE.digest(expected) != VALIDATE.digest(request):
        raise ValueError(
            "provider request metadata does not match its verified catalog schema"
        )
    return CATALOG[model_id]


def _validate_route_binding(report: dict[str, Any], request: dict[str, Any]) -> None:
    capability = request.get("capability")
    routes = ((report.get("plan") or {}).get("model_routing") or {}).get("routes")
    if not isinstance(routes, list):
        raise PermissionError("audited plan has no model routing contracts")
    route = next((item for item in routes
                  if isinstance(item, dict) and item.get("capability") == capability), None)
    if route is None:
        raise PermissionError(f"no audited provider route for capability: {capability}")
    if route.get("provider") != PROVIDER or route.get("verification") != "CATALOG_VERIFIED":
        raise PermissionError("audited route is not verified for Krea submission")
    allowed_models = set()
    primary = route.get("provider_model_id")
    if isinstance(primary, str) and primary:
        allowed_models.add(primary)
    for step in route.get("fallback", []):
        if (isinstance(step, dict)
                and step.get("mode") in {"variant_degrade", "model_degrade"}
                and step.get("provider") == PROVIDER
                and step.get("verification") == "CATALOG_VERIFIED"
                and isinstance(step.get("provider_model_id"), str)):
            allowed_models.add(step["provider_model_id"])
    if request.get("model_id") not in allowed_models:
        raise PermissionError(
            "requested model is not approved by the audited capability route"
        )


def _validate_prompt_binding(report: dict[str, Any], shot_id: str,
                             request: dict[str, Any]) -> None:
    source = ((report.get("audit_inputs") or {}).get("source") or {})
    shots = source.get("shots")
    if not isinstance(shots, list):
        raise PermissionError("audited source has no shot list for prompt binding")
    shot = next((item for item in shots
                 if isinstance(item, dict) and item.get("shot_id") == shot_id), None)
    if shot is None:
        raise PermissionError("provider prompt shot is absent from audited source")
    candidate = shot.get("candidate")
    fields = (
        "prompt", "visual_prompt", "video_prompt", "image_prompt",
        "keyframe_description", "character_anchor_prompt", "character_prompt",
    )
    approved_prompts = {
        value for value in (
            [shot.get(field) for field in fields]
            + ([candidate.get(field) for field in fields]
               if isinstance(candidate, dict) else [])
        )
        if isinstance(value, str) and value.strip()
    }
    if request["input"]["prompt"] not in approved_prompts:
        raise PermissionError(
            "provider prompt is not an exact prompt in the audited shot candidate; "
            "revise and re-audit before submission"
        )


def _preflight_quote(transport, request, credits_cap, estimated_credits):
    preflight = getattr(transport, "preflight", None)
    if not callable(preflight):
        raise PermissionError(
            "provider preflight is required; account permission and price must be verified"
        )
    quote = preflight(deepcopy(request))
    if not isinstance(quote, dict):
        raise PermissionError("provider preflight must return a quote object")
    if quote.get("provider") != PROVIDER or quote.get("model_id") != request["model_id"]:
        raise PermissionError("provider preflight quote identity mismatch")
    if quote.get("authorized") is not True or quote.get("price_verified") is not True:
        raise PermissionError("provider account permission and price are not verified")
    quote_id = quote.get("quote_id")
    if (not isinstance(quote_id, str) or not quote_id.strip()
            or len(quote_id) > 256):
        raise PermissionError("provider preflight quote_id is required")
    expires_at = quote.get("expires_at")
    if not isinstance(expires_at, str):
        raise PermissionError("provider preflight quote expiry is required")
    try:
        expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PermissionError("provider preflight quote expiry is invalid") from exc
    if expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
        raise PermissionError("provider preflight quote is expired or lacks a timezone")
    quoted_credits = quote.get("quoted_credits")
    _check_credits(quoted_credits, credits_cap)
    _check_credits(estimated_credits, credits_cap)
    if estimated_credits < quoted_credits:
        raise PermissionError("caller estimate is below the verified provider quote")
    return {
        "quote_id": quote_id,
        "quoted_credits": quoted_credits,
        "expires_at": expiry.isoformat(),
    }


def submit(report: dict[str, Any], *, phrase: str, plan_hash: str,
           provider_confirmation: str, provider_approval_hash: str,
           shot_id: str, request: dict[str, Any], transport,
           estimated_credits, credits_cap,
           ledger: Ledger | None = None) -> dict[str, Any]:
    """Submit one route-bound job after a verified provider preflight.

    The Phase B confirmation is not sufficient to authorize paid work:
    a separate exact provider confirmation and a digest of the complete
    request/budget are required. A persistent cross-process ledger reservation
    is written before transport submission. The provider transport must bind
    the quote_id and deterministic idempotency_key to the submit operation.
    Unknown outcomes are never retried.
    """
    if provider_confirmation != PROVIDER_CONFIRMATION_PHRASE:
        raise PermissionError("separate exact Krea provider confirmation required")
    _check_credits(estimated_credits, credits_cap)
    expected_approval = provider_approval_digest(
        plan_hash, shot_id, request, estimated_credits, credits_cap
    )
    if provider_approval_hash != expected_approval:
        raise PermissionError("provider approval digest does not match request and budget")
    model_entry = _validate_request_binding(request)
    if request.get("provider") != PROVIDER:
        raise ValueError("request provider must be Krea")
    if model_entry.get("capability") != request.get("capability"):
        raise ValueError("request capability does not match catalog model")
    _validate_route_binding(report, request)
    _validate_prompt_binding(report, shot_id, request)

    current_routing = CLI.read(ROUTING.DEFAULT_ROUTING_PATH)
    queue = ENGINE.dispatch(
        report, phrase, plan_hash, current_routing=current_routing
    )
    job = next((item for item in queue["jobs"]
                if item["shot_id"] == shot_id), None)
    if job is None:
        raise ValueError(f"shot not in dispatched queue: {shot_id}")

    expected_ledger_path = Path(os.path.abspath(
        os.fspath(ledger_path_for_plan(plan_hash))
    ))
    if ledger is None:
        ledger = Ledger(expected_ledger_path)
    elif (ledger.path is None
          or Path(os.path.abspath(os.fspath(ledger.path))) != expected_ledger_path):
        raise PermissionError(
            "provider submissions must use the canonical per-plan ledger path"
        )
    key = idempotency_key(plan_hash, shot_id, request)
    existing = ledger.get(key)
    if existing is not None:
        if existing.get("status") in {"unknown", "submitting"}:
            raise PermissionError(
                "previous submission is unresolved; no resubmission is allowed"
            )
        return {**existing, "idempotent_replay": True}

    quote = _preflight_quote(
        transport, request, credits_cap, estimated_credits
    )
    entry = {
        "idempotency_key": key,
        "plan_hash": plan_hash,
        "shot_id": shot_id,
        "provider": PROVIDER,
        "model_id": request["model_id"],
        "request_digest": request["request_digest"],
        "provider_approval_hash": provider_approval_hash,
        "approved_estimate_credits": estimated_credits,
        "verification": "CATALOG_VERIFIED",
        "estimated_credits": quote["quoted_credits"],
        "credits_cap": credits_cap,
        "quote_id": quote["quote_id"],
        "quote_expires_at": quote["expires_at"],
        "status": "submitting",
        "job_id": None,
        "result": None,
    }
    reserved = ledger.reserve(key, entry)
    if reserved is not None:
        if reserved.get("status") in {"unknown", "submitting"}:
            raise PermissionError(
                "another process reserved this submission; resolve it before retrying"
            )
        return {**reserved, "idempotent_replay": True}

    try:
        response = transport.submit(
            deepcopy(request), quote_id=quote["quote_id"],
            idempotency_key=key,
        )
    except Exception as exc:  # outcome unknown: job may have started
        entry["status"] = "unknown"
        entry["error"] = type(exc).__name__
        ledger.put(key, entry)
        raise PermissionError(
            "transport failed during submit; outcome unknown, entry "
            "recorded as unknown -- resolve via get_job, do not resubmit"
        ) from exc
    if (not isinstance(response, dict)
            or not isinstance(response.get("job_id"), str)
            or not response["job_id"].strip()):
        entry["status"] = "unknown"
        entry["error"] = "transport returned no valid job_id"
        ledger.put(key, entry)
        raise PermissionError(
            "transport returned no valid job_id; outcome unknown -- resolve "
            "via get_job, do not resubmit")
    status = response.get("status") or "submitted"
    if not isinstance(status, str) or not status.strip():
        entry["status"] = "unknown"
        entry["error"] = "transport returned invalid status"
        ledger.put(key, entry)
        raise PermissionError("transport returned invalid status; outcome unknown")
    entry["status"] = status
    entry["job_id"] = response["job_id"]
    entry["result"] = VALIDATE.redact(response.get("result"))
    ledger.put(key, entry)
    return {**entry, "idempotent_replay": False}

def refresh_job(ledger: Ledger, key: str, transport) -> dict[str, Any]:
    """Resolve a ledger entry (especially ``unknown``) via get_job."""
    entry = ledger.get(key)
    if entry is None:
        raise ValueError(f"unknown idempotency key: {key}")
    if not entry.get("job_id"):
        raise PermissionError(
            "entry has no job_id; it cannot be resolved automatically "
            "and must not be resubmitted without human review")
    response = transport.get_job(entry["job_id"])
    if not isinstance(response, dict):
        raise ValueError("transport get_job must return an object")
    returned_job_id = response.get("job_id")
    if returned_job_id is not None and returned_job_id != entry["job_id"]:
        raise ValueError("transport get_job returned a different job_id")
    status = response.get("status") or entry["status"]
    if not isinstance(status, str) or not status.strip():
        raise ValueError("transport get_job returned an invalid status")
    entry = {**entry,
             "status": status,
             "result": VALIDATE.redact(response.get("result"))}
    ledger.put(key, entry)
    return entry


def write_back(queue: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    """Attach a provider job result only to the exact approved plan queue."""
    if not isinstance(queue, dict) or not isinstance(entry, dict):
        raise ValueError("queue and provider ledger entry must be objects")
    if entry.get("provider") != PROVIDER or entry.get("verification") != "CATALOG_VERIFIED":
        raise PermissionError("provider ledger entry is not catalog-verified Krea work")
    if entry.get("plan_hash") != queue.get("plan_hash"):
        raise PermissionError("provider ledger entry belongs to a different plan")
    if entry.get("model_id") not in CATALOG:
        raise ValueError("provider ledger entry has an unknown model")
    job_id = entry.get("job_id")
    if not isinstance(job_id, str) or not job_id.strip():
        raise PermissionError("provider ledger entry has no confirmed provider job ID")
    if entry.get("status") in {"unknown", "submitting"}:
        raise PermissionError("unresolved provider submission cannot be written back")
    key = entry.get("idempotency_key")
    request_digest = entry.get("request_digest")
    if (not isinstance(request_digest, str) or len(request_digest) != 64
            or any(char not in "0123456789abcdef" for char in request_digest)):
        raise ValueError("provider ledger entry has an invalid request digest")
    approval_hash = entry.get("provider_approval_hash")
    if (not isinstance(approval_hash, str) or len(approval_hash) != 64
            or any(char not in "0123456789abcdef" for char in approval_hash)):
        raise ValueError("provider ledger entry has no valid paid-approval digest")
    expected_key = idempotency_key(
        entry["plan_hash"], entry["shot_id"],
        {"model_id": entry["model_id"], "request_digest": request_digest},
    )
    if key != expected_key:
        raise ValueError("provider ledger idempotency key does not match its fields")
    approved_estimate = entry.get("approved_estimate_credits")
    credits_cap = entry.get("credits_cap")
    _check_credits(approved_estimate, credits_cap)
    expected_approval = provider_approval_digest(
        entry["plan_hash"], entry["shot_id"],
        {"model_id": entry["model_id"], "request_digest": request_digest},
        approved_estimate, credits_cap,
    )
    if approval_hash != expected_approval:
        raise ValueError("provider paid-approval digest does not match ledger fields")
    updated = deepcopy(queue)
    for job in updated.get("jobs", []):
        if job.get("shot_id") == entry.get("shot_id"):
            job["provider_submission"] = True
            job["provider"] = PROVIDER
            job["provider_model_id"] = entry["model_id"]
            job["provider_job_id"] = job_id
            job["provider_status"] = entry.get("status")
            job["provider_result"] = VALIDATE.redact(entry.get("result"))
            job["execution"] = "PROVIDER_SUBMITTED"
            job["provider_idempotency_key"] = key
            return updated
    raise ValueError(f"shot not in queue: {entry.get('shot_id')}")
