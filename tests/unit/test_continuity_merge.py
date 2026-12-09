"""Tests for deterministic M02/M03 continuity sequence assembly."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.continuity_engine import ContinuityEngine
from tools.merge_continuity_sequence import merge_sequences

ROOT = Path(__file__).resolve().parents[2]


def sample_inputs():
    character = json.loads((ROOT / "examples" / "character-continuity-sequence.example.json").read_text(encoding="utf-8"))
    spatial = json.loads((ROOT / "examples" / "shot-spatial-sequence.example.json").read_text(encoding="utf-8"))
    return character, spatial


class ContinuityMergeTests(unittest.TestCase):
    def test_valid_m02_m03_inputs_merge_to_complete_sequence(self):
        character, spatial = sample_inputs()
        combined, errors = merge_sequences(character, spatial)
        self.assertEqual(errors, [])
        self.assertIsNotNone(combined)
        self.assertEqual(combined["shot_order"], character["shot_order"])
        self.assertEqual(ContinuityEngine().validate_sequence(combined), [])
        coverage = ContinuityEngine().coverage_report(combined)
        self.assertEqual(coverage["spatial_axis_screen_direction_eyeline"], "PASS")

    def test_project_id_mismatch_blocks_merge(self):
        character, spatial = sample_inputs()
        spatial["project_id"] = "different-project"
        combined, errors = merge_sequences(character, spatial)
        self.assertIsNone(combined)
        self.assertTrue(any("project_id mismatch" in error for error in errors))

    def test_shot_order_mismatch_blocks_merge(self):
        character, spatial = sample_inputs()
        spatial["shot_order"] = list(reversed(spatial["shot_order"]))
        combined, errors = merge_sequences(character, spatial)
        self.assertIsNone(combined)
        self.assertTrue(any("shot_order mismatch" in error for error in errors))

    def test_spatial_arrays_must_follow_exact_shot_order(self):
        character, spatial = sample_inputs()
        spatial["shot_contexts"] = list(reversed(spatial["shot_contexts"]))
        combined, errors = merge_sequences(character, spatial)
        self.assertIsNone(combined)
        self.assertTrue(any("exact shot_order" in error for error in errors))

    def test_missing_spatial_shot_spec_blocks_merge(self):
        character, spatial = sample_inputs()
        spatial["shot_specs"].pop()
        combined, errors = merge_sequences(character, spatial)
        self.assertIsNone(combined)
        self.assertTrue(any("exactly one spec" in error for error in errors))

    def test_missing_spatial_context_blocks_merge(self):
        character, spatial = sample_inputs()
        spatial["shot_contexts"].pop()
        combined, errors = merge_sequences(character, spatial)
        self.assertIsNone(combined)
        self.assertTrue(any("exactly one context" in error for error in errors))

    def test_character_input_cannot_smuggle_spatial_fields(self):
        character, spatial = sample_inputs()
        character["shot_specs"] = spatial["shot_specs"]
        combined, errors = merge_sequences(character, spatial)
        self.assertIsNone(combined)
        self.assertTrue(any("character_sequence must contain" in error for error in errors))

    def test_cli_writes_valid_combined_artifact_and_protects_existing_output(self):
        character, spatial = sample_inputs()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            character_path = root / "character.json"
            spatial_path = root / "spatial.json"
            output_path = root / "combined.json"
            character_path.write_text(json.dumps(character), encoding="utf-8")
            spatial_path.write_text(json.dumps(spatial), encoding="utf-8")
            command = [
                sys.executable, "-m", "tools.merge_continuity_sequence",
                "--character-input", str(character_path),
                "--spatial-input", str(spatial_path),
                "--output", str(output_path),
            ]
            first = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
            self.assertTrue(output_path.exists())
            self.assertEqual(json.loads(first.stdout)["coverage_status"], "COMPLETE_STRUCTURED")
            second = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(second.returncode, 2)
            self.assertIn("output already exists", json.loads(second.stdout)["message"])
            overwrite = subprocess.run(
                command + ["--overwrite"], cwd=ROOT, capture_output=True, text=True, check=False
            )
            self.assertEqual(overwrite.returncode, 0, overwrite.stdout + overwrite.stderr)
            self.assertEqual(json.loads(overwrite.stdout)["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
