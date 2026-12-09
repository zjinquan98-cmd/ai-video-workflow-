#!/usr/bin/env python3
"""Merge M02 character states and M03 spatial shot data into one validated sequence."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from tools.continuity_engine import ContinuityEngine
from tools.validate_artifact import validate

ROOT = Path(__file__).resolve().parents[1]
CHARACTER_SCHEMA = ROOT / "contracts/continuity-sequence.schema.json"
SPATIAL_SCHEMA = ROOT / "contracts/shot-spatial-sequence.schema.json"


def _schema_errors(schema_path: Path, payload: dict[str, Any], label: str) -> list[str]:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return [
        f"{label}/{ '/'.join(map(str, error.absolute_path)) }: {error.message}"
        for error in Draft202012Validator(schema).iter_errors(payload)
    ]


def merge_sequences(
    character_payload: dict[str, Any], spatial_payload: dict[str, Any]
) -> tuple[dict[str, Any] | None, list[str]]:
    """Return a fully validated combined sequence or explicit blocking errors."""
    errors: list[str] = []
    errors.extend(_schema_errors(CHARACTER_SCHEMA, character_payload, "character_sequence"))
    errors.extend(_schema_errors(SPATIAL_SCHEMA, spatial_payload, "spatial_sequence"))
    if errors:
        return None, errors

    if "shot_specs" in character_payload or "shot_contexts" in character_payload:
        errors.append(
            "character_sequence must contain M02 character/prop states only; "
            "spatial fields belong to the M03 input"
        )
    if character_payload["project_id"] != spatial_payload["project_id"]:
        errors.append("project_id mismatch between M02 and M03 inputs")
    if character_payload["shot_order"] != spatial_payload["shot_order"]:
        errors.append("shot_order mismatch: M02 and M03 inputs must use identical ordered shot IDs")

    expected_shots = character_payload["shot_order"]
    expected_set = set(expected_shots)
    specs = spatial_payload["shot_specs"]
    contexts = spatial_payload["shot_contexts"]
    spec_ids = [item.get("shot_id") for item in specs]
    context_ids = [item.get("shot_id") for item in contexts]

    if len(spec_ids) != len(set(spec_ids)) or spec_ids != expected_shots:
        errors.append("M03 shot_specs must contain exactly one spec per shot, in exact shot_order")
    if len(context_ids) != len(set(context_ids)) or context_ids != expected_shots:
        errors.append("M03 shot_contexts must contain exactly one context per shot, in exact shot_order")

    for index, spec in enumerate(specs):
        errors.extend(f"shot_specs[{index}]: {message}" for message in validate("shot_spec", spec))
        if spec.get("project_id") != character_payload["project_id"]:
            errors.append(f"shot_specs[{index}]: project_id does not match M02/M03 project")

    if errors:
        return None, errors

    combined = {
        "project_id": character_payload["project_id"],
        "shot_order": expected_shots,
        "states": character_payload["states"],
        "events": character_payload["events"],
        "shot_specs": specs,
        "shot_contexts": contexts,
    }
    errors = ContinuityEngine().validate_sequence(combined)
    if errors:
        return None, errors

    coverage = ContinuityEngine().coverage_report(combined)
    if (
        coverage["shot_spec_schema_validation"] != "PASS"
        or coverage["spatial_axis_screen_direction_eyeline"] != "PASS"
    ):
        return None, ["merged sequence does not meet COMPLETE_STRUCTURED coverage"]
    return combined, []


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"JSON input root must be an object: {path}")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--character-input", required=True, type=Path, help="M02 character_continuity_sequence JSON")
    parser.add_argument("--spatial-input", required=True, type=Path, help="M03 shot_spatial_sequence JSON")
    parser.add_argument("--output", required=True, type=Path, help="Destination combined sequence JSON")
    parser.add_argument("--overwrite", action="store_true", help="Allow replacing an existing output file")
    args = parser.parse_args()

    try:
        character_path = args.character_input.resolve()
        spatial_path = args.spatial_input.resolve()
        output_path = args.output.resolve()
        if output_path in {character_path, spatial_path}:
            raise ValueError("output path must differ from both input paths")
        if output_path.exists() and not args.overwrite:
            raise ValueError(f"output already exists (use --overwrite to replace): {output_path}")
        character_payload = _read_json(args.character_input)
        spatial_payload = _read_json(args.spatial_input)
        combined, errors = merge_sequences(character_payload, spatial_payload)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, indent=2))
        return 2

    if errors or combined is None:
        print(json.dumps({"status": "FAIL", "error_count": len(errors), "errors": errors}, indent=2))
        return 1

    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = output_path.with_name(output_path.name + ".tmp")
        temporary_path.write_text(
            json.dumps(combined, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        temporary_path.replace(output_path)
        persisted = _read_json(output_path)
        persistence_errors = ContinuityEngine().validate_sequence(persisted)
        if persistence_errors:
            output_path.unlink(missing_ok=True)
            print(json.dumps({
                "status": "FAIL",
                "message": "written artifact failed read-back validation",
                "errors": persistence_errors,
            }, indent=2))
            return 1
    except OSError as exc:
        print(json.dumps({"status": "ERROR", "message": f"cannot persist output: {exc}"}, indent=2))
        return 2

    coverage = ContinuityEngine().coverage_report(persisted)
    print(json.dumps({
        "status": "PASS",
        "coverage_status": "COMPLETE_STRUCTURED",
        "output": str(output_path),
        "project_id": persisted["project_id"],
        "shot_count": len(persisted["shot_order"]),
        "character_state_count": len(persisted["states"]),
        "event_count": len(persisted["events"]),
        "coverage": coverage,
        "next_gate": "Run tools.continuity_engine with --require-complete; generated-media inspection remains separate.",
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
