#!/usr/bin/env python3
"""Deterministic scale test for the cross-shot continuity engine."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.continuity_engine import ContinuityEngine


def build_sequence(shot_count: int = 200, character_count: int = 20, props_per_character: int = 3):
    shot_order = [f"SH{index:04d}" for index in range(shot_count)]
    states = []
    events = []
    for character_index in range(character_count):
        character_id = f"C{character_index:03d}"
        prop_ids = [f"{character_id}-PROP-{prop_index:02d}" for prop_index in range(props_per_character)]
        previous_state_id = None
        previous_costume_state = "clean"
        previous_prop_state = "secured"
        for shot_index, shot_id in enumerate(shot_order):
            state_id = f"{character_id}-{shot_id}"
            costume_state = "muddy" if shot_index in (50, 150) else "clean"
            prop_state = "used" if shot_index >= 100 else "secured"
            state = {
                "project_id": "scale-test",
                "scene_id": "SC01",
                "shot_id": shot_id,
                "state_id": state_id,
                "character_id": character_id,
                "identity_ref": f"references/{character_id}.png",
                "appearance_revision": "v1",
                "costume": {
                    "outfit_id": f"{character_id}-OUTFIT",
                    "garments": [{
                        "item_id": f"{character_id}-GARMENT",
                        "description": "Continuity test garment",
                        "state": costume_state,
                    }],
                },
                "accessories": [],
                "props": [
                    {
                        "prop_id": prop_id,
                        "owner_character_id": character_id,
                        "position_m": {
                            "x": float(character_index),
                            "y": 0.0,
                            "z": float(prop_index),
                        },
                        "state": prop_state,
                    }
                    for prop_index, prop_id in enumerate(prop_ids)
                ],
                "physical_condition": "healthy",
                "action": "holds established position",
                "position_m": {
                    "x": float(character_index),
                    "y": 0.0,
                    "z": 0.0,
                },
            }
            if previous_state_id is not None:
                state["previous_state_id"] = previous_state_id
                if costume_state != previous_costume_state:
                    events.append({
                        "event_id": f"EV-COSTUME-{character_id}-{shot_id}",
                        "event_type": "costume_change",
                        "shot_id": shot_id,
                        "entity_id": character_id,
                        "from_state_id": previous_state_id,
                        "to_state_id": state_id,
                        "description": "Scale fixture documents costume condition transition",
                        "evidence_ref": f"scale-evidence/{character_id}/{shot_id}/costume",
                    })
                if prop_state != previous_prop_state:
                    for prop_id in prop_ids:
                        events.append({
                            "event_id": f"EV-PROP-{prop_id}-{shot_id}",
                            "event_type": "prop_state_change",
                            "shot_id": shot_id,
                            "entity_id": prop_id,
                            "from_state_id": previous_state_id,
                            "to_state_id": state_id,
                            "description": "Scale fixture documents prop state transition",
                            "evidence_ref": f"scale-evidence/{prop_id}/{shot_id}/state",
                        })
            states.append(state)
            previous_state_id = state_id
            previous_costume_state = costume_state
            previous_prop_state = prop_state
    return {
        "project_id": "scale-test",
        "shot_order": shot_order,
        "states": states,
        "events": events,
    }


def main() -> int:
    payload = build_sequence()
    started = time.perf_counter()
    errors = ContinuityEngine().validate_sequence(payload)
    elapsed = time.perf_counter() - started
    report = {
        "status": "PASS" if not errors else "FAIL",
        "shots": len(payload["shot_order"]),
        "characters": len({state["character_id"] for state in payload["states"]}),
        "character_state_records": len(payload["states"]),
        "prop_snapshots": sum(len(state["props"]) for state in payload["states"]),
        "transition_events": len(payload["events"]),
        "elapsed_seconds": round(elapsed, 3),
        "errors": errors[:20],
        "scope": "Synthetic structured-data scale test; not a media or live-module integration test.",
    }
    print(json.dumps(report, indent=2))
    return 0 if not errors and elapsed < 30 else 1


if __name__ == "__main__":
    raise SystemExit(main())
