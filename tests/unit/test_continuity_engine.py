"""Tests for event-backed cross-shot character and prop continuity."""
import unittest

from tools.continuity_engine import ContinuityEngine


def state(state_id, shot_id, *, previous=None, costume_state="clean",
          accessory_state="worn", condition="healthy", action="standing",
          position=None, prop_owner="C01", prop_state="closed", prop_position=None,
          identity_ref="refs/character-c01.png", scene_id="SC01"):
    return {
        "project_id": "continuity-demo",
        "scene_id": scene_id,
        "shot_id": shot_id,
        "state_id": state_id,
        **({"previous_state_id": previous} if previous else {}),
        "character_id": "C01",
        "identity_ref": identity_ref,
        "appearance_revision": "appearance-v1",
        "costume": {
            "outfit_id": "OUTFIT-01",
            "garments": [{
                "item_id": "JACKET-01", "description": "Blue jacket",
                "color": "blue", "state": costume_state,
            }],
        },
        "accessories": [{
            "item_id": "WATCH-01", "description": "Wristwatch", "state": accessory_state,
        }],
        "props": [{
            "prop_id": "KEY-01", "owner_character_id": prop_owner,
            "position_m": prop_position or {"x": 1, "y": 0, "z": 0},
            "state": prop_state,
        }],
        "physical_condition": condition,
        "action": action,
        **({"position_m": position} if position is not None else {}),
    }


def event(event_id, event_type, shot_id, entity_id, from_state, to_state):
    return {
        "event_id": event_id, "event_type": event_type, "shot_id": shot_id,
        "entity_id": entity_id, "from_state_id": from_state, "to_state_id": to_state,
        "description": f"Documented {event_type.replace('_', ' ')}",
        "evidence_ref": f"evidence/{event_id}.json",
    }


def sequence(states, events=None):
    return {
        "project_id": "continuity-demo",
        "shot_order": list(dict.fromkeys(item["shot_id"] for item in states)),
        "states": states,
        "events": events or [],
    }


class ContinuityEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = ContinuityEngine()
        self.s1 = state("ST01", "SH01", position={"x": 0, "y": 0, "z": 0})
        self.s2 = state("ST02", "SH02", previous="ST01", position={"x": 0, "y": 0, "z": 0})

    def test_unchanged_state_inherits_without_events(self):
        self.assertEqual(self.engine.validate_sequence(sequence([self.s1, self.s2])), [])

    def test_unexplained_costume_change_fails(self):
        changed = state("ST02", "SH02", previous="ST01", costume_state="wet",
                        position={"x": 0, "y": 0, "z": 0})
        errors = self.engine.validate_sequence(sequence([self.s1, changed]))
        self.assertTrue(any("costume_change event" in error for error in errors))

    def test_documented_costume_change_passes(self):
        changed = state("ST02", "SH02", previous="ST01", costume_state="wet",
                        position={"x": 0, "y": 0, "z": 0})
        evidence = event("EV01", "costume_change", "SH02", "C01", "ST01", "ST02")
        self.assertEqual(self.engine.validate_sequence(sequence([self.s1, changed], [evidence])), [])

    def test_core_identity_drift_fails_even_with_event(self):
        changed = state("ST02", "SH02", previous="ST01", identity_ref="refs/other-person.png",
                        position={"x": 0, "y": 0, "z": 0})
        evidence = event("EV01", "costume_change", "SH02", "C01", "ST01", "ST02")
        errors = self.engine.validate_sequence(sequence([self.s1, changed], [evidence]))
        self.assertTrue(any("identity_ref changed" in error for error in errors))

    def test_appearance_revision_change_requires_event(self):
        changed = state("ST02", "SH02", previous="ST01",
                        position={"x": 0, "y": 0, "z": 0})
        changed["appearance_revision"] = "appearance-v2"
        errors = self.engine.validate_sequence(sequence([self.s1, changed]))
        self.assertTrue(any("appearance_revision_change event" in error for error in errors))

    def test_documented_appearance_revision_change_passes(self):
        changed = state("ST02", "SH02", previous="ST01",
                        position={"x": 0, "y": 0, "z": 0})
        changed["appearance_revision"] = "appearance-v2"
        evidence = event("EV01", "appearance_revision_change", "SH02", "C01", "ST01", "ST02")
        self.assertEqual(self.engine.validate_sequence(sequence([self.s1, changed], [evidence])), [])

    def test_duplicate_garment_ids_within_state_fail(self):
        duplicated = dict(self.s1)
        duplicated["costume"] = dict(self.s1["costume"])
        duplicated["costume"]["garments"] = list(self.s1["costume"]["garments"]) * 2
        errors = self.engine.validate_sequence(sequence([duplicated]))
        self.assertTrue(any("duplicate garment item_id" in error for error in errors))

    def test_duplicate_accessory_ids_within_state_fail(self):
        duplicated = dict(self.s1)
        duplicated["accessories"] = [
            {"item_id": "WATCH-01", "description": "Watch", "state": "worn"},
            {"item_id": "WATCH-01", "description": "Watch", "state": "worn"},
        ]
        errors = self.engine.validate_sequence(sequence([duplicated]))
        self.assertTrue(any("duplicate accessory item_id" in error for error in errors))

    def test_duplicate_prop_ids_within_state_fail(self):
        duplicated = dict(self.s1)
        duplicated["props"] = list(self.s1["props"]) * 2
        errors = self.engine.validate_sequence(sequence([duplicated]))
        self.assertTrue(any("duplicate prop_id" in error for error in errors))

    def test_prop_owner_must_reference_registered_character(self):
        changed = state("ST02", "SH02", previous="ST01", prop_owner="UNKNOWN",
                        position={"x": 0, "y": 0, "z": 0})
        errors = self.engine.validate_sequence(sequence([self.s1, changed]))
        self.assertTrue(any("is not a registered character_id" in error for error in errors))

    def test_physical_condition_change_requires_evidence(self):
        changed = state("ST02", "SH02", previous="ST01", condition="left hand injured",
                        position={"x": 0, "y": 0, "z": 0})
        errors = self.engine.validate_sequence(sequence([self.s1, changed]))
        self.assertTrue(any("physical_condition_change event" in error for error in errors))

    def test_accessory_change_requires_evidence(self):
        changed = state("ST02", "SH02", previous="ST01", accessory_state="missing",
                        position={"x": 0, "y": 0, "z": 0})
        errors = self.engine.validate_sequence(sequence([self.s1, changed]))
        self.assertTrue(any("accessory_change event" in error for error in errors))

    def test_prop_transfer_requires_transfer_event(self):
        changed = state("ST02", "SH02", previous="ST01", prop_owner="C02",
                        position={"x": 0, "y": 0, "z": 0})
        errors = self.engine.validate_sequence(sequence([self.s1, changed]))
        self.assertTrue(any("prop_transfer event" in error for error in errors))

    def test_documented_prop_transfer_passes(self):
        changed = state("ST02", "SH02", previous="ST01", prop_owner="C02",
                        position={"x": 0, "y": 0, "z": 0})
        changed["props"][0]["transfer_event_id"] = "EV01"
        evidence = event("EV01", "prop_transfer", "SH02", "KEY-01", "ST01", "ST02")
        c02_first = dict(self.s1)
        c02_first["state_id"] = "C02-SH01"
        c02_first["character_id"] = "C02"
        c02_second = dict(changed)
        c02_second["state_id"] = "C02-SH02"
        c02_second["previous_state_id"] = "C02-SH01"
        c02_second["character_id"] = "C02"
        self.assertEqual(
            self.engine.validate_sequence(sequence([self.s1, changed, c02_first, c02_second], [evidence])),
            [],
        )

    def test_duplicate_transition_events_are_rejected(self):
        changed = state("ST02", "SH02", previous="ST01", costume_state="wet",
                        position={"x": 0, "y": 0, "z": 0})
        first = event("EV01", "costume_change", "SH02", "C01", "ST01", "ST02")
        second = event("EV02", "costume_change", "SH02", "C01", "ST01", "ST02")
        errors = self.engine.validate_sequence(sequence([self.s1, changed], [first, second]))
        self.assertTrue(any("exactly one is required" in error for error in errors))

    def test_prop_disappearance_requires_presence_event(self):
        disappeared = state("ST02", "SH02", previous="ST01",
                             position={"x": 0, "y": 0, "z": 0})
        disappeared["props"] = []
        errors = self.engine.validate_sequence(sequence([self.s1, disappeared]))
        self.assertTrue(any("prop_presence_change event" in error for error in errors))

    def test_prop_reentry_requires_presence_event(self):
        absent = state("ST02", "SH02", previous="ST01",
                       position={"x": 0, "y": 0, "z": 0})
        absent["props"] = []
        returned = state("ST03", "SH03", previous="ST02",
                         position={"x": 0, "y": 0, "z": 0})
        errors = self.engine.validate_sequence(sequence([self.s1, absent, returned]))
        self.assertTrue(any("prop_presence_change event" in error for error in errors))

    def test_documented_prop_reentry_passes(self):
        absent = state("ST02", "SH02", previous="ST01",
                       position={"x": 0, "y": 0, "z": 0})
        absent["props"] = []
        returned = state("ST03", "SH03", previous="ST02",
                         position={"x": 0, "y": 0, "z": 0})
        leave = event("EV01", "prop_presence_change", "SH02", "KEY-01", "ST01", "ST02")
        reenter = event("EV02", "prop_presence_change", "SH03", "KEY-01", "ST02", "ST03")
        self.assertEqual(self.engine.validate_sequence(sequence([self.s1, absent, returned], [leave, reenter])), [])

    def test_documented_prop_disappearance_passes(self):
        disappeared = state("ST02", "SH02", previous="ST01",
                             position={"x": 0, "y": 0, "z": 0})
        disappeared["props"] = []
        evidence = event("EV01", "prop_presence_change", "SH02", "KEY-01", "ST01", "ST02")
        self.assertEqual(self.engine.validate_sequence(sequence([self.s1, disappeared], [evidence])), [])

    def test_documented_character_orientation_change_passes(self):
        changed = state("ST02", "SH02", previous="ST01",
                        position={"x": 0, "y": 0, "z": 0})
        changed["orientation_degrees"] = 90
        evidence = event("EV01", "character_reposition", "SH02", "C01", "ST01", "ST02")
        self.assertEqual(self.engine.validate_sequence(sequence([self.s1, changed], [evidence])), [])

    def test_character_orientation_change_requires_spatial_event(self):
        changed = state("ST02", "SH02", previous="ST01",
                        position={"x": 0, "y": 0, "z": 0})
        changed["orientation_degrees"] = 90
        errors = self.engine.validate_sequence(sequence([self.s1, changed]))
        self.assertTrue(any("character_reposition event" in error for error in errors))

    def test_prop_transfer_requires_matching_transfer_event_id(self):
        changed = state("ST02", "SH02", previous="ST01", prop_owner="C02",
                        position={"x": 0, "y": 0, "z": 0})
        evidence = event("EV01", "prop_transfer", "SH02", "KEY-01", "ST01", "ST02")
        errors = self.engine.validate_sequence(sequence([self.s1, changed], [evidence]))
        self.assertTrue(any("transfer_event_id" in error for error in errors))

    def test_prop_transfer_rejects_wrong_transfer_event_id(self):
        changed = state("ST02", "SH02", previous="ST01", prop_owner="C02",
                        position={"x": 0, "y": 0, "z": 0})
        changed["props"][0]["transfer_event_id"] = "EV-WRONG"
        evidence = event("EV01", "prop_transfer", "SH02", "KEY-01", "ST01", "ST02")
        errors = self.engine.validate_sequence(sequence([self.s1, changed], [evidence]))
        self.assertTrue(any("transfer_event_id" in error for error in errors))

    def test_prop_relocation_requires_evidence(self):
        changed = state("ST02", "SH02", previous="ST01",
                        prop_position={"x": 3, "y": 0, "z": 0},
                        position={"x": 0, "y": 0, "z": 0})
        errors = self.engine.validate_sequence(sequence([self.s1, changed]))
        self.assertTrue(any("prop_relocation event" in error for error in errors))

    def test_first_state_cannot_claim_unprovided_predecessor(self):
        initial = state("ST00", "SH01", previous="UNKNOWN",
                        position={"x": 0, "y": 0, "z": 0})
        errors = self.engine.validate_sequence(sequence([initial]))
        self.assertTrue(any("must not claim an unprovided previous_state_id" in error for error in errors))

    def test_orphaned_event_is_rejected(self):
        unused = event("EV99", "costume_change", "SH02", "C01", "ST01", "ST02")
        errors = self.engine.validate_sequence(sequence([self.s1, self.s2], [unused]))
        self.assertTrue(any("is orphaned" in error for error in errors))

    def test_state_lineage_must_reference_immediate_predecessor(self):
        changed = state("ST02", "SH02", previous="NOT-ST01",
                        position={"x": 0, "y": 0, "z": 0})
        errors = self.engine.validate_sequence(sequence([self.s1, changed]))
        self.assertTrue(any("previous_state_id" in error for error in errors))

    def test_action_and_spatial_changes_require_events(self):
        changed = state("ST02", "SH02", previous="ST01", action="walking",
                        position={"x": 2, "y": 0, "z": 0})
        errors = self.engine.validate_sequence(sequence([self.s1, changed]))
        self.assertTrue(any("action_transition event" in error for error in errors))
        self.assertTrue(any("character_reposition event" in error for error in errors))

    def test_duplicate_prop_snapshots_in_one_shot_must_agree(self):
        second_character = dict(self.s1)
        second_character["character_id"] = "C02"
        second_character["state_id"] = "ST03"
        second_character["props"] = [{
            "prop_id": "KEY-01", "owner_character_id": "C02",
            "position_m": {"x": 1, "y": 0, "z": 0}, "state": "closed",
        }]
        errors = self.engine.validate_sequence(sequence([self.s1, second_character]))
        self.assertTrue(any("conflicting snapshots" in error for error in errors))

    def test_event_must_point_to_target_shot_and_known_states(self):
        changed = state("ST02", "SH02", previous="ST01", costume_state="wet",
                        position={"x": 0, "y": 0, "z": 0})
        wrong_shot = event("EV01", "costume_change", "SH03", "C01", "ST01", "ST02")
        errors = self.engine.validate_sequence(sequence([self.s1, changed], [wrong_shot]))
        self.assertTrue(any("shot_id must match" in error for error in errors))

    def test_scene_change_requires_transition_event(self):
        changed = state("ST02", "SH02", previous="ST01", scene_id="SC02",
                        position={"x": 0, "y": 0, "z": 0})
        errors = self.engine.validate_sequence(sequence([self.s1, changed]))
        self.assertTrue(any("scene_transition event" in error for error in errors))



def shot_spec(shot_id, *, start=None, end=None, scene_id="SC01"):
    start = start or {"x": 0, "y": 0, "z": 0}
    end = end or {"x": 1, "y": 0, "z": 0}
    distance = sum((start[axis] - end[axis]) ** 2 for axis in ("x", "y", "z")) ** 0.5
    return {
        "project_id": "continuity-demo", "scene_id": scene_id, "shot_id": shot_id,
        "duration_seconds": 3, "frame_rate_fps": 24,
        "framing": {"shot_size": "medium", "angle": "eye level",
                    "start_frame": "character centered", "end_frame": "character exits frame"},
        "camera": {"camera_id": "CAM-A", "lens": {"focal_length_mm": 35},
                   "movement": {"type": "tracking", "start_position_m": start,
                                "end_position_m": end, "path_m": [start, end],
                                "speed_mps": distance / 3, "duration_seconds": 3}},
        "lighting": {"key_light_direction": "window left", "continuity_notes": "daylight"},
        "blocking": [{"subject_id": "C01", "start_position_m": {"x": 0, "y": 0, "z": 0},
                      "end_position_m": {"x": 1, "y": 0, "z": 0},
                      "action": "walks", "screen_direction": "left_to_right"}],
        "continuity_constraints": ["Preserve screen direction"],
    }


def context(shot_id, *, side="A", axis="AXIS-01", direction="left_to_right",
            anchor_x=0, transition=None):
    value = {
        "shot_id": shot_id, "scene_id": "SC01", "axis_id": axis, "camera_side": side,
        "screen_direction": {"C01": direction},
        "anchors": [{"anchor_id": "DOOR-01", "position_m": {"x": anchor_x, "y": 0, "z": 0}}],
        "eyelines": [{"subject_id": "C01", "target_id": "C02", "relation": "screen_right"}],
    }
    if transition:
        value["transition_from_previous"] = transition
    return value


def transition(kind):
    return {"type": kind, "description": "Documented transition", "evidence_ref": "evidence/transition.json"}


class SpatialContinuityTests(unittest.TestCase):
    def setUp(self):
        self.engine = ContinuityEngine()
        self.base_states = [
            state("ST01", "SH01", position={"x": 0, "y": 0, "z": 0}),
            state("ST02", "SH02", previous="ST01", position={"x": 0, "y": 0, "z": 0}),
        ]

    def payload(self, contexts, specs=None):
        states = list(self.base_states)
        existing_shots = {item["shot_id"] for item in states}
        previous = states[-1]
        for context_item in contexts:
            if context_item["shot_id"] not in existing_shots:
                next_index = len(states) + 1
                next_state = state(
                    f"ST{next_index:02d}", context_item["shot_id"],
                    previous=previous["state_id"],
                    position={"x": 0, "y": 0, "z": 0},
                )
                states.append(next_state)
                existing_shots.add(context_item["shot_id"])
                previous = next_state
        value = sequence(states)
        value["shot_order"] = [item["shot_id"] for item in contexts]
        value["shot_contexts"] = contexts
        if specs is not None:
            value["shot_specs"] = specs
        return value

    def test_stable_axis_and_anchor_pass(self):
        contexts = [context("SH01"), context("SH02")]
        specs = [shot_spec("SH01"), shot_spec("SH02")]
        self.assertEqual(self.engine.validate_sequence(self.payload(contexts, specs)), [])

    def test_180_degree_axis_crossing_requires_motivation(self):
        contexts = [context("SH01", side="A"), context("SH02", side="B")]
        errors = self.engine.validate_sequence(self.payload(contexts))
        self.assertTrue(any("crossed the 180-degree axis" in error for error in errors))

    def test_neutral_establishing_shot_must_be_declared(self):
        contexts = [
            context("SH01", side="A"),
            context("SH02", side="NEUTRAL"),
            context("SH03", side="B"),
        ]
        errors = self.engine.validate_sequence(self.payload(contexts))
        self.assertTrue(any("entering a neutral camera axis" in error for error in errors))
        self.assertTrue(any("preceding neutral shot" in error for error in errors))

    def test_documented_neutral_establishing_allows_axis_change(self):
        contexts = [
            context("SH01", side="A"),
            context("SH02", side="NEUTRAL", transition=transition("neutral_establishing")),
            context("SH03", side="B"),
        ]
        self.assertEqual(self.engine.validate_sequence(self.payload(contexts)), [])

    def test_documented_axis_crossing_passes(self):
        contexts = [context("SH01", side="A"),
                    context("SH02", side="B", transition=transition("motivated_axis_crossing"))]
        self.assertEqual(self.engine.validate_sequence(self.payload(contexts)), [])

    def test_axis_redefinition_requires_neutral_establishing(self):
        contexts = [context("SH01", axis="AXIS-01"),
                    context("SH02", axis="AXIS-02", transition=transition("neutral_establishing"))]
        self.assertEqual(self.engine.validate_sequence(self.payload(contexts)), [])

    def test_fixed_environment_anchor_cannot_teleport(self):
        contexts = [context("SH01", anchor_x=0), context("SH02", anchor_x=0.5)]
        errors = self.engine.validate_sequence(self.payload(contexts))
        self.assertTrue(any("fixed anchor" in error for error in errors))

    def test_screen_direction_change_requires_evidence(self):
        contexts = [context("SH01", direction="left_to_right"),
                    context("SH02", direction="right_to_left")]
        errors = self.engine.validate_sequence(self.payload(contexts))
        self.assertTrue(any("screen direction changed" in error for error in errors))

    def test_documented_screen_direction_change_passes(self):
        current = context("SH02", direction="right_to_left")
        current["screen_direction_change_evidence"] = [{
            "subject_id": "C01", "evidence_ref": "evidence/reverse-movement.json"
        }]
        self.assertEqual(self.engine.validate_sequence(self.payload([context("SH01"), current])), [])

    def test_documented_eyeline_change_passes(self):
        first = context("SH01")
        current = context("SH02")
        current["eyelines"][0]["relation"] = "screen_left"
        current["eyeline_change_evidence"] = [{
            "subject_id": "C01", "target_id": "C02", "evidence_ref": "evidence/eyeline-reversal"
        }]
        self.assertEqual(self.engine.validate_sequence(self.payload([first, current])), [])

    def test_orphaned_eyeline_evidence_fails(self):
        first = context("SH01")
        current = context("SH02")
        current["eyeline_change_evidence"] = [{
            "subject_id": "C01", "target_id": "C02", "evidence_ref": "evidence/no-change"
        }]
        errors = self.engine.validate_sequence(self.payload([first, current]))
        self.assertTrue(any("orphaned eyeline evidence" in error for error in errors))

    def test_shot_spec_blocking_direction_must_match_context(self):
        contexts = [context("SH01"), context("SH02")]
        specs = [shot_spec("SH01"), shot_spec("SH02")]
        specs[0]["blocking"][0]["screen_direction"] = "right_to_left"
        errors = self.engine.validate_sequence(self.payload(contexts, specs))
        self.assertTrue(any("contradicts shot_context" in error for error in errors))

    def test_eyeline_change_requires_evidence(self):
        first = context("SH01")
        current = context("SH02")
        current["eyelines"][0]["relation"] = "screen_left"
        errors = self.engine.validate_sequence(self.payload([first, current]))
        self.assertTrue(any("eyeline changed" in error for error in errors))

    def test_documented_example_sequence_passes(self):
        import json
        from pathlib import Path
        root = Path(__file__).resolve().parents[2]
        payload = json.loads((root / "examples" / "continuity-sequence.example.json").read_text(encoding="utf-8"))
        self.assertEqual(self.engine.validate_sequence(payload), [])

    def test_coverage_report_marks_unprovided_spatial_layers_not_run(self):
        report = self.engine.coverage_report(sequence([self.base_states[0], self.base_states[1]]))
        self.assertEqual(report["character_prop_state_lineage"], "PASS")
        self.assertEqual(report["shot_spec_schema_validation"], "NOT RUN")
        self.assertEqual(report["spatial_axis_screen_direction_eyeline"], "NOT RUN")
        self.assertEqual(report["generated_media_visual_inspection"], "NOT RUN")

    def test_coverage_report_marks_partial_shot_spec_coverage(self):
        contexts = [context("SH01"), context("SH02")]
        report = self.engine.coverage_report(self.payload(contexts, [shot_spec("SH01")]))
        self.assertEqual(report["shot_spec_schema_validation"], "PARTIAL")
        self.assertEqual(report["spatial_axis_screen_direction_eyeline"], "PASS")

    def test_cli_runs_documented_example_and_reports_coverage(self):
        import json
        import subprocess
        import sys
        from pathlib import Path
        root = Path(__file__).resolve().parents[2]
        result = subprocess.run(
            [sys.executable, "-m", "tools.continuity_engine", "--input",
             str(root / "examples" / "continuity-sequence.example.json"), "--require-complete"],
            cwd=root, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["coverage_status"], "COMPLETE_STRUCTURED")
        self.assertEqual(report["coverage"]["generated_media_visual_inspection"], "NOT RUN")

    def test_coverage_report_requires_explicit_empty_spatial_fields(self):
        contexts = [context("SH01"), context("SH02")]
        del contexts[0]["eyelines"]
        report = self.engine.coverage_report(self.payload(contexts, [shot_spec("SH01"), shot_spec("SH02")]))
        self.assertEqual(report["spatial_axis_screen_direction_eyeline"], "PARTIAL")

    def test_coverage_report_marks_full_structured_layers(self):
        contexts = [context("SH01"), context("SH02")]
        specs = [shot_spec("SH01"), shot_spec("SH02")]
        report = self.engine.coverage_report(self.payload(contexts, specs))
        self.assertEqual(report["shot_spec_schema_validation"], "PASS")
        self.assertEqual(report["spatial_axis_screen_direction_eyeline"], "PASS")

    def test_camera_path_endpoints_must_match_declared_positions(self):
        spec = shot_spec("SH01")
        spec["camera"]["movement"]["path_m"][0] = {"x": 4, "y": 0, "z": 0}
        payload = {**sequence([self.base_states[0], self.base_states[1]]), "shot_specs": [spec]}
        errors = self.engine.validate_sequence(payload)
        self.assertTrue(any("does not begin at start_position_m" in error for error in errors))

    def test_static_camera_cannot_have_motion_path(self):
        spec = shot_spec("SH01")
        spec["camera"]["movement"]["type"] = "static"
        payload = {**sequence([self.base_states[0], self.base_states[1]]), "shot_specs": [spec]}
        errors = self.engine.validate_sequence(payload)
        self.assertTrue(any("static camera has a moving path" in error for error in errors))

    def test_action_cut_requires_subject_position_continuity(self):
        first = shot_spec("SH01", end={"x": 1, "y": 0, "z": 0})
        second = shot_spec("SH02", start={"x": 3, "y": 0, "z": 0}, end={"x": 4, "y": 0, "z": 0})
        second["blocking"][0]["start_position_m"] = {"x": 3, "y": 0, "z": 0}
        contexts = [context("SH01"), context("SH02", transition=transition("action_cut"))]
        errors = self.engine.validate_sequence(self.payload(contexts, [first, second]))
        self.assertTrue(any("action_cut blocking gap" in error for error in errors))

    def test_lighting_change_requires_evidence(self):
        first, second = shot_spec("SH01"), shot_spec("SH02")
        second["lighting"]["key_light_direction"] = "window right"
        payload = {**sequence([self.base_states[0], self.base_states[1]]),
                   "shot_order": ["SH01", "SH02"],
                   "shot_specs": [first, second],
                   "shot_contexts": [context("SH01"), context("SH02")]}
        errors = self.engine.validate_sequence(payload)
        self.assertTrue(any("lighting state changed" in error for error in errors))

    def test_documented_lighting_change_passes(self):
        first, second = shot_spec("SH01"), shot_spec("SH02")
        second["lighting"]["key_light_direction"] = "window right"
        current = context("SH02")
        current["lighting_change_evidence_ref"] = "lighting/sun-position-change"
        payload = {**sequence([self.base_states[0], self.base_states[1]]),
                   "shot_order": ["SH01", "SH02"],
                   "shot_specs": [first, second],
                   "shot_contexts": [context("SH01"), current]}
        self.assertEqual(self.engine.validate_sequence(payload), [])

    def test_lens_change_requires_note(self):
        first, second = shot_spec("SH01"), shot_spec("SH02")
        second["camera"]["lens"]["focal_length_mm"] = 50
        payload = {**sequence([self.base_states[0], self.base_states[1]]),
                   "shot_order": ["SH01", "SH02"],
                   "shot_specs": [first, second],
                   "shot_contexts": [context("SH01"), context("SH02")]}
        errors = self.engine.validate_sequence(payload)
        self.assertTrue(any("lens configuration changed" in error for error in errors))

    def test_cli_require_complete_rejects_partial_coverage(self):
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path
        root = Path(__file__).resolve().parents[2]
        payload = json.loads((root / "examples" / "continuity-sequence.example.json").read_text(encoding="utf-8"))
        payload.pop("shot_specs")
        payload.pop("shot_contexts")
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "partial-sequence.json"
            input_path.write_text(json.dumps(payload), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "tools.continuity_engine", "--input",
                 str(input_path), "--require-complete"],
                cwd=root, capture_output=True, text=True, check=False,
            )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["status"], "INCOMPLETE")

    def test_cli_returns_fail_for_unexplained_state_change(self):
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path
        root = Path(__file__).resolve().parents[2]
        payload = json.loads((root / "examples" / "continuity-sequence.example.json").read_text(encoding="utf-8"))
        payload["states"][1]["costume"]["garments"][0]["state"] = "wet"
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "invalid-sequence.json"
            input_path.write_text(json.dumps(payload), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "tools.continuity_engine", "--input", str(input_path)],
                cwd=root, capture_output=True, text=True, check=False,
            )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["status"], "FAIL")

    def test_cli_returns_error_for_malformed_json(self):
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path
        root = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "broken.json"
            input_path.write_text("{not json", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "tools.continuity_engine", "--input", str(input_path)],
                cwd=root, capture_output=True, text=True, check=False,
            )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["status"], "ERROR")

    def test_malformed_shot_spec_returns_validation_error_not_exception(self):
        contexts = [context("SH01"), context("SH02")]
        errors = self.engine.validate_sequence(self.payload(contexts, [{"shot_id": "SH01"}]))
        self.assertTrue(any("shot_specs[0]" in error for error in errors))

    def test_continuous_camera_move_requires_matching_camera_positions(self):
        contexts = [context("SH01"), context("SH02", transition=transition("continuous_camera_move"))]
        specs = [shot_spec("SH01", end={"x": 1, "y": 0, "z": 0}),
                 shot_spec("SH02", start={"x": 3, "y": 0, "z": 0})]
        errors = self.engine.validate_sequence(self.payload(contexts, specs))
        self.assertTrue(any("position gap" in error for error in errors))

    def test_continuous_camera_move_with_joined_positions_passes(self):
        contexts = [context("SH01"), context("SH02", transition=transition("continuous_camera_move"))]
        specs = [shot_spec("SH01", end={"x": 1, "y": 0, "z": 0}),
                 shot_spec("SH02", start={"x": 1.1, "y": 0, "z": 0})]
        self.assertEqual(self.engine.validate_sequence(self.payload(contexts, specs)), [])


if __name__ == "__main__":
    unittest.main()
