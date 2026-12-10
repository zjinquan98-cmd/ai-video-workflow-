"""Tests for LibTV Agent Plugin handoff compilation; no plugin access or generation."""
import json
import tempfile
import unittest
from pathlib import Path

from tools.libtv_handoff import LibTVHandoffError, build_handoff, compile_handoff


class LibTVHandoffTests(unittest.TestCase):
    def request(self, shot_id="shot-01"):
        return {
            "schema_version": "1.0.0",
            "project_id": "project-1",
            "shot_id": shot_id,
            "platform": "libtv",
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

    def test_builds_handoff_with_plugin_auth_preflight_and_verbatim_prompt(self):
        content = build_handoff([self.request()])
        self.assertIn("libtv@libtv", content)
        self.assertIn("authorization flow", content)
        self.assertIn("harmless capability/status operation", content)
        self.assertIn("Estimated credit/cost impact", content)
        self.assertIn("A continuous handheld shot. Preserve all constraints.", content)
        self.assertIn("character_identity_and_state", content)
        self.assertIn("cue-01", content)
        self.assertIn("refs/person.png", content)
        self.assertIn("does not install or authorize the plugin", content)

    def test_rejects_non_libtv_platform(self):
        request = self.request()
        request["platform"] = "muse"
        with self.assertRaisesRegex(LibTVHandoffError, "not libtv"):
            build_handoff([request])

    def test_rejects_duplicate_shots_and_mixed_projects(self):
        with self.assertRaisesRegex(LibTVHandoffError, "duplicate"):
            build_handoff([self.request(), self.request()])
        second = self.request("shot-02")
        second["project_id"] = "another-project"
        with self.assertRaisesRegex(LibTVHandoffError, "same project"):
            build_handoff([self.request(), second])

    def test_compiles_json_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "requests.json"
            output = root / "libtv-handoff.md"
            source.write_text(json.dumps([self.request()]), encoding="utf-8")
            result = compile_handoff(source, output)
            self.assertEqual(result["status"], "PASS")
            self.assertFalse(result["plugin_accessed"])
            self.assertFalse(result["generation_submitted"])
            self.assertFalse(result["credits_spent"])
            self.assertTrue(output.is_file())
            with self.assertRaisesRegex(LibTVHandoffError, "already exists"):
                compile_handoff(source, output)

    def test_rejects_symlink_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.json"
            source.write_text("[]", encoding="utf-8")
            linked = root / "linked.json"
            linked.symlink_to(source)
            with self.assertRaisesRegex(LibTVHandoffError, "regular file"):
                compile_handoff(linked, root / "out.md")


if __name__ == "__main__":
    unittest.main()
