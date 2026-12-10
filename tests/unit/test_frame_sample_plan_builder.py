"""M06 timeline to frame-review plan builder tests."""
import json
import tempfile
import unittest
from pathlib import Path

from tools.frame_sample_plan_builder import (
    FramePlanBuildError, build_frame_sample_plan, write_plan,
)


class FrameSamplePlanBuilderTests(unittest.TestCase):
    def timeline(self, unit="frames"):
        timebase = {"unit": unit}
        if unit == "frames":
            timebase["frame_rate_fps"] = 25
        return {
            "project_id": "p1",
            "timeline_id": "tl1",
            "timeline_version": "1",
            "timebase": timebase,
            "tracks": [{
                "track_id": "v1",
                "track_type": "video",
                "clips": [{
                    "clip_id": "clip01",
                    "shot_id": "shot01",
                    "source_asset_id": "asset01",
                    "source_asset_version": "1",
                    "source_in": 0,
                    "source_out": 100,
                    "timeline_start": 100,
                    "timeline_end": 200,
                }]
            }]
        }

    def test_builds_three_ordered_samples_from_frame_timeline(self):
        plan = build_frame_sample_plan(self.timeline(), "final-video")
        self.assertEqual(len(plan["samples"]), 3)
        self.assertEqual(
            [item["purpose"] for item in plan["samples"]],
            ["shot_start", "shot_midpoint", "shot_end"],
        )
        self.assertEqual(
            [item["timestamp_seconds"] for item in plan["samples"]],
            [4.2, 6.0, 7.8],
        )
        self.assertTrue(all(item["shot_id"] == "shot01" for item in plan["samples"]))

    def test_converts_milliseconds_and_requires_explicit_shot_identity(self):
        timeline = self.timeline("milliseconds")
        plan = build_frame_sample_plan(timeline, "final-video")
        self.assertEqual(plan["samples"][1]["timestamp_seconds"], 0.15)
        del timeline["tracks"][0]["clips"][0]["shot_id"]
        with self.assertRaisesRegex(FramePlanBuildError, "must declare a safe shot_id"):
            build_frame_sample_plan(timeline, "final-video")

    def test_rejects_non_positive_duration_and_unsafe_identifiers(self):
        timeline = self.timeline()
        timeline["tracks"][0]["clips"][0]["timeline_end"] = 100
        with self.assertRaisesRegex(FramePlanBuildError, "timeline_end must be greater than timeline_start"):
            build_frame_sample_plan(timeline, "final-video")
        timeline = self.timeline()
        timeline["tracks"][0]["clips"][0]["clip_id"] = "../unsafe"
        with self.assertRaises(FramePlanBuildError):
            build_frame_sample_plan(timeline, "final-video")

    def test_write_plan_is_atomic_and_refuses_overwrite(self):
        plan = build_frame_sample_plan(self.timeline(), "final-video")
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "plan.json"
            write_plan(plan, output)
            self.assertEqual(json.loads(output.read_text())["samples"], plan["samples"])
            with self.assertRaisesRegex(FramePlanBuildError, "already exists"):
                write_plan(plan, output)


if __name__ == "__main__":
    unittest.main()
