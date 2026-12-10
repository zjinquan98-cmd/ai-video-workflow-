"""Unit tests for safe and deterministic frame sample plan validation."""
import unittest
from tools.media_frame_sampler import validate_plan

BASE = {
    "project_id": "p1",
    "video_asset_id": "v1",
    "samples": [{
        "sample_id": "shot01_mid",
        "shot_id": "shot01",
        "timestamp_seconds": 1.0,
        "purpose": "shot_midpoint"
    }]
}


class FrameSamplerUnitTests(unittest.TestCase):
    def test_valid_plan_is_accepted(self):
        validate_plan(BASE)

    def test_duplicate_sample_ids_are_rejected(self):
        plan = {**BASE, "samples": BASE["samples"] + [dict(BASE["samples"][0])]}
        with self.assertRaisesRegex(ValueError, "unique"):
            validate_plan(plan)

    def test_path_traversal_sample_id_is_rejected(self):
        plan = {**BASE, "samples": [dict(BASE["samples"][0], sample_id="../escape")]}
        with self.assertRaisesRegex(ValueError, "unsafe"):
            validate_plan(plan)

    def test_negative_timestamp_is_rejected_by_schema(self):
        plan = {**BASE, "samples": [dict(BASE["samples"][0], timestamp_seconds=-0.1)]}
        with self.assertRaises(ValueError):
            validate_plan(plan)


if __name__ == "__main__":
    unittest.main()
