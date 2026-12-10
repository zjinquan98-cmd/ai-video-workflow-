"""Domain validation tests for story artifacts."""
from __future__ import annotations

import unittest

from tools.validate_artifact import validate


class CausalChainValidationTests(unittest.TestCase):
    def setUp(self):
        self.valid = {
            "project_id": "project-1",
            "chain_id": "chain-1",
            "events": [
                {
                    "event_id": "event-1", "sequence": 1,
                    "event_type": "initial_state", "description": "A family is at home.",
                    "actor_ids": ["character-1"], "cause_event_ids": [],
                    "resulting_change": "The initial situation is established.",
                    "evidence_ref": "story/causal-chain.md#event-1",
                },
                {
                    "event_id": "event-2", "sequence": 2,
                    "event_type": "inciting_event", "description": "The power fails.",
                    "actor_ids": [], "cause_event_ids": ["event-1"],
                    "resulting_change": "The house becomes dark.",
                    "evidence_ref": "story/causal-chain.md#event-2",
                },
            ],
        }

    def test_valid_causal_chain_passes(self):
        self.assertEqual(validate("causal_chain", self.valid), [])

    def test_causal_chain_rejects_unknown_cause(self):
        self.valid["events"][1]["cause_event_ids"] = ["missing-event"]
        self.assertTrue(any("unknown cause_event_id" in e for e in validate("causal_chain", self.valid)))

    def test_causal_chain_rejects_future_cause(self):
        self.valid["events"][0]["cause_event_ids"] = ["event-2"]
        self.assertTrue(any("must precede" in e for e in validate("causal_chain", self.valid)))

    def test_causal_chain_rejects_duplicate_ids_and_noncontiguous_order(self):
        self.valid["events"][1]["event_id"] = "event-1"
        self.valid["events"][1]["sequence"] = 3
        errors = validate("causal_chain", self.valid)
        self.assertTrue(any("must be unique" in e for e in errors))
        self.assertTrue(any("contiguous" in e for e in errors))

    def test_causal_chain_requires_initial_state_first(self):
        self.valid["events"][0]["event_type"] = "action"
        self.assertTrue(any("first causal-chain event" in e for e in validate("causal_chain", self.valid)))


class NarrativeOutlineValidationTests(unittest.TestCase):
    def setUp(self):
        self.valid = {
            "project_id": "project-1",
            "outline_id": "outline-1",
            "dramatic_question": "Will the family find a way out?",
            "structure_type": "linear",
            "beats": [
                {
                    "beat_id": "beat-1", "sequence": 1, "function": "setup",
                    "description": "Establish the family and their home.",
                    "character_ids": ["character-1"], "scene_ids": ["scene-1"],
                    "causal_predecessor_ids": [], "state_change": "Normal life is established.",
                },
                {
                    "beat_id": "beat-2", "sequence": 2, "function": "inciting_incident",
                    "description": "A storm cuts the power.",
                    "character_ids": ["character-1"], "scene_ids": ["scene-2"],
                    "causal_predecessor_ids": ["beat-1"], "state_change": "The family must respond.",
                },
            ],
        }

    def test_valid_outline_passes(self):
        self.assertEqual(validate("narrative_outline", self.valid), [])

    def test_outline_rejects_unknown_predecessor(self):
        self.valid["beats"][1]["causal_predecessor_ids"] = ["missing-beat"]
        self.assertTrue(any("unknown causal predecessor" in e for e in validate("narrative_outline", self.valid)))

    def test_outline_rejects_future_predecessor(self):
        self.valid["beats"][0]["causal_predecessor_ids"] = ["beat-2"]
        self.assertTrue(any("must occur earlier" in e for e in validate("narrative_outline", self.valid)))

    def test_outline_rejects_duplicate_ids_and_noncontiguous_order(self):
        self.valid["beats"][1]["beat_id"] = "beat-1"
        self.valid["beats"][1]["sequence"] = 3
        errors = validate("narrative_outline", self.valid)
        self.assertTrue(any("must be unique" in e for e in errors))
        self.assertTrue(any("contiguous" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
