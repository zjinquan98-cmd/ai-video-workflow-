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
    "appearance_revision": "appearance_revision_change",
    "accessories": "accessory_change",
    "physical_condition": "physical_condition_change",
    "position_m": "character_reposition",
    "orientation_degrees": "character_reposition",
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


def _distance3(left: dict[str, float], right: dict[str, float]) -> float:
    return sum((left[axis] - right[axis]) ** 2 for axis in ("x", "y", "z")) ** 0.5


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
            if not state_errors:
                for label, identifiers in (
                    ("garment item_id", [item["item_id"] for item in state["costume"]["garments"]]),
                    ("accessory item_id", [item["item_id"] for item in state["accessories"]]),
                    ("prop_id", [item["prop_id"] for item in state["props"]]),
                ):
                    if len(identifiers) != len(set(identifiers)):
                        errors.append(f"{prefix}: duplicate {label} within one character state")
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
                          current: dict[str, Any], label: str) -> list[dict[str, Any]]:
            key = (event_type, entity_id, previous["state_id"], current["state_id"])
            matching = events_by_key.get(key, [])
            if not matching:
                errors.append(
                    f"{label} changed between {previous['state_id']} and {current['state_id']} "
                    f"without {event_type} event"
                )
                return []
            if len(matching) > 1:
                errors.append(
                    f"{label} transition has {len(matching)} matching events; exactly one is required"
                )
            used_event_ids.update(event["event_id"] for event in matching)
            return matching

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

        known_character_ids = set(by_character)
        for state in valid_states:
            for prop in state["props"]:
                if prop["owner_character_id"] not in known_character_ids:
                    errors.append(
                        f"state {state['state_id']!r}: prop {prop['prop_id']!r} owner "
                        f"{prop['owner_character_id']!r} is not a registered character_id"
                    )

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

        states_by_shot: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for state in valid_states:
            states_by_shot[state["shot_id"]].append(state)

        for prop_id, observations in prop_observations.items():
            observations.sort(key=lambda item: item[0])
            observed_shots = {state["shot_id"] for _, state, _ in observations}
            for shot_position in range(1, len(shot_order)):
                previous_shot_id = shot_order[shot_position - 1]
                current_shot_id = shot_order[shot_position]
                was_present = previous_shot_id in observed_shots
                is_present = current_shot_id in observed_shots
                if was_present != is_present:
                    previous_candidates = states_by_shot.get(previous_shot_id, [])
                    current_candidates = states_by_shot.get(current_shot_id, [])
                    if not previous_candidates or not current_candidates:
                        errors.append(
                            f"prop {prop_id!r} presence changed between {previous_shot_id!r} "
                            f"and {current_shot_id!r}, but both shots need state records "
                            "to anchor the transition"
                        )
                    else:
                        previous_prop_records = by_shot_prop.get((previous_shot_id, prop_id), [])
                        current_prop_records = by_shot_prop.get((current_shot_id, prop_id), [])
                        previous_anchor = previous_prop_records[0][0] if was_present else previous_candidates[0]
                        current_anchor = current_prop_records[0][0] if is_present else current_candidates[0]
                        require_event(
                            "prop_presence_change", prop_id,
                            previous_anchor, current_anchor,
                            f"prop {prop_id!r} presence",
                        )

            for (_, previous_state, previous_prop), (_, current_state, current_prop) in zip(observations, observations[1:]):
                if previous_state["state_id"] == current_state["state_id"]:
                    continue
                for field, event_type in PROP_EVENTS.items():
                    if _canonical(previous_prop[field]) != _canonical(current_prop[field]):
                        matching_events = require_event(
                            event_type, prop_id, previous_state, current_state,
                            f"prop {prop_id!r} field {field}",
                        )
                        if field == "owner_character_id" and matching_events:
                            valid_transfer_ids = {item["event_id"] for item in matching_events}
                            if current_prop.get("transfer_event_id") not in valid_transfer_ids:
                                errors.append(
                                    f"prop {prop_id!r}: owner change requires transfer_event_id "
                                    "to reference the matching prop_transfer event"
                                )

        for event in events:
            if event["event_id"] not in used_event_ids:
                errors.append(
                    f"event {event['event_id']!r} is orphaned: it does not correspond "
                    "to a detected state transition"
                )

        errors.extend(self._validate_spatial_contexts(payload, shot_index))
        return errors

    def coverage_report(self, payload: dict[str, Any]) -> dict[str, str]:
        """Report which structured validation layers were actually supplied."""
        shot_count = len(payload.get("shot_order", []))
        contexts = payload.get("shot_contexts", [])
        context_count = len(contexts)
        spec_count = len(payload.get("shot_specs", []))
        spatial_fields_present = bool(contexts) and all(
            all(field in context for field in ("screen_direction", "eyelines", "anchors"))
            for context in contexts
        )
        return {
            "character_prop_state_lineage": "PASS" if payload.get("states") and shot_count else "NOT RUN",
            "shot_spec_schema_validation": (
                "PASS" if shot_count and spec_count == shot_count
                else "PARTIAL" if spec_count else "NOT RUN"
            ),
            "spatial_axis_screen_direction_eyeline": (
                "PASS" if shot_count and context_count == shot_count and spatial_fields_present
                else "PARTIAL" if context_count else "NOT RUN"
            ),
            "generated_media_visual_inspection": "NOT RUN",
        }

    def _validate_spatial_contexts(
        self, payload: dict[str, Any], shot_index: dict[str, int]
    ) -> list[str]:
        """Validate axis, screen direction, eyeline, anchors, and camera joins."""
        errors: list[str] = []
        raw_specs = payload.get("shot_specs", [])
        contexts = payload.get("shot_contexts", [])
        project_id = payload["project_id"]
        specs: dict[str, dict[str, Any]] = {}

        for index, spec in enumerate(raw_specs):
            spec_errors = validate("shot_spec", spec)
            errors.extend(f"shot_specs[{index}]: {message}" for message in spec_errors)
            if spec_errors:
                continue
            shot_id = spec.get("shot_id")
            if spec.get("project_id") != project_id:
                errors.append(f"shot_specs[{index}]: project_id does not match sequence")
            if shot_id not in shot_index:
                errors.append(f"shot_specs[{index}]: shot_id is absent from shot_order")
            elif shot_id in specs:
                errors.append(f"shot_specs contains duplicate shot_id {shot_id!r}")
            else:
                specs[shot_id] = spec
            movement = spec["camera"]["movement"]
            path = movement["path_m"]
            start = movement["start_position_m"]
            end = movement["end_position_m"]
            if _distance3(path[0], start) > 0.05:
                errors.append(f"shot_specs[{index}]: camera path does not begin at start_position_m")
            if _distance3(path[-1], end) > 0.05:
                errors.append(f"shot_specs[{index}]: camera path does not end at end_position_m")
            path_length = sum(_distance3(left, right) for left, right in zip(path, path[1:]))
            average_speed = path_length / movement["duration_seconds"]
            speed_tolerance = max(0.05, average_speed * 0.15)
            if abs(average_speed - movement["speed_mps"]) > speed_tolerance:
                errors.append(
                    f"shot_specs[{index}]: declared speed_mps differs from average path speed "
                    f"({movement['speed_mps']:.3f} vs {average_speed:.3f} m/s)"
                )
            if movement["type"] == "static" and path_length > 0.05:
                errors.append(f"shot_specs[{index}]: static camera has a moving path")
            blocking_ids = [item["subject_id"] for item in spec["blocking"]]
            if len(blocking_ids) != len(set(blocking_ids)):
                errors.append(f"shot_specs[{index}]: duplicate blocking subject_id")
            context = next((item for item in contexts if item.get("shot_id") == shot_id), None)
            if context:
                declared_directions = context.get("screen_direction", {})
                for block in spec["blocking"]:
                    direction = block.get("screen_direction")
                    if direction and block["subject_id"] in declared_directions:
                        if direction != declared_directions[block["subject_id"]]:
                            errors.append(
                                f"shot {shot_id!r}: blocking screen_direction for "
                                f"{block['subject_id']!r} contradicts shot_context"
                            )

        if not contexts:
            return errors
        context_by_shot: dict[str, dict[str, Any]] = {}
        for index, context in enumerate(contexts):
            shot_id = context["shot_id"]
            if shot_id not in shot_index:
                errors.append(f"shot_contexts[{index}]: shot_id is absent from shot_order")
            elif shot_id in context_by_shot:
                errors.append(f"shot_contexts contains duplicate shot_id {shot_id!r}")
            else:
                context_by_shot[shot_id] = context
            spec = specs.get(shot_id)
            if spec and spec["scene_id"] != context["scene_id"]:
                errors.append(f"shot_contexts[{index}]: scene_id disagrees with shot_spec")

        missing_contexts = sorted(set(shot_index) - set(context_by_shot), key=shot_index.get)
        if missing_contexts:
            errors.append("shot_contexts missing shots: " + ", ".join(missing_contexts))
            return errors

        ordered = sorted(context_by_shot.values(), key=lambda item: shot_index[item["shot_id"]])
        anchor_positions: dict[tuple[str, str], dict[str, float]] = {}
        consumed_direction_evidence: set[tuple[str, str]] = set()
        consumed_eyeline_evidence: set[tuple[str, str, str]] = set()

        for context in ordered:
            scene_id = context["scene_id"]
            for anchor in context.get("anchors", []):
                key = (scene_id, anchor["anchor_id"])
                position = anchor["position_m"]
                if key in anchor_positions:
                    prior = anchor_positions[key]
                    anchor_delta = _distance3(position, prior)
                    if anchor_delta > 0.05:
                        errors.append(
                            f"fixed anchor {anchor['anchor_id']!r} moved {anchor_delta:.3f}m "
                            f"within scene {scene_id!r} (tolerance 0.05m)"
                        )
                else:
                    anchor_positions[key] = position

        for previous, current in zip(ordered, ordered[1:]):
            if previous["scene_id"] != current["scene_id"]:
                continue
            previous_shot = previous["shot_id"]
            current_shot = current["shot_id"]
            transition = current.get("transition_from_previous", {})
            transition_type = transition.get("type")

            if previous["axis_id"] != current["axis_id"] and transition_type not in {
                "axis_reestablished", "neutral_establishing"
            }:
                errors.append(
                    f"scene {current['scene_id']!r}: axis_id changed from "
                    f"{previous['axis_id']!r} to {current['axis_id']!r} without axis_reestablished "
                    "or neutral_establishing transition"
                )

            if previous["camera_side"] != "NEUTRAL" and current["camera_side"] == "NEUTRAL":
                if transition_type != "neutral_establishing":
                    errors.append(
                        f"shot {current_shot!r}: entering a neutral camera axis requires "
                        "a neutral_establishing transition"
                    )

            if previous["camera_side"] == "NEUTRAL" and current["camera_side"] != "NEUTRAL":
                prior_transition = previous.get("transition_from_previous", {}).get("type")
                if shot_index[previous_shot] > 0 and prior_transition != "neutral_establishing":
                    errors.append(
                        f"shot {current_shot!r}: leaving a neutral camera axis requires "
                        "the preceding neutral shot to be documented as neutral_establishing"
                    )

            if (previous["camera_side"] != "NEUTRAL"
                    and current["camera_side"] != "NEUTRAL"
                    and previous["camera_side"] != current["camera_side"]
                    and transition_type not in {
                        "continuous_camera_move", "neutral_establishing", "motivated_axis_crossing"
                    }):
                errors.append(
                    f"shot {current_shot!r}: camera crossed the 180-degree axis without "
                    "a continuous move, neutral establishing shot, or motivated crossing"
                )

            prior_spec, next_spec = specs.get(previous_shot), specs.get(current_shot)
            if prior_spec and next_spec:
                prior_lighting = prior_spec["lighting"]
                next_lighting = next_spec["lighting"]
                lighting_fields = ("key_light_direction", "key_light_intensity_lux", "color_temperature_k")
                lighting_changed = any(
                    prior_lighting.get(field) != next_lighting.get(field)
                    for field in lighting_fields
                )
                if lighting_changed and not current.get("lighting_change_evidence_ref"):
                    errors.append(
                        f"shot {current_shot!r}: lighting state changed without lighting_change_evidence_ref"
                    )
                prior_lens = prior_spec["camera"]["lens"]
                next_lens = next_spec["camera"]["lens"]
                if _canonical(prior_lens) != _canonical(next_lens) and not current.get("lens_change_note"):
                    errors.append(
                        f"shot {current_shot!r}: lens configuration changed without lens_change_note"
                    )

            if transition_type == "action_cut":
                if not prior_spec or not next_spec:
                    errors.append(
                        f"shot {current_shot!r}: action_cut requires shot_specs for both adjacent shots"
                    )
                else:
                    prior_blocks = {item["subject_id"]: item for item in prior_spec["blocking"]}
                    next_blocks = {item["subject_id"]: item for item in next_spec["blocking"]}
                    for subject_id in set(prior_blocks) & set(next_blocks):
                        gap = _distance3(
                            prior_blocks[subject_id]["end_position_m"],
                            next_blocks[subject_id]["start_position_m"],
                        )
                        if gap > 0.5:
                            errors.append(
                                f"shot {current_shot!r}: action_cut blocking gap for "
                                f"{subject_id!r} is {gap:.3f}m (tolerance 0.5m)"
                            )

            if transition_type == "continuous_camera_move":
                prior_spec, next_spec = specs.get(previous_shot), specs.get(current_shot)
                if not prior_spec or not next_spec:
                    errors.append(
                        f"shot {current_shot!r}: continuous_camera_move requires shot_specs "
                        "for both adjacent shots"
                    )
                else:
                    prior_camera = prior_spec["camera"]
                    next_camera = next_spec["camera"]
                    if prior_camera["camera_id"] != next_camera["camera_id"]:
                        errors.append(
                            f"shot {current_shot!r}: continuous camera move changes camera_id"
                        )
                    end = prior_camera["movement"]["end_position_m"]
                    start = next_camera["movement"]["start_position_m"]
                    camera_gap = _distance3(end, start)
                    if camera_gap > 0.25:
                        errors.append(
                            f"shot {current_shot!r}: continuous camera join has a "
                            f"{camera_gap:.3f}m position gap (tolerance 0.25m)"
                        )

            prior_directions = previous.get("screen_direction", {})
            current_directions = current.get("screen_direction", {})
            direction_evidence = {
                item["subject_id"]: item["evidence_ref"]
                for item in current.get("screen_direction_change_evidence", [])
            }
            for subject_id in set(prior_directions) & set(current_directions):
                if prior_directions[subject_id] != current_directions[subject_id]:
                    if not direction_evidence.get(subject_id):
                        errors.append(
                            f"shot {current_shot!r}: screen direction changed for "
                            f"{subject_id!r} without screen_direction_change_evidence"
                        )
                    else:
                        consumed_direction_evidence.add((current_shot, subject_id))

            prior_eyelines = {
                (item["subject_id"], item["target_id"]): item["relation"]
                for item in previous.get("eyelines", [])
            }
            current_eyelines = {
                (item["subject_id"], item["target_id"]): item["relation"]
                for item in current.get("eyelines", [])
            }
            eyeline_evidence = {
                (item["subject_id"], item["target_id"]): item["evidence_ref"]
                for item in current.get("eyeline_change_evidence", [])
            }
            for pair in set(prior_eyelines) & set(current_eyelines):
                if prior_eyelines[pair] != current_eyelines[pair]:
                    if not eyeline_evidence.get(pair):
                        errors.append(
                            f"shot {current_shot!r}: eyeline changed for "
                            f"{pair[0]!r}->{pair[1]!r} without eyeline_change_evidence"
                        )
                    else:
                        consumed_eyeline_evidence.add((current_shot, pair[0], pair[1]))

        for context in ordered:
            shot_id = context["shot_id"]
            for item in context.get("screen_direction_change_evidence", []):
                if (shot_id, item["subject_id"]) not in consumed_direction_evidence:
                    errors.append(
                        f"shot {shot_id!r}: orphaned screen-direction evidence for {item['subject_id']!r}"
                    )
            for item in context.get("eyeline_change_evidence", []):
                key = (shot_id, item["subject_id"], item["target_id"])
                if key not in consumed_eyeline_evidence:
                    errors.append(
                        f"shot {shot_id!r}: orphaned eyeline evidence for "
                        f"{item['subject_id']!r}->{item['target_id']!r}"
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
    parser.add_argument(
        "--require-complete", action="store_true",
        help="Fail unless every ordered shot has a valid shot spec and complete spatial context",
    )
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
    coverage = ContinuityEngine().coverage_report(payload)
    coverage_status = (
        "COMPLETE_STRUCTURED"
        if coverage["shot_spec_schema_validation"] == "PASS"
        and coverage["spatial_axis_screen_direction_eyeline"] == "PASS"
        else "PARTIAL_STRUCTURED"
    )
    if args.require_complete and coverage_status != "COMPLETE_STRUCTURED":
        print(json.dumps({
            "status": "INCOMPLETE",
            "coverage_status": coverage_status,
            "coverage": coverage,
            "message": "Complete structured acceptance requires shot_specs and explicit screen_direction, eyelines, and anchors fields for every ordered shot.",
        }, indent=2))
        return 1
    print(json.dumps({
        "status": "PASS",
        "coverage_status": coverage_status,
        "project_id": payload["project_id"],
        "shot_count": len(payload["shot_order"]),
        "character_state_count": len(payload["states"]),
        "event_count": len(payload["events"]),
        "coverage": coverage,
        "scope": "Structured JSON validation only. Generated media visual inspection is NOT RUN.",
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
