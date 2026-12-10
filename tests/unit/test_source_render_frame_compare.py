import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.source_render_frame_compare import (
    SourceRenderComparisonError, build_source_render_comparison, verify_source_render_comparison,
)


class SourceRenderFrameCompareTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.archive = self.root / "archive"
        self.asset_dir = self.archive / "p1" / "shot01" / "assets" / "asset01"
        self.asset_dir.mkdir(parents=True)
        self.source = self.asset_dir / "source.mp4"
        self.source.write_bytes(b"source-media-bytes")
        self.video = self.root / "final.mp4"
        self.video.write_bytes(b"rendered-media-bytes")
        self.timeline = {
            "project_id": "p1", "timeline_id": "tl1", "timeline_version": "1",
            "timebase": {"unit": "seconds"},
            "tracks": [{
                "track_id": "v1", "track_type": "video",
                "clips": [{
                    "clip_id": "clip01", "shot_id": "shot01",
                    "source_asset_id": "asset01", "source_asset_version": "1",
                    "source_in": 2, "source_out": 7,
                    "timeline_start": 10, "timeline_end": 15,
                }],
            }],
        }
        self.timeline_path = self.root / "timeline.json"
        self.timeline_path.write_text(json.dumps(self.timeline), encoding="utf-8")
        self.source_hash = hashlib.sha256(self.source.read_bytes()).hexdigest()
        (self.asset_dir / "media-manifest.json").write_text(json.dumps({
            "file_name": "source.mp4", "sha256": self.source_hash,
        }), encoding="utf-8")
        self.output = self.root / "pairs"

    def tearDown(self):
        self.temp.cleanup()

    def fake_extract(self, video_path, timestamp, output_path):
        output_path.write_bytes(f"{video_path.name}:{timestamp:.3f}".encode())

    def fake_probe_frame(self, frame_path):
        return {"width": 160, "height": 90}

    def fake_verify(self, timeline, archive):
        return {
            "status": "PASS",
            "clips": [{
                "clip_id": "clip01", "shot_id": "shot01",
                "asset_id": "asset01", "asset_version": "1",
                "sha256": self.source_hash,
                "source_in_seconds": 2, "source_out_seconds": 7,
            }],
        }

    def test_builds_three_source_render_frame_pairs_with_distinct_timebases(self):
        with patch("tools.source_render_frame_compare.verify_timeline_assets", side_effect=self.fake_verify), \
             patch("tools.source_render_frame_compare.extract_frame", side_effect=self.fake_extract), \
             patch("tools.source_render_frame_compare.probe_frame", side_effect=self.fake_probe_frame):
            manifest = build_source_render_comparison(
                self.video, self.timeline_path, self.archive, self.output
            )
        self.assertEqual(manifest["source_clip_count"], 1)
        self.assertEqual(manifest["pair_count"], 3)
        self.assertEqual(
            [item["source_timestamp_seconds"] for item in manifest["pairs"]],
            [2.25, 4.5, 6.75],
        )
        self.assertEqual(
            [item["render_timestamp_seconds"] for item in manifest["pairs"]],
            [10.25, 12.5, 14.75],
        )
        self.assertTrue((self.output / "source-render-frame-comparison.html").is_file())
        self.assertTrue((self.output / "source-render-frame-comparison.json").is_file())
        self.assertEqual(manifest["pairs"][1]["source_asset_sha256"], self.source_hash)

    def test_blocks_if_archived_source_bytes_change_after_provenance_check(self):
        def verify_then_change(timeline, archive):
            result = self.fake_verify(timeline, archive)
            self.source.write_bytes(b"tampered-source-media")
            return result
        with patch("tools.source_render_frame_compare.verify_timeline_assets", side_effect=verify_then_change):
            with self.assertRaisesRegex(SourceRenderComparisonError, "changed after provenance"):
                build_source_render_comparison(
                    self.video, self.timeline_path, self.archive, self.output
                )

    def test_blocks_unsafe_clip_id(self):
        self.timeline["tracks"][0]["clips"][0]["clip_id"] = "../escape"
        self.timeline_path.write_text(json.dumps(self.timeline), encoding="utf-8")
        with patch("tools.source_render_frame_compare.verify_timeline_assets", side_effect=self.fake_verify):
            with self.assertRaisesRegex(SourceRenderComparisonError, "unsafe"):
                build_source_render_comparison(
                    self.video, self.timeline_path, self.archive, self.output
                )

    def test_refuses_existing_output_directory(self):
        self.output.mkdir()
        with self.assertRaisesRegex(SourceRenderComparisonError, "must not already exist"):
            build_source_render_comparison(
                self.video, self.timeline_path, self.archive, self.output
            )



    def test_revalidates_existing_pairs_and_rebuilds_against_current_media(self):
        patches = (
            patch("tools.source_render_frame_compare.verify_timeline_assets", side_effect=self.fake_verify),
            patch("tools.source_render_frame_compare.extract_frame", side_effect=self.fake_extract),
            patch("tools.source_render_frame_compare.probe_frame", side_effect=self.fake_probe_frame),
        )
        with patches[0], patches[1], patches[2]:
            manifest = build_source_render_comparison(
                self.video, self.timeline_path, self.archive, self.output
            )
        with patches[0], patches[1], patches[2]:
            verified = verify_source_render_comparison(
                self.output / "source-render-frame-comparison.json",
                self.video, self.timeline_path, self.archive,
            )
        self.assertEqual(verified["status"], "PASS")
        self.assertEqual(verified["pair_count"], 3)
        self.assertEqual(verified["video_sha256"], manifest["rendered_video_sha256"])

    def test_blocks_tampered_pair_frame_bytes(self):
        patches = (
            patch("tools.source_render_frame_compare.verify_timeline_assets", side_effect=self.fake_verify),
            patch("tools.source_render_frame_compare.extract_frame", side_effect=self.fake_extract),
            patch("tools.source_render_frame_compare.probe_frame", side_effect=self.fake_probe_frame),
        )
        with patches[0], patches[1], patches[2]:
            manifest = build_source_render_comparison(
                self.video, self.timeline_path, self.archive, self.output
            )
        frame_path = self.output / manifest["pairs"][0]["source_frame"]["image_file"]
        frame_path.write_bytes(b"tampered")
        with patches[0], patches[1], patches[2]:
            with self.assertRaisesRegex(SourceRenderComparisonError, "bytes changed"):
                verify_source_render_comparison(
                    self.output / "source-render-frame-comparison.json",
                    self.video, self.timeline_path, self.archive,
                )

    def test_blocks_tampered_html_review_artifact(self):
        patches = (
            patch("tools.source_render_frame_compare.verify_timeline_assets", side_effect=self.fake_verify),
            patch("tools.source_render_frame_compare.extract_frame", side_effect=self.fake_extract),
            patch("tools.source_render_frame_compare.probe_frame", side_effect=self.fake_probe_frame),
        )
        with patches[0], patches[1], patches[2]:
            build_source_render_comparison(
                self.video, self.timeline_path, self.archive, self.output
            )
        html_path = self.output / "source-render-frame-comparison.html"
        html_path.write_text("modified", encoding="utf-8")
        with patches[0], patches[1], patches[2]:
            with self.assertRaisesRegex(SourceRenderComparisonError, "HTML review artifact changed"):
                verify_source_render_comparison(
                    self.output / "source-render-frame-comparison.json",
                    self.video, self.timeline_path, self.archive,
                )


    def test_release_rebuild_verifies_every_paired_frame_hash(self):
        with patch("tools.source_render_frame_compare.verify_timeline_assets", side_effect=self.fake_verify), \
             patch("tools.source_render_frame_compare.extract_frame", side_effect=self.fake_extract), \
             patch("tools.source_render_frame_compare.probe_frame", side_effect=self.fake_probe_frame):
            manifest = build_source_render_comparison(
                self.video, self.timeline_path, self.archive, self.output
            )
            manifest_path = self.output / "source-render-frame-comparison.json"
            verified = verify_source_render_comparison(
                manifest_path, self.video, self.timeline_path, self.archive
            )
        self.assertEqual(verified["status"], "PASS")
        self.assertEqual(verified["pair_count"], manifest["pair_count"])

    def test_release_revalidation_blocks_modified_pair_frame_hash(self):
        with patch("tools.source_render_frame_compare.verify_timeline_assets", side_effect=self.fake_verify), \
             patch("tools.source_render_frame_compare.extract_frame", side_effect=self.fake_extract), \
             patch("tools.source_render_frame_compare.probe_frame", side_effect=self.fake_probe_frame):
            build_source_render_comparison(
                self.video, self.timeline_path, self.archive, self.output
            )
            manifest_path = self.output / "source-render-frame-comparison.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["pairs"][0]["source_frame"]["sha256"] = "0" * 64
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(SourceRenderComparisonError, "paired frame bytes changed"):
                verify_source_render_comparison(
                    manifest_path, self.video, self.timeline_path, self.archive
                )

if __name__ == "__main__":
    unittest.main()
