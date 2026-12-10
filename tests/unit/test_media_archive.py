"""Tests for hash-addressed media archiving; ffprobe is mocked in unit tests."""
import hashlib
import json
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


    def test_archives_source_and_five_second_derivative_as_distinct_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "ten-second-original.mp4"
            cut = root / "five-second-cut.mp4"
            source.write_bytes(b"original-ten-second-bytes")
            cut.write_bytes(b"edited-five-second-bytes")
            with patch("tools.media_archive.probe", side_effect=self.fake_probe):
                original = archive_video(source, root / "archive", "project-1", "shot-01", "muse")
                derivative = archive_video(
                    cut, root / "archive", "project-1", "shot-01", "muse",
                    asset_id="cut-5s", asset_role="derivative", parent_asset_id="source",
                )
            self.assertTrue(Path(original["video_path"]).is_file())
            self.assertTrue(Path(derivative["video_path"]).is_file())
            self.assertNotEqual(original["sha256"], derivative["sha256"])
            self.assertIn("/shot-01/source.mp4", original["video_path"])
            self.assertIn("/shot-01/assets/cut-5s/source.mp4", derivative["video_path"])
            manifest = json.loads(Path(derivative["manifest_path"]).read_text(encoding="utf-8"))
            self.assertEqual(manifest["asset_id"], "cut-5s")
            self.assertEqual(manifest["asset_role"], "derivative")
            self.assertEqual(manifest["parent_asset_id"], "source")
            self.assertEqual(manifest["parent_asset_sha256"], original["sha256"])

    def test_rejects_source_mutation_between_probe_and_archive_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "generated.mp4"
            source.write_bytes(b"original-video-bytes")

            def mutate_after_probe(path):
                path.write_bytes(b"tampered-video-bytes")
                return self.fake_probe(path)

            with patch("tools.media_archive.probe", side_effect=mutate_after_probe):
                with self.assertRaisesRegex(MediaArchiveError, "changed while it was being probed"):
                    archive_video(source, root / "archive", "project-1", "shot-01", "muse")
            self.assertFalse((root / "archive" / "project-1" / "shot-01" / "source.mp4").exists())

    def test_derivative_requires_existing_parent_with_matching_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cut = root / "five-second-cut.mp4"
            cut.write_bytes(b"cut")
            with patch("tools.media_archive.probe", side_effect=self.fake_probe):
                with self.assertRaisesRegex(MediaArchiveError, "not archived"):
                    archive_video(cut, root / "archive", "project-1", "shot-01", "muse",
                                  asset_id="cut-5s", asset_role="derivative", parent_asset_id="source")

    def test_archive_manifest_contract_rejects_broken_derivative_lineage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "original.mp4"
            cut = root / "cut.mp4"
            source.write_bytes(b"original")
            cut.write_bytes(b"cut")
            with patch("tools.media_archive.probe", side_effect=self.fake_probe):
                archive_video(source, root / "archive", "project-1", "shot-01", "muse")
                derivative = archive_video(
                    cut, root / "archive", "project-1", "shot-01", "muse",
                    asset_id="cut-5s", asset_role="derivative", parent_asset_id="source",
                )
            manifest = json.loads(Path(derivative["manifest_path"]).read_text(encoding="utf-8"))
            manifest["parent_asset_sha256"] = "invalid"
            from tools.validate_artifact import validate
            self.assertTrue(validate("media_archive_manifest", manifest))


    def test_derivative_rejects_parent_bytes_that_no_longer_match_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "original.mp4"
            cut = root / "cut.mp4"
            source.write_bytes(b"original")
            cut.write_bytes(b"cut")
            with patch("tools.media_archive.probe", side_effect=self.fake_probe):
                archived = archive_video(source, root / "archive", "project-1", "shot-01", "muse")
                Path(archived["video_path"]).write_bytes(b"tampered-parent")
                with self.assertRaisesRegex(MediaArchiveError, "SHA-256 does not match"):
                    archive_video(cut, root / "archive", "project-1", "shot-01", "muse",
                                  asset_id="cut-5s", asset_role="derivative", parent_asset_id="source")

    def test_source_role_and_reserved_source_asset_id_must_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "video.mp4"
            video.write_bytes(b"video")
            with patch("tools.media_archive.probe", side_effect=self.fake_probe):
                with self.assertRaisesRegex(MediaArchiveError, "reserved for the source"):
                    archive_video(video, root / "archive", "project-1", "shot-01", "muse",
                                  asset_id="cut-5s", asset_role="source")

    def test_archive_rejects_source_path_through_symlinked_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real_dir = root / "real"
            real_dir.mkdir()
            source = real_dir / "video.mp4"
            source.write_bytes(b"video")
            linked_dir = root / "linked"
            try:
                linked_dir.symlink_to(real_dir, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable on this runner")
            with patch("tools.media_archive.probe", side_effect=self.fake_probe):
                with self.assertRaisesRegex(MediaArchiveError, "source path must not traverse symlinks"):
                    archive_video(linked_dir / "video.mp4", root / "archive", "p1", "s1", "muse")

    def test_archive_rejects_symlinked_project_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "video.mp4"
            source.write_bytes(b"video")
            archive = root / "archive"
            archive.mkdir()
            outside = root / "outside"
            outside.mkdir()
            try:
                (archive / "project-1").symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable on this runner")
            with patch("tools.media_archive.probe", side_effect=self.fake_probe):
                with self.assertRaisesRegex(MediaArchiveError, "archive destination must not traverse symlinks"):
                    archive_video(source, archive, "project-1", "shot-01", "muse")
            self.assertEqual(list(outside.iterdir()), [])

    def test_archive_rejects_symlinked_assets_directory_for_derivative(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "original.mp4"
            cut = root / "cut.mp4"
            source.write_bytes(b"original")
            cut.write_bytes(b"cut")
            archive = root / "archive"
            outside = root / "outside"
            outside.mkdir()
            with patch("tools.media_archive.probe", side_effect=self.fake_probe):
                archive_video(source, archive, "project-1", "shot-01", "muse")
            assets_dir = archive / "project-1" / "shot-01" / "assets"
            assets_dir.symlink_to(outside, target_is_directory=True)
            with patch("tools.media_archive.probe", side_effect=self.fake_probe):
                with self.assertRaisesRegex(MediaArchiveError, "archive destination must not traverse symlinks"):
                    archive_video(cut, archive, "project-1", "shot-01", "muse",
                                  asset_id="cut-5s", asset_role="derivative", parent_asset_id="source")
            self.assertEqual(list(outside.iterdir()), [])

    def test_archive_recovers_matching_orphan_video_without_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "generated.mp4"
            source.write_bytes(b"verified video bytes")
            archive = root / "archive"
            with patch("tools.media_archive.probe", side_effect=self.fake_probe):
                first = archive_video(source, archive, "p1", "s1", "muse")
                Path(first["manifest_path"]).unlink()
                recovered = archive_video(source, archive, "p1", "s1", "muse")
            self.assertEqual(recovered["sha256"], first["sha256"])
            self.assertEqual(Path(recovered["video_path"]).read_bytes(), source.read_bytes())
            manifest = json.loads(Path(recovered["manifest_path"]).read_text(encoding="utf-8"))
            self.assertEqual(manifest["sha256"], recovered["sha256"])
            self.assertEqual(manifest["size_bytes"], source.stat().st_size)

    def test_archive_refuses_to_recover_orphan_video_with_mismatched_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "generated.mp4"
            source.write_bytes(b"original verified bytes")
            archive = root / "archive"
            with patch("tools.media_archive.probe", side_effect=self.fake_probe):
                first = archive_video(source, archive, "p1", "s1", "muse")
                Path(first["manifest_path"]).unlink()
                Path(first["video_path"]).write_bytes(b"tampered orphan bytes")
                with self.assertRaisesRegex(MediaArchiveError, "does not exactly match"):
                    archive_video(source, archive, "p1", "s1", "muse")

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
