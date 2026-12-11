"""Tests for deterministic, evidence-bound M04 prompt export."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.render_prompt_package import render_prompt_files, validate_renderable_package


class RenderPromptPackageTests(unittest.TestCase):
    def setUp(self):
        self.package = {
            "project_id": "project-1",
            "package_id": "package-1",
            "version": "1.0.0",
            "generation_mode": "text_to_video",
            "target": {
                "provider": "Kling",
                "model_id": "kling-4.0",
                "interface": "consumer_app",
                "model_version": "Kling 4.0",
                "model_version_status": "verified",
                "adapter_version": "1.0.0",
            },
            "shots": [{
                "shot_id": "shot-1",
                "sequence": 1,
                "canonical_prompt": "人物走进厨房。",
                "prompt_character_count": 7,
                "provider_prompt": "镜头保持稳定。人物走进厨房。",
                "provider_prompt_character_count": 14,
                "reference_asset_ids": ["image-1"],
            }],
        }

    def test_valid_package_renders_verbatim_prompt_and_hash_manifest(self):
        self.assertEqual(validate_renderable_package(self.package), [])
        with tempfile.TemporaryDirectory() as temp:
            manifest = render_prompt_files(self.package, Path(temp))
            prompt_bytes = (Path(temp) / "01-shot-1.txt").read_bytes()
            self.assertEqual(prompt_bytes.decode("utf-8"), "镜头保持稳定。人物走进厨房。\n")
            self.assertEqual(
                manifest["shots"][0]["sha256"],
                hashlib.sha256(prompt_bytes).hexdigest(),
            )
            saved = json.loads((Path(temp) / "render-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["render_policy"], manifest["render_policy"])
            self.assertIn("no prompt rewrite", saved["render_policy"])

    def test_blocks_unverified_model_version(self):
        self.package["target"]["model_version_status"] = "unknown"
        self.assertTrue(any("model version must be verified" in e for e in validate_renderable_package(self.package)))

    def test_blocks_unknown_interface(self):
        self.package["target"]["interface"] = "unknown"
        self.assertTrue(any("interface must be identified" in e for e in validate_renderable_package(self.package)))

    def test_blocks_missing_adapter_version(self):
        del self.package["target"]["adapter_version"]
        self.assertTrue(any("adapter_version is required" in e for e in validate_renderable_package(self.package)))

    def test_blocks_prompt_character_count_mismatch(self):
        self.package["shots"][0]["provider_prompt_character_count"] = 999
        self.assertTrue(any("Unicode code points" in e for e in validate_renderable_package(self.package)))

    def test_blocks_missing_provider_prompt(self):
        del self.package["shots"][0]["provider_prompt"]
        self.assertTrue(any("missing an approved provider_prompt" in e for e in validate_renderable_package(self.package)))

    def test_blocks_non_contiguous_or_reordered_shots(self):
        second = dict(self.package["shots"][0], shot_id="shot-2", sequence=3)
        self.package["shots"].append(second)
        self.assertTrue(any("contiguous and ordered" in e for e in validate_renderable_package(self.package)))

    def test_blocks_duplicate_shot_ids(self):
        second = dict(self.package["shots"][0], sequence=2)
        self.package["shots"].append(second)
        self.assertTrue(any("duplicate shot_id" in e for e in validate_renderable_package(self.package)))


if __name__ == "__main__":
    unittest.main()
