"""Human-review release gate tests; all paths remain offline."""
import hashlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(
        f"release_test_{name}", SKILL_DIR / "tools" / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


CLI = load("kling_paid_gate_cli")
GATE = CLI.GATE

CATEGORIES = {
    "subject_identity", "composition_framing", "motion_continuity",
    "story_meaning", "visual_artifacts", "audio_quality", "lip_sync",
}
CONFIRMATION = "确认人工审片通过并允许交付"


class HumanReviewReleaseTests(unittest.TestCase):
    def setUp(self):
        self.entry = {
            "idempotency_key": "a" * 64, "status": "succeeded",
            "provider": "kling", "model_id": "kling-4.0",
            "job_id": "provider-task-1", "external_task_id": "external-task-1",
            "plan_hash": "b" * 64, "shot_id": "S001",
            "request_digest": "c" * 64, "approval_hash": "d" * 64,
            "quality_status": "PASS", "quality_media_sha256": "e" * 64,
            "delivery_status": "NOT_ACCEPTED",
        }
        self.report = {
            "schema_version": 1, "status": "PASS", "failed_checks": [],
            "findings": [{"code": "sha256", "status": "PASS"}],
            "sha256": "e" * 64, "size_bytes": 123,
            "media_path": "/tmp/shot-S001.mp4",
            "manifest_path": "/tmp/shot-S001.mp4.asset.json",
            "provenance": {
                "job_id": self.entry["job_id"],
                "external_task_id": self.entry["external_task_id"],
                "plan_hash": self.entry["plan_hash"], "shot_id": self.entry["shot_id"],
                "request_digest": self.entry["request_digest"],
                "approval_hash": self.entry["approval_hash"],
                "actual_duration": 10, "usage": {}, "billing": [],
            },
            "media": {"format_name": "mov,mp4,m4a,3gp,3g2,mj2",
                      "width": 1920, "height": 1080, "duration_seconds": 10.0},
        }
        self.report_text = json.dumps(self.report, ensure_ascii=False, sort_keys=True)
        self.entry["quality_report_sha256"] = hashlib.sha256(
            self.report_text.encode("utf-8")
        ).hexdigest()
        self.review = {
            "schema_version": 1, "reviewer": "human-reviewer",
            "reviewed_at_utc": datetime.now(timezone.utc).isoformat(),
            "media_sha256": self.report["sha256"],
            "quality_report_sha256": self.entry["quality_report_sha256"],
            "job_id": self.entry["job_id"],
            "external_task_id": self.entry["external_task_id"],
            "plan_hash": self.entry["plan_hash"], "shot_id": self.entry["shot_id"],
            "approval_hash": self.entry["approval_hash"],
            "checks": {key: "PASS" for key in CATEGORIES},
            "not_applicable_reasons": {},
            "notes": "Reviewed the complete output against the shot plan.",
            "signature": {"algorithm": "Ed25519", "key_id": "test-key", "signature_base64": "A" * 88},
        }
        self.review_text = json.dumps(self.review, ensure_ascii=False, sort_keys=True)

    @staticmethod
    def _close_if_open(descriptor):
        try:
            os.close(descriptor)
        except OSError:
            pass

    def _patches(self, *, entry=None, report_text=None, review_text=None):
        ledger = patch.object(CLI.GATE, "Ledger")
        validator = patch.object(CLI.GATE, "validate_ledger_entry")
        reader = patch.object(CLI.GATE.CLI, "read_text_secure",
                              side_effect=[report_text or self.report_text,
                                           review_text or self.review_text,
                                           '{"schema_version":1,"algorithm":"Ed25519","keys":[]}'])
        pinned_fds = (os.open("/dev/null", os.O_RDONLY), os.open("/dev/null", os.O_RDONLY))
        self.pinned_fds = pinned_fds
        for descriptor in pinned_fds:
            self.addCleanup(self._close_if_open, descriptor)
        asset = patch.object(CLI, "_open_verified_asset_for_release",
                             return_value=pinned_fds)
        digest = patch.object(CLI.ASSET_QUALITY, "_hash_fd",
                              return_value=(self.report["sha256"], self.report["size_bytes"]))
        manifest = patch.object(CLI.ASSET_QUALITY, "_load_manifest", return_value={
            "sha256": self.report["sha256"], "file_name": "shot-S001.mp4",
            "provenance": self.report["provenance"],
        })
        transport = patch.object(CLI.GATE, "KlingAPITransport",
                                 side_effect=AssertionError("release must never contact Kling"))
        signature = patch.object(CLI.REVIEW_SIGNATURE, "verify_review_signature", return_value={
            "status": "VERIFIED", "algorithm": "Ed25519", "key_id": "test-key",
            "reviewer": "human-reviewer", "trust_store_sha256": "f" * 64,
        })
        ledger_mock = ledger.start()
        validator.start()
        reader.start()
        asset.start()
        digest.start()
        manifest.start()
        transport.start()
        signature.start()
        ledger_mock.return_value.get.return_value = entry or self.entry
        def update_while_asset_is_pinned(key, expected, **changes):
            for descriptor in pinned_fds:
                os.fstat(descriptor)
            return {**(entry or self.entry), **changes}
        ledger_mock.return_value.update_if_matches.side_effect = update_while_asset_is_pinned
        self.addCleanup(ledger.stop)
        self.addCleanup(validator.stop)
        self.addCleanup(reader.stop)
        self.addCleanup(asset.stop)
        self.addCleanup(digest.stop)
        self.addCleanup(manifest.stop)
        self.addCleanup(transport.stop)
        self.addCleanup(signature.stop)
        return ledger_mock

    def test_release_requires_exact_human_confirmation_and_persists_acceptance(self):
        ledger = self._patches()
        output = io.StringIO()
        with redirect_stdout(output):
            result = CLI.main([
                "release", "--idempotency-key", self.entry["idempotency_key"],
                "--quality-report", "/tmp/quality-report.json",
                "--review-record", "/tmp/review.json", "--confirmation", CONFIRMATION,
                "--trust-store", "/tmp/reviewer-trust-store.json", "--trust-store-sha256", "f" * 64,
            ])
        self.assertEqual(result, 0)
        payload = json.loads(output.getvalue())
        self.assertEqual(payload["status"], "ACCEPTED_FOR_DELIVERY")
        self.assertEqual(payload["media_sha256"], self.report["sha256"])
        self.assertEqual(ledger.return_value.update_if_matches.call_args.kwargs["delivery_status"],
                         "ACCEPTED_FOR_DELIVERY")
        self.assertEqual(ledger.return_value.update_if_matches.call_args.kwargs["human_review_status"], "PASS")
        self.assertEqual(ledger.return_value.update_if_matches.call_args.kwargs["human_review_key_id"], "test-key")
        self.assertEqual(ledger.return_value.update_if_matches.call_args.kwargs["human_review_signature_algorithm"], "Ed25519")
        self.assertEqual(ledger.return_value.update_if_matches.call_args.kwargs["human_review_trust_store_sha256"], "f" * 64)
        expected_state = ledger.return_value.update_if_matches.call_args.args[1]
        for field in ("job_id", "external_task_id", "plan_hash", "shot_id",
                      "request_digest", "approval_hash", "quality_report_path",
                      "quality_failed_checks", "human_review_sha256",
                      "human_review_key_id", "human_review_signature_algorithm",
                      "human_review_trust_store_sha256",
                      "human_reviewer", "human_reviewed_at_utc",
                      "delivery_accepted_at_utc"):
            self.assertIn(field, expected_state)
        for descriptor in self.pinned_fds:
            with self.assertRaises(OSError):
                os.fstat(descriptor)

    def test_release_rejects_stale_task_or_review_snapshot(self):
        ledger = self._patches()
        ledger.return_value.update_if_matches.side_effect = CLI.GATE.KlingGateError(
            "Kling ledger changed during release validation: plan_hash"
        )
        output = io.StringIO()
        with redirect_stderr(output):
            result = CLI.main([
                "release", "--idempotency-key", self.entry["idempotency_key"],
                "--quality-report", "/tmp/quality-report.json",
                "--review-record", "/tmp/review.json", "--confirmation", CONFIRMATION,
                "--trust-store", "/tmp/reviewer-trust-store.json", "--trust-store-sha256", "f" * 64,
            ])
        self.assertEqual(result, 2)
        self.assertIn("changed during release validation", output.getvalue())
        ledger.return_value.update_if_matches.assert_called_once()
        for descriptor in self.pinned_fds:
            with self.assertRaises(OSError):
                os.fstat(descriptor)

    def test_release_rejects_wrong_confirmation(self):
        ledger = self._patches()
        output = io.StringIO()
        with redirect_stderr(output):
            result = CLI.main([
                "release", "--idempotency-key", self.entry["idempotency_key"],
                "--quality-report", "/tmp/quality-report.json",
                "--review-record", "/tmp/review.json", "--confirmation", "looks good",
                "--trust-store", "/tmp/reviewer-trust-store.json", "--trust-store-sha256", "f" * 64,
            ])
        self.assertEqual(result, 2)
        self.assertIn("exact human-review", output.getvalue())
        ledger.return_value.update_if_matches.assert_not_called()

    def test_release_rejects_review_failure(self):
        review = dict(self.review)
        review["checks"] = dict(review["checks"], visual_artifacts="FAIL")
        ledger = self._patches(review_text=json.dumps(review))
        output = io.StringIO()
        with redirect_stderr(output):
            result = CLI.main([
                "release", "--idempotency-key", self.entry["idempotency_key"],
                "--quality-report", "/tmp/quality-report.json",
                "--review-record", "/tmp/review.json", "--confirmation", CONFIRMATION,
                "--trust-store", "/tmp/reviewer-trust-store.json", "--trust-store-sha256", "f" * 64,
            ])
        self.assertEqual(result, 2)
        self.assertIn("failed, pending, or unknown", output.getvalue())
        ledger.return_value.update_if_matches.assert_not_called()

    def test_release_rejects_not_applicable_without_reason(self):
        review = dict(self.review)
        review["checks"] = dict(review["checks"], lip_sync="NOT_APPLICABLE")
        ledger = self._patches(review_text=json.dumps(review))
        output = io.StringIO()
        with redirect_stderr(output):
            result = CLI.main([
                "release", "--idempotency-key", self.entry["idempotency_key"],
                "--quality-report", "/tmp/quality-report.json",
                "--review-record", "/tmp/review.json", "--confirmation", CONFIRMATION,
                "--trust-store", "/tmp/reviewer-trust-store.json", "--trust-store-sha256", "f" * 64,
            ])
        self.assertEqual(result, 2)
        self.assertIn("exactly one reason", output.getvalue())
        ledger.return_value.update_if_matches.assert_not_called()

    def test_release_rejects_review_bound_to_different_quality_report(self):
        review = dict(self.review, quality_report_sha256="f" * 64)
        ledger = self._patches(review_text=json.dumps(review))
        output = io.StringIO()
        with redirect_stderr(output):
            result = CLI.main([
                "release", "--idempotency-key", self.entry["idempotency_key"],
                "--quality-report", "/tmp/quality-report.json",
                "--review-record", "/tmp/review.json", "--confirmation", CONFIRMATION,
                "--trust-store", "/tmp/reviewer-trust-store.json", "--trust-store-sha256", "f" * 64,
            ])
        self.assertEqual(result, 2)
        self.assertIn("quality_report_sha256", output.getvalue())
        ledger.return_value.update_if_matches.assert_not_called()

    def test_release_rejects_tampered_quality_report(self):
        ledger = self._patches(report_text=self.report_text + " ")
        output = io.StringIO()
        with redirect_stderr(output):
            result = CLI.main([
                "release", "--idempotency-key", self.entry["idempotency_key"],
                "--quality-report", "/tmp/quality-report.json",
                "--review-record", "/tmp/review.json", "--confirmation", CONFIRMATION,
                "--trust-store", "/tmp/reviewer-trust-store.json", "--trust-store-sha256", "f" * 64,
            ])
        self.assertEqual(result, 2)
        self.assertIn("quality report bytes", output.getvalue())
        ledger.return_value.update_if_matches.assert_not_called()

    def test_release_requires_technical_pass_in_ledger(self):
        entry = dict(self.entry, quality_status="FAIL")
        ledger = self._patches(entry=entry)
        output = io.StringIO()
        with redirect_stderr(output):
            result = CLI.main([
                "release", "--idempotency-key", self.entry["idempotency_key"],
                "--quality-report", "/tmp/quality-report.json",
                "--review-record", "/tmp/review.json", "--confirmation", CONFIRMATION,
                "--trust-store", "/tmp/reviewer-trust-store.json", "--trust-store-sha256", "f" * 64,
            ])
        self.assertEqual(result, 2)
        self.assertIn("technical quality PASS", output.getvalue())
        ledger.return_value.update_if_matches.assert_not_called()


    def test_release_rejects_invalid_signature_before_ledger_acceptance(self):
        ledger = self._patches()
        output = io.StringIO()
        with patch.object(CLI.REVIEW_SIGNATURE, "verify_review_signature",
                          side_effect=CLI.REVIEW_SIGNATURE.ReviewSignatureError("Ed25519 signature verification failed")):
            with redirect_stderr(output):
                result = CLI.main([
                    "release", "--idempotency-key", self.entry["idempotency_key"],
                    "--quality-report", "/tmp/quality-report.json",
                    "--review-record", "/tmp/review.json", "--confirmation", CONFIRMATION,
                    "--trust-store", "/tmp/reviewer-trust-store.json", "--trust-store-sha256", "f" * 64,
                ])
        self.assertEqual(result, 2)
        self.assertIn("signature verification failed", output.getvalue())
        ledger.return_value.update_if_matches.assert_not_called()



class ReleaseNonRegularFileTests(unittest.TestCase):
    def test_release_rejects_fifo_media_without_blocking(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            os.mkfifo(media, 0o600)
            report = {
                "media_path": str(media),
                "manifest_path": str(Path(str(media) + ".asset.json")),
            }
            with self.assertRaisesRegex(CLI.GATE.KlingGateError, "regular non-empty file"):
                CLI._open_verified_asset_for_release(report, {})


if __name__ == "__main__":
    unittest.main()
