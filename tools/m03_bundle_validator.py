#!/usr/bin/env python3
"""Cross-artifact M03 validator for shot, camera, lighting and spatial continuity plans."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from tools.validate_artifact import validate


def validate_m03_bundle(
    shot_specs: list[dict[str, Any]],
    camera_plan: dict[str, Any],
    lighting_plan: dict[str, Any],
    spatial_map: dict[str, Any],
    shot_spatial_sequence: dict[str, Any],
    scene_breakdown: dict[str, Any] | None = None,
    character_bible: dict[str, Any] | None = None,
) -> list[str]:
    errors: list[str] = []
    for index, shot in enumerate(shot_specs):
        for error in validate("shot_spec", shot):
            errors.append(f"shot_specs[{index}]: {error}")
    for name, payload in (
        ("camera_plan", camera_plan),
        ("lighting_plan", lighting_plan),
        ("spatial_continuity_map", spatial_map),
        ("shot_spatial_sequence", shot_spatial_sequence),
    ):
        for error in validate(name, payload):
            errors.append(f"{name}: {error}")
    if scene_breakdown is not None:
        errors.extend(
            f"scene_breakdown: {error}"
            for error in validate("scene_breakdown", scene_breakdown)
        )
    if character_bible is not None:
        errors.extend(
            f"character_bible: {error}"
            for error in validate("character_bible", character_bible)
        )
    if errors:
        return errors

    project_ids = {
        camera_plan["project_id"], lighting_plan["project_id"],
        spatial_map["project_id"], shot_spatial_sequence["project_id"],
        *[shot["project_id"] for shot in shot_specs],
    }
    if scene_breakdown is not None:
        project_ids.add(scene_breakdown["project_id"])
    if character_bible is not None:
        project_ids.add(character_bible["project_id"])
    if len(project_ids) != 1:
        errors.append("all M03 artifacts and shot specs must share one project_id")

    shot_ids = [shot["shot_id"] for shot in shot_specs]
    if len(shot_ids) != len(set(shot_ids)):
        errors.append("shot_specs shot_id values must be unique")
    scene_by_shot = {shot["shot_id"]: shot["scene_id"] for shot in shot_specs}
    if not shot_specs:
        errors.append("M03 bundle must contain at least one shot spec")

    if scene_breakdown is not None:
        known_scenes = {scene["scene_id"] for scene in scene_breakdown["scenes"]}
        unknown_scenes = sorted(set(scene_by_shot.values()) - known_scenes)
        if unknown_scenes:
            errors.append("shot_specs reference scenes absent from M01 scene breakdown: " + ", ".join(unknown_scenes))
    if character_bible is not None:
        known_characters = {character["character_id"] for character in character_bible["characters"]}
        for shot in shot_specs:
            unknown_subjects = sorted(
                {block["subject_id"] for block in shot["blocking"]} - known_characters
            )
            if unknown_subjects:
                errors.append(
                    f"shot {shot['shot_id']} blocking references characters absent from M02 character bible: "
                    + ", ".join(unknown_subjects)
                )

    camera_shots = camera_plan["shots"]
    camera_ids = [shot["shot_id"] for shot in camera_shots]
    if camera_ids != shot_ids:
        errors.append("camera_plan shot IDs and order must exactly match shot_specs")
    for index, shot in enumerate(camera_shots):
        expected_scene = scene_by_shot.get(shot["shot_id"])
        if expected_scene is not None and shot["scene_id"] != expected_scene:
            errors.append(f"camera_plan.shots[{index}] scene_id differs from its shot spec")

    camera_by_shot = {shot["shot_id"]: shot for shot in camera_shots}
    setup_ids = [setup["setup_id"] for setup in lighting_plan["setups"]]
    if len(setup_ids) != len(set(setup_ids)):
        errors.append("lighting setup_id values must be unique")
    shot_scenes = set(scene_by_shot.values())
    lighting_scenes = {setup["scene_id"] for setup in lighting_plan["setups"]}
    missing_lighting = sorted(shot_scenes - lighting_scenes)
    if missing_lighting:
        errors.append("lighting plan has no setup for scenes: " + ", ".join(missing_lighting))
    unknown_lighting = sorted(lighting_scenes - shot_scenes)
    if unknown_lighting:
        errors.append("lighting plan references scenes absent from shot_specs: " + ", ".join(unknown_lighting))

    spaces_by_scene: dict[str, list[dict[str, Any]]] = {}
    space_ids: set[str] = set()
    for space in spatial_map["spaces"]:
        if space["space_id"] in space_ids:
            errors.append(f"duplicate spatial space_id {space['space_id']!r}")
        space_ids.add(space["space_id"])
        spaces_by_scene.setdefault(space["scene_id"], []).append(space)
        zones = {zone["zone_id"] for zone in space["zones"]}
        if len(zones) != len(space["zones"]):
            errors.append(f"space {space['space_id']} contains duplicate zone IDs")
        for zone in space["zones"]:
            unknown = set(zone.get("adjacent_zone_ids", [])) - zones
            if unknown:
                errors.append(f"space {space['space_id']} zone {zone['zone_id']} references unknown adjacent zones: {', '.join(sorted(unknown))}")
        for position in space["character_positions"]:
            if position["zone_id"] not in zones:
                errors.append(f"space {space['space_id']} character position references unknown zone {position['zone_id']!r}")
        for path in space["movement_paths"]:
            for field in ("from_zone_id", "to_zone_id"):
                if path[field] not in zones:
                    errors.append(f"space {space['space_id']} movement path {path['path_id']} references unknown {field} {path[field]!r}")

    missing_spaces = sorted(scene for scene in shot_scenes if scene not in spaces_by_scene)
    if missing_spaces:
        errors.append("spatial continuity map has no space for scenes: " + ", ".join(missing_spaces))
    unknown_spaces = sorted(set(spaces_by_scene) - shot_scenes)
    if unknown_spaces:
        errors.append("spatial continuity map references scenes absent from shot_specs: " + ", ".join(unknown_spaces))

    sequence_order = shot_spatial_sequence["shot_order"]
    if sequence_order != shot_ids:
        errors.append("shot_spatial_sequence.shot_order must exactly match shot_specs order")
    sequence_specs = shot_spatial_sequence["shot_specs"]
    sequence_spec_ids = [item["shot_id"] for item in sequence_specs]
    if sequence_spec_ids != shot_ids:
        errors.append("shot_spatial_sequence.shot_specs must exactly match shot_specs order")
    for index, item in enumerate(sequence_specs):
        if item["project_id"] != shot_specs[index]["project_id"] or item["scene_id"] != shot_specs[index]["scene_id"]:
            errors.append(f"shot_spatial_sequence.shot_specs[{index}] project/scene identity differs from shot_specs")

    contexts = shot_spatial_sequence["shot_contexts"]
    context_ids = [item["shot_id"] for item in contexts]
    if len(context_ids) != len(set(context_ids)):
        errors.append("shot_spatial_sequence shot_contexts must have unique shot IDs")
    if set(context_ids) != set(shot_ids):
        errors.append("shot_spatial_sequence shot_contexts must cover every shot exactly once")
    for context in contexts:
        shot = camera_by_shot.get(context["shot_id"])
        if shot is None:
            continue
        if context["scene_id"] != shot["scene_id"]:
            errors.append(f"shot context {context['shot_id']} scene_id differs from camera plan")
        if shot.get("axis_id") and shot["axis_id"] != context["axis_id"]:
            errors.append(f"shot {context['shot_id']} axis_id differs between camera and spatial plans")
        if shot.get("camera_side") and shot["camera_side"] != context["camera_side"]:
            errors.append(f"shot {context['shot_id']} camera_side differs between camera and spatial plans")

    for shot in shot_specs:
        scene_spaces = spaces_by_scene.get(shot["scene_id"], [])
        if not scene_spaces:
            continue
        valid_zones = {zone["zone_id"] for space in scene_spaces for zone in space["zones"]}
        for block in shot["blocking"]:
            # Shot blocking coordinates are geometric; spatial zones are semantic labels.
            # The validator therefore checks actor presence only when a matching position is declared.
            declared_actors = {
                position["character_id"]
                for space in scene_spaces
                for position in space["character_positions"]
            }
            if declared_actors and block["subject_id"] not in declared_actors:
                errors.append(f"shot {shot['shot_id']} blocking subject {block['subject_id']} is absent from its spatial scene map")

    return errors


def _read_json(path: Path) -> Any:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON input {path}: {exc}") from exc
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shot-specs", required=True, type=Path, help="JSON array of shot-spec objects")
    parser.add_argument("--camera-plan", required=True, type=Path)
    parser.add_argument("--lighting-plan", required=True, type=Path)
    parser.add_argument("--spatial-map", required=True, type=Path)
    parser.add_argument("--shot-spatial-sequence", required=True, type=Path)
    args = parser.parse_args()
    try:
        shot_specs = _read_json(args.shot_specs)
        if not isinstance(shot_specs, list) or any(not isinstance(item, dict) for item in shot_specs):
            raise ValueError("--shot-specs must contain a JSON array of objects")
        errors = validate_m03_bundle(
            shot_specs, _read_json(args.camera_plan), _read_json(args.lighting_plan),
            _read_json(args.spatial_map), _read_json(args.shot_spatial_sequence)
        )
    except ValueError as exc:
        print(json.dumps({"status": "BLOCKED", "errors": [str(exc)]}, indent=2))
        return 2
    if errors:
        print(json.dumps({"status": "FAIL", "errors": errors}, indent=2))
        return 1
    print(json.dumps({
        "status": "PASS",
        "project_id": _read_json(args.camera_plan)["project_id"],
        "shot_count": len(_read_json(args.shot_specs)),
        "scene_count": len({item["scene_id"] for item in _read_json(args.shot_specs)}),
        "scope": "M03 shot/camera/lighting/spatial plan consistency only; no rendered media is inspected."
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
