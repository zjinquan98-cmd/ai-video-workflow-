"""Unit tests for release gate status aggregation and input safety."""
import hashlib
import tempfile
import unittest
from unittest.mock import patch
from tools.media_frame_sampler import FrameSamplerError
from pathlib import Path
from tools.release_gate import aggregate_status, build_release_report, ReleaseGateError, _shot_acceptance_check, _frame_shot_coverage_check, _frame_evidence_integrity_check, _visual_review_provenance_check, _timeline_asset_provenance_check, _render_provenance_check, _source_render_comparison_check, _temporal_review_check, _audio_listening_review_check, _frame_plan_provenance_check, _path_has_symlink_component
from tools.validate_artifact import validate


class ReleaseGateUnitTests(unittest.TestCase):
    def test_report_schema_semantics_reject_inconsistent_pass_counts(self):
        report = {
            "report_version":"1.0.0","project_id":"p1","video_asset_id":"v1",
            "video_file_name":"render.mp4","video_sha256":"a"*64,
            "generated_at_utc":"2026-12-10T00:00:00+00:00",
            "status":"PASS","check_count":1,"pass_count":0,"fail_count":0,
            "blocked_count":0,"review_required_count":0,"not_run_count":0,
            "checks":[{"check_id":"source_media_identity","status":"PASS","details":"ok"}],
            "scope_boundary":"test"
        }
        errors = validate("release_gate_report", report)
        self.assertTrue(any("pass_count" in error for error in errors))

    def test_all_pass_is_release_pass(self):
        self.assertEqual(aggregate_status([{"status":"PASS"}] * 5), "PASS")

    def test_empty_evidence_is_blocked_not_passed(self):
        self.assertEqual(aggregate_status([]), "BLOCKED")

    def test_unknown_status_fails_closed(self):
        self.assertEqual(aggregate_status([{"status":"PASS"}, {"status":"SKIPPED"}]), "BLOCKED")

    def test_symlink_video_input_is_rejected_before_evidence_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            actual = root / "actual.mp4"
            actual.write_bytes(b"not-used")
            linked = root / "linked.mp4"
            linked.symlink_to(actual)
            with self.assertRaisesRegex(ReleaseGateError, "must not be a symlink"):
                build_release_report(
                    linked, root / "continuity.json", root / "frames.json",
                    root / "review.json", root / "sync.json", root / "qc.json",
                )


    def test_required_release_input_rejects_symlinked_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real-inputs"
            real.mkdir()
            (real / "actual.mp4").write_bytes(b"placeholder")
            linked = root / "linked-inputs"
            try:
                linked.symlink_to(real, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable on this runner")
            with self.assertRaisesRegex(ReleaseGateError, "traverse symlinked parents"):
                build_release_report(
                    linked / "actual.mp4", root / "continuity.json", root / "frames.json",
                    root / "review.json", root / "sync.json", root / "qc.json",
                )

    def test_release_output_path_guard_detects_symlinked_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real-output"
            real.mkdir()
            linked = root / "linked-output"
            try:
                linked.symlink_to(real, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable on this runner")
            self.assertTrue(_path_has_symlink_component(linked / "release.json"))
            self.assertFalse(_path_has_symlink_component(real / "release.json"))

    def test_optional_release_evidence_rejects_symlinked_parent_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real-evidence"
            real.mkdir()
            linked = root / "linked-evidence"
            try:
                linked.symlink_to(real, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable on this runner")
            continuity = {"project_id": "p1", "shot_order": ["s1"]}
            self.assertEqual(
                _frame_plan_provenance_check(linked / "timeline.json", linked / "plan.json", {})["status"],
                "BLOCKED",
            )
            self.assertEqual(
                _render_provenance_check(linked / "receipt.json", root / "video.mp4", root / "timeline.json", root / "archive")["status"],
                "BLOCKED",
            )
            self.assertEqual(
                _visual_review_provenance_check(root / "frames.json", {}, linked / "review-input.json")["status"],
                "BLOCKED",
            )
            self.assertEqual(
                _audio_listening_review_check(root / "video.mp4", "p1", "v1", linked / "audio-report.json", root / "audio-input.json")["status"],
                "BLOCKED",
            )
            self.assertEqual(
                _source_render_comparison_check(linked / "comparison.json", root / "video.mp4", root / "timeline.json", root / "archive")["status"],
                "BLOCKED",
            )
            self.assertEqual(
                _timeline_asset_provenance_check(root / "timeline.json", linked)["status"],
                "BLOCKED",
            )
            self.assertEqual(
                _render_provenance_check(root / "receipt.json", root / "video.mp4", root / "timeline.json", linked)["status"],
                "BLOCKED",
            )
            self.assertEqual(
                _temporal_review_check(linked / "manifest.json", linked / "review-input.json", root / "report.json", root / "video.mp4", root / "timeline.json", root / "archive")["status"],
                "BLOCKED",
            )

    def test_shot_acceptance_blocks_acceptance_root_through_symlinked_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real-acceptance"
            real.mkdir()
            linked = root / "linked-acceptance"
            linked.symlink_to(real, target_is_directory=True)
            result = _shot_acceptance_check(
                {"project_id": "p1", "shot_order": ["s1"]}, linked
            )
            self.assertEqual(result["status"], "BLOCKED")
            self.assertIn("symlink", result["details"])

    def test_shot_acceptance_gate_requires_every_ordered_shot_report(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            continuity = {"project_id": "p1", "shot_order": ["s1", "s2"]}
            self.assertEqual(_shot_acceptance_check(continuity, None)["status"], "NOT RUN")
            self.assertEqual(_shot_acceptance_check(continuity, root / "missing")["status"], "BLOCKED")
            for shot_id in continuity["shot_order"]:
                shot_dir = root / shot_id
                shot_dir.mkdir()
                video = shot_dir / "source.mp4"
                video.write_bytes(shot_id.encode("utf-8"))
                report = {
                    "report_version": "1.0.0", "project_id": "p1",
                    "shot_id": shot_id, "platform": "muse",
                    "archive_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                    "archive_video_path": str(video),
                    "status": "PASS", "scope": "metadata-only", "checks": []
                }
                (shot_dir / "shot-acceptance.json").write_text(json.dumps(report), encoding="utf-8")
            result = _shot_acceptance_check(continuity, root)
            self.assertEqual(result["status"], "PASS")
            self.assertIn("2 of 2", result["details"])

    def test_shot_acceptance_gate_propagates_review_and_rejects_identity_mismatch(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shot_dir = root / "s1"
            shot_dir.mkdir()
            video = shot_dir / "source.mp4"
            video.write_bytes(b"shot-1")
            report = {
                "report_version": "1.0.0", "project_id": "p1",
                "shot_id": "s1", "platform": "muse",
                "archive_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                "archive_video_path": str(video),
                "status": "REVIEW_REQUIRED", "scope": "metadata-only", "checks": []
            }
            path = shot_dir / "shot-acceptance.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = _shot_acceptance_check({"project_id": "p1", "shot_order": ["s1"]}, root)
            self.assertEqual(result["status"], "REVIEW_REQUIRED")
            report["shot_id"] = "different-shot"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = _shot_acceptance_check({"project_id": "p1", "shot_order": ["s1"]}, root)
            self.assertEqual(result["status"], "FAIL")

    def test_shot_acceptance_gate_blocks_unsafe_or_duplicate_shot_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            unsafe = _shot_acceptance_check(
                {"project_id": "p1", "shot_order": ["../outside"]}, root
            )
            self.assertEqual(unsafe["status"], "BLOCKED")
            duplicate = _shot_acceptance_check(
                {"project_id": "p1", "shot_order": ["s1", "s1"]}, root
            )
            self.assertEqual(duplicate["status"], "BLOCKED")

    def test_shot_acceptance_gate_blocks_malformed_media_path_and_hash(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shot_dir = root / "s1"
            shot_dir.mkdir()
            video = shot_dir / "source.mp4"
            video.write_bytes(b"shot-1")
            report = {
                "report_version": "1.0.0", "project_id": "p1",
                "shot_id": "s1", "platform": "muse",
                "archive_sha256": None,
                "archive_video_path": None,
                "status": "PASS", "scope": "metadata-only", "checks": []
            }
            (shot_dir / "shot-acceptance.json").write_text(json.dumps(report), encoding="utf-8")
            result = _shot_acceptance_check({"project_id": "p1", "shot_order": ["s1"]}, root)
            self.assertEqual(result["status"], "BLOCKED")

    def test_shot_acceptance_gate_blocks_media_outside_archive_and_symlink(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = base / "archive"
            root.mkdir()
            shot_dir = root / "s1"
            shot_dir.mkdir()
            outside = base / "outside.mp4"
            outside.write_bytes(b"outside")
            report = {
                "report_version": "1.0.0", "project_id": "p1",
                "shot_id": "s1", "platform": "muse",
                "archive_sha256": hashlib.sha256(outside.read_bytes()).hexdigest(),
                "archive_video_path": str(outside),
                "status": "PASS", "scope": "metadata-only", "checks": []
            }
            path = shot_dir / "shot-acceptance.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            result = _shot_acceptance_check({"project_id": "p1", "shot_order": ["s1"]}, root)
            self.assertEqual(result["status"], "BLOCKED")
            linked = shot_dir / "linked.mp4"
            linked.symlink_to(outside)
            report["archive_video_path"] = str(linked)
            path.write_text(json.dumps(report), encoding="utf-8")
            result = _shot_acceptance_check({"project_id": "p1", "shot_order": ["s1"]}, root)
            self.assertEqual(result["status"], "BLOCKED")

    def test_shot_acceptance_blocks_symlink_to_media_inside_archive(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "archive"
            shot_dir = root / "s1"
            real_dir = shot_dir / "real"
            real_dir.mkdir(parents=True)
            actual = real_dir / "source.mp4"
            actual.write_bytes(b"archived-media")
            linked_dir = shot_dir / "linked"
            linked_dir.symlink_to(real_dir, target_is_directory=True)
            report = {
                "report_version": "1.0.0", "project_id": "p1",
                "shot_id": "s1", "platform": "muse",
                "archive_sha256": hashlib.sha256(actual.read_bytes()).hexdigest(),
                "archive_video_path": str(linked_dir / "source.mp4"),
                "status": "PASS", "scope": "metadata-only", "checks": []
            }
            (shot_dir / "shot-acceptance.json").write_text(json.dumps(report), encoding="utf-8")
            result = _shot_acceptance_check({"project_id": "p1", "shot_order": ["s1"]}, root)
            self.assertEqual(result["status"], "BLOCKED")
            self.assertIn("symlink", result["details"])

    def test_visual_review_provenance_revalidates_original_assessment_input(self):
        import json
        from tools.visual_review_validator import CATEGORIES, validate_visual_review
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frame = root / "frame01.jpg"
            frame.write_bytes(b"frame-for-review")
            digest = hashlib.sha256(frame.read_bytes()).hexdigest()
            manifest = {
                "manifest_version": "1.0.0", "project_id": "p1", "video_asset_id": "v1",
                "video_file_name": "render.mp4", "video_sha256": "b" * 64,
                "generated_at_utc": "2026-12-10T00:00:00+00:00",
                "media": {
                    "tool_versions": {"ffmpeg": "test", "ffprobe": "test"},
                    "container_format": "mp4", "duration_seconds": 2.0,
                    "codec": "h264", "width": 160, "height": 120,
                    "frame_rate": "25/1", "time_base": "1/1"
                },
                "sample_count": 1,
                "samples": [{
                    "sample_id": "s01", "shot_id": "shot01", "timestamp_seconds": 1.0,
                    "purpose": "visual_event", "image_file": "frame01.jpg",
                    "sha256": digest, "file_size_bytes": frame.stat().st_size,
                    "width": 160, "height": 120
                }],
                "review_boundary": "test"
            }
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            review = {
                "project_id": "p1", "video_asset_id": "v1", "reviewer_ref": "reviewer-01",
                "reviewed_at_utc": "2026-12-10T00:00:00+00:00",
                "assessments": [{
                    "sample_id": "s01", "sha256": digest,
                    "categories": {category: {"status": "PASS"} for category in CATEGORIES}
                }]
            }
            review_path = root / "review.json"
            review_path.write_text(json.dumps(review), encoding="utf-8")
            report = validate_visual_review(manifest_path, review_path)
            self.assertEqual(
                _visual_review_provenance_check(manifest_path, report, review_path)["status"],
                "PASS"
            )
            report["reviewer_ref"] = "forged-reviewer"
            self.assertEqual(
                _visual_review_provenance_check(manifest_path, report, review_path)["status"],
                "FAIL"
            )
            self.assertEqual(
                _visual_review_provenance_check(manifest_path, report, None)["status"],
                "NOT RUN"
            )

    def test_frame_evidence_integrity_verifies_real_file_hash_size_and_timestamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frame = root / "frame01.jpg"
            frame.write_bytes(b"real-frame-bytes")
            manifest_path = root / "frame-evidence-manifest.json"
            manifest_path.write_text("{}", encoding="utf-8")
            sample = {
                "sample_id": "s01", "shot_id": "shot01", "timestamp_seconds": 1.0,
                "purpose": "shot_midpoint", "image_file": "frame01.jpg",
                "sha256": hashlib.sha256(frame.read_bytes()).hexdigest(),
                "file_size_bytes": frame.stat().st_size, "width": 160, "height": 120
            }
            manifest = {
                "sample_count": 1, "samples": [sample],
                "media": {"duration_seconds": 2.0}
            }
            with patch("tools.release_gate.probe_frame", return_value={"width": 160, "height": 120}):
                self.assertEqual(
                    _frame_evidence_integrity_check(manifest_path, manifest)["status"], "PASS"
                )
            frame.write_bytes(b"tampered-frame")
            with patch("tools.release_gate.probe_frame", return_value={"width": 160, "height": 120}):
                self.assertEqual(
                    _frame_evidence_integrity_check(manifest_path, manifest)["status"], "FAIL"
                )

    def test_frame_evidence_integrity_blocks_corrupt_jpeg_and_fails_dimension_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frame = root / "frame01.jpg"
            frame.write_bytes(b"jpeg-shaped-but-not-decodable")
            manifest_path = root / "frame-evidence-manifest.json"
            manifest_path.write_text("{}", encoding="utf-8")
            sample = {
                "sample_id": "s01", "shot_id": "shot01", "timestamp_seconds": 1.0,
                "purpose": "shot_midpoint", "image_file": "frame01.jpg",
                "sha256": hashlib.sha256(frame.read_bytes()).hexdigest(),
                "file_size_bytes": frame.stat().st_size, "width": 160, "height": 120
            }
            manifest = {"sample_count": 1, "samples": [sample], "media": {"duration_seconds": 2.0}}
            with patch("tools.release_gate.probe_frame", side_effect=FrameSamplerError("decode failed")):
                self.assertEqual(
                    _frame_evidence_integrity_check(manifest_path, manifest)["status"], "BLOCKED"
                )
            with patch("tools.release_gate.probe_frame", return_value={"width": 320, "height": 240}):
                result = _frame_evidence_integrity_check(manifest_path, manifest)
            self.assertEqual(result["status"], "FAIL")
            self.assertIn("dimensions", result["details"])

    def test_frame_evidence_integrity_blocks_symlinks_duplicate_ids_and_bad_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside.jpg"
            outside.write_bytes(b"frame")
            linked = root / "frame01.jpg"
            linked.symlink_to(outside)
            manifest_path = root / "frame-evidence-manifest.json"
            manifest_path.write_text("{}", encoding="utf-8")
            sample = {
                "sample_id": "s01", "shot_id": "shot01", "timestamp_seconds": 0.5,
                "purpose": "shot_midpoint", "image_file": "frame01.jpg",
                "sha256": hashlib.sha256(outside.read_bytes()).hexdigest(),
                "file_size_bytes": outside.stat().st_size, "width": 160, "height": 120
            }
            manifest = {"sample_count": 1, "samples": [sample], "media": {"duration_seconds": 1.0}}
            self.assertEqual(
                _frame_evidence_integrity_check(manifest_path, manifest)["status"], "BLOCKED"
            )
            linked.unlink()
            (root / "frame01.jpg").write_bytes(b"frame")
            duplicate = dict(sample, image_file="frame01.jpg")
            manifest["samples"] = [sample, duplicate]
            manifest["sample_count"] = 2
            self.assertEqual(
                _frame_evidence_integrity_check(manifest_path, manifest)["status"], "BLOCKED"
            )
            manifest["samples"] = [sample]
            manifest["sample_count"] = 2
            self.assertEqual(
                _frame_evidence_integrity_check(manifest_path, manifest)["status"], "BLOCKED"
            )

    def test_frame_shot_coverage_requires_start_midpoint_and_end_for_each_shot(self):
        continuity = {"shot_order": ["s1", "s2"]}
        samples = []
        for shot_id in continuity["shot_order"]:
            for purpose in ("shot_start", "shot_midpoint", "shot_end"):
                samples.append({"sample_id": f"{shot_id}_{purpose}", "shot_id": shot_id, "purpose": purpose})
        result = _frame_shot_coverage_check(continuity, {"samples": samples})
        self.assertEqual(result["status"], "PASS")
        incomplete = [item for item in samples if not (
            item["shot_id"] == "s2" and item["purpose"] == "shot_end"
        )]
        result = _frame_shot_coverage_check(continuity, {"samples": incomplete})
        self.assertEqual(result["status"], "BLOCKED")
        self.assertIn("s2 missing shot_end", result["details"])

    def test_frame_shot_coverage_blocks_missing_shots_and_rejects_extra_shots(self):
        continuity = {"shot_order": ["s1", "s2"]}
        samples = [
            {"sample_id": f"s1_{purpose}", "shot_id": "s1", "purpose": purpose}
            for purpose in ("shot_start", "shot_midpoint", "shot_end")
        ]
        self.assertEqual(
            _frame_shot_coverage_check(continuity, {"samples": samples})["status"],
            "BLOCKED",
        )
        samples.extend([
            {"sample_id": f"s2_{purpose}", "shot_id": "s2", "purpose": purpose}
            for purpose in ("shot_start", "shot_midpoint", "shot_end")
        ])
        samples.extend([
            {"sample_id": f"unexpected_{purpose}", "shot_id": "unexpected", "purpose": purpose}
            for purpose in ("shot_start", "shot_midpoint", "shot_end")
        ])
        self.assertEqual(
            _frame_shot_coverage_check(continuity, {"samples": samples})["status"],
            "FAIL",
        )

    def test_fail_takes_precedence(self):
        self.assertEqual(aggregate_status([
            {"status":"PASS"}, {"status":"REVIEW_REQUIRED"}, {"status":"FAIL"}
        ]), "FAIL")

    def test_blocked_precedes_review_required(self):
        self.assertEqual(aggregate_status([
            {"status":"REVIEW_REQUIRED"}, {"status":"BLOCKED"}
        ]), "BLOCKED")

    def test_review_required_prevents_release_pass(self):
        self.assertEqual(aggregate_status([
            {"status":"PASS"}, {"status":"REVIEW_REQUIRED"}
        ]), "REVIEW_REQUIRED")

    def test_not_run_prevents_release_pass(self):
        self.assertEqual(aggregate_status([
            {"status":"PASS"}, {"status":"NOT RUN"}
        ]), "NOT RUN")



    def test_timeline_asset_provenance_is_not_run_without_archive_root(self):
        self.assertEqual(_timeline_asset_provenance_check(None, None)["status"], "NOT RUN")

    def test_timeline_asset_provenance_blocks_missing_timeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "archive"
            archive.mkdir()
            self.assertEqual(
                _timeline_asset_provenance_check(root / "missing.json", archive)["status"],
                "BLOCKED",
            )

    def test_timeline_asset_provenance_passes_only_hash_verified_matching_version(self):
        import json
        from tools.media_hash import sha256_file
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "archive"
            asset_dir = archive / "p1" / "shot01" / "assets" / "asset01"
            asset_dir.mkdir(parents=True)
            media = asset_dir / "source.mp4"
            media.write_bytes(b"actual-archived-video")
            manifest = {
                "manifest_version": "1.0.0", "project_id": "p1", "shot_id": "shot01",
                "asset_id": "asset01", "asset_version": "1", "asset_role": "render",
                "parent_asset_id": None, "parent_asset_sha256": None, "platform": "muse",
                "provider_task_id": "task-1", "archived_at_utc": "2026-12-10T00:00:00+00:00",
                "file_name": "source.mp4", "size_bytes": media.stat().st_size,
                "sha256": sha256_file(media), "media": {"duration_seconds": 10.0},
                "source_file_name": "source.mp4", "reencoded": False,
            }
            (asset_dir / "media-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            timeline = {
                "project_id": "p1", "timeline_id": "tl1", "timeline_version": "1",
                "timebase": {"unit": "seconds"},
                "tracks": [{"track_id": "v1", "track_type": "video", "clips": [{
                    "clip_id": "clip01", "shot_id": "shot01", "source_asset_id": "asset01",
                    "source_asset_version": "1", "source_in": 0, "source_out": 5,
                    "timeline_start": 0, "timeline_end": 5,
                }]}],
            }
            timeline_path = root / "timeline.json"
            timeline_path.write_text(json.dumps(timeline), encoding="utf-8")
            with patch("tools.timeline_asset_provenance.probe", return_value={
                "duration_seconds": 10.0, "video": {"width": 1280, "height": 720}
            }):
                result = _timeline_asset_provenance_check(timeline_path, archive)
            self.assertEqual(result["status"], "PASS")
            self.assertIn("SHA-256", result["details"])

    def test_timeline_asset_provenance_blocks_tampered_asset_bytes(self):
        import json
        from tools.media_hash import sha256_file
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "archive"
            asset_dir = archive / "p1" / "shot01" / "assets" / "asset01"
            asset_dir.mkdir(parents=True)
            media = asset_dir / "source.mp4"
            media.write_bytes(b"original")
            manifest = {
                "manifest_version": "1.0.0", "project_id": "p1", "shot_id": "shot01",
                "asset_id": "asset01", "asset_version": "1", "asset_role": "render",
                "parent_asset_id": None, "parent_asset_sha256": None, "platform": "muse",
                "provider_task_id": None, "archived_at_utc": "2026-12-10T00:00:00+00:00",
                "file_name": "source.mp4", "size_bytes": media.stat().st_size,
                "sha256": sha256_file(media), "media": {"duration_seconds": 10.0},
                "source_file_name": "source.mp4", "reencoded": False,
            }
            (asset_dir / "media-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            media.write_bytes(b"tampered")
            timeline = {
                "project_id": "p1", "timeline_id": "tl1", "timeline_version": "1",
                "timebase": {"unit": "seconds"},
                "tracks": [{"track_id": "v1", "track_type": "video", "clips": [{
                    "clip_id": "clip01", "shot_id": "shot01", "source_asset_id": "asset01",
                    "source_asset_version": "1", "source_in": 0, "source_out": 5,
                    "timeline_start": 0, "timeline_end": 5,
                }]}],
            }
            timeline_path = root / "timeline.json"
            timeline_path.write_text(json.dumps(timeline), encoding="utf-8")
            with patch("tools.timeline_asset_provenance.probe", return_value={
                "duration_seconds": 10.0, "video": {"width": 1280, "height": 720}
            }):
                result = _timeline_asset_provenance_check(timeline_path, archive)
            self.assertEqual(result["status"], "BLOCKED")
            self.assertIn("SHA-256", result["details"])


    def test_render_provenance_is_not_run_without_receipt(self):
        result = _render_provenance_check(None, Path("final.mp4"), None, None)
        self.assertEqual(result["check_id"], "render_provenance")
        self.assertEqual(result["status"], "NOT RUN")

    def test_render_provenance_blocks_receipt_without_timeline_or_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            receipt = Path(tmp) / "receipt.json"
            receipt.write_text("{}", encoding="utf-8")
            result = _render_provenance_check(receipt, Path("final.mp4"), None, None)
            self.assertEqual(result["status"], "BLOCKED")


    def test_source_render_comparison_is_not_run_without_manifest(self):
        result = _source_render_comparison_check(None, Path("final.mp4"), None, None)
        self.assertEqual(result["check_id"], "source_render_frame_comparison")
        self.assertEqual(result["status"], "NOT RUN")

    def test_source_render_comparison_blocks_without_timeline_or_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "source-render-frame-comparison.json"
            manifest.write_text("{}", encoding="utf-8")
            result = _source_render_comparison_check(
                manifest, Path("final.mp4"), None, None
            )
            self.assertEqual(result["status"], "BLOCKED")


    def test_temporal_review_is_not_run_without_complete_evidence_set(self):
        result = _temporal_review_check(
            None, None, None, Path("final.mp4"), None, None
        )
        self.assertEqual(result["check_id"], "temporal_video_quality_review")
        self.assertEqual(result["status"], "NOT RUN")

    def test_temporal_review_blocks_without_timeline_and_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest.json"
            review = Path(tmp) / "review.json"
            report = Path(tmp) / "report.json"
            for path in (manifest, review, report):
                path.write_text("{}", encoding="utf-8")
            result = _temporal_review_check(
                manifest, review, report, Path("final.mp4"), None, None
            )
            self.assertEqual(result["status"], "BLOCKED")


    def test_audio_listening_review_is_not_run_without_both_evidence_files(self):
        with tempfile.TemporaryDirectory() as directory:
            video = Path(directory) / "final.mp4"
            video.write_bytes(b"video")
            result = _audio_listening_review_check(video, "p1", "v1", None, None)
            self.assertEqual(result["check_id"], "audio_listening_review")
            self.assertEqual(result["status"], "NOT RUN")
            self.assertEqual(aggregate_status([result]), "NOT RUN")
            # Supplying only one half of the evidence pair must also remain NOT RUN.
            input_only = Path(directory) / "audio-review-input.json"
            input_only.write_text("{}", encoding="utf-8")
            result = _audio_listening_review_check(video, "p1", "v1", None, input_only)
            self.assertEqual(result["status"], "NOT RUN")
            self.assertEqual(aggregate_status([result]), "NOT RUN")

    def test_audio_listening_review_revalidates_hash_bound_human_input_and_report(self):
        import hashlib
        import json
        from unittest.mock import patch
        from tools.audio_review_validator import validate_audio_review, CATEGORIES
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video = root / "final.mp4"
            video.write_bytes(b"final-video")
            review = {
                "project_id": "p1", "video_asset_id": "v1",
                "video_file_name": "final.mp4",
                "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                "audio_stream_ordinal": 0, "reviewer_ref": "reviewer-1",
                "reviewed_at_utc": "2026-12-10T00:00:00Z",
                "playback_completed": True, "reviewed_duration_seconds": 4.0,
                "playback_method": "Full-duration headphone playback.",
                "assessments": {category: {"status": "PASS"} for category in CATEGORIES},
            }
            review_path = root / "audio-review-input.json"
            report_path = root / "audio-review-report.json"
            review_path.write_text(json.dumps(review), encoding="utf-8")
            with patch("tools.audio_review_validator.probe_media", return_value={"duration_seconds": 4.0, "audio": {"codec": "aac"}}):
                report = validate_audio_review(video, review_path)
                report_path.write_text(json.dumps(report), encoding="utf-8")
                result = _audio_listening_review_check(video, "p1", "v1", report_path, review_path)
                self.assertEqual(result["status"], "PASS")
                self.assertEqual(result["check_id"], "audio_listening_review")
                review["assessments"]["music_balance"] = {
                    "status": "FAIL", "notes": "Music masks dialogue."
                }
                review_path.write_text(json.dumps(review), encoding="utf-8")
                result = _audio_listening_review_check(video, "p1", "v1", report_path, review_path)
                self.assertEqual(result["status"], "FAIL")

    def test_audio_listening_review_rejects_wrong_project_or_video_asset(self):
        import hashlib
        import json
        from unittest.mock import patch
        from tools.audio_review_validator import validate_audio_review, CATEGORIES
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video = root / "final.mp4"
            video.write_bytes(b"final-video")
            review = {
                "project_id": "other-project", "video_asset_id": "v1",
                "video_file_name": "final.mp4",
                "video_sha256": hashlib.sha256(video.read_bytes()).hexdigest(),
                "audio_stream_ordinal": 0, "reviewer_ref": "reviewer-1",
                "reviewed_at_utc": "2026-12-10T00:00:00Z",
                "playback_completed": True, "reviewed_duration_seconds": 4.0,
                "playback_method": "Full-duration headphone playback.",
                "assessments": {category: {"status": "PASS"} for category in CATEGORIES},
            }
            review_path = root / "audio-review-input.json"
            report_path = root / "audio-review-report.json"
            review_path.write_text(json.dumps(review), encoding="utf-8")
            with patch("tools.audio_review_validator.probe_media", return_value={"duration_seconds": 4.0, "audio": {"codec": "aac"}}):
                report_path.write_text(json.dumps(validate_audio_review(video, review_path)), encoding="utf-8")
                result = _audio_listening_review_check(video, "p1", "v1", report_path, review_path)
            self.assertEqual(result["status"], "FAIL")

if __name__ == "__main__":
    unittest.main()
