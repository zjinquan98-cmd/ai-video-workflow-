"""Tests for hash-addressed media archiving; ffprobe is mocked in unit tests."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.media_archive import MediaArchiveError, archive_video


class MediaArchiveTests(unittest.TestCase):
    def fake_probe(self, path):
        return {"duration_seconds": 2.0, "video": {"width": 640, "height": 360},
                "audio": {"codec": "aac"}}

    def test_archive_copies_original_bytes_and_writes_hash_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "generated.mp4"
            source.write_bytes(b"synthetic-video-bytes")
            with patch("tools.media_archive.probe", side_effect=self.fake_probe):
                result = archive_video(source, root / "archive", "project-1", "shot-01",
                                       "muse", "external-task-7")
            archived = Path(result["video_path"])
            self.assertEqual(archived.read_bytes(), source.read_bytes())
            self.assertEqual(result["sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
            manifest = Path(result["manifest_path"]).read_text(encoding="utf-8")
            self.assertIn('"reencoded": false', manifest)
            self.assertIn('"provider_task_id": "external-task-7"', manifest)

    def test_archive_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "generated.mp4"
            source.write_bytes(b"video")
            with patch("tools.media_archive.probe", side_effect=self.fake_probe):
                archive_video(source, root / "archive", "p1", "s1", "muse")
                with self.assertRaisesRegex(MediaArchiveError, "already contains"):
                    archive_video(source, root / "archive", "p1", "s1", "muse")

    def test_archive_rejects_unsafe_ids_and_unknown_extension(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "generated.mp4"
            source.write_bytes(b"video")
            with self.assertRaisesRegex(MediaArchiveError, "safe filesystem"):
                archive_video(source, root / "archive", "../p1", "s1", "muse")
            unknown = root / "generated.avi"
            unknown.write_bytes(b"video")
            with self.assertRaisesRegex(MediaArchiveError, "extension"):
                archive_video(unknown, root / "archive", "p1", "s1", "muse")


if __name__ == "__main__":
    unittest.main()
