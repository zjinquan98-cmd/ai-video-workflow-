#!/usr/bin/env python3
"""Cross-artifact M01 validator for story concept, outline, scenes, character motives and dialogue."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from tools.validate_artifact import validate


def validate_m01_bundle(
    story_concept: dict[str, Any],
    narrative_outline: dict[str, Any],
    scene_breakdown: dict[str, Any],
    character_motivation_map: dict[str, Any],
    dialogue_script: dict[str, Any],
    causal_chain: dict[str, Any],
    narrative_constraints: dict[str, Any],
) -> list[str]:
    errors: list[str] = []
    for name, payload in (
        ("story_concept", story_concept),
        ("narrative_outline", narrative_outline),
        ("scene_breakdown", scene_breakdown),
        ("character_motivation_map", character_motivation_map),
        ("dialogue_script", dialogue_script),
        ("causal_chain", causal_chain),
        ("narrative_constraints", narrative_constraints),
    ):
        for error in validate(name, payload):
            errors.append(f"{name}: {error}")
    if errors:
        return errors

    project_ids = {
        story_concept["project_id"], narrative_outline["project_id"],
        scene_breakdown["project_id"], character_motivation_map["project_id"],
        dialogue_script["project_id"], causal_chain["project_id"],
        narrative_constraints["project_id"],
    }
    if len(project_ids) != 1:
        errors.append("all M01 narrative artifacts must share one project_id")
    if story_concept["dramatic_question"] != narrative_outline["dramatic_question"]:
        errors.append("story concept and narrative outline dramatic_question must match")

    scenes = scene_breakdown["scenes"]
    scene_ids = [scene["scene_id"] for scene in scenes]
    if len(scene_ids) != len(set(scene_ids)):
        errors.append("scene_breakdown scene_id values must be unique")
    scene_sequence = [scene["sequence"] for scene in scenes]
    if scene_sequence != list(range(1, len(scene_sequence) + 1)):
        errors.append("scene_breakdown sequence values must be ordered and contiguous from 1")
    scene_by_id = {scene["scene_id"]: scene for scene in scenes}
    for index, scene in enumerate(scenes):
        for predecessor in scene["causal_predecessor_scene_ids"]:
            if predecessor not in scene_by_id:
                errors.append(f"scene {scene['scene_id']} references unknown predecessor scene {predecessor!r}")
            elif scene_by_id[predecessor]["sequence"] >= scene["sequence"]:
                errors.append(f"scene {scene['scene_id']} predecessor {predecessor!r} must occur earlier")

    characters = {item["character_id"]: item for item in character_motivation_map["characters"]}
    if len(characters) != len(character_motivation_map["characters"]):
        errors.append("character_motivation_map character_id values must be unique")

    outline_beats = narrative_outline["beats"]
    outline_ids = [beat["beat_id"] for beat in outline_beats]
    if len(outline_ids) != len(set(outline_ids)):
        errors.append("narrative_outline beat_id values must be unique")
    outline_sequences = [beat["sequence"] for beat in outline_beats]
    if outline_sequences != list(range(1, len(outline_sequences) + 1)):
        errors.append("narrative_outline beat sequence values must be ordered and contiguous from 1")
    for beat in outline_beats:
        for scene_id in beat["scene_ids"]:
            if scene_id not in scene_by_id:
                errors.append(f"outline beat {beat['beat_id']} references unknown scene {scene_id!r}")
        for character_id in beat["character_ids"]:
            if character_id not in characters:
                errors.append(f"outline beat {beat['beat_id']} references unknown character {character_id!r}")
        for predecessor in beat["causal_predecessor_ids"]:
            if predecessor not in set(outline_ids):
                errors.append(f"outline beat {beat['beat_id']} references unknown causal predecessor {predecessor!r}")
            elif next(item["sequence"] for item in outline_beats if item["beat_id"] == predecessor) >= beat["sequence"]:
                errors.append(f"outline beat {beat['beat_id']} causal predecessor {predecessor!r} must occur earlier")

    for scene in scenes:
        for character_id in scene["character_ids"]:
            if character_id not in characters:
                errors.append(f"scene {scene['scene_id']} references unknown character {character_id!r}")

    script_scenes = dialogue_script["scenes"]
    script_scene_ids = [scene["scene_id"] for scene in script_scenes]
    if len(script_scene_ids) != len(set(script_scene_ids)):
        errors.append("dialogue_script scene_id values must be unique")
    if set(script_scene_ids) != set(scene_ids):
        missing = sorted(set(scene_ids) - set(script_scene_ids))
        extra = sorted(set(script_scene_ids) - set(scene_ids))
        if missing:
            errors.append("dialogue script omits scenes: " + ", ".join(missing))
        if extra:
            errors.append("dialogue script contains unknown scenes: " + ", ".join(extra))
    dialogue_beats: list[tuple[int, dict[str, Any]]] = []
    dialogue_ids: set[str] = set()
    for scene in script_scenes:
        if scene["scene_id"] in scene_by_id and scene["sequence"] != scene_by_id[scene["scene_id"]]["sequence"]:
            errors.append(f"dialogue scene {scene['scene_id']} sequence differs from scene breakdown")
        for beat in scene["beats"]:
            if beat["beat_id"] in dialogue_ids:
                errors.append(f"duplicate dialogue beat_id {beat['beat_id']!r}")
            dialogue_ids.add(beat["beat_id"])
            dialogue_beats.append((scene["sequence"], beat))
            if beat["speaker_id"] not in characters:
                errors.append(f"dialogue beat {beat['beat_id']} references unknown speaker {beat['speaker_id']!r}")
    ordered_dialogue = sorted(dialogue_beats, key=lambda pair: (pair[0], pair[1]["sequence"]))
    prior_dialogue_ids: set[str] = set()
    for _, beat in ordered_dialogue:
        unknown = set(beat["response_to_beat_ids"]) - dialogue_ids
        if unknown:
            errors.append(f"dialogue beat {beat['beat_id']} responds to unknown beats: {', '.join(sorted(unknown))}")
        future = set(beat["response_to_beat_ids"]) - prior_dialogue_ids
        if future:
            errors.append(f"dialogue beat {beat['beat_id']} responds to beats that do not occur earlier: {', '.join(sorted(future))}")
        prior_dialogue_ids.add(beat["beat_id"])

    causal_events = causal_chain["events"]
    event_ids = [event["event_id"] for event in causal_events]
    if len(event_ids) != len(set(event_ids)):
        errors.append("causal_chain event_id values must be unique")
    event_sequences = [event["sequence"] for event in causal_events]
    if event_sequences != list(range(1, len(event_sequences) + 1)):
        errors.append("causal_chain event sequence values must be ordered and contiguous from 1")
    prior_events: set[str] = set()
    for event in causal_events:
        unknown_causes = set(event["cause_event_ids"]) - set(event_ids)
        if unknown_causes:
            errors.append(f"causal event {event['event_id']} references unknown causes: {', '.join(sorted(unknown_causes))}")
        future_causes = set(event["cause_event_ids"]) - prior_events
        if future_causes:
            errors.append(f"causal event {event['event_id']} references causes that do not occur earlier: {', '.join(sorted(future_causes))}")
        unknown_actors = set(event["actor_ids"]) - set(characters)
        if unknown_actors:
            errors.append(f"causal event {event['event_id']} references unknown actors: {', '.join(sorted(unknown_actors))}")
        prior_events.add(event["event_id"])

    constraint_ids = [item["constraint_id"] for item in narrative_constraints["constraints"]]
    if len(constraint_ids) != len(set(constraint_ids)):
        errors.append("narrative constraint IDs must be unique")
    for constraint in narrative_constraints["constraints"]:
        targets = set(constraint.get("applies_to_ids", []))
        if constraint["scope"] == "scene":
            unknown = targets - set(scene_ids)
            if unknown:
                errors.append(f"scene constraint {constraint['constraint_id']} references unknown scenes: {', '.join(sorted(unknown))}")
        elif constraint["scope"] == "character":
            unknown = targets - set(characters)
            if unknown:
                errors.append(f"character constraint {constraint['constraint_id']} references unknown characters: {', '.join(sorted(unknown))}")
        elif constraint["scope"] == "sequence":
            known_sequences = {str(beat["sequence"]) for beat in outline_beats}
            unknown = targets - known_sequences
            if unknown:
                errors.append(f"sequence constraint {constraint['constraint_id']} references unknown outline sequence numbers: {', '.join(sorted(unknown))}")

    return errors


def _read(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"JSON input {path} must contain an object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("story-concept", "narrative-outline", "scene-breakdown", "character-motivation-map", "dialogue-script", "causal-chain", "narrative-constraints"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    args = parser.parse_args()
    try:
        errors = validate_m01_bundle(
            _read(args.story_concept), _read(args.narrative_outline),
            _read(args.scene_breakdown), _read(args.character_motivation_map),
            _read(args.dialogue_script), _read(args.causal_chain),
            _read(args.narrative_constraints),
        )
    except ValueError as exc:
        print(json.dumps({"status": "BLOCKED", "errors": [str(exc)]}, indent=2))
        return 2
    if errors:
        print(json.dumps({"status": "FAIL", "errors": errors}, indent=2))
        return 1
    print(json.dumps({
        "status": "PASS",
        "project_id": _read(args.story_concept)["project_id"],
        "scene_count": len(_read(args.scene_breakdown)["scenes"]),
        "character_count": len(_read(args.character_motivation_map)["characters"]),
        "dialogue_beat_count": sum(len(scene["beats"]) for scene in _read(args.dialogue_script)["scenes"]),
        "scope": "M01 story/scene/character/causality/dialogue reference consistency only; no creative quality judgment is automated."
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
