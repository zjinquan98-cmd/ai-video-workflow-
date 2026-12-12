"""Unit tests for release gate status aggregation."""
import unittest
from tools.release_gate import aggregate_status, _read_json, _evidence_digest
from tools.validate_artifact import validate


class ReleaseGateUnitTests(unittest.TestCase):
    def test_report_schema_semantics_reject_inconsistent_pass_counts(self):
        report = {
            "report_version":"1.0.0","project_id":"p1","video_asset_id":"v1",
            "video_file_name":"render.mp4","video_sha256":"a"*64,
            "evidence_hashes": {
                "continuity_sequence":"b"*64,"frame_manifest":"c"*64,
                "visual_review_input":"d"*64,"visual_review_report":"e"*64,
                "media_sync_report":"f"*64,"technical_qc_report":"1"*64,
            },
            "generated_at_utc":"2026-12-10T00:00:00+00:00",
            "status":"PASS","check_count":1,"pass_count":0,"fail_count":0,
            "blocked_count":0,"review_required_count":0,"not_run_count":0,
            "checks":[{"check_id":"source_media_identity","status":"PASS","details":"ok"}],
            "scope_boundary":"test"
        }
        errors = validate("release_gate_report", report)
        self.assertTrue(any("pass_count" in error for error in errors))

    def test_release_gate_report_rejects_duplicate_check_ids(self):
        report = {
            "report_version": "1.0.0", "project_id": "p1", "video_asset_id": "v1",
            "video_file_name": "render.mp4", "video_sha256": "a" * 64,
            "evidence_hashes": {
                "continuity_sequence": "b" * 64, "frame_manifest": "c" * 64,
                "visual_review_input": "d" * 64, "visual_review_report": "e" * 64,
                "media_sync_report": "f" * 64, "technical_qc_report": "1" * 64,
            },
            "generated_at_utc": "2026-12-10T00:00:00+00:00",
            "status": "PASS", "check_count": 5, "pass_count": 5, "fail_count": 0,
            "blocked_count": 0, "review_required_count": 0, "not_run_count": 0,
            "checks": [
                {"check_id": check_id, "status": "PASS", "details": "ok"}
                for check_id in (
                    "source_media_identity", "structured_continuity",
                    "visual_review", "audio_video_sync", "audio_video_sync",
                )
            ],
            "scope_boundary": "test",
        }
        errors = validate("release_gate_report", report)
        self.assertTrue(any("duplicate check_id" in error for error in errors), errors)
        self.assertTrue(any("missing required check_id" in error for error in errors), errors)

    def test_release_gate_report_requires_every_core_check(self):
        report = {
            "report_version": "1.0.0", "project_id": "p1", "video_asset_id": "v1",
            "video_file_name": "render.mp4", "video_sha256": "a" * 64,
            "evidence_hashes": {
                "continuity_sequence": "b" * 64, "frame_manifest": "c" * 64,
                "visual_review_input": "d" * 64, "visual_review_report": "e" * 64,
                "media_sync_report": "f" * 64, "technical_qc_report": "1" * 64,
            },
            "generated_at_utc": "2026-12-10T00:00:00+00:00",
            "status": "PASS", "check_count": 1, "pass_count": 1, "fail_count": 0,
            "blocked_count": 0, "review_required_count": 0, "not_run_count": 0,
            "checks": [
                {"check_id": "source_media_identity", "status": "PASS", "details": "ok"}
            ],
            "scope_boundary": "test",
        }
        errors = validate("release_gate_report", report)
        self.assertTrue(any("missing required check_id" in error for error in errors), errors)

    def test_kling_provider_check_requires_bundle_evidence_hash(self):
        report = {
            "report_version": "1.0.0", "project_id": "p1", "video_asset_id": "v1",
            "video_file_name": "render.mp4", "video_sha256": "a" * 64,
            "evidence_hashes": {
                "continuity_sequence": "b" * 64, "frame_manifest": "c" * 64,
                "visual_review_input": "d" * 64, "visual_review_report": "e" * 64,
                "media_sync_report": "f" * 64, "technical_qc_report": "1" * 64,
            },
            "generated_at_utc": "2026-12-10T00:00:00+00:00",
            "status": "PASS", "check_count": 1, "pass_count": 1, "fail_count": 0,
            "blocked_count": 0, "review_required_count": 0, "not_run_count": 0,
            "checks": [
                {"check_id": "provider_output_acceptance", "status": "PASS", "details": "synthetic"}
            ],
            "scope_boundary": "test",
        }
        errors = validate("release_gate_report", report)
        self.assertTrue(any("kling_acceptance_bundle" in error for error in errors), errors)

    def test_visual_review_semantics_rejects_inconsistent_pass_status(self):
        from tools.release_gate import validate_visual_review_semantics
        report = {
            "sample_count": 1, "assessment_count": 8, "status": "PASS",
            "category_summary": {
                category: {"PASS": 1, "FAIL": 0, "BLOCKED": 0, "NOT RUN": 0, "NOT APPLICABLE": 0}
                for category in (
                    "character_identity", "wardrobe", "prop_continuity", "screen_direction",
                    "eyeline", "spatial_continuity", "lighting_continuity", "camera_continuity",
                )
            },
            "failed_assessments": [],
        }
        manifest = {"sample_count": 1, "samples": [{"sample_id": "s1"}]}
        report["category_summary"]["wardrobe"] = {
            "PASS": 0, "FAIL": 1, "BLOCKED": 0, "NOT RUN": 0, "NOT APPLICABLE": 0
        }
        errors = validate_visual_review_semantics(report, manifest)
        self.assertTrue(any("contradicts category counts" in error for error in errors))
        self.assertTrue(any("failed_assessments must uniquely enumerate" in error for error in errors))

    def test_all_not_applicable_visual_review_is_blocked_not_passed(self):
        from tools.release_gate import validate_visual_review_semantics
        categories = (
            "character_identity", "wardrobe", "prop_continuity", "screen_direction",
            "eyeline", "spatial_continuity", "lighting_continuity", "camera_continuity",
        )
        report = {
            "sample_count": 1, "assessment_count": 1, "status": "BLOCKED",
            "category_summary": {
                category: {"PASS": 0, "FAIL": 0, "BLOCKED": 0, "NOT RUN": 0, "NOT APPLICABLE": 1}
                for category in categories
            },
            "failed_assessments": [],
        }
        manifest = {"sample_count": 1, "samples": [{"sample_id": "s1"}]}
        errors = validate_visual_review_semantics(report, manifest)
        self.assertFalse(errors, errors)

    def test_visual_review_semantics_requires_all_categories_per_frame(self):
        from tools.release_gate import validate_visual_review_semantics
        categories = (
            "character_identity", "wardrobe", "prop_continuity", "screen_direction",
            "eyeline", "spatial_continuity", "lighting_continuity", "camera_continuity",
        )
        report = {
            "sample_count": 2, "assessment_count": 2, "status": "PASS",
            "category_summary": {
                category: {"PASS": 1, "FAIL": 0, "BLOCKED": 0, "NOT RUN": 0, "NOT APPLICABLE": 0}
                for category in categories
            },
            "failed_assessments": [],
        }
        manifest = {"sample_count": 2, "samples": [{"sample_id": "s1"}, {"sample_id": "s2"}]}
        errors = validate_visual_review_semantics(report, manifest)
        self.assertTrue(any("category character_identity counts must sum" in error for error in errors))

    def test_release_report_writer_cleans_staging_directory_when_temp_close_raises(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from tools import release_gate

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            real_open = release_gate.os.open
            real_close = release_gate.os.close
            temp_fd = None

            def tracking_open(path, flags, *args, **kwargs):
                nonlocal temp_fd
                fd = real_open(path, flags, *args, **kwargs)
                if path == "report.json" and kwargs.get("dir_fd") is not None:
                    temp_fd = fd
                return fd

            def close_then_raise(fd):
                real_close(fd)
                if fd == temp_fd:
                    raise OSError("injected temporary-file close failure")

            with mock.patch("tools.release_gate.os.open", side_effect=tracking_open), \
                 mock.patch("tools.release_gate.os.close", side_effect=close_then_raise):
                with self.assertRaisesRegex(OSError, "injected temporary-file close failure"):
                    release_gate._write_json_output(
                        root / "report.json", {"status": "PASS"}, overwrite=False
                    )

            self.assertFalse((root / "report.json").exists())
            self.assertEqual(list(root.iterdir()), [])

    def test_release_report_writer_does_not_follow_temp_symlink(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from tools.release_gate import _write_json_output

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            outside = root / "outside.txt"
            outside.write_text("keep-original", encoding="utf-8")
            output = root / "report.json"
            predictable_temp = root / ".report.json.fixed.stage"
            predictable_temp.symlink_to(outside, target_is_directory=True)

            with mock.patch("tools.release_gate.secrets.token_hex", return_value="fixed"):
                with self.assertRaises(FileExistsError):
                    _write_json_output(output, {"status": "PASS"}, overwrite=False)

            self.assertEqual(outside.read_text(encoding="utf-8"), "keep-original")
            self.assertTrue(predictable_temp.is_symlink())
            self.assertFalse(output.exists())

    def test_release_report_writer_overwrite_replaces_symlink_not_target(self):
        import json
        import tempfile
        from pathlib import Path
        from tools.release_gate import _write_json_output

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            outside = root / "outside.json"
            outside.write_text('{"status":"KEEP"}', encoding="utf-8")
            output = root / "report.json"
            output.symlink_to(outside)

            _write_json_output(output, {"status": "PASS"}, overwrite=True)

            self.assertFalse(output.is_symlink())
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), {"status": "PASS"})
            self.assertEqual(outside.read_text(encoding="utf-8"), '{"status":"KEEP"}')

    def test_release_report_writer_does_not_create_children_through_symlink_parent(self):
        import tempfile
        from pathlib import Path
        from tools.release_gate import _write_json_output

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            outside = root / "outside"
            outside.mkdir()
            linked_parent = root / "linked-parent"
            linked_parent.symlink_to(outside, target_is_directory=True)

            with self.assertRaises(OSError):
                _write_json_output(
                    linked_parent / "new-child" / "report.json",
                    {"status": "PASS"},
                    overwrite=False,
                )

            self.assertFalse((outside / "new-child").exists())
            self.assertEqual(list(outside.iterdir()), [])

    def test_release_report_writer_rejects_symlinked_parent_directory(self):
        import tempfile
        from pathlib import Path
        from tools.release_gate import _write_json_output

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            outside = root / "outside"
            outside.mkdir()
            linked_parent = root / "linked-parent"
            linked_parent.symlink_to(outside, target_is_directory=True)

            with self.assertRaises(OSError):
                _write_json_output(
                    linked_parent / "report.json", {"status": "PASS"}, overwrite=False
                )

            self.assertEqual(list(outside.iterdir()), [])

    def test_release_gate_hash_uses_the_exact_json_bytes_that_were_parsed(self):
        import hashlib
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            original = b'{"decision":"APPROVE"}'
            path.write_bytes(original)
            cache = {}
            payload = _read_json(path, "test evidence", cache)
            path.write_bytes(b'{"decision":"REJECT"}')
            self.assertEqual(payload, {"decision": "APPROVE"})
            self.assertEqual(_evidence_digest(path, cache), hashlib.sha256(original).hexdigest())

    def test_all_pass_is_release_pass(self):
        self.assertEqual(aggregate_status([{"status":"PASS"}] * 5), "PASS")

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


if __name__ == "__main__":
    unittest.main()
