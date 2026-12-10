"""Tests for Meta Muse handoff compilation; no Muse access or generation."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.muse_handoff import MuseHandoffError, build_handoff, compile_handoff


class MuseHandoffTests(unittest.TestCase):
    def request(self, shot_id="shot-01"):
        return {
            "schema_version": "1.0.0",
            "project_id": "project-1",
            "shot_id": shot_id,
            "platform": "muse",
            "prompt": "A continuous handheld shot. Preserve all constraints.",
            "aspect_ratio": "16:9",
            "duration_seconds": 15,
            "generate_audio": True,
            "continuity_context": {
                "character_identity_and_state": "Same person throughout.",
                "wardrobe_and_accessories": "Blue jacket remains unchanged.",
                "props_and_ownership": "Cup stays in right hand.",
                "spatial_blocking": "Move from doorway to kitchen.",
                "camera_and_lens": "Handheld consumer DV, wide lens.",
                "lighting_and_exposure": "Kitchen practical light only.",
                "audio_and_sync": "Natural room tone and synchronized speech.",
                "continuity_constraints": "No cuts or teleporting.",
            },
            "audio_cue_ids": ["cue-01"],
            "reference_assets": [{"kind": "reference_image", "path": "refs/person.png"}],
        }

    def test_builds_copy_ready_handoff_with_capability_gate_and_full_prompt(self):
        content = build_handoff([self.request()])
        self.assertIn("standard Secure VM", content)
        self.assertIn("Confidential VM", content)
        self.assertIn("ask the user for explicit approval", content)
        self.assertIn("10-second video generation succeeded", content)
        self.assertIn("999M before to 997M after", content)
        self.assertIn("starting 999M Additional Tokens came from inviting friends", content)
        self.assertIn("exact debit and per-video price remain UNKNOWN", content)
        self.assertIn("Additional Tokens balance", content)
        self.assertIn("BLOCKED_FOR_QUOTA", content)
        self.assertIn("A continuous handheld shot. Preserve all constraints.", content)
        self.assertIn("character_identity_and_state", content)
        self.assertIn("cue-01", content)
        self.assertIn("refs/person.png", content)
        self.assertIn("not an API submission", content)
        expected = hashlib.sha256(self.request()["prompt"].encode("utf-8")).hexdigest()
        self.assertIn(f"Canonical prompt UTF-8 SHA-256: {expected}", content)

    def test_preserves_prompt_verbatim_when_it_contains_markdown_fences(self):
        request = self.request()
        backticks = chr(96) * 3
        request["prompt"] = f"First line with {backticks} code.\nSecond line with ~~~ fence.\nKeep both exactly."
        content = build_handoff([request])
        self.assertIn("\n" + request["prompt"] + "\n", content)
        self.assertIn(chr(96) * 4 + "text", content)

    def test_rejects_non_muse_platform(self):
        request = self.request()
        request["platform"] = "libtv"
        with self.assertRaisesRegex(MuseHandoffError, "not Muse"):
            build_handoff([request])

    def test_rejects_duplicate_shots_and_mixed_projects(self):
        with self.assertRaisesRegex(MuseHandoffError, "duplicate"):
            build_handoff([self.request(), self.request()])
        second = self.request("shot-02")
        second["project_id"] = "another-project"
        with self.assertRaisesRegex(MuseHandoffError, "same project"):
            build_handoff([self.request(), second])

    def test_compiles_json_input_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "requests.json"
            output = root / "muse-handoff.md"
            source.write_text(json.dumps([self.request()]), encoding="utf-8")
            result = compile_handoff(source, output)
            self.assertEqual(result["status"], "PASS")
            self.assertFalse(result["muse_accessed"])
            self.assertFalse(result["generation_submitted"])
            self.assertFalse(result["credits_spent"])
            self.assertTrue(output.is_file())
            with self.assertRaisesRegex(MuseHandoffError, "already exists"):
                compile_handoff(source, output)

    def test_rejects_symlink_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.json"
            source.write_text("[]", encoding="utf-8")
            linked = root / "linked.json"
            linked.symlink_to(source)
            with self.assertRaisesRegex(MuseHandoffError, "regular file"):
                compile_handoff(linked, root / "out.md")


if __name__ == "__main__":
    unittest.main()
