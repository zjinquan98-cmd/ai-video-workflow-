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
        "shot_order": ["SH01", "SH02", "SH03"],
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
        evidence = event("EV01", "prop_transfer", "SH02", "KEY-01", "ST01", "ST02")
        self.assertEqual(self.engine.validate_sequence(sequence([self.s1, changed], [evidence])), [])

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


if __name__ == "__main__":
    unittest.main()
