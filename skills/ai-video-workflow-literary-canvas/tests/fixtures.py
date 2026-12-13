from copy import deepcopy


def valid_source():
    shots = [
        {
            "shot_id": "S1",
            "storyboard_order": 1,
            "scene_id": "SC-001",
            "shot_group_id": "SG-001",
            "dialogue": "等一下，我们再说。",
            "candidate": {"visual_prompt": "人物站在门边。"},
        },
        {
            "shot_id": "S2",
            "storyboard_order": 2,
            "scene_id": "SC-001",
            "shot_group_id": "SG-001",
            "dialogue": "好。",
            "candidate": {"visual_prompt": "人物仍站在门边。"},
        },
    ]

    def state(state_id, shot_id, previous=None):
        value = {
            "project_id": "p",
            "scene_id": "SC-001",
            "shot_id": shot_id,
            "state_id": state_id,
            "character_id": "C01",
            "identity_ref": "references/C01.png",
            "appearance_revision": "v1",
            "costume": {
                "outfit_id": "OUTFIT-C01",
                "garments": [
                    {
                        "item_id": "COAT-C01",
                        "description": "dark coat",
                        "color": "dark grey",
                        "state": "dry",
                    }
                ],
            },
            "accessories": [],
            "props": [
                {
                    "prop_id": "KEY-01",
                    "owner_character_id": "C01",
                    "position_m": {"x": 1, "y": 0, "z": 0},
                    "state": "held",
                }
            ],
            "physical_condition": "healthy",
            "action": "stands still",
            "position_m": {"x": 0, "y": 0, "z": 0},
            "orientation_degrees": 0,
        }
        if previous:
            value["previous_state_id"] = previous
        return value

    def spec(shot_id):
        return {
            "project_id": "p",
            "scene_id": "SC-001",
            "shot_id": shot_id,
            "duration_seconds": 6,
            "frame_rate_fps": 24,
            "framing": {
                "shot_size": "medium",
                "angle": "eye level",
                "start_frame": "C01 in frame",
                "end_frame": "C01 in frame",
            },
            "camera": {
                "camera_id": "CAM-A",
                "lens": {"focal_length_mm": 35},
                "movement": {
                    "type": "static",
                    "start_position_m": {"x": 0, "y": 1.5, "z": -4},
                    "end_position_m": {"x": 0, "y": 1.5, "z": -4},
                    "path_m": [
                        {"x": 0, "y": 1.5, "z": -4},
                        {"x": 0, "y": 1.5, "z": -4},
                    ],
                    "speed_mps": 0,
                    "duration_seconds": 6,
                },
            },
            "lighting": {
                "key_light_direction": "window left",
                "continuity_notes": "stable daylight",
            },
            "blocking": [
                {
                    "subject_id": "C01",
                    "start_position_m": {"x": 0, "y": 0, "z": 0},
                    "end_position_m": {"x": 0, "y": 0, "z": 0},
                    "action": "stands still",
                    "screen_direction": "left_to_right",
                }
            ],
            "continuity_constraints": ["Preserve axis and prop ownership"],
        }

    def context(shot_id, transition=False):
        value = {
            "shot_id": shot_id,
            "scene_id": "SC-001",
            "axis_id": "AXIS-01",
            "camera_side": "A",
            "screen_direction": {"C01": "left_to_right"},
            "anchors": [
                {
                    "anchor_id": "DOOR-01",
                    "position_m": {"x": 4, "y": 0, "z": 0},
                }
            ],
            "eyelines": [
                {
                    "subject_id": "C01",
                    "target_id": "DOOR-01",
                    "relation": "screen_right",
                }
            ],
        }
        if transition:
            value["transition_from_previous"] = {
                "type": "hard_cut",
                "description": "Cut while C01 remains still",
                "evidence_ref": "edit/S1-to-S2",
            }
        return value

    return {
        "project_id": "p",
        "episode_id": "EP-001",
        "shots": shots,
        "continuity_sequence": {
            "project_id": "p",
            "shot_order": ["S1", "S2"],
            "states": [state("ST01", "S1"), state("ST02", "S2", "ST01")],
            "events": [],
            "shot_specs": [spec("S1"), spec("S2")],
            "shot_contexts": [context("S1"), context("S2", True)],
        },
    }


def mutated(mutator):
    source = deepcopy(valid_source())
    mutator(source)
    return source
