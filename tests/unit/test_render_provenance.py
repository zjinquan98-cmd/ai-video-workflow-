import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.render_provenance import (
    RenderProvenanceError,
    create_render_receipt,
    verify_render_receipt,
)


class RenderProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.archive = self.root / "archive"
        self.asset_dir = self.archive / "p1" / "shot01" / "assets" / "asset01"
        self.asset_dir.mkdir(parents=True)
        self.source = self.asset_dir / "source.mp4"
        self.source.write_bytes(b"source-video-bytes")
        self.source_hash = hashlib.sha256(self.source.read_bytes()).hexdigest()
        manifest = {
            "manifest_version": "1.0.0", "project_id": "p1", "shot_id": "shot01",
            "asset_id": "asset01", "asset_version": "1", "asset_role": "render",
            "parent_asset_id": None, "parent_asset_sha256": None, "platform": "muse",
            "provider_task_id": None, "archived_at_utc": "2026-12-10T00:00:00+00:00",
            "file_name": "source.mp4", "size_bytes": self.source.stat().st_size,
            "sha256": self.source_hash, "media": {"duration_seconds": 5.0},
            "source_file_name": "source.mp4", "reencoded": False,
        }
        (self.asset_dir / "media-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        self.timeline = {
            "project_id": "p1", "timeline_id": "tl1", "timeline_version": "3",
            "timebase": {"unit": "seconds"},
            "delivery": {
                "container": "mp4", "video_codec": "h264", "resolution": "1280x720",
                "frame_rate_fps": 24, "audio_codec": "aac",
                "audio_sample_rate_hz": 48000, "channel_count": 2,
            },
            "tracks": [{"track_id": "v1", "track_type": "video", "clips": [{
                "clip_id": "c1", "shot_id": "shot01", "source_asset_id": "asset01",
                "source_asset_version": "1", "source_in": 0, "source_out": 5,
                "timeline_start": 0, "timeline_end": 5,
            }]}],
        }
        self.timeline_path = self.root / "timeline.json"
        self.timeline_path.write_text(json.dumps(self.timeline), encoding="utf-8")
        self.video = self.root / "final.mp4"
        self.video.write_bytes(b"rendered-final-video")

    def tearDown(self):
        self.temp.cleanup()

    def _probe_source(self, path):
        return {"duration_seconds": 5.0, "video": {"width": 1280, "height": 720}}

    def _probe_final(self, path):
        return {
            "duration_seconds": 5.0, "container_format": "mov,mp4,m4a,3gp,3g2,mj2",
            "video": {"codec": "h264", "width": 1280, "height": 720, "frame_rate": "24/1"},
            "audio": {"codec": "aac", "sample_rate_hz": 48000, "channel_count": 2},
        }

    def _create(self):
        with patch("tools.timeline_asset_provenance.probe", side_effect=self._probe_source), patch(
            "tools.render_provenance.probe", side_effect=self._probe_final
        ):
            return create_render_receipt(
                self.video, self.timeline_path, self.archive, "SyntheticRenderer", "1.0"
            )

    def test_receipt_binds_exact_final_timeline_and_source_hashes(self):
        receipt = self._create()
        with patch("tools.timeline_asset_provenance.probe", side_effect=self._probe_source), patch(
            "tools.render_provenance.probe", side_effect=self._probe_final
        ):
            result = verify_render_receipt(receipt, self.video, self.timeline_path, self.archive)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["verified_source_clip_count"], 1)
        self.assertEqual(receipt["rendered_video"]["sha256"], hashlib.sha256(self.video.read_bytes()).hexdigest())
        self.assertEqual(receipt["source_assets"][0]["sha256"], self.source_hash)
        self.assertEqual(receipt["attestation_mode"], "post_render_operator_record")

    def test_blocks_final_video_replacement_after_receipt(self):
        receipt = self._create()
        self.video.write_bytes(b"different-final-video")
        with patch("tools.timeline_asset_provenance.probe", side_effect=self._probe_source), patch(
            "tools.render_provenance.probe", side_effect=self._probe_final
        ):
            with self.assertRaisesRegex(RenderProvenanceError, "final video identity"):
                verify_render_receipt(receipt, self.video, self.timeline_path, self.archive)

    def test_blocks_timeline_change_after_receipt(self):
        receipt = self._create()
        self.timeline["timeline_version"] = "4"
        self.timeline_path.write_text(json.dumps(self.timeline), encoding="utf-8")
        with patch("tools.timeline_asset_provenance.probe", side_effect=self._probe_source), patch(
            "tools.render_provenance.probe", side_effect=self._probe_final
        ):
            with self.assertRaisesRegex(RenderProvenanceError, "timeline identity"):
                verify_render_receipt(receipt, self.video, self.timeline_path, self.archive)

    def test_blocks_source_asset_change_after_receipt(self):
        receipt = self._create()
        self.source.write_bytes(b"X" * self.source.stat().st_size)
        with patch("tools.timeline_asset_provenance.probe", side_effect=self._probe_source), patch(
            "tools.render_provenance.probe", side_effect=self._probe_final
        ):
            with self.assertRaisesRegex(RenderProvenanceError, "SHA-256"):
                verify_render_receipt(receipt, self.video, self.timeline_path, self.archive)

    def test_blocks_receipt_duration_mismatch(self):
        receipt = self._create()
        receipt["rendered_video"]["duration_seconds"] = 4.0
        with patch("tools.timeline_asset_provenance.probe", side_effect=self._probe_source), patch(
            "tools.render_provenance.probe", side_effect=self._probe_final
        ):
            with self.assertRaisesRegex(RenderProvenanceError, "duration"):
                verify_render_receipt(receipt, self.video, self.timeline_path, self.archive)



    def test_blocks_render_when_video_codec_does_not_match_approved_delivery(self):
        with patch("tools.timeline_asset_provenance.probe", side_effect=self._probe_source), patch(
            "tools.render_provenance.probe", return_value={
                "duration_seconds": 5.0, "container_format": "mp4",
                "video": {"codec": "hevc", "width": 1280, "height": 720, "frame_rate": "24/1"},
                "audio": {"codec": "aac", "sample_rate_hz": 48000, "channel_count": 2},
            }
        ):
            with self.assertRaisesRegex(RenderProvenanceError, "video_codec"):
                create_render_receipt(self.video, self.timeline_path, self.archive, "Renderer", "1")

    def test_blocks_render_when_resolution_does_not_match_approved_delivery(self):
        with patch("tools.timeline_asset_provenance.probe", side_effect=self._probe_source), patch(
            "tools.render_provenance.probe", return_value={
                "duration_seconds": 5.0, "container_format": "mp4",
                "video": {"codec": "h264", "width": 640, "height": 360, "frame_rate": "24/1"},
                "audio": {"codec": "aac", "sample_rate_hz": 48000, "channel_count": 2},
            }
        ):
            with self.assertRaisesRegex(RenderProvenanceError, "resolution"):
                create_render_receipt(self.video, self.timeline_path, self.archive, "Renderer", "1")

    def test_blocks_render_when_audio_profile_does_not_match_approved_delivery(self):
        with patch("tools.timeline_asset_provenance.probe", side_effect=self._probe_source), patch(
            "tools.render_provenance.probe", return_value={
                "duration_seconds": 5.0, "container_format": "mp4",
                "video": {"codec": "h264", "width": 1280, "height": 720, "frame_rate": "24/1"},
                "audio": None,
            }
        ):
            with self.assertRaisesRegex(RenderProvenanceError, "audio_codec"):
                create_render_receipt(self.video, self.timeline_path, self.archive, "Renderer", "1")

    def test_blocks_render_without_approved_delivery_profile(self):
        self.timeline.pop("delivery")
        self.timeline_path.write_text(json.dumps(self.timeline), encoding="utf-8")
        with patch("tools.timeline_asset_provenance.probe", side_effect=self._probe_source), patch(
            "tools.render_provenance.probe", side_effect=self._probe_final
        ):
            with self.assertRaisesRegex(RenderProvenanceError, "delivery profile"):
                create_render_receipt(self.video, self.timeline_path, self.archive, "Renderer", "1")

if __name__ == "__main__":
    unittest.main()
