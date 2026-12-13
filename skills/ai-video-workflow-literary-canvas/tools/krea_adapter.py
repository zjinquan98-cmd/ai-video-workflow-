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
from copy import deepcopy
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parents[1]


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

PROVIDER = "krea"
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


MAX_LEDGER_BYTES = 16 * 1024 * 1024


def _ledger_absolute_path(path: Path) -> Path:
    resolved = Path(os.path.abspath(os.fspath(path)))
    if not resolved.name or resolved.name in {".", ".."}:
        raise ValueError("ledger path must name a file")
    return resolved


def _verify_ledger_directory(directory_fd: int) -> None:
    info = os.fstat(directory_fd)
    effective_uid = os.geteuid()
    if info.st_uid not in {effective_uid, 0}:
        raise PermissionError(
            "ledger directory must be owned by the current user or root"
        )
    shared_write = info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
    sticky = info.st_mode & stat.S_ISVTX
    if shared_write and not sticky:
        raise PermissionError(
            "ledger directory is group/other-writable without the sticky bit"
        )


def _open_ledger_parent(path: Path, *, create: bool) -> int:
    path = _ledger_absolute_path(path)
    required = (
        hasattr(os, "O_DIRECTORY")
        and hasattr(os, "O_NOFOLLOW")
        and os.open in os.supports_dir_fd
        and (not create or (
            os.mkdir in os.supports_dir_fd
            and os.rename in os.supports_dir_fd
        ))
    )
    if not required:
        raise OSError("secure ledger I/O requires POSIX dir_fd/no-follow support")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory_fd = os.open(path.anchor, flags)
    try:
        _verify_ledger_directory(directory_fd)
        for component in path.parent.parts[1:]:
            if component in {"", ".", ".."}:
                raise ValueError("ledger path contains an invalid directory component")
            if create:
                try:
                    os.mkdir(component, mode=0o700, dir_fd=directory_fd)
                except FileExistsError:
                    pass
            next_fd = os.open(component, flags, dir_fd=directory_fd)
            os.close(directory_fd)
            directory_fd = next_fd
            _verify_ledger_directory(directory_fd)
        return directory_fd
    except Exception:
        os.close(directory_fd)
        raise


def _secure_read_ledger(path: Path) -> Any:
    path = _ledger_absolute_path(path)
    directory_fd = _open_ledger_parent(path, create=False)
    try:
        file_fd = os.open(
            path.name,
            os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0),
            dir_fd=directory_fd,
        )
        try:
            info = os.fstat(file_fd)
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("ledger target must be a regular file")
            if info.st_uid not in {os.geteuid(), 0} or info.st_mode & 0o077:
                raise PermissionError(
                    "ledger file must be owned by the current user or root "
                    "and not accessible to group/other users"
                )
            chunks = []
            total = 0
            while True:
                chunk = os.read(file_fd, 1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_LEDGER_BYTES:
                    raise ValueError(
                        f"ledger exceeds the maximum size of {MAX_LEDGER_BYTES} bytes"
                    )
                chunks.append(chunk)
            return VALIDATE.strict_loads(b"".join(chunks).decode("utf-8"))
        finally:
            os.close(file_fd)
    finally:
        os.close(directory_fd)


def _secure_write_ledger(path: Path, data: dict[str, Any]) -> None:
    serialized = json.dumps(
        data, ensure_ascii=False, indent=2, allow_nan=False
    ) + "\n"
    if len(serialized.encode("utf-8")) > MAX_LEDGER_BYTES:
        raise ValueError(
            f"ledger exceeds the maximum size of {MAX_LEDGER_BYTES} bytes"
        )
    path = _ledger_absolute_path(path)
    directory_fd = _open_ledger_parent(path, create=True)
    temporary_name = None
    try:
        temporary_name = f".{path.name}.{secrets.token_hex(12)}.tmp"
        file_fd = os.open(
            temporary_name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=directory_fd,
        )
        try:
            with os.fdopen(file_fd, "w", encoding="utf-8") as stream:
                stream.write(serialized)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(
                temporary_name,
                path.name,
                src_dir_fd=directory_fd,
                dst_dir_fd=directory_fd,
            )
            temporary_name = None
            os.fsync(directory_fd)
        except Exception:
            try:
                os.close(file_fd)
            except OSError:
                pass
            raise
    finally:
        if temporary_name is not None:
            try:
                os.unlink(temporary_name, dir_fd=directory_fd)
            except FileNotFoundError:
                pass
        os.close(directory_fd)


class Ledger:
    """Idempotency ledger with dir_fd/no-follow reads and atomic private writes.

    Entries never contain credentials or raw provider payloads beyond
    job id / status / result references.
    """

    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else None
        self.entries: dict[str, dict[str, Any]] = {}
        if self.path:
            try:
                data = _secure_read_ledger(self.path)
            except FileNotFoundError:
                return
            if not isinstance(data, dict) or not isinstance(
                    data.get("entries"), dict):
                raise ValueError("ledger file is not a literary-canvas ledger")
            self.entries = data["entries"]

    def save(self) -> None:
        if self.path:
            _secure_write_ledger(
                self.path,
                {"kind": "literary-canvas-krea-ledger", "entries": self.entries},
            )

    def get(self, key: str):
        return self.entries.get(key)

    def put(self, key: str, entry: dict[str, Any]) -> None:
        self.entries[key] = VALIDATE.redact(deepcopy(entry))
        self.save()

def _check_credits(estimated_credits, credits_cap) -> None:
    for name, value in (("estimated_credits", estimated_credits),
                        ("credits_cap", credits_cap)):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise PermissionError(
                f"{name} must be a finite, representable non-negative number; "
                "submission requires a user-approved credits cap")
        try:
            finite = math.isfinite(value)
        except (OverflowError, TypeError, ValueError):
            finite = False
        if not finite or value < 0:
            raise PermissionError(
                f"{name} must be a finite, representable non-negative number; "
                "submission requires a user-approved credits cap")
    if estimated_credits > credits_cap:
        raise PermissionError(
            f"estimated credits {estimated_credits} exceed the "
            f"user-approved cap {credits_cap}; not submitting")


def submit(report: dict[str, Any], *, phrase: str, plan_hash: str,
           shot_id: str, request: dict[str, Any], transport,
           estimated_credits, credits_cap,
           ledger: Ledger | None = None) -> dict[str, Any]:
    """Submit one gated job through the injected transport.

    Reuses engine.dispatch for the audit/confirmation gate (which
    re-audits from the embedded payload), so a forged plan, a
    flagged_hold node, or a wrong phrase/hash never reaches the
    transport.  The local queue itself is not written here.
    """
    if not isinstance(request, dict):
        raise ValueError("request must be an object built by build_request")
    model_id = request.get("model_id")
    input_payload = request.get("input")
    if request.get("provider") != PROVIDER \
            or not isinstance(model_id, str) or model_id not in CATALOG:
        raise ValueError("request was not built by build_request")
    if not isinstance(input_payload, dict):
        raise ValueError("request input must be an object")
    prompt = input_payload.get("prompt")
    if not isinstance(prompt, str):
        raise ValueError("request input must contain a prompt string")
    params = {key: value for key, value in input_payload.items()
              if key != "prompt"}
    expected_request = build_request(model_id, prompt, params)
    if request != expected_request:
        raise ValueError(
            "request differs from the exact catalog-validated build_request output"
        )
    if VALIDATE.digest(input_payload) != request.get("request_digest"):
        raise ValueError("request input changed after build_request")
    if not callable(getattr(transport, "submit", None)) or not callable(
        getattr(transport, "get_job", None)
    ):
        raise ValueError("transport must implement callable submit and get_job")
    _check_credits(estimated_credits, credits_cap)
    queue = ENGINE.dispatch(
        report, phrase, plan_hash,
        current_routing=json.loads(
            ROUTING.DEFAULT_ROUTING_PATH.read_text(encoding='utf-8')))
    job = next((j for j in queue["jobs"] if j["shot_id"] == shot_id), None)
    if job is None:
        raise ValueError(f"shot not in dispatched queue: {shot_id}")
    ledger = ledger if ledger is not None else Ledger()
    key = idempotency_key(plan_hash, shot_id, request)
    existing = ledger.get(key)
    if existing is not None:
        if existing.get("status") == "unknown":
            raise PermissionError(
                "previous submission outcome is unknown; resolve it via "
                "get_job before any resubmission (no blind retry)")
        return {**existing, "idempotent_replay": True}
    entry = {
        "idempotency_key": key,
        "plan_hash": plan_hash,
        "shot_id": shot_id,
        "provider": PROVIDER,
        "model_id": request["model_id"],
        "verification": "CATALOG_VERIFIED",
        "estimated_credits": estimated_credits,
        "credits_cap": credits_cap,
        "status": "submitting",
        "job_id": None,
        "result": None,
    }
    ledger.put(key, entry)
    try:
        response = transport.submit(deepcopy(request))
    except Exception as exc:  # outcome unknown: job may have started
        entry["status"] = "unknown"
        entry["error"] = f"{type(exc).__name__}: {exc}"
        ledger.put(key, entry)
        raise PermissionError(
            "transport failed during submit; outcome unknown, entry "
            "recorded as unknown -- resolve via get_job, do not resubmit"
        ) from exc
    if not isinstance(response, dict) or not response.get("job_id"):
        entry["status"] = "unknown"
        entry["error"] = "transport returned no job_id"
        ledger.put(key, entry)
        raise PermissionError(
            "transport returned no job_id; outcome unknown -- resolve "
            "via get_job, do not resubmit")
    entry["status"] = str(response.get("status") or "submitted")
    entry["job_id"] = str(response["job_id"])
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
    entry = {**entry,
             "status": str(response.get("status") or entry["status"]),
             "result": VALIDATE.redact(response.get("result"))}
    ledger.put(key, entry)
    return entry


def write_back(queue: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
    """Attach a provider job result to its queue job (copy, no mutation)."""
    updated = deepcopy(queue)
    for job in updated.get("jobs", []):
        if job.get("shot_id") == entry.get("shot_id"):
            job["provider_submission"] = True
            job["provider"] = PROVIDER
            job["provider_model_id"] = entry.get("model_id")
            job["provider_job_id"] = entry.get("job_id")
            job["provider_status"] = entry.get("status")
            job["provider_result"] = VALIDATE.redact(entry.get("result"))
            job["execution"] = "PROVIDER_SUBMITTED"
            return updated
    raise ValueError(f"shot not in queue: {entry.get('shot_id')}")
