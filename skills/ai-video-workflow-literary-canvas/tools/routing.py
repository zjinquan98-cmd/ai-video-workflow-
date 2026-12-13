"""Model routing contracts, degradation chains, and config validation.

Display names and version variants are locked verbatim.  Krea model IDs
below were verified against the connected Krea catalog (list_models +
get_model_schema, 2026-12-13, read-only): that is CATALOG_VERIFIED, not
LIVE_TESTED.  A config may not self-claim LIVE_TESTED, live connection,
or submit enablement; text routes without a connected provider stay
UNVERIFIED with null provider IDs.
"""
from __future__ import annotations

import importlib.util
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_ROUTING_PATH = SKILL_DIR / "config" / "model-routing.json"

EXPECTED = {
    "character_anchors": {
        "display_name": "角色设定与一致性锚点：Nano Banana 3（Nano Banana 3 / gemini-nano-banana-2.1）",
        "primary_model": "Nano Banana 3",
        "variants": ["Nano Banana 3", "gemini-nano-banana-2.1"],
    },
    "scene_mood": {
        "display_name": "场景氛围、空间与光影：GPT-6（GPT-6 / GPT-6 Pro / GPT-6 Sol）",
        "primary_model": "GPT-6",
        "variants": ["GPT-6", "GPT-6 Pro", "GPT-6 Sol"],
    },
    "shot_breakdown": {
        "display_name": "镜头拆解、机位与节奏：Gemini 4 Neon（Gemini 4 Neon / Gemini 4 Carbon）",
        "primary_model": "Gemini 4 Neon",
        "variants": ["Gemini 4 Neon", "Gemini 4 Carbon"],
    },
    "prompt_style": {
        "display_name": "分镜词输出格式与风格规则：HappyWan（HappyWan / HappyWan Prime）",
        "primary_model": "HappyWan",
        "variants": ["HappyWan", "HappyWan Prime"],
    },
    "keyframes": {
        "display_name": "分镜图/关键帧：GPT Image 2.5（GPT-Image-2.5 Flare 快版 / GPT-Image-2.5 Sunburst seedance5.5精修版；可选升级 GPT Image 2.6）",
        "primary_model": "GPT Image 2.5",
        "variants": ["GPT-Image-2.5 Flare 快版", "GPT-Image-2.5 Sunburst seedance5.5精修版"],
        "optional_upgrade": "GPT Image 2.6",
    },
    "video": {
        "display_name": "视频生成与运镜：Seedance 2.5 主用，Seedance 2.0 备选/降级",
        "primary_model": "Seedance 2.5",
        "variants": ["Seedance 2.5"],
        "fallback_model": "Seedance 2.0",
    },
}

ROUTE_FIELDS = {
    "capability", "config_name", "display_name", "primary_model", "variants",
    "optional_upgrade", "fallback", "input", "output", "defaults",
    "failure_handling", "human_handoff", "provider", "provider_model_id",
    "provider_note", "verification",
}
REQUIRED_ROUTE_FIELDS = ROUTE_FIELDS - {"optional_upgrade", "provider_note"}

# Exact provider bindings verified in the connected Krea catalog
# 2026-12-13.  Any other provider/model_id pairing is invalid: the
# config cannot invent IDs or upgrade its own verification level.
EXPECTED_PROVIDER = {
    "character_anchors": ("krea", "google/nano-banana-3", "CATALOG_VERIFIED"),
    "scene_mood": (None, None, "UNVERIFIED"),
    "shot_breakdown": (None, None, "UNVERIFIED"),
    "prompt_style": ("krea", "alibaba/happywan", "CATALOG_VERIFIED"),
    "keyframes": ("krea", "openai/gpt-image-2.5-flare", "CATALOG_VERIFIED"),
    "video": ("krea", "bytedance/seedance-2-5", "CATALOG_VERIFIED"),
}
EXPECTED_FALLBACK_PROVIDER = {
    "gemini-nano-banana-2.1": ("krea", "google/nano-banana-2.1",
                               "CATALOG_VERIFIED"),
    "HappyWan Prime": ("krea", "alibaba/happywan-prime", "CATALOG_VERIFIED"),
    "GPT-Image-2.5 Flare 快版": ("krea", "openai/gpt-image-2.5-flare",
                                 "CATALOG_VERIFIED"),
    "GPT-Image-2.5 Sunburst seedance5.5精修版": (
        "krea", "openai/gpt-image-2.5-sunburst", "CATALOG_VERIFIED"),
    "Seedance 2.0": ("krea", "bytedance/seedance-2", "CATALOG_VERIFIED"),
}
FALLBACK_MODES = {"variant_degrade", "model_degrade", "manual_handoff",
                  "pause_for_confirmation"}
EVOLUTION_LEVELS = (
    "configuration_only", "human_reviewed_handoff",
    "provider_adapter_interface", "automated_call_after_verification",
)


def load_default_routing() -> dict[str, Any]:
    return json.loads(DEFAULT_ROUTING_PATH.read_text(encoding="utf-8"))


def _validate_fallback(route, errors):
    capability = route.get("capability")
    fallback = route.get("fallback")
    if not isinstance(fallback, list) or not fallback:
        errors.append(f"{capability}: fallback chain must be a non-empty list")
        return
    for step in fallback:
        if not isinstance(step, dict):
            errors.append(f"{capability}: fallback step must be an object")
            continue
        unknown_step = set(step) - {"mode", "model", "provider",
                                    "provider_model_id", "verification",
                                    "note", "trigger"}
        if unknown_step:
            errors.append(
                f"{capability}: fallback step unknown fields {sorted(map(str, unknown_step))}")
        mode = step.get("mode")
        if not isinstance(mode, str) or mode not in FALLBACK_MODES:
            errors.append(f"{capability}: unknown fallback mode {mode!r}")
        degrade = mode in ("variant_degrade", "model_degrade")
        model = step.get("model")
        if degrade and (not isinstance(model, str) or not model.strip()):
            errors.append(f"{capability}: degrade step missing a valid model name")
        expected_step = (
            EXPECTED_FALLBACK_PROVIDER.get(model)
            if isinstance(model, str) else None
        )
        if degrade:
            want = expected_step or (None, None, "UNVERIFIED")
            got = (step.get("provider"), step.get("provider_model_id"),
                   step.get("verification"))
            if got != want:
                errors.append(
                    f"{capability}: fallback step {model!r} provider "
                    f"binding must be exactly {want}, got {got}")
    last_step = fallback[-1]
    if not isinstance(last_step, dict) or last_step.get("mode") not in (
        "manual_handoff", "pause_for_confirmation"
    ):
        errors.append(
            f"{capability}: fallback chain must end in manual handoff or pause"
        )
    expected = EXPECTED.get(capability, {}) if isinstance(capability, str) else {}
    if capability == "video":
        models = [s.get("model") for s in fallback if isinstance(s, dict)]
        if expected.get("fallback_model") not in models:
            errors.append("video: fallback chain must include Seedance 2.0")
    allowed = set(expected.get("variants", []))
    if expected.get("primary_model"):
        allowed.add(expected["primary_model"])
    if expected.get("fallback_model"):
        allowed.add(expected["fallback_model"])
    if expected.get("optional_upgrade"):
        allowed.add(expected["optional_upgrade"])
    for step in fallback:
        if isinstance(step, dict) and step.get("mode") in (
            "variant_degrade", "model_degrade"
        ):
            model = step.get("model")
            if not isinstance(model, str) or model not in allowed:
                errors.append(
                    f"{capability}: degrade to unlisted model "
                    f"{model!r} (no invented model names)")


def _strict_schema_errors(config: Any) -> list[str]:
    """Apply the authoritative Phase A schema before helper routing."""
    path = Path(__file__).with_name("security.py")
    spec = importlib.util.spec_from_file_location(
        "literary_canvas_routing_security", path
    )
    if spec is None or spec.loader is None:
        return ["strict routing schema validator could not be loaded"]
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
        module.validate_model_routing(config, EXPECTED)
    except (ValueError, TypeError, AttributeError, KeyError, OverflowError) as exc:
        return [
            f"strict routing schema rejected config: {type(exc).__name__}: {exc}"
        ]
    return []

def validate_routing(config: Any) -> dict[str, Any]:
    if not isinstance(config, dict):
        return {"status": "FAIL", "errors": ["routing config must be an object"]}
    errors: list[str] = _strict_schema_errors(config)
    if config.get("namespace") != "ai_video_workflow_literary_canvas":
        errors.append("namespace must be ai_video_workflow_literary_canvas")
    if config.get("environment_variable_prefix") != "AVW_LC_":
        errors.append("environment_variable_prefix must be AVW_LC_")
    if config.get("output_root") != "runs/literary-canvas/":
        errors.append("output_root must be runs/literary-canvas/")
    verification = config.get("provider_verification")
    if not isinstance(verification, dict):
        errors.append("provider_verification must be an object")
        verification = {}
    # Catalog verification is recorded, but a config cannot self-certify
    # live connection or a successful live test.
    if verification.get("live_connection"):
        errors.append("live_connection cannot be self-claimed; submission "
                      "goes through the gated adapter only")
    if verification.get("live_tested"):
        errors.append("live_tested cannot be self-claimed in config; it "
                      "requires a recorded approved live test job")
    if verification.get("provider_model_ids") not in (
            None, "UNVERIFIED", "CATALOG_VERIFIED"):
        errors.append("provider_model_ids must be UNVERIFIED or "
                      "CATALOG_VERIFIED")

    routes = config.get("routes")
    if not isinstance(routes, list) or not routes:
        errors.append("routes must be a non-empty list")
        routes = []
    seen = set()
    for route in routes:
        if not isinstance(route, dict):
            errors.append("route must be an object")
            continue
        capability = route.get("capability")
        if not isinstance(capability, str) or not capability.strip():
            errors.append("route capability must be a non-empty string")
            continue
        if capability in seen:
            errors.append(f"duplicate capability: {capability}")
        seen.add(capability)
        unknown = set(route) - ROUTE_FIELDS
        if unknown:
            errors.append(
                f"{capability}: unknown fields {sorted(map(str, unknown))}")
        missing = [f for f in REQUIRED_ROUTE_FIELDS if f not in route]
        if missing:
            errors.append(f"{capability}: missing fields {sorted(missing)}")
        expected = EXPECTED.get(capability)
        if expected is None:
            errors.append(f"unknown capability: {capability}")
            continue
        for field in ("display_name", "primary_model", "variants"):
            if route.get(field) != expected[field]:
                errors.append(
                    f"{capability}: {field} must be preserved verbatim "
                    f"as {expected[field]!r}"
                )
        if "optional_upgrade" in expected and \
                route.get("optional_upgrade") != expected["optional_upgrade"]:
            errors.append(f"{capability}: optional_upgrade changed")
        want = EXPECTED_PROVIDER[capability]
        got = (route.get("provider"), route.get("provider_model_id"),
               route.get("verification"))
        if got != want:
            errors.append(
                f"{capability}: provider binding must be exactly {want}, "
                f"got {got} (no invented IDs, no self-claimed LIVE_TESTED)")
        for field in ("input", "output"):
            values = route.get(field)
            if not isinstance(values, list) or not values or any(
                not isinstance(value, str) or not value.strip()
                for value in values
            ):
                errors.append(
                    f"{capability}: {field} contract must be a non-empty string list")
        if not isinstance(route.get("defaults"), dict):
            errors.append(f"{capability}: defaults must be an object")
        else:
            secret_keys = [k for k in route["defaults"]
                           if any(t in str(k).lower() for t in
                                  ("api_key", "apikey", "token", "password",
                                   "secret", "credential"))]
            if secret_keys:
                errors.append(
                    f"{capability}: defaults must not contain secret fields "
                    f"{sorted(map(str, secret_keys))}")
        for field in ("failure_handling", "human_handoff", "config_name"):
            if not isinstance(route.get(field), str) or not route[field].strip():
                errors.append(f"{capability}: {field} must be a non-empty string")
        _validate_fallback(route, errors)
    for capability in EXPECTED:
        if capability not in seen:
            errors.append(f"missing capability route: {capability}")

    evolution = config.get("evolution")
    if not isinstance(evolution, dict):
        errors.append("evolution must be an object")
        evolution = {}
    levels = evolution.get("levels")
    if not isinstance(levels, list):
        errors.append("evolution.levels must be a list")
        levels = []
    names = [level.get("level") for level in levels if isinstance(level, dict)]
    if names != list(EVOLUTION_LEVELS):
        errors.append(f"evolution levels must be {list(EVOLUTION_LEVELS)}")
    for level in levels:
        if isinstance(level, dict) and not level.get("gate"):
            errors.append(f"evolution level {level.get('level')} missing gate")
    adapter = evolution.get("adapter")
    if not isinstance(adapter, dict):
        errors.append("evolution.adapter must be an object")
        adapter = {}
    if adapter.get("submit_enabled"):
        errors.append("adapter submit_enabled must stay false in config; "
                      "submission is enabled per-call by the gated adapter "
                      "after confirmation and a credits cap")
    if adapter.get("live_tested"):
        errors.append("adapter live_tested cannot be self-claimed in config")

    return {
        "status": "FAIL" if errors else "PASS",
        "errors": errors,
        "capabilities": sorted(str(c) for c in seen),
        "provider_verification": deepcopy(verification),
    }

def resolve_route(config, capability, unavailable_models=()):
    """Walk primary -> fallback chain; end at manual handoff, never invent."""
    result = validate_routing(config)
    if result["status"] != "PASS":
        raise ValueError("invalid routing config: " + "; ".join(result["errors"]))
    route = next((r for r in config["routes"]
                  if r["capability"] == capability), None)
    if route is None:
        raise ValueError(f"unknown capability: {capability}")
    if isinstance(unavailable_models, (str, bytes)):
        raise ValueError("unavailable_models must be a collection of model names")
    try:
        unavailable_values = list(unavailable_models)
    except TypeError as exc:
        raise ValueError(
            "unavailable_models must be a collection of model names"
        ) from exc
    if any(not isinstance(model, str) for model in unavailable_values):
        raise ValueError(
            "unavailable_models must contain only model-name strings"
        )
    unavailable = set(unavailable_values)
    if route["primary_model"] not in unavailable:
        return {"capability": capability, "model": route["primary_model"],
                "mode": "primary", "provider": route.get("provider"),
                "provider_model_id": route["provider_model_id"],
                "verification": route["verification"]}
    for step in route["fallback"]:
        if step["mode"] in ("manual_handoff", "pause_for_confirmation"):
            return {"capability": capability, "model": None,
                    "mode": step["mode"], "provider": None,
                    "provider_model_id": None,
                    "verification": "UNVERIFIED",
                    "human_handoff": route["human_handoff"]}
        if step["model"] not in unavailable:
            return {"capability": capability, "model": step["model"],
                    "mode": step["mode"], "provider": step.get("provider"),
                    "provider_model_id": step.get("provider_model_id"),
                    "verification": step.get("verification", "UNVERIFIED")}
    raise AssertionError("fallback chain must end in manual handoff")
