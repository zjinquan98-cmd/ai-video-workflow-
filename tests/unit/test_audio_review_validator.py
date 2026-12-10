"""Tests for hash-bound human audio listening review validation."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.audio_review_validator import validate_audio_review, AudioReviewError, CATEGORIES


class AudioReviewValidatorTests(unittest.TestCase):
    def make_fixture(self, root: Path):
        video = root / "final.mp4"
        video.write_bytes(b"synthetic-final-video")
        review = {
            "project_id": "project-1",
            "video_asset_id": "final-video-1",
            "video_file_name": video.name,
            "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
            "audio_stream_ordinal": 0,
            "reviewer_ref": "reviewer-test",
            "reviewed_at_utc": "2026-12-10T00:00:00Z",
            "playback_completed": True,
            "reviewed_duration_seconds": 12.0,
            "playback_method": "Headphones; full-duration playback at normal speed.",
            "assessments": {category: {"status": "PASS"} for category in CATEGORIES},
        }
        review_path = root / "audio-review-input.json"
        review_path.write_text(json.dumps(review), encoding="utf-8")
        return video, review_path, review

    @patch("tools.audio_review_validator.probe_media")
    def test_complete_review_bound_to_exact_video_passes(self, probe):
        probe.return_value = {"duration_seconds": 12.0, "audio": {"codec": "aac"}}
        with tempfile.TemporaryDirectory() as directory:
            video, review_path, _ = self.make_fixture(Path(directory))
            report = validate_audio_review(video, review_path)
            self.assertEqual(report["status"], "PASS")
            self.assertEqual(report["assessment_count"], 10)
            self.assertEqual(report["video_sha256"], hashlib.sha256(video.read_bytes()).hexdigest())
            self.assertEqual(report["category_summary"]["music_balance"]["PASS"], 1)

    @patch("tools.audio_review_validator.probe_media")
    def test_video_byte_change_invalidates_review(self, probe):
        probe.return_value = {"duration_seconds": 12.0, "audio": {"codec": "aac"}}
        with tempfile.TemporaryDirectory() as directory:
            video, review_path, _ = self.make_fixture(Path(directory))
            video.write_bytes(b"changed-final-video")
            with self.assertRaisesRegex(AudioReviewError, "SHA-256"):
                validate_audio_review(video, review_path)

    @patch("tools.audio_review_validator.probe_media")
    def test_incomplete_playback_is_rejected(self, probe):
        probe.return_value = {"duration_seconds": 12.0, "audio": {"codec": "aac"}}
        with tempfile.TemporaryDirectory() as directory:
            video, review_path, review = self.make_fixture(Path(directory))
            review["playback_completed"] = False
            review_path.write_text(json.dumps(review), encoding="utf-8")
            with self.assertRaisesRegex(AudioReviewError, "schema validation failed"):
                validate_audio_review(video, review_path)

    @patch("tools.audio_review_validator.probe_media")
    def test_duration_mismatch_is_rejected(self, probe):
        probe.return_value = {"duration_seconds": 12.0, "audio": {"codec": "aac"}}
        with tempfile.TemporaryDirectory() as directory:
            video, review_path, review = self.make_fixture(Path(directory))
            review["reviewed_duration_seconds"] = 5.0
            review_path.write_text(json.dumps(review), encoding="utf-8")
            with self.assertRaisesRegex(AudioReviewError, "duration differs"):
                validate_audio_review(video, review_path)

    @patch("tools.audio_review_validator.probe_media")
    def test_nonpass_assessment_propagates_to_report(self, probe):
        probe.return_value = {"duration_seconds": 12.0, "audio": {"codec": "aac"}}
        with tempfile.TemporaryDirectory() as directory:
            video, review_path, review = self.make_fixture(Path(directory))
            review["assessments"]["music_balance"] = {
                "status": "FAIL", "notes": "Music masks dialogue during the final scene."
            }
            review_path.write_text(json.dumps(review), encoding="utf-8")
            report = validate_audio_review(video, review_path)
            self.assertEqual(report["status"], "FAIL")
            self.assertEqual(report["failed_assessments"][0]["category"], "music_balance")

    @patch("tools.audio_review_validator.probe_media")
    def test_only_first_audio_stream_is_currently_supported(self, probe):
        probe.return_value = {"duration_seconds": 12.0, "audio": {"codec": "aac"}}
        with tempfile.TemporaryDirectory() as directory:
            video, review_path, review = self.make_fixture(Path(directory))
            review["audio_stream_ordinal"] = 1
            review_path.write_text(json.dumps(review), encoding="utf-8")
            with self.assertRaisesRegex(AudioReviewError, "first audio stream"):
                validate_audio_review(video, review_path)


if __name__ == "__main__":
    unittest.main()
