"""Character-domain artifact validation tests."""

import unittest

from tools.validate_artifact import validate


class CharacterBibleValidationTests(unittest.TestCase):
    def setUp(self):
        self.valid = {
            "project_id": "project-1", "bible_id": "bible-1", "version": "1.0.0",
            "characters": [
                {
                    "character_id": "character-1", "canonical_name": "Mina",
                    "role": "protagonist", "age_range": "late teens",
                    "physical_profile": {
                        "height_build": "average height, lean build",
                        "face": "oval face, soft jawline", "hair": "dark shoulder-length hair",
                        "skin_tone": "medium warm complexion", "posture": "slightly guarded",
                        "other_features": ["small scar above left eyebrow"],
                    },
                    "distinctive_features": ["small scar above left eyebrow"],
                    "voice_profile": {
                        "pitch": "mid-high", "timbre": "clear with slight breathiness",
                        "accent": "standard Mandarin", "speech_rhythm": "short phrases under stress",
                        "vocal_mannerisms": ["brief pause before difficult answers"],
                    },
                    "personality_traits": ["observant", "protective"],
                    "behavioral_patterns": ["checks exits when entering a room"],
                    "relationships": [{
                        "other_character_id": "character-2", "relationship": "younger sibling",
                        "dynamic": "protective but increasingly collaborative",
                    }],
                    "identity_anchors": ["left eyebrow scar", "shoulder-length dark hair"],
                    "evidence_ref": "characters/mina.md",
                },
                {
                    "character_id": "character-2", "canonical_name": "Jun",
                    "role": "supporting", "age_range": "early teens",
                    "physical_profile": {
                        "height_build": "short, slight build", "face": "round face",
                        "hair": "short dark hair", "skin_tone": "medium warm complexion",
                        "posture": "restless, shifts weight frequently",
                    },
                    "distinctive_features": ["small dimple on right cheek"],
                    "voice_profile": {
                        "pitch": "mid", "timbre": "light", "accent": "standard Mandarin",
                        "speech_rhythm": "quick, overlapping phrases",
                        "vocal_mannerisms": ["trails off when uncertain"],
                    },
                    "personality_traits": ["curious"], "behavioral_patterns": ["touches nearby objects"],
                    "relationships": [], "identity_anchors": ["right cheek dimple"],
                    "evidence_ref": "characters/jun.md",
                },
            ],
        }

    def test_valid_character_bible_passes(self):
        self.assertEqual(validate("character_bible", self.valid), [])

    def test_character_ids_must_be_unique(self):
        self.valid["characters"].append(dict(self.valid["characters"][0]))
        self.assertTrue(any("character_id values must be unique" in e for e in validate("character_bible", self.valid)))

    def test_relationship_must_resolve_to_known_character(self):
        self.valid["characters"][0]["relationships"][0]["other_character_id"] = "unknown"
        self.assertTrue(any("unknown relationship character" in e for e in validate("character_bible", self.valid)))

    def test_self_relationship_is_rejected(self):
        self.valid["characters"][0]["relationships"][0]["other_character_id"] = "character-1"
        self.assertTrue(any("cannot define a relationship to itself" in e for e in validate("character_bible", self.valid)))

    def test_identity_anchors_must_be_unique(self):
        self.valid["characters"][0]["identity_anchors"].append("left eyebrow scar")
        self.assertTrue(any("identity_anchors must be unique" in e for e in validate("character_bible", self.valid)))



class VoiceIdentitySpecValidationTests(unittest.TestCase):
    def setUp(self):
        self.valid = {
            "project_id": "project-1", "spec_id": "voice-spec-1", "version": "1.0.0",
            "voices": [{
                "voice_id": "voice-mina", "character_id": "character-1",
                "language": "zh-CN", "accent": "standard Mandarin",
                "perceived_age": "late teens", "pitch_range": "mid-high",
                "timbre": "clear, lightly breathy", "resonance": "forward with soft chest resonance",
                "articulation": "precise consonants, softened endings",
                "speech_rhythm": "short phrases with deliberate pauses under stress",
                "emotional_baseline": "restrained warmth with guarded delivery",
                "pronunciation_rules": ["Keep retroflex initials natural, not exaggerated"],
                "consistency_anchors": ["light breathiness", "short stress phrases"],
                "avoidance_rules": ["No sudden pitch jumps", "No exaggerated theatrical projection"],
                "reference_basis": "Approved character voice description and user-selected reference sample",
                "sample_asset_refs": ["references/mina-voice.wav"],
            }],
        }

    def test_valid_voice_identity_spec_passes(self):
        self.assertEqual(validate("voice_identity_spec", self.valid), [])

    def test_voice_ids_must_be_unique(self):
        self.valid["voices"].append(dict(self.valid["voices"][0]))
        self.assertTrue(any("voice_id values must be unique" in e for e in validate("voice_identity_spec", self.valid)))

    def test_character_has_one_canonical_voice_identity(self):
        voice = dict(self.valid["voices"][0])
        voice["voice_id"] = "voice-mina-alt"
        self.valid["voices"].append(voice)
        self.assertTrue(any("exactly one canonical voice identity" in e for e in validate("voice_identity_spec", self.valid)))

    def test_voice_consistency_anchors_must_be_unique(self):
        self.valid["voices"][0]["consistency_anchors"].append("light breathiness")
        self.assertTrue(any("consistency_anchors" in e for e in validate("voice_identity_spec", self.valid)))

    def test_voice_identity_requires_reference_basis(self):
        self.valid["voices"][0]["reference_basis"] = ""
        self.assertTrue(any("reference_basis" in e for e in validate("voice_identity_spec", self.valid)))



class PropStateLedgerValidationTests(unittest.TestCase):
    def setUp(self):
        self.valid = {
            "project_id": "project-1", "ledger_id": "props-1", "version": "1.0.0",
            "props": [{
                "prop_id": "key-1", "canonical_name": "Brass house key",
                "description": "A worn brass key with a blue thread tied through its bow",
                "category": "handheld", "initial_state": "on kitchen counter",
                "initial_location": "kitchen counter, frame left",
                "custodian_character_ids": ["character-1"],
                "state_transitions": [
                    {
                        "transition_id": "transfer-1", "sequence": 1,
                        "from_state": "on kitchen counter", "to_state": "held in right hand",
                        "cause": "Character picks up the key", "actor_character_ids": ["character-1"],
                        "location_after": "character-1 right hand",
                        "transfer_to_character_id": "character-1", "evidence_ref": "story/props.md#1",
                    },
                    {
                        "transition_id": "drop-1", "sequence": 2,
                        "from_state": "held in right hand", "to_state": "on floor beside doorway",
                        "cause": "Character drops the key while opening the door",
                        "actor_character_ids": ["character-1"], "location_after": "floor beside doorway",
                        "evidence_ref": "story/props.md#2",
                    },
                ],
                "continuity_anchors": ["blue thread", "worn brass finish"],
                "evidence_ref": "story/props.md",
            }],
        }

    def test_valid_prop_state_ledger_passes(self):
        self.assertEqual(validate("prop_state_ledger", self.valid), [])

    def test_prop_ids_must_be_unique(self):
        self.valid["props"].append(dict(self.valid["props"][0]))
        self.assertTrue(any("prop_id values must be unique" in e for e in validate("prop_state_ledger", self.valid)))

    def test_transition_chain_must_match_previous_state(self):
        self.valid["props"][0]["state_transitions"][1]["from_state"] = "inside coat pocket"
        self.assertTrue(any("from_state must match the preceding state" in e for e in validate("prop_state_ledger", self.valid)))

    def test_transition_sequence_must_be_contiguous(self):
        self.valid["props"][0]["state_transitions"][1]["sequence"] = 3
        self.assertTrue(any("contiguous from 1" in e for e in validate("prop_state_ledger", self.valid)))

    def test_transition_must_change_state(self):
        self.valid["props"][0]["state_transitions"][0]["to_state"] = "on kitchen counter"
        self.assertTrue(any("must change the prop state" in e for e in validate("prop_state_ledger", self.valid)))



class CharacterContinuitySheetValidationTests(unittest.TestCase):
    def setUp(self):
        self.valid = {
            "project_id": "project-1", "sheet_id": "continuity-1", "version": "1.0.0",
            "characters": [{
                "character_id": "character-1", "identity_ref": "characters/mina.md",
                "canonical_appearance": "Dark shoulder-length hair, left eyebrow scar, average lean build",
                "baseline_wardrobe": [{
                    "garment_id": "coat-1", "description": "Dark navy wool coat",
                    "color": "navy", "continuity_anchor": "Two visible horn buttons",
                }],
                "states": [
                    {
                        "state_id": "state-1", "sequence": 1, "scene_id": "scene-1",
                        "shot_ids": ["shot-1"], "appearance_delta": "Baseline appearance",
                        "wardrobe_state": ["navy coat buttoned"], "accessory_state": ["brass key in right pocket"],
                        "physical_condition": "dry, uninjured", "action": "standing by kitchen counter",
                        "evidence_ref": "story/states.md#1",
                    },
                    {
                        "state_id": "state-2", "sequence": 2, "previous_state_id": "state-1",
                        "scene_id": "scene-1", "shot_ids": ["shot-2"],
                        "appearance_delta": "Coat sleeve becomes wet",
                        "wardrobe_state": ["navy coat, right sleeve wet"],
                        "accessory_state": ["brass key in right hand"],
                        "physical_condition": "right sleeve wet, otherwise uninjured",
                        "action": "reaching for the door", "evidence_ref": "story/states.md#2",
                    },
                ],
            }],
        }

    def test_valid_character_continuity_sheet_passes(self):
        self.assertEqual(validate("character_continuity_sheet", self.valid), [])

    def test_state_lineage_must_be_contiguous(self):
        self.valid["characters"][0]["states"][1]["previous_state_id"] = "missing"
        self.assertTrue(any("previous_state_id must reference" in e for e in validate("character_continuity_sheet", self.valid)))

    def test_state_sequence_must_be_contiguous(self):
        self.valid["characters"][0]["states"][1]["sequence"] = 3
        self.assertTrue(any("state sequence must be contiguous" in e for e in validate("character_continuity_sheet", self.valid)))

    def test_character_ids_must_be_unique(self):
        self.valid["characters"].append(dict(self.valid["characters"][0]))
        self.assertTrue(any("character_id values must be unique" in e for e in validate("character_continuity_sheet", self.valid)))


if __name__ == "__main__":
    unittest.main()
