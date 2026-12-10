"""Tests for real-MP4 M06 export evidence generation."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.m06_export_evidence import (
    M06ExportEvidenceError,
    build_m06_export_evidence,
    _write_json_new,
)


MEDIA = {
    "container_format": "mov,mp4,m4a,3gp,3g2,mj2",
    "duration_seconds": 5.0,
    "video": {
        "codec": "h264",
        "width": 1920,
        "height": 1080,
        "frame_rate": "30/1",
    },
    "audio": {"codec": "aac", "sample_rate_hz": 48000, "channel_count": 2},
}


class M06ExportEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.video = self.workspace / "delivery.mp4"
        self.video.write_bytes(b"real-media-bytes-for-hash-test")

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, media=MEDIA):
        with patch("tools.m06_export_evidence.probe", return_value=media):
            return build_m06_export_evidence(
                self.video, self.workspace, "project-1", "video-final",
                "artifact-edited-video-1",
            )

    def test_builds_schema_valid_hash_bound_m06_artifacts(self):
        edited, manifest = self.build()
        expected_hash = hashlib.sha256(self.video.read_bytes()).hexdigest()
        self.assertEqual(edited["sha256"], expected_hash)
        self.assertEqual(manifest["sha256"], expected_hash)
        self.assertEqual(edited["file_path"], "delivery.mp4")
        self.assertEqual(manifest["edited_video_artifact_id"], "artifact-edited-video-1")
        self.assertEqual(manifest["delivery"]["frame_rate_fps"], 30.0)
        self.assertEqual(manifest["delivery"]["audio_codec"], "aac")

    def test_records_absent_audio_stream_as_none(self):
        media = dict(MEDIA)
        media["audio"] = None
        edited, manifest = self.build(media)
        self.assertEqual(manifest["delivery"]["audio_codec"], "none")
        self.assertEqual(edited["media_type"], "video/mp4")

    def test_rejects_output_path_through_symlinked_parent(self):
        real_dir = self.root / "real-output"
        real_dir.mkdir()
        linked_dir = self.root / "linked-output"
        try:
            linked_dir.symlink_to(real_dir, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("directory symlinks are unavailable on this runner")
        output = linked_dir / "evidence.json"
        with self.assertRaisesRegex(M06ExportEvidenceError, "output path must not traverse symlinks"):
            _write_json_new(output, {"status": "BUILT"})
        self.assertFalse((real_dir / "evidence.json").exists())

    def test_rejects_video_outside_workspace(self):
        outside = self.root / "outside.mp4"
        outside.write_bytes(b"outside")
        with patch("tools.m06_export_evidence.probe", return_value=MEDIA):
            with self.assertRaisesRegex(M06ExportEvidenceError, "inside the declared workspace"):
                build_m06_export_evidence(
                    outside, self.workspace, "project-1", "video-final",
                    "artifact-edited-video-1",
                )

    def test_rejects_symlink_video(self):
        link = self.workspace / "linked.mp4"
        try:
            link.symlink_to(self.video)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks are unavailable on this runner")
        with self.assertRaisesRegex(M06ExportEvidenceError, "must not traverse symlinks"):
            build_m06_export_evidence(
                link, self.workspace, "project-1", "video-final",
                "artifact-edited-video-1",
            )

    def test_rejects_symlinked_parent_directory(self):
        real_dir = self.workspace / "real"
        real_dir.mkdir()
        real_video = real_dir / "delivery.mp4"
        real_video.write_bytes(b"media")
        link_dir = self.workspace / "linked-dir"
        try:
            link_dir.symlink_to(real_dir, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("directory symlinks are unavailable on this runner")
        with patch("tools.m06_export_evidence.probe", return_value=MEDIA):
            with self.assertRaisesRegex(M06ExportEvidenceError, "must not traverse symlinks"):
                build_m06_export_evidence(
                    link_dir / "delivery.mp4", self.workspace, "project-1",
                    "video-final", "artifact-edited-video-1",
                )

    def test_rejects_non_mp4_input(self):
        mov = self.workspace / "delivery.mov"
        mov.write_bytes(b"media")
        with self.assertRaisesRegex(M06ExportEvidenceError, "MP4 files only"):
            build_m06_export_evidence(
                mov, self.workspace, "project-1", "video-final",
                "artifact-edited-video-1",
            )

    def test_rejects_video_modified_during_measurement(self):
        def mutate_during_probe(path):
            path.write_bytes(b"changed-after-initial-hash")
            return MEDIA

        with patch("tools.m06_export_evidence.probe", side_effect=mutate_during_probe):
            with self.assertRaisesRegex(M06ExportEvidenceError, "changed while export evidence"):
                build_m06_export_evidence(
                    self.video, self.workspace, "project-1", "video-final",
                    "artifact-edited-video-1",
                )

    def test_rejects_invalid_frame_rate(self):
        media = dict(MEDIA)
        media["video"] = dict(MEDIA["video"], frame_rate="0/0")
        with patch("tools.m06_export_evidence.probe", return_value=media):
            with self.assertRaisesRegex(M06ExportEvidenceError, "invalid video frame rate"):
                build_m06_export_evidence(
                    self.video, self.workspace, "project-1", "video-final",
                    "artifact-edited-video-1",
                )


if __name__ == "__main__":
    unittest.main()
