"""Fail-closed preflight for model reference assets before a generation request.

This validates a supplied compatibility report and an asset manifest. It does not
upload assets, call a provider, or guarantee that a live account UI accepts them.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from tools.validate_artifact import validate as validate_artifact


VIDEO_ASSET_TYPES = {"video", "video_element", "video_edit_clip"}
KNOWN_ASSET_TYPES = {
    "image", "video", "element", "video_element", "video_edit_clip",
    "voice_profile", "background_music", "sound_effect",
}
ASSET_CAPABILITIES = {
    "image": "image_to_video",
    "video": "reference_to_video",
    "element": "reference_asset_roles",
    "video_element": "reference_asset_roles",
    "video_edit_clip": "video_edit",
    "voice_profile": "voice_profile_reference",
    "background_music": "background_music_upload",
    "sound_effect": "sound_effect_upload",
}


def validate_reference_assets(
    compatibility_report: Mapping[str, Any],
    assets: Sequence[Mapping[str, Any]],
) -> list[str]:
    """Return deterministic errors when assets conflict with verified route limits."""
    errors: list[str] = []
    if not isinstance(compatibility_report, Mapping):
        return ["compatibility_report must be an object"]
    if isinstance(assets, (str, bytes)) or not isinstance(assets, Sequence):
        return ["assets must be an array of asset objects"]

    route = compatibility_report.get("target_route")
    if not isinstance(route, Mapping):
        errors.append("compatibility_report.target_route must be an object")
        route = {}
    if (
        route.get("model_version_status") != "verified"
        or not isinstance(route.get("model_version"), str)
        or not route.get("model_version").strip()
        or route.get("interface") in (None, "", "unknown")
        or not isinstance(route.get("provider"), str)
        or not route.get("provider").strip()
        or not isinstance(route.get("model_id"), str)
        or not route.get("model_id").strip()
    ):
        errors.append("target route identity must be verified before asset preflight")
    if compatibility_report.get("overall_status") not in ("READY", "READY_WITH_ADAPTATIONS"):
        errors.append("compatibility report must be READY or READY_WITH_ADAPTATIONS before asset preflight")

    requirements = compatibility_report.get("requirements", [])
    by_capability: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    if not isinstance(requirements, list):
        errors.append("compatibility_report.requirements must be an array")
        requirements = []
    for item in requirements:
        if isinstance(item, Mapping) and isinstance(item.get("capability"), str):
            by_capability[item["capability"]].append(item)

    def require_supported(capability: str) -> None:
        entries = by_capability.get(capability, [])
        if len(entries) != 1:
            errors.append(
                f"required capability {capability!r} must appear exactly once in compatibility report"
            )
            return
        entry = entries[0]
        if (
            entry.get("status") != "SUPPORTED"
            or entry.get("evidence_status") != "verified"
            or not isinstance(entry.get("evidence_refs"), list)
            or not entry.get("evidence_refs")
            or not all(isinstance(ref, str) and ref.strip() for ref in entry.get("evidence_refs", []))
        ):
            errors.append(f"capability {capability!r} must be verified SUPPORTED for asset preflight")

    def verified_limit(capability: str, unit: str, *, integer: bool = False) -> float | None:
        entries = by_capability.get(capability, [])
        if len(entries) != 1:
            errors.append(
                f"required capability {capability!r} must appear exactly once in compatibility report"
            )
            return None
        entry = entries[0]
        if (
            entry.get("status") != "SUPPORTED"
            or entry.get("evidence_status") != "verified"
            or not isinstance(entry.get("evidence_refs"), list)
            or not entry.get("evidence_refs")
            or not all(isinstance(ref, str) and ref.strip() for ref in entry.get("evidence_refs", []))
        ):
            errors.append(f"capability {capability!r} must be verified SUPPORTED for asset preflight")
            return None
        if entry.get("limit_unit") != unit:
            errors.append(f"capability {capability!r} must declare limit_unit {unit!r}")
            return None
        value = entry.get("limit_value")
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value <= 0
            or (integer and not float(value).is_integer())
        ):
            qualifier = "positive finite integer" if integer else "positive finite"
            errors.append(f"capability {capability!r} must declare a {qualifier} limit_value")
            return None
        return float(value)

    asset_ids: set[str] = set()
    normalized: list[Mapping[str, Any]] = []
    for index, asset in enumerate(assets):
        if not isinstance(asset, Mapping):
            errors.append(f"assets[{index}] must be an object")
            continue
        asset_id = asset.get("asset_id")
        asset_type = asset.get("asset_type")
        if not isinstance(asset_id, str) or not asset_id.strip():
            errors.append(f"assets[{index}].asset_id must be a non-empty string")
        elif asset_id in asset_ids:
            errors.append(f"assets[{index}] duplicates asset_id {asset_id!r}")
        else:
            asset_ids.add(asset_id)
        if not isinstance(asset_type, str) or asset_type not in KNOWN_ASSET_TYPES:
            errors.append(f"assets[{index}].asset_type {asset_type!r} is unsupported or unknown")
            continue
        normalized.append(asset)
        require_supported(ASSET_CAPABILITIES[asset_type])
        if asset_type in VIDEO_ASSET_TYPES:
            duration = asset.get("duration_seconds")
            if (
                isinstance(duration, bool)
                or not isinstance(duration, (int, float))
                or not math.isfinite(duration)
                or duration <= 0
            ):
                errors.append(f"assets[{index}] video asset requires positive finite duration_seconds")

    if not normalized:
        return errors

    total_limit = verified_limit("reference_asset_count_limit", "assets per task", integer=True)
    if total_limit is not None and len(normalized) > total_limit:
        errors.append(f"combined reference asset count {len(normalized)} exceeds route limit {total_limit:g}")

    voice_count = sum(a.get("asset_type") == "voice_profile" for a in normalized)
    if voice_count:
        voice_limit = verified_limit(
            "voice_profile_reference", "voice profiles per task", integer=True
        )
        if voice_limit is not None and voice_count > voice_limit:
            errors.append(f"voice profile count {voice_count} exceeds route limit {voice_limit:g}")

    video_assets = [a for a in normalized if a.get("asset_type") in VIDEO_ASSET_TYPES]
    if video_assets:
        video_count_limit = verified_limit("video_reference_count_limit", "video clips per task", integer=True)
        if video_count_limit is not None and len(video_assets) > video_count_limit:
            errors.append(f"combined video asset count {len(video_assets)} exceeds route limit {video_count_limit:g}")
        durations = [
            a.get("duration_seconds") for a in video_assets
            if isinstance(a.get("duration_seconds"), (int, float))
            and not isinstance(a.get("duration_seconds"), bool)
            and math.isfinite(a.get("duration_seconds"))
            and a.get("duration_seconds") > 0
        ]
        duration_limit = verified_limit("video_reference_duration_limit", "seconds per task")
        if duration_limit is not None and len(durations) == len(video_assets):
            total_duration = sum(durations)
            if total_duration > duration_limit:
                errors.append(
                    f"combined video duration {total_duration:g}s exceeds route limit {duration_limit:g}s"
                )

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compatibility-report", required=True, type=Path)
    parser.add_argument("--asset-manifest", required=True, type=Path)
    args = parser.parse_args()

    try:
        report = json.loads(args.compatibility_report.read_text(encoding="utf-8"))
        manifest = json.loads(args.asset_manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "BLOCKED", "errors": [str(exc)]}, indent=2))
        return 2

    schema_errors = validate_artifact("model_compatibility_report", report)
    if schema_errors:
        result = {"status": "BLOCKED", "errors": [f"compatibility report: {item}" for item in schema_errors]}
        print(json.dumps(result, indent=2))
        return 1
    if not isinstance(manifest, Mapping) or not isinstance(manifest.get("assets"), list):
        result = {"status": "BLOCKED", "errors": ["asset manifest must be an object with an assets array"]}
        print(json.dumps(result, indent=2))
        return 1

    errors = validate_reference_assets(report, manifest["assets"])
    result = {
        "status": "BLOCKED" if errors else "PASS",
        "route": report["target_route"],
        "asset_count": len(manifest["assets"]),
        "errors": errors,
        "scope": "Metadata and verified compatibility limits only; no provider upload or live account acceptance is performed.",
    }
    print(json.dumps(result, indent=2))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
