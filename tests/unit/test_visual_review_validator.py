"""Tests for reviewer visual review evidence validation."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.visual_review_validator import validate_visual_review, CATEGORIES


class VisualReviewValidatorTests(unittest.TestCase):
    def make_fixture(self, root: Path):
        image = root / "frame01.jpg"
        image.write_bytes(b"synthetic-frame-evidence")
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        manifest = {
            "manifest_version":"1.0.0","project_id":"p1","video_asset_id":"v1",
            "video_file_name":"render.mp4","video_sha256":"b"*64,"generated_at_utc":"2026-12-10T00:00:00+00:00",
            "media":{"tool_versions":{"ffmpeg":"ffmpeg test","ffprobe":"ffprobe test"},
                     "container_format":"mp4","duration_seconds":2.0,
                     "codec":"h264","width":160,"height":120,"frame_rate":"25/1","time_base":"1/1"},
            "sample_count":1,"samples":[{
                "sample_id":"s01","shot_id":"shot01","timestamp_seconds":1.0,
                "purpose":"visual_event","image_file":"frame01.jpg","sha256":digest,
                "file_size_bytes":image.stat().st_size,"width":160,"height":120
            }],
            "review_boundary":"test fixture"
        }
        review = {
            "project_id":"p1","video_asset_id":"v1","video_sha256":"b"*64,"reviewer_ref":"reviewer-test",
            "reviewed_at_utc":"2026-12-10T00:00:00+00:00",
            "assessments":[{
                "sample_id":"s01","sha256":digest,
                "categories":{category:{"status":"PASS"} for category in CATEGORIES}
            }]
        }
        manifest_path = root / "manifest.json"
        review_path = root / "review.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        review_path.write_text(json.dumps(review), encoding="utf-8")
        return manifest_path, review_path, manifest, review

    def test_complete_review_with_matching_hashes_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest_path, review_path, _, _ = self.make_fixture(Path(directory))
            report = validate_visual_review(manifest_path, review_path)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["sample_count"], 1)
        self.assertEqual(report["video_sha256"], "b"*64)
        self.assertEqual(report["category_summary"]["wardrobe"]["PASS"], 1)

    def test_missing_frame_assessment_blocks_review(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest_path, review_path, _, review = self.make_fixture(Path(directory))
            review["assessments"] = []
            review_path.write_text(json.dumps(review), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "schema validation failed"):
                validate_visual_review(manifest_path, review_path)

    def test_video_hash_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest_path, review_path, _, review = self.make_fixture(Path(directory))
            review["video_sha256"] = "c" * 64
            review_path.write_text(json.dumps(review), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "video_sha256 mismatch"):
                validate_visual_review(manifest_path, review_path)

    def test_frame_hash_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest_path, review_path, _, review = self.make_fixture(Path(directory))
            review["assessments"][0]["sha256"] = "0" * 64
            review_path.write_text(json.dumps(review), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                validate_visual_review(manifest_path, review_path)

    def test_not_applicable_category_requires_reason_and_does_not_block_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest_path, review_path, _, review = self.make_fixture(Path(directory))
            review["assessments"][0]["categories"]["character_identity"] = {
                "status": "NOT APPLICABLE", "notes": "No human characters appear in this frame."
            }
            review_path.write_text(json.dumps(review), encoding="utf-8")
            report = validate_visual_review(manifest_path, review_path)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["category_summary"]["character_identity"]["NOT APPLICABLE"], 1)
        self.assertEqual(report["category_summary"]["character_identity"]["PASS"], 0)

    def test_all_categories_not_applicable_is_blocked_not_vacuous_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest_path, review_path, _, review = self.make_fixture(Path(directory))
            review["assessments"][0]["categories"] = {
                category: {
                    "status": "NOT APPLICABLE",
                    "notes": "This category does not apply to the reviewed frame.",
                }
                for category in CATEGORIES
            }
            review_path.write_text(json.dumps(review), encoding="utf-8")
            report = validate_visual_review(manifest_path, review_path)
        self.assertEqual(report["status"], "BLOCKED")
        for category in CATEGORIES:
            self.assertEqual(report["category_summary"][category]["NOT APPLICABLE"], 1)

    def test_not_applicable_category_without_reason_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest_path, review_path, _, review = self.make_fixture(Path(directory))
            review["assessments"][0]["categories"]["eyeline"] = {"status": "NOT APPLICABLE"}
            review_path.write_text(json.dumps(review), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "schema validation failed"):
                validate_visual_review(manifest_path, review_path)

    def test_failed_visual_category_produces_fail_status(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest_path, review_path, _, review = self.make_fixture(Path(directory))
            review["assessments"][0]["categories"]["wardrobe"] = {
                "status":"FAIL","notes":"Jacket color differs from approved continuity reference."
            }
            review_path.write_text(json.dumps(review), encoding="utf-8")
            report = validate_visual_review(manifest_path, review_path)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["failed_assessments"][0]["category"], "wardrobe")

    def test_supplied_manifest_and_review_bytes_are_the_hashed_bytes(self):
        import hashlib

        with tempfile.TemporaryDirectory() as directory:
            manifest_path, review_path, _, _ = self.make_fixture(Path(directory))
            manifest_bytes = manifest_path.read_bytes()
            review_bytes = review_path.read_bytes()
            manifest_path.write_text('{"changed": true}', encoding="utf-8")
            review_path.write_text('{"changed": true}', encoding="utf-8")
            report = validate_visual_review(
                manifest_path, review_path,
                manifest_bytes=manifest_bytes, review_bytes=review_bytes,
            )
        self.assertEqual(report["frame_manifest_sha256"], hashlib.sha256(manifest_bytes).hexdigest())
        self.assertEqual(report["review_input_sha256"], hashlib.sha256(review_bytes).hexdigest())
        self.assertEqual(report["status"], "PASS")

    def test_manifest_image_bytes_are_verified_not_just_declared_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest_path, review_path, _, _ = self.make_fixture(Path(directory))
            (Path(directory) / "frame01.jpg").write_bytes(b"tampered-frame")
            with self.assertRaisesRegex(ValueError, "on-disk frame hash mismatch"):
                validate_visual_review(manifest_path, review_path)


if __name__ == "__main__":
    unittest.main()
