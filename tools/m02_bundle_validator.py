"""Cross-artifact M02 validator for character identity, continuity, props and voice."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from tools.validate_artifact import validate


def validate_m02_bundle(
    character_bible: dict[str, Any],
    continuity_sheet: dict[str, Any],
    prop_ledger: dict[str, Any],
    voice_identity: dict[str, Any],
    continuity_sequence: dict[str, Any],
    character_motivation_map: dict[str, Any] | None = None,
    scene_breakdown: dict[str, Any] | None = None,
) -> list[str]:
    errors: list[str] = []
    for name, payload in (
        ("character_bible", character_bible),
        ("character_continuity_sheet", continuity_sheet),
        ("prop_state_ledger", prop_ledger),
        ("voice_identity_spec", voice_identity),
        ("continuity_sequence", continuity_sequence),
    ):
        for error in validate(name, payload):
            errors.append(f"{name}: {error}")
    if character_motivation_map is not None:
        errors.extend(
            f"character_motivation_map: {error}"
            for error in validate("character_motivation_map", character_motivation_map)
        )
    if scene_breakdown is not None:
        errors.extend(
            f"scene_breakdown: {error}"
            for error in validate("scene_breakdown", scene_breakdown)
        )
    if (character_motivation_map is None) != (scene_breakdown is None):
        errors.append("M02 story cross-check requires character_motivation_map and scene_breakdown together")
    if errors:
        return errors

    project_ids = {
        character_bible["project_id"], continuity_sheet["project_id"],
        prop_ledger["project_id"], voice_identity["project_id"],
        continuity_sequence["project_id"],
    }
    if character_motivation_map is not None:
        project_ids.update({
            character_motivation_map["project_id"],
            scene_breakdown["project_id"],
        })
    if len(project_ids) != 1:
        errors.append("all M02 character, voice, prop and continuity artifacts must share one project_id")

    if character_motivation_map is not None and scene_breakdown is not None:
        bible_ids = {item["character_id"] for item in character_bible["characters"]}
        story_character_ids = {item["character_id"] for item in character_motivation_map["characters"]}
        if bible_ids != story_character_ids:
            missing_bible = sorted(story_character_ids - bible_ids)
            extra_bible = sorted(bible_ids - story_character_ids)
            if missing_bible:
                errors.append("character bible omits M01 story characters: " + ", ".join(missing_bible))
            if extra_bible:
                errors.append("character bible introduces characters absent from M01 motivation map: " + ", ".join(extra_bible))
        known_scenes = {item["scene_id"] for item in scene_breakdown["scenes"]}
        for character in continuity_sheet["characters"]:
            for state in character["states"]:
                if state["scene_id"] not in known_scenes:
                    errors.append(
                        f"character {character['character_id']} state {state['state_id']} references scene absent from M01 scene breakdown: {state['scene_id']}"
                    )

    characters = {item["character_id"]: item for item in character_bible["characters"]}
    sheet_characters = {item["character_id"]: item for item in continuity_sheet["characters"]}
    if set(characters) != set(sheet_characters):
        missing_sheets = sorted(set(characters) - set(sheet_characters))
        missing_bible = sorted(set(sheet_characters) - set(characters))
        if missing_sheets:
            errors.append("character continuity sheet omits bible characters: " + ", ".join(missing_sheets))
        if missing_bible:
            errors.append("character continuity sheet contains characters absent from bible: " + ", ".join(missing_bible))

    voice_by_character: dict[str, list[str]] = {}
    voice_ids: set[str] = set()
    for voice in voice_identity["voices"]:
        if voice["voice_id"] in voice_ids:
            errors.append(f"duplicate canonical voice_id {voice['voice_id']!r}")
        voice_ids.add(voice["voice_id"])
        character_id = voice["character_id"]
        if character_id not in characters:
            errors.append(f"voice {voice['voice_id']} references unknown character {character_id!r}")
        voice_by_character.setdefault(character_id, []).append(voice["voice_id"])

    shot_order = continuity_sequence["shot_order"]
    known_shots = set(shot_order)
    state_ids: set[str] = set()
    for character_id, character in sheet_characters.items():
        local_states = character["states"]
        for state in local_states:
            state_id = state["state_id"]
            if state_id in state_ids:
                errors.append(f"duplicate character continuity state_id {state_id!r}")
            state_ids.add(state_id)
            unknown_shots = set(state["shot_ids"]) - known_shots
            if unknown_shots:
                errors.append(f"character {character_id} state {state_id} references unknown shots: {', '.join(sorted(unknown_shots))}")

    prop_ids: set[str] = set()
    for prop in prop_ledger["props"]:
        prop_id = prop["prop_id"]
        if prop_id in prop_ids:
            errors.append(f"duplicate prop_id {prop_id!r}")
        prop_ids.add(prop_id)
        for character_id in prop["custodian_character_ids"]:
            if character_id not in characters:
                errors.append(f"prop {prop_id} has unknown custodian character {character_id!r}")
        for transition in prop["state_transitions"]:
            for character_id in transition["actor_character_ids"]:
                if character_id not in characters:
                    errors.append(f"prop {prop_id} transition {transition['transition_id']} has unknown actor {character_id!r}")
            recipient = transition.get("transfer_to_character_id")
            if recipient and recipient not in characters:
                errors.append(f"prop {prop_id} transition {transition['transition_id']} transfers to unknown character {recipient!r}")

    entities = set(characters) | prop_ids
    events = continuity_sequence["events"]
    event_ids: set[str] = set()
    for event in events:
        if event["event_id"] in event_ids:
            errors.append(f"duplicate continuity event_id {event['event_id']!r}")
        event_ids.add(event["event_id"])
        if event["shot_id"] not in known_shots:
            errors.append(f"continuity event {event['event_id']} references unknown shot {event['shot_id']!r}")
        if event["event_type"] == "scene_transition":
            # Scene transitions are anchored to scene identity rather than a
            # character/prop entity; the sequence schema carries no scene catalog.
            continue
        if event["entity_id"] not in entities:
            errors.append(f"continuity event {event['event_id']} references unknown character/prop entity {event['entity_id']!r}")
        if event["event_type"].startswith("prop_") and event["entity_id"] not in prop_ids:
            errors.append(f"continuity event {event['event_id']} is a prop event but entity_id is not a known prop")
        if not event["event_type"].startswith("prop_") and event["entity_id"] not in characters:
            errors.append(f"continuity event {event['event_id']} is a character event but entity_id is not a known character")

    return errors


def _read(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"JSON input {path} must contain an object")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("character-bible", "continuity-sheet", "prop-ledger", "voice-identity", "continuity-sequence"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    args = parser.parse_args()
    try:
        errors = validate_m02_bundle(
            _read(args.character_bible), _read(args.continuity_sheet),
            _read(args.prop_ledger), _read(args.voice_identity),
            _read(args.continuity_sequence),
        )
    except ValueError as exc:
        print(json.dumps({"status": "BLOCKED", "errors": [str(exc)]}, indent=2))
        return 2
    if errors:
        print(json.dumps({"status": "FAIL", "errors": errors}, indent=2))
        return 1
    print(json.dumps({
        "status": "PASS",
        "project_id": _read(args.character_bible)["project_id"],
        "character_count": len(_read(args.character_bible)["characters"]),
        "prop_count": len(_read(args.prop_ledger)["props"]),
        "shot_count": len(_read(args.continuity_sequence)["shot_order"]),
        "scope": "M02 character/voice/prop/continuity reference consistency only; no generated media is inspected."
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
