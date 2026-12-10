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



class SceneBreakdownValidationTests(unittest.TestCase):
    def setUp(self):
        self.valid = {
            "project_id": "project-1", "breakdown_id": "breakdown-1",
            "scenes": [
                {
                    "scene_id": "scene-1", "sequence": 1, "location": "Family kitchen",
                    "time_context": "Late night", "character_ids": ["character-1"],
                    "objectives": ["Prepare to sleep"], "conflict": "A storm approaches",
                    "key_actions": ["The character turns off the radio"],
                    "emotional_progression": "Calm becomes uneasy",
                    "beginning_state": "The family is relaxed",
                    "ending_state": "The family notices the storm",
                    "causal_predecessor_scene_ids": [], "narrative_function": "setup",
                    "evidence_ref": "story/scenes.md#scene-1",
                },
                {
                    "scene_id": "scene-2", "sequence": 2, "location": "Family kitchen",
                    "time_context": "Moments later", "character_ids": ["character-1"],
                    "objectives": ["Find the source of the noise"], "conflict": "The lights fail",
                    "key_actions": ["The character reaches for a flashlight"],
                    "emotional_progression": "Unease becomes fear",
                    "beginning_state": "The room is lit",
                    "ending_state": "The room is dark",
                    "causal_predecessor_scene_ids": ["scene-1"], "narrative_function": "inciting_incident",
                    "evidence_ref": "story/scenes.md#scene-2",
                },
            ],
        }

    def test_valid_scene_breakdown_passes(self):
        self.assertEqual(validate("scene_breakdown", self.valid), [])

    def test_scene_breakdown_rejects_unknown_predecessor(self):
        self.valid["scenes"][1]["causal_predecessor_scene_ids"] = ["missing"]
        self.assertTrue(any("unknown predecessor" in e for e in validate("scene_breakdown", self.valid)))

    def test_scene_breakdown_rejects_future_predecessor(self):
        self.valid["scenes"][0]["causal_predecessor_scene_ids"] = ["scene-2"]
        self.assertTrue(any("must occur earlier" in e for e in validate("scene_breakdown", self.valid)))

    def test_scene_breakdown_rejects_duplicate_ids_and_sequence_gaps(self):
        self.valid["scenes"][1]["scene_id"] = "scene-1"
        self.valid["scenes"][1]["sequence"] = 3
        errors = validate("scene_breakdown", self.valid)
        self.assertTrue(any("must be unique" in e for e in errors))
        self.assertTrue(any("contiguous" in e for e in errors))

    def test_scene_breakdown_rejects_unchanged_state_without_transition_function(self):
        self.valid["scenes"][1]["ending_state"] = self.valid["scenes"][1]["beginning_state"]
        self.assertTrue(any("meaningful state change" in e for e in validate("scene_breakdown", self.valid)))

    def test_first_scene_cannot_reference_an_in_document_predecessor(self):
        self.valid["scenes"][0]["causal_predecessor_scene_ids"] = ["scene-1"]
        errors = validate("scene_breakdown", self.valid)
        self.assertTrue(any("first scene cannot" in e for e in errors))



class CharacterMotivationMapValidationTests(unittest.TestCase):
    def setUp(self):
        self.valid = {
            "project_id": "project-1", "map_id": "motivation-map-1",
            "characters": [{
                "character_id": "character-1", "dramatic_role": "protagonist",
                "external_objective": "Get the family safely out of the house",
                "internal_need": "Accept that asking for help is not weakness",
                "conscious_motivation": "Protect the younger sibling",
                "fear": "Being responsible for another loss",
                "beliefs": ["Preparation can prevent disaster"],
                "stakes": ["The sibling's safety", "Trust within the family"],
                "constraints": ["The power is out", "The exit is blocked"],
                "knowledge_state": [
                    {"fact": "A storm is approaching", "source_ref": "scene-1", "known_from_sequence": 1},
                    {"fact": "The rear exit is blocked", "source_ref": "scene-2", "known_from_sequence": 2},
                ],
                "decision_logic": [{
                    "trigger": "The rear exit is blocked",
                    "perceived_options": ["Wait for help", "Try the side door"],
                    "chosen_action": "Try the side door",
                    "rationale": "The sibling is in immediate danger",
                    "expected_consequence": "Reach a safer part of the house",
                }],
                "conflicts": [{
                    "conflict_type": "internal", "opposing_force": "Fear of repeating a past failure",
                    "description": "The character hesitates despite knowing action is necessary",
                }],
                "arc_start_state": "Avoids asking others for help",
                "arc_target_state": "Accepts shared responsibility",
                "evidence_ref": "story/motivations.md#character-1",
            }],
        }

    def test_valid_character_motivation_map_passes(self):
        self.assertEqual(validate("character_motivation_map", self.valid), [])

    def test_motivation_map_rejects_duplicate_character_ids(self):
        self.valid["characters"].append(dict(self.valid["characters"][0]))
        errors = validate("character_motivation_map", self.valid)
        self.assertTrue(any("character_id values must be unique" in e for e in errors))

    def test_decision_must_be_selected_from_perceived_options(self):
        self.valid["characters"][0]["decision_logic"][0]["chosen_action"] = "Teleport away"
        errors = validate("character_motivation_map", self.valid)
        self.assertTrue(any("chosen_action must be one" in e for e in errors))

    def test_decision_triggers_must_be_unique(self):
        self.valid["characters"][0]["decision_logic"].append(
            dict(self.valid["characters"][0]["decision_logic"][0])
        )
        errors = validate("character_motivation_map", self.valid)
        self.assertTrue(any("decision triggers must be unique" in e for e in errors))

    def test_knowledge_state_must_be_chronological(self):
        self.valid["characters"][0]["knowledge_state"].reverse()
        errors = validate("character_motivation_map", self.valid)
        self.assertTrue(any("must be ordered" in e for e in errors))

    def test_knowledge_state_sequence_must_be_unique(self):
        self.valid["characters"][0]["knowledge_state"][1]["known_from_sequence"] = 1
        errors = validate("character_motivation_map", self.valid)
        self.assertTrue(any("values must be unique" in e for e in errors))



class StoryConceptValidationTests(unittest.TestCase):
    def setUp(self):
        self.valid = {
            "project_id": "project-1", "concept_id": "concept-1",
            "working_title": "The Last Light",
            "concept_statement": "A family discovers what binds them together during a night-long power failure.",
            "logline": "When a storm cuts power to their isolated home, a guarded teenager must overcome distrust to guide the family to safety.",
            "genre": ["family drama", "survival"],
            "theme": "Trust is built through shared responsibility.",
            "dramatic_question": "Can the teenager accept help before the storm makes escape impossible?",
            "synopsis": "During a severe storm, a power failure traps a family inside their rural home. The teenager initially hides their fear and tries to solve everything alone. As new obstacles reveal the limits of that approach, the family must coordinate and share responsibility to reach safety.",
            "tone": ["grounded", "tense", "intimate"],
            "audience": "General audience",
            "target_duration_seconds": 90,
            "narrative_perspective": "third_person_limited",
            "emotional_promise": "A tense but humane progression from isolation to mutual trust.",
            "production_constraints": ["Two primary interior locations", "No visible supernatural events"],
            "core_story_elements": ["Power failure", "Family trust", "Approaching storm"],
            "evidence_ref": "story/concept.md",
        }

    def test_valid_story_concept_passes(self):
        self.assertEqual(validate("story_concept", self.valid), [])

    def test_story_concept_rejects_underdeveloped_synopsis(self):
        self.valid["synopsis"] = "A family faces a storm."
        self.assertTrue(any("synopsis" in e for e in validate("story_concept", self.valid)))

    def test_story_concept_rejects_nonpositive_duration(self):
        self.valid["target_duration_seconds"] = 0
        self.assertTrue(any("target_duration_seconds" in e for e in validate("story_concept", self.valid)))

    def test_story_concept_rejects_duplicate_genre_tags(self):
        self.valid["genre"] = ["drama", "drama"]
        self.assertTrue(any("genre" in e for e in validate("story_concept", self.valid)))



class DialogueScriptValidationTests(unittest.TestCase):
    def setUp(self):
        self.valid = {
            "project_id": "project-1", "script_id": "script-1", "language": "zh-CN",
            "scenes": [{
                "scene_id": "scene-1", "sequence": 1, "setting_context": "Kitchen, late night",
                "beats": [
                    {"beat_id": "beat-1", "sequence": 1, "speaker_id": "character-1",
                     "delivery_intent": "Conceal concern", "text": "你还没睡？",
                     "subtext": "I heard the noise too.", "response_to_beat_ids": [],
                     "performance_notes": "Quietly, without turning around."},
                    {"beat_id": "beat-2", "sequence": 2, "speaker_id": "character-2",
                     "delivery_intent": "Deflect", "text": "马上就睡。",
                     "subtext": "I do not want to explain.", "response_to_beat_ids": ["beat-1"],
                     "performance_notes": "A short pause before answering."},
                ],
            }],
        }

    def test_valid_dialogue_script_passes(self):
        self.assertEqual(validate("dialogue_script", self.valid), [])

    def test_dialogue_rejects_unknown_response_beat(self):
        self.valid["scenes"][0]["beats"][1]["response_to_beat_ids"] = ["missing"]
        self.assertTrue(any("unknown response beat" in e for e in validate("dialogue_script", self.valid)))

    def test_dialogue_response_must_point_to_earlier_beat(self):
        self.valid["scenes"][0]["beats"][0]["response_to_beat_ids"] = ["beat-2"]
        self.assertTrue(any("response target must occur earlier" in e for e in validate("dialogue_script", self.valid)))

    def test_dialogue_rejects_duplicate_ids_and_sequence_gaps(self):
        beats = self.valid["scenes"][0]["beats"]
        beats[1]["beat_id"] = "beat-1"
        beats[1]["sequence"] = 3
        errors = validate("dialogue_script", self.valid)
        self.assertTrue(any("beat_id values must be unique" in e for e in errors))
        self.assertTrue(any("contiguous from 1" in e for e in errors))

    def test_empty_line_must_be_marked_nonverbal(self):
        self.valid["scenes"][0]["beats"][0]["text"] = ""
        self.assertTrue(any("explicitly nonverbal" in e for e in validate("dialogue_script", self.valid)))

    def test_nonverbal_beat_can_have_empty_dialogue(self):
        beat = self.valid["scenes"][0]["beats"][0]
        beat["text"] = ""
        beat["is_nonverbal"] = True
        self.assertEqual(validate("dialogue_script", self.valid), [])



class NarrativeConstraintsValidationTests(unittest.TestCase):
    def setUp(self):
        self.valid = {
            "project_id": "project-1", "register_id": "constraints-1",
            "global_constraints": {
                "point_of_view": "Third-person limited",
                "tone": ["grounded", "intimate"],
                "continuity_policy": "Maintain screen direction and prop states across cuts",
                "physical_realism_policy": "Movement, inertia, and object handling obey physical laws",
            },
            "constraints": [{
                "constraint_id": "constraint-1", "category": "spatial_continuity",
                "scope": "sequence", "rule": "The kitchen door remains on frame left",
                "severity": "critical", "rationale": "Preserve geography",
                "enforcement_method": "Use the approved spatial continuity map",
                "validation_method": "Compare each shot against the map",
                "applies_to_ids": ["scene-1"], "evidence_ref": "story/constraints.md#1",
            }],
        }

    def test_valid_narrative_constraints_pass(self):
        self.assertEqual(validate("narrative_constraints", self.valid), [])

    def test_constraint_ids_must_be_unique(self):
        self.valid["constraints"].append(dict(self.valid["constraints"][0]))
        self.assertTrue(any("constraint_id values must be unique" in e for e in validate("narrative_constraints", self.valid)))

    def test_critical_constraint_requires_validation_method(self):
        self.valid["constraints"][0]["validation_method"] = "none"
        self.assertTrue(any("critical constraints must declare" in e for e in validate("narrative_constraints", self.valid)))

    def test_continuity_constraint_requires_target_ids(self):
        self.valid["constraints"][0]["applies_to_ids"] = []
        self.assertTrue(any("must identify applies_to_ids" in e for e in validate("narrative_constraints", self.valid)))

    def test_constraint_requires_enforcement_method(self):
        self.valid["constraints"][0]["enforcement_method"] = "TBD"
        self.assertTrue(any("must specify an enforcement_method" in e for e in validate("narrative_constraints", self.valid)))


if __name__ == "__main__":
    unittest.main()
