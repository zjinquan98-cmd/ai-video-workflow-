#!/usr/bin/env python3
"""Deterministic cross-shot continuity validation for character and prop states.

The engine checks structured JSON state records and declared transition evidence.
It does not inspect pixels, infer actions from footage, or prove that generated
media visually matches the supplied records.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from tools.validate_artifact import validate

ROOT = Path(__file__).resolve().parents[1]
SEQUENCE_SCHEMA = ROOT / "contracts/continuity-sequence.schema.json"

CHARACTER_EVENTS = {
    "costume": "costume_change",
    "accessories": "accessory_change",
    "physical_condition": "physical_condition_change",
    "position_m": "character_reposition",
    "action": "action_transition",
    "scene_id": "scene_transition",
}
PROP_EVENTS = {
    "owner_character_id": "prop_transfer",
    "state": "prop_state_change",
    "position_m": "prop_relocation",
}


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class ContinuityEngine:
    """Validate state lineage and event-backed changes across an ordered shot list."""

    def validate_sequence(self, payload: dict[str, Any]) -> list[str]:
        schema = json.loads(SEQUENCE_SCHEMA.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        schema_errors = [
            f"sequence schema/{'/'.join(map(str, error.absolute_path))}: {error.message}"
            for error in Draft202012Validator(schema).iter_errors(payload)
        ]
        if schema_errors:
            return schema_errors

        errors: list[str] = []
        project_id = payload["project_id"]
        shot_order = payload["shot_order"]
        shot_index = {shot_id: index for index, shot_id in enumerate(shot_order)}
        states = payload["states"]
        events = payload["events"]

        event_ids = [event["event_id"] for event in events]
        if len(event_ids) != len(set(event_ids)):
            errors.append("events contains duplicate event_id values")

        state_ids = [state.get("state_id") for state in states]
        if len(state_ids) != len(set(state_ids)):
            errors.append("states contains duplicate state_id values")
        state_by_id = {state.get("state_id"): state for state in states}

        valid_states: list[dict[str, Any]] = []
        for index, state in enumerate(states):
            prefix = f"states[{index}]"
            state_errors = validate("character_continuity", state)
            errors.extend(f"{prefix}: {message}" for message in state_errors)
            if state.get("project_id") != project_id:
                errors.append(f"{prefix}: project_id does not match sequence project_id")
            if state.get("shot_id") not in shot_index:
                errors.append(f"{prefix}: shot_id {state.get('shot_id')!r} is absent from shot_order")
            else:
                valid_states.append(state)

        if errors:
            return errors

        events_by_key: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
        for event in events:
            key = (
                event["event_type"], event["entity_id"],
                event["from_state_id"], event["to_state_id"],
            )
            events_by_key[key].append(event)
            if event["shot_id"] not in shot_index:
                errors.append(f"event {event['event_id']}: shot_id is absent from shot_order")
            if event["to_state_id"] not in state_by_id or event["from_state_id"] not in state_by_id:
                errors.append(f"event {event['event_id']}: from/to state reference does not exist")
            elif shot_index.get(state_by_id[event["to_state_id"]]["shot_id"], -1) != shot_index.get(event["shot_id"], -2):
                errors.append(f"event {event['event_id']}: shot_id must match its to_state_id shot")

        used_event_ids: set[str] = set()

        def require_event(event_type: str, entity_id: str, previous: dict[str, Any],
                          current: dict[str, Any], label: str) -> None:
            key = (event_type, entity_id, previous["state_id"], current["state_id"])
            matching = events_by_key.get(key, [])
            if not matching:
                errors.append(
                    f"{label} changed between {previous['state_id']} and {current['state_id']} "
                    f"without {event_type} event"
                )
            else:
                used_event_ids.update(event["event_id"] for event in matching)

        by_character: dict[str, list[dict[str, Any]]] = defaultdict(list)
        by_shot_prop: dict[tuple[str, str], list[tuple[dict[str, Any], dict[str, Any]]]] = defaultdict(list)
        for state in valid_states:
            by_character[state["character_id"]].append(state)
            for prop in state["props"]:
                by_shot_prop[(state["shot_id"], prop["prop_id"])].append((state, prop))

        # A prop can be represented in multiple character snapshots for a shot,
        # but every representation must agree on owner, position, and state.
        prop_observations: dict[str, list[tuple[int, dict[str, Any], dict[str, Any]]]] = defaultdict(list)
        for (shot_id, prop_id), records in by_shot_prop.items():
            signatures = {
                _canonical({key: prop[key] for key in ("owner_character_id", "position_m", "state")})
                for _, prop in records
            }
            if len(signatures) > 1:
                errors.append(f"prop {prop_id!r} has conflicting snapshots within shot {shot_id!r}")
            state, prop = records[0]
            prop_observations[prop_id].append((shot_index[shot_id], state, prop))

        for character_id, timeline in by_character.items():
            timeline.sort(key=lambda item: shot_index[item["shot_id"]])
            seen_shots: set[str] = set()
            for state in timeline:
                if state["shot_id"] in seen_shots:
                    errors.append(f"character {character_id!r} has multiple states in shot {state['shot_id']!r}")
                seen_shots.add(state["shot_id"])

            if timeline and timeline[0].get("previous_state_id"):
                errors.append(
                    f"character {character_id!r}: first state {timeline[0]['state_id']} "
                    "must not claim an unprovided previous_state_id"
                )

            for previous, current in zip(timeline, timeline[1:]):
                if current.get("previous_state_id") != previous["state_id"]:
                    errors.append(
                        f"character {character_id!r}: {current['state_id']} previous_state_id "
                        f"must reference immediately preceding state {previous['state_id']!r}"
                    )
                if previous["identity_ref"] != current["identity_ref"]:
                    errors.append(
                        f"character {character_id!r}: identity_ref changed; core identity cannot drift "
                        "through a continuity event"
                    )
                for field, event_type in CHARACTER_EVENTS.items():
                    if _canonical(previous.get(field)) != _canonical(current.get(field)):
                        require_event(event_type, character_id, previous, current, f"character {character_id!r} field {field}")

        for prop_id, observations in prop_observations.items():
            observations.sort(key=lambda item: item[0])
            for (_, previous_state, previous_prop), (_, current_state, current_prop) in zip(observations, observations[1:]):
                if previous_state["state_id"] == current_state["state_id"]:
                    continue
                for field, event_type in PROP_EVENTS.items():
                    if _canonical(previous_prop[field]) != _canonical(current_prop[field]):
                        require_event(
                            event_type, prop_id, previous_state, current_state,
                            f"prop {prop_id!r} field {field}",
                        )

        for event in events:
            if event["event_id"] not in used_event_ids:
                errors.append(
                    f"event {event['event_id']!r} is orphaned: it does not correspond "
                    "to a detected state transition"
                )

        return errors


def _read_input(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError("JSON input root must be an object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="Ordered continuity sequence JSON")
    args = parser.parse_args()
    try:
        payload = _read_input(args.input)
        errors = ContinuityEngine().validate_sequence(payload)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, indent=2))
        return 2
    if errors:
        print(json.dumps({"status": "FAIL", "error_count": len(errors), "errors": errors}, indent=2))
        return 1
    print(json.dumps({
        "status": "PASS",
        "project_id": payload["project_id"],
        "shot_count": len(payload["shot_order"]),
        "character_state_count": len(payload["states"]),
        "event_count": len(payload["events"]),
        "scope": "Structured state lineage and event-backed transitions only; generated media is not inspected.",
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
