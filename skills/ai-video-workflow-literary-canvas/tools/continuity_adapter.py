"""Read-only adapter to the frozen original ContinuityEngine.

This module deliberately imports and calls the original engine.  It does not
copy or weaken the original axis, camera, eyeline, blocking, prop, structure,
or shot-logic rules.  The adapter only:

* locates the original engine from this Skill's repository position;
* prevents bytecode writes while importing it;
* requires complete structured coverage for dispatch;
* converts original error strings into structured evidence records.
"""
from __future__ import annotations

import importlib
import re
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
ORIGINAL_ENGINE_PATH = REPO_ROOT / "tools" / "continuity_engine.py"


def _load_original_engine():
    if not ORIGINAL_ENGINE_PATH.is_file():
        raise FileNotFoundError(f"original continuity engine not found: {ORIGINAL_ENGINE_PATH}")
    root_text = str(REPO_ROOT)
    inserted = root_text not in sys.path
    if inserted:
        sys.path.insert(0, root_text)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        module = importlib.import_module("tools.continuity_engine")
        return module.ContinuityEngine()
    finally:
        sys.dont_write_bytecode = previous
        if inserted:
            try:
                sys.path.remove(root_text)
            except ValueError:
                pass


def extract_sequence(source: dict[str, Any]) -> dict[str, Any] | None:
    for key in ("continuity_sequence", "continuity"):
        value = source.get(key)
        if isinstance(value, dict):
            return deepcopy(value)
    if all(key in source for key in ("project_id", "shot_order", "states", "events")):
        return {
            key: deepcopy(source[key])
            for key in (
                "project_id",
                "shot_order",
                "states",
                "events",
                "shot_specs",
                "shot_contexts",
            )
            if key in source
        }
    return None


def _classify(message: str) -> str:
    lowered = message.lower()
    checks = (
        ("LC-CONT-AXIS", ("180-degree axis", "axis_id", "neutral camera", "neutral shot")),
        ("LC-CONT-CAMERA", ("camera", "lens", "lighting")),
        ("LC-CONT-DIRECTION", ("screen direction", "screen_direction")),
        ("LC-CONT-EYELINE", ("eyeline",)),
        ("LC-CONT-BLOCKING", ("blocking", "action_cut", "anchor")),
        ("LC-CONT-PROP", ("prop", "transfer_event_id")),
        ("LC-CONT-ORDER", ("previous_state_id", "shot_order", "absent from shot_order", "shot_id must match")),
        ("LC-CONT-IDENTITY", ("identity_ref", "identity")),
        ("LC-CONT-STATE", ("changed between", "event", "state", "costume", "accessory")),
        ("LC-CONT-SCHEMA", ("schema", "is not valid", "required", "additional properties")),
    )
    for code, needles in checks:
        if any(needle in lowered for needle in needles):
            return code
    return "LC-CONT-ORIGINAL"


def _field_path(message: str) -> str:
    prefix = re.match(r"^([A-Za-z_][\w]*(?:\[\d+\])?(?:/[\w-]+)*)\s*:", message)
    if prefix:
        return prefix.group(1).replace("/", ".")
    field = re.search(r"\bfield\s+([A-Za-z_][\w]*)", message)
    if field:
        return field.group(1)
    for name in (
        "axis_id",
        "camera_side",
        "screen_direction",
        "eyelines",
        "anchors",
        "blocking",
        "previous_state_id",
        "identity_ref",
        "transfer_event_id",
        "shot_order",
        "shot_specs",
        "shot_contexts",
        "states",
        "events",
    ):
        if name in message:
            return name
    return "continuity_sequence"


def _shot_id(message: str, shot_order: list[str]) -> str | None:
    for shot_id in shot_order:
        if f"'{shot_id}'" in message or f'"{shot_id}"' in message:
            return shot_id
    match = re.search(r"\bshot\s+['\"]([^'\"]+)['\"]", message)
    return match.group(1) if match else None


def _error(
    code: str,
    message: str,
    *,
    shot_id: str | None = None,
    field_path: str = "continuity_sequence",
    evidence: str | None = None,
) -> dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "shot_id": shot_id,
        "field_path": field_path,
        "evidence": evidence or message,
        "source": "original_continuity_engine",
    }


def validate_continuity(
    source: dict[str, Any],
    *,
    expected_shot_order: list[str],
    expected_project_id: str | None = None,
) -> dict[str, Any]:
    sequence = extract_sequence(source)
    base = {
        "engine": "tools.continuity_engine.ContinuityEngine",
        "engine_path": "tools/continuity_engine.py",
        "read_only": True,
        "expected_shot_order": list(expected_shot_order),
        "coverage": {
            "character_prop_state_lineage": "NOT RUN",
            "shot_spec_schema_validation": "NOT RUN",
            "spatial_axis_screen_direction_eyeline": "NOT RUN",
            "generated_media_visual_inspection": "NOT RUN",
        },
        "coverage_status": "NOT RUN",
        "errors": [],
    }
    if sequence is None:
        base["status"] = "FAIL"
        base["errors"] = [
            _error(
                "LC-CONT-MISSING",
                "continuity_sequence is required for original hard validation; "
                "missing structured input fails closed",
                field_path="continuity_sequence",
            )
        ]
        return base

    errors: list[dict[str, Any]] = []
    shot_order = sequence.get("shot_order") if isinstance(sequence.get("shot_order"), list) else []
    if shot_order != expected_shot_order:
        errors.append(
            _error(
                "LC-CONT-ORDER",
                "continuity_sequence.shot_order must exactly match storyboard order",
                field_path="continuity_sequence.shot_order",
                evidence=f"expected={expected_shot_order!r}; actual={shot_order!r}",
            )
        )
    if not expected_project_id:
        errors.append(
            _error(
                "LC-CONT-PROJECT",
                "project_id is required in storyboard or config; "
                "unbound continuity_sequence fails closed",
                field_path="project_id",
            )
        )
    elif sequence.get("project_id") != expected_project_id:
        errors.append(
            _error(
                "LC-CONT-PROJECT",
                "continuity_sequence.project_id does not match project config",
                field_path="continuity_sequence.project_id",
                evidence=(
                    f"expected={expected_project_id!r}; "
                    f"actual={sequence.get('project_id')!r}"
                ),
            )
        )

    try:
        engine = _load_original_engine()
        original_errors = engine.validate_sequence(deepcopy(sequence))
        coverage = engine.coverage_report(deepcopy(sequence))
    except Exception as exc:  # fail closed; never turn an adapter error into PASS
        base["status"] = "FAIL"
        base["errors"] = errors + [
            _error(
                "LC-CONT-ADAPTER",
                f"original continuity engine could not run: {type(exc).__name__}: {exc}",
                field_path="continuity_sequence",
            )
        ]
        return base

    base["coverage"] = coverage
    complete = (
        coverage.get("character_prop_state_lineage") == "PASS"
        and coverage.get("shot_spec_schema_validation") == "PASS"
        and coverage.get("spatial_axis_screen_direction_eyeline") == "PASS"
    )
    base["coverage_status"] = "COMPLETE_STRUCTURED" if complete else "PARTIAL_STRUCTURED"
    if not complete:
        errors.append(
            _error(
                "LC-CONT-INCOMPLETE",
                "complete structured continuity coverage is required before dispatch; "
                "every shot needs states, shot_specs, and shot_contexts with explicit "
                "screen_direction, eyelines, and anchors",
                field_path="continuity_sequence",
                evidence=str(coverage),
            )
        )
    for message in original_errors:
        errors.append(
            _error(
                _classify(message),
                message,
                shot_id=_shot_id(message, expected_shot_order),
                field_path=_field_path(message),
                evidence=message,
            )
        )
    base["errors"] = errors
    base["status"] = "PASS" if not errors else "FAIL"
    base["shot_count"] = len(shot_order)
    base["state_count"] = len(sequence["states"]) \
        if isinstance(sequence.get("states"), list) else 0
    base["event_count"] = len(sequence["events"]) \
        if isinstance(sequence.get("events"), list) else 0
    return base
