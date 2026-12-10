"""Unit tests for release gate status aggregation and input safety."""
import tempfile
import unittest
from pathlib import Path
from tools.release_gate import aggregate_status, build_release_report, ReleaseGateError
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
