"""Style Skill registry, layered mounting, and protected-field guard.

Priority (low to high): project < episode < scene < shot_group < shot.
Within one layer an inline override beats a mounted Skill at that same
layer, because it is the more specific instruction; it never beats a
higher layer.  Protected continuity fields are rejected recursively,
including alias spellings, at every layer.  Style may never change
dialogue timing: timing-shaped keys are downgraded (dropped with a
recorded conflict) so hard validation and readable speech win.
"""
from __future__ import annotations

import json
import re
import unicodedata
from copy import deepcopy
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY_PATH = SKILL_DIR / "config" / "style-registry.default.json"

LAYERS = ("project", "episode", "scene", "shot_group", "shot")

# Canonical protected field -> alias spellings (compared after
# normalisation: lower-case, separators removed).
_PROTECTED_ALIASES = {
    "axis": ("axis", "axis_line", "axisline", "action_axis", "180_line", "180_degree", "180_degree_rule", "axis_side"),
    "camera": ("camera", "camera_id", "camera_position", "camera_angle", "cam", "cam_position", "shot_size", "framing"),
    "camera_path": ("camera_path", "camera_movement", "camera_move", "dolly_path", "camera_motion", "tracking_path"),
    "lens": ("lens", "focal_length", "focal_length_mm", "lens_mm", "focal"),
    "screen_direction": ("screen_direction", "screen_dir", "travel_direction"),
    "eyeline": ("eyeline", "eye_line", "gaze_direction", "look_direction"),
    "blocking": ("blocking", "staging", "actor_blocking", "movement_route", "actor_position", "character_position"),
    "character_identity": (
        "character_id", "character_identity", "identity", "identity_ref",
        "face", "appearance_revision",
    ),
    "costume": ("costume", "wardrobe", "outfit", "outfit_id", "clothing"),
    "prop_identity": ("prop", "prop_id", "prop_identity"),
    "prop_owner": ("prop_owner", "prop_owner_character_id", "owner_character_id"),
    "prop_state": ("prop_state", "prop_status"),
    "prop_location": ("prop_location", "prop_position", "prop_position_m"),
    "shot_order": ("shot_order", "storyboard_order", "shot_sequence", "order_index"),
}

TIMING_KEYS = {
    "duration", "duration_seconds", "shot_duration", "shot_seconds",
    "total_shot_seconds", "dialogue_speed", "characters_per_minute",
    "speech_rate", "read_seconds", "recommended_read_seconds",
}

REQUIRED_SKILL_FIELDS = (
    "id", "version", "scope", "color_lighting", "negative_space",
    "emotional_register", "prompt_template", "forbidden_expressions",
    "conflict_policy",
)

# Style profile fields a Skill contributes when mounted.
PROFILE_FIELDS = (
    "aesthetic", "color_lighting", "palette", "visual_texture",
    "negative_space", "emotional_register", "prompt_template",
    "prose_cadence",
)


_DANGEROUS_KEYS = {"__proto__", "constructor", "prototype"}


def _norm(key: Any) -> str:
    # NFKC folds full-width spellings; format chars (zero-width) and every
    # separator (space, _, -, ., /, :) are removed so "camera.position",
    # "cam\u200bera" and "ｃａｍｅｒａ" all normalise to "camera".
    folded = unicodedata.normalize("NFKC", str(key)).casefold()
    return "".join(ch for ch in folded
                   if ch.isalnum() and unicodedata.category(ch) != "Cf")


_PROTECTED_BY_NORM = {
    _norm(alias): canonical
    for canonical, aliases in _PROTECTED_ALIASES.items()
    for alias in aliases
}
_TIMING_BY_NORM = {_norm(key) for key in TIMING_KEYS}
PROTECTED = frozenset(_PROTECTED_ALIASES)


def find_protected(value: Any, path: str = "") -> list[dict[str, str]]:
    """Recursively locate protected keys, including alias spellings."""
    hits: list[dict[str, str]] = []
    if isinstance(value, dict):
        for key, item in value.items():
            child = f"{path}.{key}" if path else str(key)
            if str(key).strip().casefold() in _DANGEROUS_KEYS:
                hits.append({"field_path": child, "key": str(key),
                             "canonical": "dangerous_key"})
            canonical = _PROTECTED_BY_NORM.get(_norm(key))
            if canonical:
                hits.append(
                    {"field_path": child, "key": str(key), "canonical": canonical}
                )
            hits.extend(find_protected(item, child))
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            hits.extend(find_protected(item, f"{path}[{index}]"))
    return hits


def assert_no_protected(value: Any, where: str) -> None:
    hits = find_protected(value)
    if hits:
        detail = ", ".join(
            f"{hit['field_path']} ({hit['canonical']})" for hit in hits
        )
        raise ValueError(
            f"style cannot override continuity fields in {where}: {detail}"
        )


def validate_style_skill(skill: Any) -> dict[str, Any]:
    if not isinstance(skill, dict):
        raise ValueError("style skill must be an object")
    missing = [
        f for f in REQUIRED_SKILL_FIELDS
        if f not in skill or skill[f] is None or skill[f] == ""
    ]
    if missing:
        raise ValueError(
            f"style skill {skill.get('id', '<unknown>')} missing fields: "
            + ", ".join(missing)
        )
    if not isinstance(skill["forbidden_expressions"], list):
        raise ValueError(f"style skill {skill['id']} forbidden_expressions must be a list")
    assert_no_protected(
        {k: v for k, v in skill.items() if k not in ("id", "version", "scope")},
        f"style skill {skill['id']}",
    )
    return deepcopy(skill)


def load_default_registry() -> dict[str, dict[str, Any]]:
    data = json.loads(DEFAULT_REGISTRY_PATH.read_text(encoding="utf-8"))
    return {skill["id"]: validate_style_skill(skill) for skill in data["skills"]}


def build_registry(cfg: dict[str, Any] | None = None,
                   source: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    cfg = cfg or {}
    source = source or {}
    registry_cfg = cfg.get("style_registry") or {}
    registry: dict[str, dict[str, Any]] = {}
    if registry_cfg.get("use_default", True):
        registry.update(load_default_registry())
    for extra in (registry_cfg.get("skills") or []) + (source.get("style_skills") or []):
        skill = validate_style_skill(extra)
        if skill["id"] in registry:
            raise ValueError(
                f"style skill id {skill['id']!r} is already registered; "
                "overriding a registered/default style skill is not allowed")
        registry[skill["id"]] = skill
    return registry


def _mount_spec(value: Any) -> tuple[str | None, dict[str, Any]]:
    """A mount is a skill id, {skill_id, overrides}, or an inline profile."""
    if value is None:
        return None, {}
    if isinstance(value, str):
        return value, {}
    if isinstance(value, dict):
        skill_id = value.get("skill_id") or value.get("style_skill_id")
        overrides = value.get("overrides") or value.get("style_overrides") or {}
        if not isinstance(overrides, dict):
            raise ValueError("style mount overrides must be an object")
        if skill_id:
            return str(skill_id), dict(overrides)
        return None, dict(value)
    raise ValueError(f"invalid style mount: {value!r}")


def _layer_mounts(cfg, source, shot):
    mounts_cfg = {}
    for container in (cfg, source):
        for key in ("style_mounts", "style_mount"):
            if isinstance(container.get(key), dict):
                mounts_cfg.update(container[key])
    scene_id = str(shot.get("scene_id", "SC-001"))
    group_id = str(shot.get("shot_group_id", "SG-001"))
    scene_mounts = source.get("scene_styles") or {}
    group_mounts = source.get("shot_group_styles") or {}
    return {
        "project": mounts_cfg.get("project", cfg.get("project_style_skill")),
        "episode": mounts_cfg.get("episode", source.get("episode_style_skill")),
        "scene": mounts_cfg.get("scene", scene_mounts.get(scene_id)),
        "shot_group": mounts_cfg.get("shot_group", group_mounts.get(group_id)),
        "shot": mounts_cfg.get("shot"),
    }


def _legacy_inline(cfg, source, shot):
    """Backward-compatible inline profiles, mapped onto layers."""
    return {
        "project": cfg.get("style_profile") or {},
        "episode": source.get("episode_style") or {},
        "scene": shot.get("scene_style") or {},
        "shot_group": shot.get("shot_group_style") or {},
        "shot": shot.get("style_overrides") or shot.get("style_profile") or {},
    }


def _merge_into(profile, provenance, values, *, layer, skill_id, conflicts, prefix=""):
    for key, value in values.items():
        path = f"{prefix}.{key}" if prefix else str(key)
        if _norm(key) in _TIMING_BY_NORM:
            conflicts.append({
                "type": "timing_conflict_downgrade",
                "field_path": path,
                "layer": layer,
                "skill_id": skill_id,
                "resolution": "dropped; dialogue timing and hard validation win",
            })
            continue
        if isinstance(value, dict) and isinstance(profile.get(key), dict):
            _merge_into(profile[key], provenance, value, layer=layer,
                        skill_id=skill_id, conflicts=conflicts, prefix=path)
            continue
        previous = provenance.get(path)
        profile[key] = deepcopy(value)
        provenance[path] = {
            "field_path": path,
            "skill_id": skill_id,
            "layer": layer,
            "overrides": (
                {"skill_id": previous["skill_id"], "layer": previous["layer"]}
                if previous else None
            ),
        }
        # Drop stale provenance for replaced subtrees.
        for stale in [p for p in provenance if p.startswith(path + ".")]:
            del provenance[stale]


def resolve_style(cfg=None, source=None, shot=None, timing=None):
    cfg = cfg or {}
    source = source or {}
    shot = shot or {}
    registry = build_registry(cfg, source)
    mounts = _layer_mounts(cfg, source, shot)
    legacy = _legacy_inline(cfg, source, shot)

    profile: dict[str, Any] = {}
    provenance: dict[str, Any] = {}
    conflicts: list[dict[str, Any]] = []
    applied: list[dict[str, Any]] = []
    forbidden: list[tuple[str, str]] = []  # (expression, skill_id)

    for layer in LAYERS:
        skill_id, overrides = _mount_spec(mounts.get(layer))
        if skill_id:
            skill = registry.get(skill_id)
            if skill is None:
                raise ValueError(f"unknown style skill mounted at {layer}: {skill_id}")
            values = {
                field: skill[field] for field in PROFILE_FIELDS if field in skill
            }
            assert_no_protected(values, f"{layer} style skill {skill_id}")
            _merge_into(profile, provenance, values, layer=layer,
                        skill_id=skill_id, conflicts=conflicts)
            applied.append({
                "layer": layer, "skill_id": skill_id,
                "version": skill["version"], "scope": skill["scope"],
            })
            forbidden.extend((str(e), skill_id) for e in skill["forbidden_expressions"])
        if legacy.get(layer) is not None and not isinstance(legacy.get(layer), dict):
            raise ValueError(f"{layer} style profile must be an object")
        inline = dict(legacy.get(layer) or {})
        inline.update(overrides)
        if inline:
            assert_no_protected(inline, f"{layer} style overrides")
            _merge_into(profile, provenance, inline, layer=layer,
                        skill_id=skill_id, conflicts=conflicts)

    # Forbidden expressions: downgrade the offending leaf, record conflict.
    for expression, owner in forbidden:
        if not expression:
            continue
        for path in list(provenance):
            value = profile
            parts = path.split(".")
            try:
                for part in parts[:-1]:
                    value = value[part]
                leaf = value[parts[-1]]
            except (KeyError, TypeError):
                continue
            if isinstance(leaf, str) and (
                    expression in leaf
                    or _norm(expression) in _norm(leaf) and _norm(expression)):
                conflicts.append({
                    "type": "forbidden_expression_downgrade",
                    "field_path": path,
                    "expression": expression,
                    "skill_id": owner,
                    "resolution": "expression removed from resolved style",
                })
                cleaned = leaf.replace(expression, "")
                if cleaned == leaf:
                    cleaned = "[removed forbidden expression]"
                value[parts[-1]] = cleaned.strip(" ，,;；")

    if timing is not None:
        # Timing is authoritative; surface it for traceability only.
        profile.setdefault("_timing_authority", {
            "total_shot_seconds": timing.get("total_shot_seconds"),
            "source": "dialogue_timing",
        })

    return {
        "profile": profile,
        "provenance": [provenance[path] for path in sorted(provenance)],
        "mounts": applied,
        "conflicts": conflicts,
        "priority": list(LAYERS),
    }


def merge_style(project, episode):
    """Legacy two-layer merge, now with recursive protected-field checks."""
    assert_no_protected(episode or {}, "episode style")
    assert_no_protected(project or {}, "project style")
    profile: dict[str, Any] = {}
    provenance: dict[str, Any] = {}
    conflicts: list[dict[str, Any]] = []
    _merge_into(profile, provenance, project or {}, layer="project",
                skill_id=None, conflicts=conflicts)
    _merge_into(profile, provenance, episode or {}, layer="episode",
                skill_id=None, conflicts=conflicts)
    return profile
