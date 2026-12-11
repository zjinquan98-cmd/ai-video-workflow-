"""Cross-artifact M01 story, scene, character, causality and dialogue tests."""
from __future__ import annotations

import unittest

from tools.m01_bundle_validator import validate_m01_bundle


class M01BundleValidatorTests(unittest.TestCase):
    def setUp(self):
        self.story = {
            "project_id": "p", "concept_id": "concept-1", "working_title": "The Last Light",
            "concept_statement": "A person must decide whether to preserve a fading family memory.",
            "logline": "When the final family recording begins to fail, one daughter must choose what to save.",
            "genre": ["Drama"], "theme": "Memory and responsibility",
            "dramatic_question": "Will she preserve the truth or protect her family?",
            "synopsis": "A daughter discovers that a damaged recording contains the last clear account of a family event. She must decide whether to preserve the difficult truth or keep a comforting version of the past.",
            "tone": ["Grounded"], "audience": "General audience", "target_duration_seconds": 60,
            "narrative_perspective": "third_person_limited", "emotional_promise": "A restrained emotional resolution.",
            "production_constraints": ["One interior location."], "evidence_ref": "concept/brief.md"
        }
        self.outline = {
            "project_id": "p", "outline_id": "outline-1",
            "dramatic_question": "Will she preserve the truth or protect her family?",
            "structure_type": "linear",
            "beats": [
                {"beat_id": "beat-1", "sequence": 1, "function": "setup", "description": "She discovers the damaged recording.",
                 "character_ids": ["character-1"], "scene_ids": ["scene-1"], "causal_predecessor_ids": [],
                 "state_change": "She learns the recording is incomplete."},
                {"beat_id": "beat-2", "sequence": 2, "function": "resolution", "description": "She chooses to preserve the original.",
                 "character_ids": ["character-1"], "scene_ids": ["scene-1"], "causal_predecessor_ids": ["beat-1"],
                 "state_change": "She accepts the difficult memory."}
            ]
        }
        self.scenes = {
            "project_id": "p", "breakdown_id": "scenes-1",
            "scenes": [{
                "scene_id": "scene-1", "sequence": 1, "location": "Apartment living room",
                "time_context": "Night", "character_ids": ["character-1"],
                "objectives": ["Decide what to preserve."], "conflict": "The recording contradicts a comforting family story.",
                "key_actions": ["Listen to the recording.", "Save the original file."],
                "emotional_progression": "Doubt to acceptance.", "beginning_state": "She avoids the recording.",
                "ending_state": "She saves the original recording.", "causal_predecessor_scene_ids": [],
                "narrative_function": "resolution", "evidence_ref": "scenes/scene-1.md"
            }]
        }
        self.motivation = {
            "project_id": "p", "map_id": "motivation-1",
            "characters": [{
                "character_id": "character-1", "dramatic_role": "protagonist",
                "external_objective": "Preserve the recording.", "internal_need": "Accept a difficult truth.",
                "conscious_motivation": "Protect the family's memory.", "fear": "Hurting her family.",
                "beliefs": ["Truth should be preserved."], "stakes": ["Family trust."], "constraints": [],
                "knowledge_state": [{"fact": "The recording is incomplete.", "source_ref": "beat-1", "known_from_sequence": 1}],
                "decision_logic": [{"trigger": "She hears the missing detail.", "perceived_options": ["Delete it", "Preserve it."],
                                    "chosen_action": "Preserve it.", "rationale": "The original matters.", "expected_consequence": "The family can face the truth."}],
                "conflicts": [{"conflict_type": "internal", "opposing_force": "Fear", "description": "She fears the consequences."}],
                "arc_start_state": "Avoidant.", "arc_target_state": "Accepting.", "evidence_ref": "characters/character-1.md"
            }]
        }
        self.dialogue = {
            "project_id": "p", "script_id": "script-1", "language": "en",
            "scenes": [{
                "scene_id": "scene-1", "sequence": 1, "setting_context": "Living room at night.",
                "beats": [{
                    "beat_id": "dialogue-1", "sequence": 1, "speaker_id": "character-1",
                    "delivery_intent": "A quiet realization.", "text": "I will keep the original.",
                    "subtext": "She has accepted the truth.", "response_to_beat_ids": [],
                    "performance_notes": "Measured and restrained."
                }]
            }]
        }
        self.causal = {
            "project_id": "p", "chain_id": "causal-1",
            "events": [
                {"event_id": "event-1", "sequence": 1, "event_type": "initial_state",
                 "description": "The recording is discovered to be damaged.", "actor_ids": ["character-1"],
                 "cause_event_ids": [], "resulting_change": "She investigates the original.", "evidence_ref": "causal/event-1.md"},
                {"event_id": "event-2", "sequence": 2, "event_type": "decision",
                 "description": "She chooses to preserve the original.", "actor_ids": ["character-1"],
                 "cause_event_ids": ["event-1"], "resulting_change": "The original is saved.", "evidence_ref": "causal/event-2.md"}
            ]
        }
        self.constraints = {
            "project_id": "p", "register_id": "constraints-1",
            "global_constraints": {
                "point_of_view": "Third-person limited", "tone": ["Grounded"],
                "continuity_policy": "Preserve recording state across scenes.",
                "physical_realism_policy": "All actions must be physically plausible."
            },
            "constraints": [{
                "constraint_id": "constraint-1", "category": "dialogue", "scope": "scene",
                "rule": "Do not paraphrase the approved line.", "severity": "critical",
                "rationale": "Preserve the character's decision.", "enforcement_method": "Exact script reference.",
                "validation_method": "Compare line text.", "applies_to_ids": ["scene-1"],
                "evidence_ref": "constraints/dialogue.md"
            }]
        }

    def run_bundle(self):
        return validate_m01_bundle(
            self.story, self.outline, self.scenes, self.motivation,
            self.dialogue, self.causal, self.constraints
        )

    def test_valid_m01_bundle_passes(self):
        self.assertEqual(self.run_bundle(), [])

    def test_story_and_outline_dramatic_question_must_match(self):
        self.outline["dramatic_question"] = "A different question?"
        self.assertTrue(any("dramatic_question must match" in error for error in self.run_bundle()))

    def test_outline_scene_and_character_references_must_resolve(self):
        self.outline["beats"][0]["scene_ids"] = ["missing-scene"]
        self.outline["beats"][0]["character_ids"] = ["missing-character"]
        errors = self.run_bundle()
        self.assertTrue(any("references unknown scene" in error for error in errors))
        self.assertTrue(any("references unknown character" in error for error in errors))

    def test_scene_predecessors_must_resolve_to_earlier_scenes(self):
        self.scenes["scenes"][0]["causal_predecessor_scene_ids"] = ["missing-scene"]
        self.assertTrue(any("unknown predecessor scene" in error for error in self.run_bundle()))

    def test_dialogue_speakers_must_resolve_to_motivation_map(self):
        self.dialogue["scenes"][0]["beats"][0]["speaker_id"] = "unknown-speaker"
        self.assertTrue(any("unknown speaker" in error for error in self.run_bundle()))

    def test_causal_chain_cannot_reference_future_causes(self):
        self.causal["events"][0]["cause_event_ids"] = ["event-2"]
        future = dict(self.causal["events"][0])
        future.update({
            "event_id": "event-2", "sequence": 2,
            "event_type": "decision", "cause_event_ids": [],
            "description": "Mina decides to ask Jun.",
        })
        self.causal["events"].append(future)
        self.assertTrue(any("do not occur earlier" in error for error in self.run_bundle()))

    def test_narrative_constraints_must_resolve_scene_targets(self):
        self.constraints["constraints"][0]["applies_to_ids"] = ["missing-scene"]
        self.assertTrue(any("references unknown scenes" in error for error in self.run_bundle()))

    def test_all_m01_artifacts_must_share_project_identity(self):
        self.dialogue["project_id"] = "other"
        self.assertTrue(any("share one project_id" in error for error in self.run_bundle()))


if __name__ == "__main__":
    unittest.main()
