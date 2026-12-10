import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.timeline_asset_provenance import (
    TimelineAssetProvenanceError,
    verify_timeline_assets,
)


class TimelineAssetProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.archive = self.root / "archive"
        self.asset_dir = self.archive / "p1" / "shot01" / "assets" / "asset01"
        self.asset_dir.mkdir(parents=True)
        self.media = self.asset_dir / "source.mp4"
        self.media.write_bytes(b"verified-media-bytes")
        self.manifest = {
            "manifest_version": "1.0.0",
            "project_id": "p1",
            "shot_id": "shot01",
            "asset_id": "asset01",
            "asset_version": "1",
            "asset_role": "render",
            "parent_asset_id": None,
            "parent_asset_sha256": None,
            "platform": "muse",
            "provider_task_id": "task-01",
            "archived_at_utc": "2026-12-10T00:00:00+00:00",
            "file_name": "source.mp4",
            "size_bytes": self.media.stat().st_size,
            "sha256": hashlib.sha256(self.media.read_bytes()).hexdigest(),
            "media": {"duration_seconds": 10.0},
            "source_file_name": "source.mp4",
            "reencoded": False,
        }
        (self.asset_dir / "media-manifest.json").write_text(json.dumps(self.manifest), encoding="utf-8")
        self.timeline = {
            "project_id": "p1",
            "timeline_id": "tl1",
            "timeline_version": "1",
            "timebase": {"unit": "seconds"},
            "tracks": [{
                "track_id": "v1",
                "track_type": "video",
                "clips": [{
                    "clip_id": "clip01",
                    "shot_id": "shot01",
                    "source_asset_id": "asset01",
                    "source_asset_version": "1",
                    "source_in": 0,
                    "source_out": 5,
                    "timeline_start": 0,
                    "timeline_end": 5,
                }],
            }],
        }

    def tearDown(self):
        self.temp.cleanup()

    def fake_probe(self, path):
        return {"duration_seconds": 10.0, "video": {"width": 1280, "height": 720}}

    def _configure_derivative_parent(self, asset_role="derivative"):
        parent_dir = self.archive / "p1" / "shot01"
        parent_dir.mkdir(parents=True, exist_ok=True)
        self.parent_media = parent_dir / "source.mp4"
        self.parent_media.write_bytes(b"original-ten-second-source")
        parent_hash = hashlib.sha256(self.parent_media.read_bytes()).hexdigest()
        parent_manifest = {
            "manifest_version": "1.0.0",
            "project_id": "p1",
            "shot_id": "shot01",
            "asset_id": "source",
            "asset_version": "1",
            "asset_role": "source",
            "parent_asset_id": None,
            "parent_asset_sha256": None,
            "platform": "muse",
            "provider_task_id": None,
            "archived_at_utc": "2026-12-10T00:00:00+00:00",
            "file_name": "source.mp4",
            "size_bytes": self.parent_media.stat().st_size,
            "sha256": parent_hash,
            "media": {"duration_seconds": 10.0},
            "source_file_name": "original.mp4",
            "reencoded": False,
        }
        (parent_dir / "media-manifest.json").write_text(
            json.dumps(parent_manifest), encoding="utf-8"
        )
        self.manifest.update({
            "asset_role": asset_role,
            "parent_asset_id": "source",
            "parent_asset_sha256": parent_hash,
        })
        (self.asset_dir / "media-manifest.json").write_text(
            json.dumps(self.manifest), encoding="utf-8"
        )

    def test_derivative_parent_lineage_is_revalidated(self):
        self._configure_derivative_parent()
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            report = verify_timeline_assets(self.timeline, self.archive)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["verified_clip_count"], 1)

    def test_render_asset_may_declare_and_revalidate_parent_lineage(self):
        self._configure_derivative_parent(asset_role="render")
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            report = verify_timeline_assets(self.timeline, self.archive)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["verified_clip_count"], 1)

    def _configure_multilevel_parent_chain(self):
        self._configure_derivative_parent()
        shot_dir = self.archive / "p1" / "shot01"
        source_manifest = json.loads((shot_dir / "media-manifest.json").read_text(encoding="utf-8"))
        intermediate_dir = shot_dir / "assets" / "intermediate01"
        intermediate_dir.mkdir(parents=True)
        intermediate_media = intermediate_dir / "source.mp4"
        intermediate_media.write_bytes(b"intermediate-derivative-bytes")
        intermediate_hash = hashlib.sha256(intermediate_media.read_bytes()).hexdigest()
        intermediate_manifest = {
            "manifest_version": "1.0.0",
            "project_id": "p1",
            "shot_id": "shot01",
            "asset_id": "intermediate01",
            "asset_version": "1",
            "asset_role": "derivative",
            "parent_asset_id": "source",
            "parent_asset_sha256": source_manifest["sha256"],
            "platform": "muse",
            "provider_task_id": None,
            "archived_at_utc": "2026-12-10T00:00:00+00:00",
            "file_name": "source.mp4",
            "size_bytes": intermediate_media.stat().st_size,
            "sha256": intermediate_hash,
            "media": {"duration_seconds": 10.0},
            "source_file_name": "source.mp4",
            "reencoded": False,
        }
        (intermediate_dir / "media-manifest.json").write_text(
            json.dumps(intermediate_manifest), encoding="utf-8"
        )
        self.manifest["parent_asset_id"] = "intermediate01"
        self.manifest["parent_asset_sha256"] = intermediate_hash
        (self.asset_dir / "media-manifest.json").write_text(
            json.dumps(self.manifest), encoding="utf-8"
        )
        self.grandparent_media = shot_dir / source_manifest["file_name"]


    def _configure_parent_chain_depth(self, intermediate_count):
        """Build a valid chain with the requested number of derivative ancestors."""
        self._configure_derivative_parent()
        shot_dir = self.archive / "p1" / "shot01"
        source_manifest = json.loads(
            (shot_dir / "media-manifest.json").read_text(encoding="utf-8")
        )
        parent_id = "source"
        parent_hash = source_manifest["sha256"]
        first_parent_id = None
        for index in reversed(range(intermediate_count)):
            asset_id = f"lineage{index:02d}"
            asset_dir = shot_dir / "assets" / asset_id
            asset_dir.mkdir(parents=True)
            media = asset_dir / "source.mp4"
            media.write_bytes(f"lineage-media-{index}".encode("utf-8"))
            media_hash = hashlib.sha256(media.read_bytes()).hexdigest()
            manifest = {
                "manifest_version": "1.0.0",
                "project_id": "p1",
                "shot_id": "shot01",
                "asset_id": asset_id,
                "asset_version": "1",
                "asset_role": "derivative",
                "parent_asset_id": parent_id,
                "parent_asset_sha256": parent_hash,
                "platform": "muse",
                "provider_task_id": None,
                "archived_at_utc": "2026-12-10T00:00:00+00:00",
                "file_name": "source.mp4",
                "size_bytes": media.stat().st_size,
                "sha256": media_hash,
                "media": {"duration_seconds": 10.0},
                "source_file_name": "source.mp4",
                "reencoded": False,
            }
            (asset_dir / "media-manifest.json").write_text(
                json.dumps(manifest), encoding="utf-8"
            )
            parent_id, parent_hash = asset_id, media_hash
            first_parent_id = asset_id
        self.manifest["parent_asset_id"] = first_parent_id
        self.manifest["parent_asset_sha256"] = parent_hash
        (self.asset_dir / "media-manifest.json").write_text(
            json.dumps(self.manifest), encoding="utf-8"
        )

    def test_parent_lineage_at_maximum_depth_is_accepted(self):
        # Current asset -> 31 intermediate derivatives -> source = 32 parent edges.
        self._configure_parent_chain_depth(intermediate_count=31)
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            report = verify_timeline_assets(self.timeline, self.archive)
        self.assertEqual(report["status"], "PASS")

    def test_parent_lineage_beyond_maximum_depth_is_rejected(self):
        # Current asset -> 32 intermediate derivatives -> source = 33 parent edges.
        self._configure_parent_chain_depth(intermediate_count=32)
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            with self.assertRaisesRegex(
                TimelineAssetProvenanceError, "exceeds maximum depth 32"
            ):
                verify_timeline_assets(self.timeline, self.archive)

    def test_multilevel_parent_chain_is_revalidated(self):
        self._configure_multilevel_parent_chain()
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            report = verify_timeline_assets(self.timeline, self.archive)
        self.assertEqual(report["status"], "PASS")

    def test_blocks_cyclic_parent_lineage(self):
        self._configure_multilevel_parent_chain()
        intermediate_manifest_path = (
            self.archive / "p1" / "shot01" / "assets" / "intermediate01" / "media-manifest.json"
        )
        intermediate_manifest = json.loads(
            intermediate_manifest_path.read_text(encoding="utf-8")
        )
        intermediate_manifest["parent_asset_id"] = "asset01"
        intermediate_manifest["parent_asset_sha256"] = self.manifest["sha256"]
        intermediate_manifest_path.write_text(
            json.dumps(intermediate_manifest), encoding="utf-8"
        )
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            with self.assertRaisesRegex(TimelineAssetProvenanceError, "cyclic"):
                verify_timeline_assets(self.timeline, self.archive)

    def test_blocks_tampered_grandparent_in_multilevel_chain(self):
        self._configure_multilevel_parent_chain()
        self.grandparent_media.write_bytes(b"X" * self.grandparent_media.stat().st_size)
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            with self.assertRaisesRegex(TimelineAssetProvenanceError, "parent asset SHA-256"):
                verify_timeline_assets(self.timeline, self.archive)

    def test_blocks_parent_bytes_changed_after_derivative_archive(self):
        self._configure_derivative_parent()
        self.parent_media.write_bytes(b"X" * self.parent_media.stat().st_size)
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            with self.assertRaisesRegex(TimelineAssetProvenanceError, "parent asset SHA-256"):
                verify_timeline_assets(self.timeline, self.archive)

    def test_blocks_missing_derivative_parent_manifest(self):
        self._configure_derivative_parent()
        (self.archive / "p1" / "shot01" / "media-manifest.json").unlink()
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            with self.assertRaisesRegex(TimelineAssetProvenanceError, "parent asset manifest missing"):
                verify_timeline_assets(self.timeline, self.archive)

    def test_blocks_parent_manifest_with_wrong_shot_identity(self):
        self._configure_derivative_parent()
        parent_manifest_path = self.archive / "p1" / "shot01" / "media-manifest.json"
        parent_manifest = json.loads(parent_manifest_path.read_text(encoding="utf-8"))
        parent_manifest["shot_id"] = "another-shot"
        parent_manifest_path.write_text(json.dumps(parent_manifest), encoding="utf-8")
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            with self.assertRaisesRegex(TimelineAssetProvenanceError, "parent asset project/shot/asset identity mismatch"):
                verify_timeline_assets(self.timeline, self.archive)

    def test_passes_exact_asset_version_hash_and_source_interval(self):
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            report = verify_timeline_assets(self.timeline, self.archive)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["verified_clip_count"], 1)
        self.assertEqual(report["clips"][0]["source_out_seconds"], 5.0)
        self.assertEqual(report["clips"][0]["sha256"], self.manifest["sha256"])

    def test_blocks_wrong_asset_version(self):
        self.timeline["tracks"][0]["clips"][0]["source_asset_version"] = "2"
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            with self.assertRaisesRegex(TimelineAssetProvenanceError, "version mismatch"):
                verify_timeline_assets(self.timeline, self.archive)

    def test_blocks_asset_bytes_changed_after_archiving(self):
        self.media.write_bytes(b"X" * self.media.stat().st_size)
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            with self.assertRaisesRegex(TimelineAssetProvenanceError, "SHA-256"):
                verify_timeline_assets(self.timeline, self.archive)

    def test_blocks_source_out_beyond_measured_media_duration(self):
        self.timeline["tracks"][0]["clips"][0]["source_out"] = 10.1
        self.timeline["tracks"][0]["clips"][0]["timeline_end"] = 10.1
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            with self.assertRaisesRegex(TimelineAssetProvenanceError, "exceeds actual asset duration"):
                verify_timeline_assets(self.timeline, self.archive)

    def test_blocks_source_interval_that_disagrees_with_timeline_duration(self):
        self.timeline["tracks"][0]["clips"][0]["timeline_end"] = 6
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            with self.assertRaisesRegex(TimelineAssetProvenanceError, "does not match timeline interval"):
                verify_timeline_assets(self.timeline, self.archive)

    def test_blocks_wrong_shot_identity(self):
        self.timeline["tracks"][0]["clips"][0]["shot_id"] = "shot02"
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            with self.assertRaisesRegex(TimelineAssetProvenanceError, "manifest missing or unsafe"):
                verify_timeline_assets(self.timeline, self.archive)

    def test_converts_frame_timebase_for_source_in_out(self):
        self.timeline["timebase"] = {"unit": "frames", "frame_rate_fps": 24}
        clip = self.timeline["tracks"][0]["clips"][0]
        clip.update({"source_in": 0, "source_out": 120, "timeline_start": 0, "timeline_end": 120})
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            report = verify_timeline_assets(self.timeline, self.archive)
        self.assertEqual(report["clips"][0]["source_out_seconds"], 5.0)



    def test_blocks_symlinked_project_archive_directory(self):
        import shutil
        project_dir = self.archive / "p1"
        shutil.rmtree(project_dir)
        outside = self.root / "outside-project"
        outside_asset = outside / "shot01" / "assets" / "asset01"
        outside_asset.mkdir(parents=True)
        (outside_asset / "media-manifest.json").write_text("{}", encoding="utf-8")
        project_dir.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(TimelineAssetProvenanceError, "missing or unsafe"):
            verify_timeline_assets(self.timeline, self.archive)

    def test_blocks_asset_path_through_internal_symlink_directory(self):
        shot_dir = self.archive / "p1" / "shot01"
        assets_dir = shot_dir / "assets"
        real_assets = shot_dir / "real-assets"
        assets_dir.rename(real_assets)
        assets_dir.symlink_to(real_assets, target_is_directory=True)
        with patch("tools.timeline_asset_provenance.probe", side_effect=self.fake_probe):
            with self.assertRaisesRegex(TimelineAssetProvenanceError, "missing or unsafe"):
                verify_timeline_assets(self.timeline, self.archive)

    def test_blocks_unsafe_project_id_before_path_resolution(self):
        self.timeline["project_id"] = "../outside"
        with self.assertRaisesRegex(TimelineAssetProvenanceError, "safe filesystem identifier"):
            verify_timeline_assets(self.timeline, self.archive)

if __name__ == "__main__":
    unittest.main()
