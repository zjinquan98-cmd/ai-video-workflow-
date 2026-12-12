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
