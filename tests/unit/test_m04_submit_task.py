"""Tests for explicit, single-attempt Kling task submission."""
from __future__ import annotations

import json
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from tools.m04_submission_gate import assess_submission_readiness
from tools.m04_submit_task import KlingSubmissionError, submit_kling_task
from tools.validate_artifact import validate


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = json.dumps(payload).encode("utf-8")
        self.status = status
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, size=-1):
        return self.payload[:size]


class FakeOpener:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.calls = response, error, 0
        self.request = None
    def open(self, request, timeout):
        self.calls += 1
        self.request = request
        if self.error:
            raise self.error
        return self.response


class KlingSubmitTests(unittest.TestCase):
    def _manifest_and_gate(self):
        manifest = {
            "manifest_version": "1.0.0", "provider": "Kling", "model": "Kling 4.0",
            "interface": "developer_api", "shot_id": "shot-1", "generation_mode": "text_to_video",
            "method": "POST", "endpoint_url": "https://api-singapore.klingai.com/text-to-video/kling-4.0",
            "request_body": {"prompt": "A person walks.", "settings": {"duration": 5, "resolution": "1080p"}},
            "submission_status": "NOT_SUBMITTED", "authentication_status": "NOT_CONFIGURED",
            "media_acceptance_status": "NOT_RUN",
            "evidence_refs": ["https://kling.ai/document-api/api/video/4-0/text-to-video", "https://kling.ai/document-api/api/usage-guide/kling-4-0"],
            "notes": ["Draft only."]
        }
        gate = assess_submission_readiness(manifest, "kling_task_manifest", {
            "authentication_status": "VERIFIED", "evidence_refs": ["https://audit.example/auth-check/123"]
        })
        return manifest, gate

    def test_explicitly_authorized_task_creation_records_real_provider_task_id(self):
        manifest, gate = self._manifest_and_gate()
        opener = FakeOpener(FakeResponse({
            "code": 0, "request_id": "req-123",
            "data": {"id": "task-123", "status": "submitted"}
        }))
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / "attempt.json"
            with patch("tools.m04_submit_task.urllib.request.build_opener", return_value=opener):
                report, raw = submit_kling_task(
                    manifest, "kling_task_manifest", gate, "secret-not-to-log",
                    confirm_submit=True, acknowledge_billing=True, attempt_marker=marker
                )
        self.assertEqual(report["submission_status"], "ACCEPTED")
        self.assertEqual(report["task_id"], "task-123")
        self.assertEqual(report["credits_spent_status"], "UNKNOWN")
        self.assertEqual(opener.calls, 1)
        self.assertEqual(opener.request.get_header("Authorization"), "Bearer secret-not-to-log")
        self.assertNotIn("secret-not-to-log", json.dumps(report))
        self.assertEqual(validate("kling_task_submission", report), [])
        self.assertTrue(raw)

    def test_existing_attempt_marker_blocks_duplicate_post(self):
        manifest, gate = self._manifest_and_gate()
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / "already-attempted.json"
            marker.write_text("prior attempt")
            opener = FakeOpener(FakeResponse({"code": 0, "data": {"id": "task-123"}}))
            with patch("tools.m04_submit_task.urllib.request.build_opener", return_value=opener):
                with self.assertRaisesRegex(KlingSubmissionError, "marker already exists"):
                    submit_kling_task(
                        manifest, "kling_task_manifest", gate, "secret",
                        confirm_submit=True, acknowledge_billing=True, attempt_marker=marker
                    )
            self.assertEqual(opener.calls, 0)

    def test_attempt_marker_is_persisted_before_single_network_post(self):
        manifest, gate = self._manifest_and_gate()
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / "attempted.json"
            opener = FakeOpener(error=TimeoutError("simulated timeout"))
            with patch("tools.m04_submit_task.urllib.request.build_opener", return_value=opener):
                report, _ = submit_kling_task(
                    manifest, "kling_task_manifest", gate, "secret",
                    confirm_submit=True, acknowledge_billing=True, attempt_marker=marker
                )
            self.assertTrue(marker.is_file())
            self.assertEqual(json.loads(marker.read_text())["manifest_sha256"], report["manifest_sha256"])
            self.assertEqual(report["submission_status"], "UNKNOWN")
            self.assertEqual(opener.calls, 1)

    def test_gate_manifest_hash_mismatch_blocks_before_network(self):
        manifest, gate = self._manifest_and_gate()
        manifest["request_body"]["prompt"] = "Changed after readiness audit."
        opener = FakeOpener(FakeResponse({"code": 0, "data": {"id": "task-123"}}))
        with tempfile.TemporaryDirectory() as directory:
            with patch("tools.m04_submit_task.urllib.request.build_opener", return_value=opener):
                with self.assertRaisesRegex(KlingSubmissionError, "exact manifest"):
                    submit_kling_task(manifest, "kling_task_manifest", gate, "secret", confirm_submit=True, acknowledge_billing=True, attempt_marker=Path(directory) / "attempt.json")
        self.assertEqual(opener.calls, 0)

    def test_missing_explicit_authorization_blocks_before_network(self):
        manifest, gate = self._manifest_and_gate()
        opener = FakeOpener(FakeResponse({"code": 0, "data": {"id": "task-123"}}))
        with tempfile.TemporaryDirectory() as directory:
            with patch("tools.m04_submit_task.urllib.request.build_opener", return_value=opener):
                with self.assertRaisesRegex(KlingSubmissionError, "confirm_submit"):
                    submit_kling_task(manifest, "kling_task_manifest", gate, "secret", confirm_submit=False, acknowledge_billing=True, attempt_marker=Path(directory) / "attempt.json")
        self.assertEqual(opener.calls, 0)

    def test_ambiguous_network_failure_is_unknown_and_never_retried(self):
        manifest, gate = self._manifest_and_gate()
        opener = FakeOpener(error=TimeoutError("simulated timeout"))
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / "attempt.json"
            with patch("tools.m04_submit_task.urllib.request.build_opener", return_value=opener):
                report, raw = submit_kling_task(
                    manifest, "kling_task_manifest", gate, "secret",
                    confirm_submit=True, acknowledge_billing=True, attempt_marker=marker
                )
            self.assertTrue(marker.is_file())
        self.assertEqual(report["submission_status"], "UNKNOWN")
        self.assertIsNone(report["task_id"])
        self.assertEqual(opener.calls, 1)
        self.assertIsNone(raw)
        self.assertEqual(validate("kling_task_submission", report), [])

    def test_provider_api_error_is_rejected(self):
        manifest, gate = self._manifest_and_gate()
        opener = FakeOpener(FakeResponse({"code": 1001, "message": "Authorization is empty"}))
        with tempfile.TemporaryDirectory() as directory:
            with patch("tools.m04_submit_task.urllib.request.build_opener", return_value=opener):
                report, _ = submit_kling_task(
                    manifest, "kling_task_manifest", gate, "secret",
                    confirm_submit=True, acknowledge_billing=True, attempt_marker=Path(directory) / "attempt.json"
                )
        self.assertEqual(report["submission_status"], "REJECTED")
        self.assertEqual(report["api_code"], 1001)
        self.assertEqual(validate("kling_task_submission", report), [])

    def test_omni_endpoint_cannot_be_used_with_text_task_manifest(self):
        manifest, gate = self._manifest_and_gate()
        manifest["endpoint_url"] = "https://api-singapore.klingai.com/omni-video/kling-4.0"
        gate = assess_submission_readiness(manifest, "kling_task_manifest", {
            "authentication_status": "VERIFIED", "evidence_refs": ["https://audit.example/auth"]
        })
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(KlingSubmissionError):
                submit_kling_task(manifest, "kling_task_manifest", gate, "secret", confirm_submit=True, acknowledge_billing=True, attempt_marker=Path(directory) / "attempt.json")
