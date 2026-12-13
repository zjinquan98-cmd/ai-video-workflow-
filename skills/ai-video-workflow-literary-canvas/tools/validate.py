"""Input validation, canonical hashing, redaction, and atomic writes.

Hardening layer for Literary Canvas.  Everything that enters the audit
(source storyboard, project config, a previously written audit report)
passes through here so that type confusion, non-finite numbers, duplicate
JSON keys, oversized/deeply-nested payloads, and secret material fail
closed with a clear error instead of silently changing semantics.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
import unicodedata
from copy import deepcopy
from pathlib import Path
from typing import Any

MAX_DEPTH = 40
MAX_STRING = 50_000
MAX_TOTAL_ITEMS = 200_000
MAX_SHOTS = 1_000
MAX_ID_LENGTH = 128
MAX_FILE_BYTES = 16 * 1024 * 1024

SUPPORTED_INPUT_SCHEMAS = {None, "1.0", "1.1", "1.2", "1.3",
                           "literary-canvas/1.0", "literary-canvas/1.1",
                           "literary-canvas/1.2", "literary-canvas/1.3"}
PLAN_SCHEMA_VERSION = "1.3"

_SECRET_KEY_RE = re.compile(
    r"(api[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token|"
    r"password|passwd|secret|private[_-]?key|credential|bearer|session[_-]?id|"
    r"cookie)", re.IGNORECASE)
_SECRET_VALUE_RES = (
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-]{16,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
)
REDACTED = "[REDACTED]"


def check_json_value(value: Any, path: str = "$", _depth: int = 0,
                     _counter: list[int] | None = None) -> None:
    """Reject non-JSON types, non-finite floats, and oversized payloads."""
    if _counter is None:
        _counter = [0]
    _counter[0] += 1
    if _counter[0] > MAX_TOTAL_ITEMS:
        raise ValueError(f"input exceeds {MAX_TOTAL_ITEMS} JSON items")
    if _depth > MAX_DEPTH:
        raise ValueError(f"input nesting exceeds {MAX_DEPTH} levels at {path}")
    if value is None or isinstance(value, bool):
        return
    if isinstance(value, int):
        if abs(value) > 2**63:
            raise ValueError(f"integer out of range at {path}")
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"non-finite number at {path}")
        return
    if isinstance(value, str):
        if len(value) > MAX_STRING:
            raise ValueError(f"string exceeds {MAX_STRING} characters at {path}")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            check_json_value(item, f"{path}[{index}]", _depth + 1, _counter)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"object key must be a string at {path}: {key!r}")
            if len(key) > MAX_STRING:
                raise ValueError(f"object key too long at {path}")
            check_json_value(item, f"{path}.{key}", _depth + 1, _counter)
        return
    raise ValueError(f"unsupported value type at {path}: {type(value).__name__}")


def strict_loads(text: str) -> Any:
    """Parse JSON rejecting duplicate keys and NaN/Infinity constants."""
    def no_duplicates(pairs):
        obj: dict[str, Any] = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate JSON object key: {key!r}")
            obj[key] = value
        return obj

    def no_constants(name):
        raise ValueError(f"non-finite JSON constant not allowed: {name}")

    value = json.loads(text, object_pairs_hook=no_duplicates,
                       parse_constant=no_constants)
    check_json_value(value)
    return value


def strict_load_file(path: Path) -> Any:
    raw = Path(path).read_bytes()
    if len(raw) > MAX_FILE_BYTES:
        raise ValueError(f"input file exceeds {MAX_FILE_BYTES} bytes: {path}")
    return strict_loads(raw.decode("utf-8"))


def canonical(value: Any) -> Any:
    """Deterministic canonical form: NFC text, -0.0/integral floats folded.

    Two plans that differ only in Unicode composition, key order, or
    1 vs 1.0 spelling hash identically; genuinely different plans do not.
    """
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, bool) or value is None or isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("non-finite number cannot be hashed")
        if value == 0:
            return 0
        if value.is_integer() and abs(value) < 2**53:
            return int(value)
        return value
    if isinstance(value, list):
        return [canonical(item) for item in value]
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"object key must be a string: {key!r}")
            nkey = unicodedata.normalize("NFC", key)
            if nkey in out:
                raise ValueError(f"duplicate object key after NFC normalisation: {nkey!r}")
            out[nkey] = canonical(item)
        return out
    raise ValueError(f"unsupported value type for hashing: {type(value).__name__}")


def digest(obj: Any) -> str:
    raw = json.dumps(canonical(obj), ensure_ascii=False, sort_keys=True,
                     separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def redact(value: Any) -> Any:
    """Deep-copy with secret-looking keys/values replaced by [REDACTED]."""
    if isinstance(value, dict):
        return {
            key: (REDACTED if _SECRET_KEY_RE.search(str(key)) else redact(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        out = value
        for pattern in _SECRET_VALUE_RES:
            out = pattern.sub(REDACTED, out)
        return out
    return deepcopy(value)


def _require_id(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    if len(value) > MAX_ID_LENGTH:
        raise ValueError(f"{field} exceeds {MAX_ID_LENGTH} characters")
    return value


KNOWN_SOURCE_FIELDS = {
    "schema_version", "plan_number", "project_id", "episode_id", "shots",
    "continuity_sequence", "continuity", "shot_order", "states", "events",
    "shot_specs", "shot_contexts", "style_mounts", "style_mount",
    "episode_style_skill", "episode_style", "scene_styles",
    "shot_group_styles", "style_skills", "anchors", "focus_shot_group_id",
    "focus_node_id", "title", "description",
}
KNOWN_SHOT_FIELDS = {
    "shot_id", "storyboard_order", "scene_id", "shot_group_id", "dialogue",
    "narration", "storyboard_text", "visual_prompt", "negative_prompt",
    "style", "style_profile", "style_overrides", "scene_style",
    "shot_group_style", "keyframe", "keyframe_description", "candidate",
    "character_anchor_ids", "scene_anchor_id", "keyframe_anchor_id",
    "anchor_refs", "active_version_id", "history_versions", "action_scale",
    "action_seconds", "gaze_shift_count", "gaze_shift_degrees",
    "emotional_pause_seconds", "environmental_rhythm_seconds",
    "head_handle_seconds", "tail_handle_seconds", "reaction_seconds",
    "environmental_silence_seconds", "max_shot_seconds", "status",
}


def validate_source(source: Any) -> dict[str, Any]:
    """Validate storyboard shape; return trace info (unknown fields etc.)."""
    if not isinstance(source, dict):
        raise ValueError("storyboard input must be a JSON object")
    check_json_value(source)
    schema = source.get("schema_version")
    if schema not in SUPPORTED_INPUT_SCHEMAS:
        raise ValueError(f"unsupported input schema_version: {schema!r}")
    plan_number = source.get("plan_number", 1)
    if isinstance(plan_number, bool) or not isinstance(plan_number, int) \
            or not 1 <= plan_number <= 9999:
        raise ValueError("plan_number must be an integer between 1 and 9999")
    if "project_id" in source:
        _require_id(source["project_id"], "project_id")
    if "episode_id" in source:
        _require_id(source["episode_id"], "episode_id")
    shots = source.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("shots must be a non-empty list")
    if len(shots) > MAX_SHOTS:
        raise ValueError(f"shots exceeds {MAX_SHOTS} entries")
    unknown_shot_fields: set[str] = set()
    for index, shot in enumerate(shots):
        if not isinstance(shot, dict):
            raise ValueError(f"shots[{index}] must be an object")
        _require_id(shot.get("shot_id"), f"shots[{index}].shot_id")
        order = shot.get("storyboard_order")
        if isinstance(order, bool) or not isinstance(order, int) \
                or not 1 <= order <= 100_000:
            raise ValueError(
                f"shots[{index}].storyboard_order must be an integer 1..100000")
        for field in ("dialogue", "narration"):
            if field in shot and shot[field] is not None \
                    and not isinstance(shot[field], str):
                raise ValueError(f"shots[{index}].{field} must be a string")
        for field in ("scene_id", "shot_group_id"):
            if field in shot:
                _require_id(shot[field], f"shots[{index}].{field}")
        anchors = shot.get("character_anchor_ids", [])
        if not isinstance(anchors, list) or any(
                not isinstance(a, str) or not a for a in anchors):
            raise ValueError(
                f"shots[{index}].character_anchor_ids must be a list of ids")
        unknown_shot_fields |= set(shot) - KNOWN_SHOT_FIELDS
    return {
        "input_schema_version": schema,
        "migrated_to": PLAN_SCHEMA_VERSION,
        "unknown_source_fields": sorted(set(source) - KNOWN_SOURCE_FIELDS),
        "unknown_shot_fields": sorted(unknown_shot_fields),
    }


def validate_config(cfg: Any) -> dict[str, Any]:
    if cfg is None:
        return {}
    if not isinstance(cfg, dict):
        raise ValueError("project config must be a JSON object")
    check_json_value(cfg)
    schema = cfg.get("schema_version")
    if schema not in SUPPORTED_INPUT_SCHEMAS:
        raise ValueError(f"unsupported config schema_version: {schema!r}")
    for field in ("risk", "dialogue_timing", "style_registry", "style_mounts",
                  "style_profile", "model_routing"):
        if field in cfg and cfg[field] is not None \
                and not isinstance(cfg[field], dict):
            raise ValueError(f"config.{field} must be an object")
    return cfg


def atomic_write_text(path: Path, text: str) -> None:
    """Write via temp file + rename; refuse to follow a final symlink."""
    path = Path(path)
    if path.is_symlink():
        raise ValueError(f"refusing to write through symlink: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink():
        # Parent symlink is the caller's explicit choice of directory;
        # only the final component must not redirect the write.
        pass
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent),
                                    prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, obj: Any) -> None:
    atomic_write_text(path, json.dumps(obj, ensure_ascii=False, indent=2,
                                       allow_nan=False) + "\n")
