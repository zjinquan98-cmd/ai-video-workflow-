"""Cross-artifact M02 character, voice, prop and continuity tests."""
from __future__ import annotations

import unittest

from tools.m02_bundle_validator import validate_m02_bundle


class M02BundleValidatorTests(unittest.TestCase):
    def setUp(self):
        self.bible = {
            "project_id": "p", "bible_id": "bible-1", "version": "1.0.0",
            "characters": [{
                "character_id": "character-1", "canonical_name": "Mina", "role": "protagonist",
                "age_range": "adult",
                "physical_profile": {"height_build": "average", "face": "oval", "hair": "dark", "skin_tone": "warm", "posture": "upright"},
                "distinctive_features": ["scar above left eyebrow"],
                "voice_profile": {"pitch": "mid", "timbre": "warm", "accent": "Mandarin", "speech_rhythm": "measured", "vocal_mannerisms": []},
                "personality_traits": ["observant"], "behavioral_patterns": ["checks exits"],
                "relationships": [], "identity_anchors": ["eyebrow scar"], "evidence_ref": "characters/mina.md"
            }]
        }
        self.sheet = {
            "project_id": "p", "sheet_id": "sheet-1", "version": "1.0.0",
            "characters": [{
                "character_id": "character-1", "identity_ref": "characters/mina.md",
                "canonical_appearance": "Dark hair, eyebrow scar.",
                "baseline_wardrobe": [{"garment_id": "coat-1", "description": "Navy coat", "color": "navy", "continuity_anchor": "Two horn buttons"}],
                "states": [{
                    "state_id": "state-1", "sequence": 1, "scene_id": "scene-1", "shot_ids": ["shot-1"],
                    "appearance_delta": "Baseline", "wardrobe_state": ["Navy coat"],
                    "accessory_state": ["Brass key"], "physical_condition": "Uninjured",
                    "action": "Standing by the door.", "evidence_ref": "continuity/state-1"
                }]
            }]
        }
        self.props = {
            "project_id": "p", "ledger_id": "props-1", "version": "1.0.0",
            "props": [{
                "prop_id": "key-1", "canonical_name": "Brass key", "description": "Worn brass key.",
                "initial_state": "On counter", "initial_location": "Kitchen counter",
                "custodian_character_ids": ["character-1"], "state_transitions": [],
                "continuity_anchors": ["Blue thread"], "evidence_ref": "props/key-1"
            }]
        }
        self.voices = {
            "project_id": "p", "spec_id": "voice-1", "version": "1.0.0",
            "voices": [{
                "voice_id": "voice-mina", "character_id": "character-1", "language": "zh-CN",
                "accent": "Standard Mandarin", "perceived_age": "Adult", "pitch_range": "Mid",
                "timbre": "Warm", "resonance": "Balanced", "articulation": "Clear",
                "speech_rhythm": "Measured", "emotional_baseline": "Restrained warmth",
                "pronunciation_rules": [], "consistency_anchors": ["Warm mid-register"],
                "avoidance_rules": [], "reference_basis": "Approved character voice brief."
            }]
        }
        self.sequence = {
            "project_id": "p", "shot_order": ["shot-1"],
            "states": [{"state_id": "state-1"}], "events": []
        }

    def run_bundle(self):
        return validate_m02_bundle(self.bible, self.sheet, self.props, self.voices, self.sequence)

    def test_valid_m02_bundle_passes(self):
        self.assertEqual(self.run_bundle(), [])

    def test_character_bible_and_continuity_sheet_must_cover_same_characters(self):
        unknown = dict(self.sheet["characters"][0])
        unknown["character_id"] = "character-unknown"
        self.sheet["characters"] = [unknown]
        self.assertTrue(any("omits bible characters" in e for e in self.run_bundle()))

    def test_voice_identity_must_resolve_to_known_character(self):
        self.voices["voices"][0]["character_id"] = "unknown-character"
        self.assertTrue(any("references unknown character" in e for e in self.run_bundle()))

    def test_prop_custodians_and_transition_actors_must_resolve(self):
        self.props["props"][0]["custodian_character_ids"] = ["unknown-character"]
        self.props["props"][0]["state_transitions"] = [{
            "transition_id": "t-1", "sequence": 1, "from_state": "On counter",
            "to_state": "Held", "cause": "Picked up", "actor_character_ids": ["unknown-character"],
            "location_after": "Hand", "evidence_ref": "props/t-1"
        }]
        errors = self.run_bundle()
        self.assertTrue(any("unknown custodian" in e for e in errors))
        self.assertTrue(any("unknown actor" in e for e in errors))

    def test_character_state_shot_refs_must_resolve(self):
        self.sheet["characters"][0]["states"][0]["shot_ids"] = ["missing-shot"]
        self.assertTrue(any("references unknown shots" in e for e in self.run_bundle()))

    def test_continuity_event_entity_type_and_shot_must_resolve(self):
        self.sequence["events"] = [{
            "event_id": "event-1", "event_type": "prop_transfer", "shot_id": "missing-shot",
            "entity_id": "character-1", "from_state_id": "a", "to_state_id": "b",
            "description": "Transfer.", "evidence_ref": "continuity/event-1"
        }]
        errors = self.run_bundle()
        self.assertTrue(any("references unknown shot" in e for e in errors))
        self.assertTrue(any("prop event but entity_id is not a known prop" in e for e in errors))

    def test_m02_characters_and_scenes_must_resolve_to_m01_story(self):
        from test_m01_bundle_validator import M01BundleValidatorTests

        story = M01BundleValidatorTests()
        story.setUp()
        errors = validate_m02_bundle(
            self.bible, self.sheet, self.props, self.voices, self.sequence,
            character_motivation_map=story.motivation,
            scene_breakdown=story.scenes,
        )
        self.assertEqual(errors, [])
        story.motivation["characters"][0]["character_id"] = "story-only-character"
        errors = validate_m02_bundle(
            self.bible, self.sheet, self.props, self.voices, self.sequence,
            character_motivation_map=story.motivation,
            scene_breakdown=story.scenes,
        )
        self.assertTrue(any("character bible omits M01 story characters" in error for error in errors))

    def test_m02_character_states_must_reference_m01_scenes(self):
        from test_m01_bundle_validator import M01BundleValidatorTests

        story = M01BundleValidatorTests()
        story.setUp()
        self.sheet["characters"][0]["states"][0]["scene_id"] = "scene-not-in-story"
        errors = validate_m02_bundle(
            self.bible, self.sheet, self.props, self.voices, self.sequence,
            character_motivation_map=story.motivation,
            scene_breakdown=story.scenes,
        )
        self.assertTrue(any("scene absent from M01 scene breakdown" in error for error in errors))

    def test_all_m02_artifacts_must_share_project_identity(self):
        self.props["project_id"] = "other"
        self.assertTrue(any("share one project_id" in e for e in self.run_bundle()))


if __name__ == "__main__":
    unittest.main()
