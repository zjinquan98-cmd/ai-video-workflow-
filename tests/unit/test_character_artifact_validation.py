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


if __name__ == "__main__":
    unittest.main()
