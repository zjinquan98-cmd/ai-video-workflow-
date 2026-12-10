import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.temporal_review import (
    TemporalReviewError,
    build_temporal_evidence,
    validate_temporal_review,
    verify_temporal_evidence,
    CATEGORIES,
)


class TemporalReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.archive = self.root / "archive"
        self.archive.mkdir()
        self.video = self.root / "final.mp4"
        self.video.write_bytes(b"final-video")
        self.timeline = {
            "project_id": "p1", "timeline_id": "tl1", "timeline_version": "1",
            "timebase": {"unit": "seconds"},
            "tracks": [{
                "track_id": "v1", "track_type": "video",
                "clips": [{
                    "clip_id": "clip01", "shot_id": "shot01",
                    "source_asset_id": "asset01", "source_asset_version": "1",
                    "source_in": 0, "source_out": 5,
                    "timeline_start": 0, "timeline_end": 5,
                }],
            }],
        }
        self.timeline_path = self.root / "timeline.json"
        self.timeline_path.write_text(json.dumps(self.timeline), encoding="utf-8")
        self.output = self.root / "temporal"
        self.source_hash = hashlib.sha256(b"source").hexdigest()

    def tearDown(self):
        self.temp.cleanup()

    def fake_verify_assets(self, timeline, archive):
        return {"status": "PASS", "clips": [{
            "clip_id": "clip01", "shot_id": "shot01", "asset_id": "asset01",
            "asset_version": "1", "sha256": self.source_hash,
            "source_in_seconds": 0, "source_out_seconds": 5,
        }]}

    def fake_extract(self, video, timestamp, output):
        output.write_bytes(f"{video.name}:{timestamp:.6f}".encode())

    def fake_probe_frame(self, path):
        return {"width": 160, "height": 90}

    def _patches(self):
        return (
            patch("tools.temporal_review.verify_timeline_assets", side_effect=self.fake_verify_assets),
            patch("tools.temporal_review.probe_video", return_value={"duration_seconds": 5.0}),
            patch("tools.temporal_review.extract_frame", side_effect=self.fake_extract),
            patch("tools.temporal_review.probe_frame", side_effect=self.fake_probe_frame),
        )

    def _build(self):
        with self._patches()[0], self._patches()[1], self._patches()[2], self._patches()[3]:
            return build_temporal_evidence(self.video, self.timeline_path, self.archive, self.output)

    def _review(self, manifest):
        review = {
            "project_id": manifest["project_id"],
            "timeline_id": manifest["timeline_id"],
            "timeline_version": manifest["timeline_version"],
            "timeline_sha256": manifest["timeline_sha256"],
            "video_sha256": manifest["video_sha256"],
            "manifest_sha256": hashlib.sha256(
                (self.output / "temporal-review-manifest.json").read_bytes()
            ).hexdigest(),
            "reviewer_ref": "human-reviewer",
            "reviewed_at_utc": "2026-12-10T00:00:00+00:00",
            "assessments": [{
                "clip_id": sequence["clip_id"],
                "shot_id": sequence["shot_id"],
                "sequence_sha256": sequence["sequence_sha256"],
                "categories": {category: {"status": "PASS"} for category in CATEGORIES},
            } for sequence in manifest["sequences"]],
        }
        path = self.output / "temporal-review-input.json"
        path.write_text(json.dumps(review), encoding="utf-8")
        return path

    def test_builds_five_ordered_frames_per_clip_and_html(self):
        manifest = self._build()
        self.assertEqual(manifest["clip_count"], 1)
        self.assertEqual(manifest["frame_count"], 5)
        self.assertEqual(manifest["temporal_sample_count"], 10)
        self.assertEqual(manifest["cut_boundary_frame_count"], 0)
        self.assertEqual(
            [frame["timestamp_seconds"] for frame in manifest["sequences"][0]["frames"]],
            [0.5, 1.5, 2.5, 3.5, 4.5],
        )
        self.assertTrue((self.output / "temporal-review.html").is_file())
        self.assertEqual(len(manifest["review_html"]["sha256"]), 64)

    def test_valid_human_temporal_review_passes(self):
        manifest = self._build()
        review_path = self._review(manifest)
        with self._patches()[3]:
            report = validate_temporal_review(
                self.output / "temporal-review-manifest.json", review_path
            )
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["assessment_count"], 1)
        self.assertEqual(report["category_summary"]["motion_coherence"]["PASS"], 1)

    def test_review_cannot_skip_a_clip(self):
        manifest = self._build()
        review_path = self._review(manifest)
        review = json.loads(review_path.read_text())
        review["assessments"] = []
        review_path.write_text(json.dumps(review), encoding="utf-8")
        with self._patches()[3]:
            with self.assertRaisesRegex(TemporalReviewError, "cover every clip exactly once"):
                validate_temporal_review(
                    self.output / "temporal-review-manifest.json", review_path
                )

    def test_non_pass_review_requires_explanation(self):
        manifest = self._build()
        review_path = self._review(manifest)
        review = json.loads(review_path.read_text())
        review["assessments"][0]["categories"]["motion_coherence"] = {"status": "FAIL"}
        review_path.write_text(json.dumps(review), encoding="utf-8")
        with self._patches()[3]:
            with self.assertRaisesRegex(TemporalReviewError, "contract invalid"):
                validate_temporal_review(
                    self.output / "temporal-review-manifest.json", review_path
                )

    def test_release_rebuilds_temporal_evidence_and_blocks_tampered_frame(self):
        manifest = self._build()
        with self._patches()[0], self._patches()[1], self._patches()[2], self._patches()[3]:
            verified = verify_temporal_evidence(
                self.output / "temporal-review-manifest.json",
                self.video, self.timeline_path, self.archive,
            )
        self.assertEqual(verified["status"], "PASS")
        frame_path = self.output / manifest["sequences"][0]["frames"][0]["image_file"]
        frame_path.write_bytes(b"tampered")
        with self._patches()[0], self._patches()[1], self._patches()[2], self._patches()[3]:
            with self.assertRaisesRegex(TemporalReviewError, "bytes changed"):
                verify_temporal_evidence(
                    self.output / "temporal-review-manifest.json",
                    self.video, self.timeline_path, self.archive,
                )



    def test_dense_sampling_adds_high_density_frames_around_adjacent_cut(self):
        self.timeline["tracks"][0]["clips"] = [
            {
                "clip_id": "clip01", "shot_id": "shot01",
                "source_asset_id": "asset01", "source_asset_version": "1",
                "source_in": 0, "source_out": 2.5,
                "timeline_start": 0, "timeline_end": 2.5,
            },
            {
                "clip_id": "clip02", "shot_id": "shot02",
                "source_asset_id": "asset02", "source_asset_version": "1",
                "source_in": 0, "source_out": 2.5,
                "timeline_start": 2.5, "timeline_end": 5,
            },
        ]
        self.timeline_path.write_text(json.dumps(self.timeline), encoding="utf-8")
        source_report = {"status": "PASS", "clips": [
            {"clip_id": "clip01", "shot_id": "shot01", "asset_id": "asset01",
             "asset_version": "1", "sha256": self.source_hash},
            {"clip_id": "clip02", "shot_id": "shot02", "asset_id": "asset02",
             "asset_version": "1", "sha256": self.source_hash},
        ]}
        with patch("tools.temporal_review.verify_timeline_assets", return_value=source_report), \
             patch("tools.temporal_review.probe_video", return_value={"duration_seconds": 5.0}), \
             patch("tools.temporal_review.extract_frame", side_effect=self.fake_extract), \
             patch("tools.temporal_review.probe_frame", side_effect=self.fake_probe_frame):
            manifest = build_temporal_evidence(
                self.video, self.timeline_path, self.archive, self.output
            )
        self.assertEqual(manifest["clip_count"], 2)
        self.assertEqual(manifest["cut_boundary_frame_count"], 11)
        self.assertEqual(len(manifest["cut_boundaries"]), 1)
        boundary = manifest["cut_boundaries"][0]
        self.assertEqual(boundary["boundary_id"], "clip01_to_clip02")
        self.assertEqual(boundary["frame_count"], 11)
        boundary_samples = [
            item for item in manifest["temporal_samples"]
            if item["purpose"] == "cut_boundary"
        ]
        self.assertEqual(
            [item["timestamp_seconds"] for item in boundary_samples],
            [2.0, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9, 3.0],
        )
        self.assertEqual(boundary_samples[4]["clip_id"], "clip01")
        self.assertEqual(boundary_samples[5]["clip_id"], "clip02")

    def test_release_revalidation_blocks_tampered_dense_motion_frame(self):
        manifest = self._build()
        dense_frame = self.output / manifest["temporal_samples"][0]["image_file"]
        dense_frame.write_bytes(b"tampered-temporal-frame")
        with self._patches()[0], self._patches()[1], self._patches()[2], self._patches()[3]:
            with self.assertRaisesRegex(TemporalReviewError, "bytes changed"):
                verify_temporal_evidence(
                    self.output / "temporal-review-manifest.json",
                    self.video, self.timeline_path, self.archive,
                )


    def test_rejects_cut_boundary_window_smaller_than_sampling_interval(self):
        with self._patches()[0], self._patches()[1], self._patches()[2], self._patches()[3]:
            with self.assertRaisesRegex(TemporalReviewError, "at least one boundary sampling interval"):
                build_temporal_evidence(
                    self.video, self.timeline_path, self.archive, self.output,
                    motion_interval_seconds=0.5,
                    boundary_window_seconds=0.05,
                    boundary_interval_seconds=0.1,
                )

if __name__ == "__main__":
    unittest.main()
