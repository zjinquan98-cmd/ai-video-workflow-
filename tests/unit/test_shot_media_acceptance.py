"""Metadata-only shot acceptance checks."""
import tempfile
import unittest
from pathlib import Path

from tools.shot_media_acceptance import (
    ShotAcceptanceError, evaluate_shot_media, write_acceptance_report,
)


class ShotMediaAcceptanceTests(unittest.TestCase):
    def request(self):
        return {"project_id": "p1", "shot_id": "s1", "platform": "muse",
                "aspect_ratio": "16:9", "resolution": "720p",
                "duration_seconds": 15, "generate_audio": True}

    def archive(self):
        return {"video_path": "archive/p1/s1/source.mp4", "sha256": "a" * 64,
                "media": {"duration_seconds": 14.2,
                          "video": {"width": 1280, "height": 720},
                          "audio": {"codec": "aac"}}}

    def test_accepts_matching_metadata_and_reports_duration_without_hard_gate(self):
        result = evaluate_shot_media(self.request(), self.archive())
        self.assertEqual(result["status"], "PASS")
        duration = next(item for item in result["checks"] if item["name"] == "duration_observation")
        self.assertEqual(duration["status"], "INFO")
        self.assertIn("0.8", duration["detail"])

    def test_missing_requested_audio_requires_review(self):
        archive = self.archive()
        archive["media"]["audio"] = None
        result = evaluate_shot_media(self.request(), archive)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        audio = next(item for item in result["checks"] if item["name"] == "audio_stream")
        self.assertEqual(audio["observed"], "missing")

    def test_wrong_aspect_and_low_resolution_require_review(self):
        archive = self.archive()
        archive["media"]["video"] = {"width": 640, "height": 480}
        result = evaluate_shot_media(self.request(), archive)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        self.assertTrue({"aspect_ratio", "resolution"}.issubset(
            {item["name"] for item in result["checks"] if item["status"] == "REVIEW_REQUIRED"}
        ))

    def test_portrait_resolution_uses_short_side_not_long_side(self):
        request = self.request()
        request["resolution"] = "1080p"
        archive = self.archive()
        archive["media"]["video"] = {"width": 960, "height": 1920}
        result = evaluate_shot_media(request, archive)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")
        resolution = next(item for item in result["checks"] if item["name"] == "resolution")
        self.assertEqual(resolution["status"], "REVIEW_REQUIRED")

    def test_requires_probed_video_metadata_and_report_is_no_overwrite(self):
        with self.assertRaises(ShotAcceptanceError):
            evaluate_shot_media(self.request(), {"media": {}})
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "acceptance.json"
            write_acceptance_report(evaluate_shot_media(self.request(), self.archive()), target)
            with self.assertRaisesRegex(ShotAcceptanceError, "already exists"):
                write_acceptance_report({}, target)


if __name__ == "__main__":
    unittest.main()
