"""Strict input and model-routing contract validation for Literary Canvas."""
from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

TIMING_KEYS = (
    "comma_pause_seconds", "breath_pause_seconds", "sentence_pause_seconds",
    "emotional_pause_seconds", "head_handle_seconds", "tail_handle_seconds",
    "reaction_seconds", "environmental_silence_seconds",
)
ROUTE_CAPABILITIES = {
    "character_anchors", "scene_mood", "shot_breakdown",
    "prompt_style", "keyframes", "video",
}
FALLBACK_MODES = {
    "variant_degrade", "model_degrade", "manual_handoff",
    "pause_for_confirmation",
}


def finite_nonnegative(value: Any, name: str, *, allow_zero: bool = True) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    try:
        numeric = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(
            f"{name} must be a finite, representable number"
        ) from exc
    if not math.isfinite(numeric) or numeric < 0 or (
        not allow_zero and numeric == 0
    ):
        qualifier = "positive" if not allow_zero else "finite and non-negative"
        raise ValueError(f"{name} must be {qualifier}")
    return numeric


def normalize_risk_text(value: Any) -> str:
    normalized = unicodedata.normalize("NFKC", str(value))
    normalized = "".join(
        char for char in normalized if unicodedata.category(char) != "Cf"
    )
    return normalized.casefold()


def validate_config(cfg: Any) -> None:
    if not isinstance(cfg, dict):
        raise ValueError("config must be an object")
    timing = cfg.get("dialogue_timing", {})
    if not isinstance(timing, dict):
        raise ValueError("dialogue_timing must be an object")
    finite_nonnegative(
        timing.get("characters_per_minute", 240),
        "characters_per_minute",
        allow_zero=False,
    )
    for key in TIMING_KEYS:
        if key in timing:
            finite_nonnegative(timing[key], key)
    risk_terms = cfg.get("risk_terms", {})
    if not isinstance(risk_terms, dict):
        raise ValueError("risk_terms must be an object")
    for category, terms in risk_terms.items():
        if not isinstance(category, str) or not isinstance(terms, list):
            raise ValueError("each risk_terms category must contain a list")
        if any(
            not isinstance(term, str) or not normalize_risk_text(term).strip()
            for term in terms
        ):
            raise ValueError(
                f"risk_terms[{category!r}] must contain non-empty normalized strings"
            )


def validate_source(source: Any) -> None:
    if not isinstance(source, dict):
        raise ValueError("storyboard input must be an object")
    shots = source.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("shots must be a non-empty list")
    plan_number = source.get("plan_number", 1)
    if isinstance(plan_number, bool) or not isinstance(plan_number, int) or plan_number < 1:
        raise ValueError("plan_number must be a positive integer")
    for key in ("episode_id",):
        if key in source and (
            not isinstance(source[key], str) or not source[key].strip()
        ):
            raise ValueError(f"{key} must be a non-empty string")
    seen_ids, seen_orders = set(), set()
    for index, shot in enumerate(shots):
        label = f"shots[{index}]"
        if not isinstance(shot, dict):
            raise ValueError(f"{label} must be an object")
        shot_id = shot.get("shot_id")
        if not isinstance(shot_id, str) or not shot_id.strip():
            raise ValueError(f"{label}.shot_id must be a non-empty string")
        if shot_id in seen_ids:
            raise ValueError(f"duplicate shot_id: {shot_id}")
        seen_ids.add(shot_id)
        order = shot.get("storyboard_order")
        if isinstance(order, bool) or not isinstance(order, int) or order < 1:
            raise ValueError(f"{label}.storyboard_order must be a positive integer")
        if order in seen_orders:
            raise ValueError(f"duplicate storyboard_order: {order}")
        seen_orders.add(order)
        for key in ("dialogue", "visual_prompt"):
            if not isinstance(shot.get(key, ""), str):
                raise ValueError(f"{label}.{key} must be a string")
        candidate = shot.get("candidate", {})
        if not isinstance(candidate, dict):
            raise ValueError(f"{label}.candidate must be an object")
        history = shot.get("history_versions", [])
        if not isinstance(history, list):
            raise ValueError(f"{label}.history_versions must be a list")
        version_ids = set()
        candidate_version = candidate.get("version_id")
        if candidate_version is not None:
            if not isinstance(candidate_version, str) or not candidate_version.strip():
                raise ValueError(
                    f"{label}.candidate.version_id must be a non-empty string"
                )
            version_ids.add(candidate_version)
        for version_index, version in enumerate(history):
            version_label = f"{label}.history_versions[{version_index}]"
            if not isinstance(version, dict):
                raise ValueError(f"{version_label} must be an object")
            version_id = version.get("version_id")
            if version_id is not None:
                if not isinstance(version_id, str) or not version_id.strip():
                    raise ValueError(
                        f"{version_label}.version_id must be a non-empty string"
                    )
                if version_id in version_ids:
                    raise ValueError(f"duplicate canvas version_id: {version_id}")
                version_ids.add(version_id)
            parent_id = version.get("parent_version_id")
            if parent_id is not None:
                if not isinstance(parent_id, str) or not parent_id.strip():
                    raise ValueError(
                        f"{version_label}.parent_version_id must be a non-empty string"
                    )
                prior_ids = {
                    item.get("version_id")
                    for item in history[:version_index]
                    if isinstance(item, dict)
                    and isinstance(item.get("version_id"), str)
                }
                if parent_id not in prior_ids:
                    raise ValueError(
                        f"{version_label}.parent_version_id must reference an earlier history version"
                    )
        candidate_parent = candidate.get("parent_version_id")
        if candidate_parent is not None:
            if (
                not isinstance(candidate_parent, str)
                or not candidate_parent.strip()
                or candidate_version is None
            ):
                raise ValueError(
                    f"{label}.candidate.parent_version_id requires a non-empty candidate version_id"
                )
            history_ids = {
                item.get("version_id")
                for item in history
                if isinstance(item, dict)
                and isinstance(item.get("version_id"), str)
            }
            if candidate_parent not in history_ids:
                raise ValueError(
                    f"{label}.candidate.parent_version_id must reference a history version"
                )
        values = shot.get("character_anchor_ids", [])
        if not isinstance(values, list) or any(
            not isinstance(item, str) or not item.strip() for item in values
        ):
            raise ValueError(
                f"{label}.character_anchor_ids must be a list of non-empty strings"
            )
        for key in (
            "scene_id", "shot_group_id", "scene_anchor_id", "keyframe_anchor_id"
        ):
            if key in shot and (
                not isinstance(shot[key], str) or not shot[key].strip()
            ):
                raise ValueError(f"{label}.{key} must be a non-empty string")
        for key in (
            "head_handle_seconds", "tail_handle_seconds",
            "reaction_seconds", "environmental_silence_seconds",
        ):
            if key in shot:
                finite_nonnegative(shot[key], f"{label}.{key}")


def _exact_keys(value: Any, required: set[str], optional: set[str], label: str) -> None:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    missing = required - set(value)
    unknown = set(value) - required - optional
    if missing or unknown:
        details = []
        if missing:
            details.append("missing " + ", ".join(sorted(missing)))
        if unknown:
            details.append("unknown " + ", ".join(sorted(unknown)))
        raise ValueError(f"{label} has invalid keys: {'; '.join(details)}")


def validate_model_routing(config: Any, expected: dict[str, Any]) -> bool:
    """Validate the main-branch routing schema without relaxing its locked contract."""
    top = {
        "namespace", "environment_variable_prefix", "output_root",
        "provider_verification", "routes", "evolution",
    }
    _exact_keys(config, top, set(), "model routing config")
    if config["namespace"] != "ai_video_workflow_literary_canvas":
        raise ValueError("model routing namespace must be ai_video_workflow_literary_canvas")
    if config["environment_variable_prefix"] != "AVW_LC_":
        raise ValueError("environment_variable_prefix must be AVW_LC_")
    if config["output_root"] != "runs/literary-canvas/":
        raise ValueError("output_root must be runs/literary-canvas/")

    verification = config["provider_verification"]
    _exact_keys(
        verification,
        {"provider_model_ids", "account_permissions", "prices",
         "live_connection", "live_tested", "catalog_source", "note"},
        set(),
        "provider_verification",
    )
    # Krea IDs/schemas are catalog-verified (2026-12-13 read-only);
    # account permissions and prices stay UNVERIFIED, and neither a
    # live connection nor a live test may be self-claimed.
    if verification["provider_model_ids"] != "CATALOG_VERIFIED":
        raise ValueError("provider_model_ids must be CATALOG_VERIFIED")
    for key in ("account_permissions", "prices"):
        if verification[key] != "UNVERIFIED":
            raise ValueError(f"{key} must remain UNVERIFIED")
    if verification["live_connection"] is not False:
        raise ValueError("live provider connection must remain disabled")
    if verification["live_tested"] is not False:
        raise ValueError("live_tested must remain false until a recorded "
                         "approved live test job")

    routes = config["routes"]
    if not isinstance(routes, list):
        raise ValueError("routes must be a list")
    capabilities = [
        route.get("capability") for route in routes if isinstance(route, dict)
    ]
    if (
        len(capabilities) != len(routes)
        or any(not isinstance(value, str) or not value.strip() for value in capabilities)
        or len(capabilities) != len(set(capabilities))
        or set(capabilities) != ROUTE_CAPABILITIES
    ):
        raise ValueError("routes must define exactly the six unique required capabilities")

    required_route = {
        "capability", "config_name", "display_name", "primary_model", "variants",
        "fallback", "input", "output", "defaults", "failure_handling",
        "human_handoff", "provider", "provider_model_id", "verification",
    }
    # Exact catalog-verified bindings; anything else is rejected.
    expected_provider = {
        "character_anchors": ("krea", "google/nano-banana-3",
                              "CATALOG_VERIFIED"),
        "scene_mood": (None, None, "UNVERIFIED"),
        "shot_breakdown": (None, None, "UNVERIFIED"),
        "prompt_style": ("krea", "alibaba/happywan", "CATALOG_VERIFIED"),
        "keyframes": ("krea", "openai/gpt-image-2.5-flare",
                      "CATALOG_VERIFIED"),
        "video": ("krea", "bytedance/seedance-2-5", "CATALOG_VERIFIED"),
    }
    expected_fallback_provider = {
        "gemini-nano-banana-2.1": ("krea", "google/nano-banana-2.1",
                                   "CATALOG_VERIFIED"),
        "HappyWan Prime": ("krea", "alibaba/happywan-prime",
                           "CATALOG_VERIFIED"),
        "GPT-Image-2.5 Flare 快版": ("krea", "openai/gpt-image-2.5-flare",
                                     "CATALOG_VERIFIED"),
        "GPT-Image-2.5 Sunburst seedance5.5精修版": (
            "krea", "openai/gpt-image-2.5-sunburst", "CATALOG_VERIFIED"),
        "Seedance 2.0": ("krea", "bytedance/seedance-2",
                         "CATALOG_VERIFIED"),
    }
    for index, route in enumerate(routes):
        label = f"routes[{index}]"
        _exact_keys(route, required_route,
                    {"optional_upgrade", "provider_note"}, label)
        capability = route["capability"]
        locked = expected.get(capability)
        if locked is None:
            raise ValueError(f"{label}.capability is unknown")
        if route["config_name"] != capability:
            raise ValueError(f"{label}.config_name must equal capability")
        for key in ("display_name", "primary_model", "variants"):
            if route[key] != locked[key]:
                raise ValueError(f"{label}.{key} must be preserved verbatim")
        if "optional_upgrade" in locked:
            if route.get("optional_upgrade") != locked["optional_upgrade"]:
                raise ValueError(f"{label}.optional_upgrade changed")
        elif "optional_upgrade" in route:
            raise ValueError(f"{label}.optional_upgrade is not supported")
        for key in ("input", "output"):
            values = route[key]
            if not isinstance(values, list) or not values or any(
                not isinstance(item, str) or not item.strip() for item in values
            ):
                raise ValueError(f"{label}.{key} must be a non-empty string list")
            if len(values) != len(set(values)):
                raise ValueError(f"{label}.{key} must not contain duplicates")
        for key in ("failure_handling", "human_handoff"):
            if not isinstance(route[key], str) or not route[key].strip():
                raise ValueError(f"{label}.{key} must be a non-empty string")
        want = expected_provider[capability]
        got = (route["provider"], route["provider_model_id"],
               route["verification"])
        if got != want:
            raise ValueError(
                f"{label} provider binding must be exactly {want}")

        defaults = route["defaults"]
        default_keys = {"mode"}
        if capability == "keyframes":
            default_keys.add("n")
        elif capability == "video":
            default_keys.add("duration_seconds")
        _exact_keys(defaults, default_keys, set(), f"{label}.defaults")
        expected_mode = (
            "disabled" if capability in {"keyframes", "video"} else "planning_only"
        )
        if defaults["mode"] != expected_mode:
            raise ValueError(f"{label}.defaults.mode must be {expected_mode}")
        if capability == "keyframes":
            count = defaults["n"]
            if isinstance(count, bool) or not isinstance(count, int) or count < 1:
                raise ValueError(f"{label}.defaults.n must be a positive integer")
        if capability == "video":
            finite_nonnegative(
                defaults["duration_seconds"],
                f"{label}.defaults.duration_seconds",
                allow_zero=False,
            )

        fallback = route["fallback"]
        if not isinstance(fallback, list) or not fallback:
            raise ValueError(f"{label}.fallback must be a non-empty list")
        allowed_variants = set(locked["variants"])
        if capability == "video":
            allowed_variants.add(locked["fallback_model"])
        for step_index, step in enumerate(fallback):
            step_label = f"{label}.fallback[{step_index}]"
            if not isinstance(step, dict):
                raise ValueError(f"{step_label} must be an object")
            mode = step.get("mode")
            if not isinstance(mode, str) or mode not in FALLBACK_MODES:
                raise ValueError(f"{step_label}.mode is invalid")
            if mode in {"manual_handoff", "pause_for_confirmation"}:
                _exact_keys(
                    step, {"mode", "trigger", "provider",
                           "provider_model_id", "verification"},
                    set(), step_label,
                )
            else:
                _exact_keys(
                    step,
                    {"model", "mode", "trigger", "provider",
                     "provider_model_id", "verification"},
                    set(), step_label,
                )
                if not isinstance(step["model"], str) or step["model"] not in allowed_variants:
                    raise ValueError(f"{step_label}.model is not a listed variant")
            if not isinstance(step.get("trigger"), str) or not step["trigger"].strip():
                raise ValueError(f"{step_label}.trigger is required")
            want_step = expected_fallback_provider.get(
                step.get("model"), (None, None, "UNVERIFIED"))
            got_step = (step["provider"], step["provider_model_id"],
                        step["verification"])
            if got_step != want_step:
                raise ValueError(
                    f"{step_label} provider binding must be exactly "
                    f"{want_step}")
        if fallback[-1]["mode"] not in {"manual_handoff", "pause_for_confirmation"}:
            raise ValueError(f"{label}.fallback must end in manual handoff")
        if capability == "video" and not any(
            step.get("model") == "Seedance 2.0" and step["mode"] == "model_degrade"
            for step in fallback
        ):
            raise ValueError("video fallback must preserve Seedance 2.0 model degradation")

    evolution = config["evolution"]
    _exact_keys(evolution, {"levels", "adapter"}, set(), "evolution")
    levels = evolution["levels"]
    expected_levels = (
        "configuration_only", "human_reviewed_handoff",
        "provider_adapter_interface", "automated_call_after_verification",
    )
    if not isinstance(levels, list) or [
        item.get("level") for item in levels if isinstance(item, dict)
    ] != list(expected_levels):
        raise ValueError("evolution levels must preserve all four gated stages")
    if len(levels) != 4 or any(
        not isinstance(item, dict)
        or not isinstance(item.get("gate"), str)
        or not item["gate"].strip()
        for item in levels
    ):
        raise ValueError("each evolution level requires a non-empty gate")
    adapter = evolution["adapter"]
    _exact_keys(adapter,
                {"submit_enabled", "provider", "module", "contract",
                 "gate", "live_tested"},
                set(), "evolution.adapter")
    if adapter["submit_enabled"] is not False:
        raise ValueError("provider adapter submission must remain disabled "
                         "in config; per-call gating only")
    if adapter["provider"] != "krea" or adapter["live_tested"] is not False:
        raise ValueError("adapter must be the gated Krea adapter, "
                         "not live-tested")
    if not isinstance(adapter["contract"], str) or not adapter["contract"].strip():
        raise ValueError("provider adapter contract description is required")
    return True
