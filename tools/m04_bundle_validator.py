#!/usr/bin/env python3
"""Cross-artifact acceptance gate for the four structured M04 outputs."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from tools.validate_artifact import validate

ARTIFACT_SCHEMAS = {
    "video_prompt_package": "video_prompt_package",
    "timed_shot_instruction": "timed_shot_instruction",
    "generation_constraints": "generation_constraints",
    "model_compatibility_report": "model_compatibility_report",
}
ROUTE_FIELDS = ("provider", "model_id", "interface", "model_version", "model_version_status")
REQUIRED_UPSTREAM_TYPES = {
    "character_bible", "character_continuity_sheet", "prop_state_ledger",
    "character_continuity_sequence", "shot_list", "camera_plan",
    "lighting_plan", "spatial_continuity_map", "shot_spatial_sequence",
}
MODE_CAPABILITY = {
    "text_to_video": "text_to_video",
    "image_to_video": "image_to_video",
    "reference_to_video": "reference_to_video",
    "video_edit": "video_edit",
    "video_extension": "video_extension",
    "first_last_frame": "first_last_frame",
}


def validate_m04_bundle(
    prompt_package: dict[str, Any],
    timed_instructions: dict[str, Any],
    generation_constraints: dict[str, Any],
    compatibility_report: dict[str, Any],
) -> list[str]:
    """Validate each payload, then enforce cross-artifact M04 invariants."""
    errors: list[str] = []
    payloads = {
        "video_prompt_package": prompt_package,
        "timed_shot_instruction": timed_instructions,
        "generation_constraints": generation_constraints,
        "model_compatibility_report": compatibility_report,
    }
    for artifact_type, payload in payloads.items():
        for error in validate(ARTIFACT_SCHEMAS[artifact_type], payload):
            errors.append(f"{artifact_type}: {error}")
    if errors:
        return errors

    project_ids = {payload["project_id"] for payload in payloads.values()}
    if len(project_ids) != 1:
        errors.append("all four M04 artifacts must have the same project_id")

    package_shots = prompt_package["shots"]
    timed_shots = timed_instructions["shots"]
    package_ids = [shot["shot_id"] for shot in package_shots]
    timed_ids = [shot["shot_id"] for shot in timed_shots]
    constraint_ids = generation_constraints["shot_ids"]
    if package_ids != timed_ids:
        errors.append("prompt package and timed-shot instructions must have identical shot IDs in identical order")
    if package_ids != constraint_ids:
        errors.append("generation constraint shot_ids must exactly match the prompt package shot IDs and order")

    report_id = compatibility_report["report_id"]
    if prompt_package["compatibility_report_ref"] != report_id:
        errors.append("prompt package compatibility_report_ref must identify the supplied compatibility report")

    package_route = prompt_package["target"]
    report_route = compatibility_report["target_route"]
    constraints_route = generation_constraints["target_route"]
    for field in ROUTE_FIELDS:
        if package_route.get(field) != report_route.get(field):
            errors.append(f"prompt package and compatibility report target route mismatch at {field}")
        if package_route.get(field) != constraints_route.get(field):
            errors.append(f"prompt package and generation constraints target route mismatch at {field}")

    source_types = {item["artifact_type"] for item in prompt_package["source_artifact_refs"]}
    missing_sources = sorted(REQUIRED_UPSTREAM_TYPES - source_types)
    if missing_sources:
        errors.append("prompt package is missing required M02/M03 source artifact references: " + ", ".join(missing_sources))
    source_ids = [item["artifact_id"] for item in prompt_package["source_artifact_refs"]]
    if len(source_ids) != len(set(source_ids)):
        errors.append("prompt package source artifact IDs must be unique")

    mode = prompt_package["generation_mode"]
    if mode == "mixed":
        shot_modes = [shot.get("generation_mode") for shot in package_shots]
        distinct_modes = set(shot_modes)
        if len(distinct_modes) < 2:
            errors.append("mixed generation mode requires at least two distinct per-shot generation_mode values")
        required_capabilities = sorted({
            MODE_CAPABILITY[shot_mode]
            for shot_mode in shot_modes
            if shot_mode in MODE_CAPABILITY
        })
    else:
        required_capabilities = [MODE_CAPABILITY[mode]] if mode in MODE_CAPABILITY else []
        for index, shot in enumerate(package_shots):
            shot_mode = shot.get("generation_mode")
            if shot_mode is not None and shot_mode != mode:
                errors.append(
                    f"prompt shot {shot['shot_id']} generation_mode must match package generation_mode {mode!r}"
                )

    for required_capability in required_capabilities:
        matching = [
            item for item in compatibility_report["requirements"]
            if item["capability"] == required_capability
        ]
        if len(matching) != 1:
            errors.append(f"compatibility report must contain exactly one {required_capability} capability record")
        elif matching[0]["status"] != "SUPPORTED" or matching[0]["evidence_status"] != "verified":
            errors.append(
                f"generation mode {mode} requires verified SUPPORTED capability {required_capability}"
            )

    if compatibility_report["overall_status"] not in {"READY", "READY_WITH_ADAPTATIONS"}:
        errors.append("M04 generation is blocked until compatibility overall_status is READY or READY_WITH_ADAPTATIONS")
    if compatibility_report["overall_status"] == "READY_WITH_ADAPTATIONS" and not compatibility_report.get("adaptations"):
        errors.append("READY_WITH_ADAPTATIONS requires at least one explicit adaptation")

    prompt_limits = [
        item for item in compatibility_report["requirements"]
        if item["capability"] == "prompt_length_limit" and item["status"] == "SUPPORTED"
    ]
    for limit in prompt_limits:
        if limit.get("limit_unit") == "characters" and limit.get("limit_value") is not None:
            maximum = limit["limit_value"]
            for index, shot in enumerate(package_shots):
                count = shot.get("provider_prompt_character_count")
                if count is None:
                    errors.append(f"prompt shot {shot['shot_id']} must record provider_prompt_character_count for a verified character limit")
                elif count > maximum:
                    errors.append(f"prompt shot {shot['shot_id']} exceeds verified provider prompt limit ({count} > {maximum} characters)")

    return errors


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"JSON input {path} must contain an object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt-package", required=True, type=Path)
    parser.add_argument("--timed-instructions", required=True, type=Path)
    parser.add_argument("--generation-constraints", required=True, type=Path)
    parser.add_argument("--compatibility-report", required=True, type=Path)
    args = parser.parse_args()
    try:
        errors = validate_m04_bundle(
            _read_json(args.prompt_package),
            _read_json(args.timed_instructions),
            _read_json(args.generation_constraints),
            _read_json(args.compatibility_report),
        )
    except ValueError as exc:
        print(json.dumps({"status": "BLOCKED", "errors": [str(exc)]}, indent=2))
        return 2
    if errors:
        print(json.dumps({"status": "FAIL", "errors": errors}, indent=2))
        return 1
    print(json.dumps({
        "status": "PASS",
        "project_id": _read_json(args.prompt_package)["project_id"],
        "shot_count": len(_read_json(args.prompt_package)["shots"]),
        "scope": "Cross-artifact M04 contract consistency only; no provider submission or rendered-media validation."
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
