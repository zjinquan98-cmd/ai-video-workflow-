"""Tests for Kling submission readiness and asynchronous task result evidence."""
from __future__ import annotations

import unittest

from tools.m04_submission_gate import assess_submission_readiness
from tools.m04_task_result import TaskResultError, parse_task_query_response
from tools.validate_artifact import validate


class KlingLifecycleTests(unittest.TestCase):
    def _task_manifest(self):
        return {
            "manifest_version": "1.0.0", "provider": "Kling", "model": "Kling 4.0",
            "interface": "developer_api", "shot_id": "shot-1", "generation_mode": "text_to_video",
            "method": "POST", "endpoint_url": "https://api-singapore.klingai.com/text-to-video/kling-4.0",
            "request_body": {"prompt": "A person walks.", "settings": {"duration": 5, "resolution": "1080p"}},
            "submission_status": "NOT_SUBMITTED", "authentication_status": "NOT_CONFIGURED",
            "media_acceptance_status": "NOT_RUN",
            "evidence_refs": ["https://kling.ai/document-api/api/video/4-0/text-to-video", "https://kling.ai/document-api/api/usage-guide/kling-4-0"],
            "notes": ["Draft only."]
        }

    def test_submission_gate_blocks_when_runtime_authentication_is_unverified(self):
        report = assess_submission_readiness(self._task_manifest(), "kling_task_manifest")
        self.assertEqual(report["gate_status"], "BLOCKED")
        self.assertFalse(report["submission_performed"])
        self.assertFalse(report["credits_spent"])
        self.assertEqual(report["provider_acceptance_status"], "NOT_RUN")
        self.assertTrue(any("authentication" in item for item in report["blockers"]))
        self.assertEqual(validate("kling_submission_gate", report), [])

    def test_submission_gate_can_be_ready_without_falsely_claiming_provider_acceptance(self):
        report = assess_submission_readiness(
            self._task_manifest(), "kling_task_manifest",
            runtime_evidence={
                "authentication_status": "VERIFIED",
                "evidence_refs": ["https://audit.example/auth-check/123"]
            }
        )
        self.assertEqual(report["gate_status"], "READY_FOR_EXPLICIT_USER_AUTHORIZATION")
        self.assertEqual(report["provider_acceptance_status"], "NOT_RUN")
        self.assertFalse(report["submission_performed"])
        self.assertFalse(report["credits_spent"])
        self.assertEqual(validate("kling_submission_gate", report), [])

    def test_verified_authentication_without_evidence_reference_stays_blocked(self):
        report = assess_submission_readiness(
            self._task_manifest(), "kling_task_manifest",
            runtime_evidence={"authentication_status": "VERIFIED", "evidence_refs": []}
        )
        self.assertEqual(report["gate_status"], "BLOCKED")
        self.assertTrue(any("evidence reference" in item for item in report["blockers"]))

    def test_omni_gate_requires_remote_content_and_upload_availability_evidence(self):
        manifest = {
            "submission_status": "NOT_SUBMITTED",
            "asset_delivery_status": "NOT_VERIFIED"
        }
        report = assess_submission_readiness(
            manifest, "kling_omni_manifest",
            runtime_evidence={"authentication_status": "VERIFIED", "evidence_refs": ["https://audit.example/auth"], "asset_upload_status": "NOT_RUN"}
        )
        self.assertEqual(report["gate_status"], "BLOCKED")
        self.assertTrue(any("remote-byte" in item for item in report["blockers"]))
        self.assertTrue(any("upload/availability" in item for item in report["blockers"]))
        self.assertEqual(validate("kling_submission_gate", report), [])

    def test_invalid_runtime_status_values_fail_closed_with_valid_report(self):
        report = assess_submission_readiness(
            self._task_manifest(), "kling_task_manifest",
            runtime_evidence={
                "authentication_status": "AUTHENTICATED_MAYBE",
                "evidence_refs": ["https://audit.example/auth"]
            }
        )
        self.assertEqual(report["gate_status"], "BLOCKED")
        self.assertEqual(report["authentication_status"], "NOT_CONFIGURED")
        self.assertEqual(validate("kling_submission_gate", report), [])

    def test_submission_gate_cli_writes_blocked_report_without_runtime_evidence(self):
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest_path = root / "manifest.json"
            output_path = root / "gate.json"
            manifest_path.write_text(json.dumps(self._task_manifest()), encoding="utf-8")
            result = subprocess.run([
                sys.executable, "-m", "tools.m04_submission_gate",
                "--manifest", str(manifest_path),
                "--manifest-type", "kling_task_manifest",
                "--output", str(output_path),
            ], capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            report = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(report["gate_status"], "BLOCKED")
            self.assertFalse(report["submission_performed"])
            self.assertEqual(validate("kling_submission_gate", report), [])

    def test_successful_task_response_requires_video_output_and_preserves_qc_boundary(self):
        response = {
            "code": 0, "message": "SUCCEED", "request_id": "req-1",
            "data": [{
                "id": "task-123", "status": "succeeded", "message": "",
                "create_time": 1790000000000, "update_time": 1790000005000,
                "outputs": [{"type": "video", "id": "video-123", "url": "https://cdn.example/video.mp4", "duration": "5"}],
                "usage": {"input_duration": "8.03", "output_duration": "5"},
                "billing": [{"charge_type": "unit", "amount": "5", "package_type": "video"}]
            }]
        }
        report = parse_task_query_response(response, expected_task_id="task-123")
        self.assertEqual(report["generation_status"], "GENERATED")
        self.assertEqual(report["usage_status"], "NOT_RETURNED")
        self.assertEqual(report["billing_status"], "NOT_RETURNED")
        self.assertEqual(report["video_outputs"][0]["provider_video_id"], "video-123")
        self.assertEqual(report["media_technical_qc_status"], "NOT_RUN")
        self.assertEqual(report["usage"]["output_duration"], "5")
        self.assertEqual(report["usage_status"], "AVAILABLE")
        self.assertEqual(report["billing"][0]["amount"], "5")
        self.assertEqual(report["billing_status"], "AVAILABLE")
        self.assertEqual(validate("kling_task_result", report), [])

    def test_task_result_cli_writes_parseable_json(self):
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            response_path = root / "response.json"
            output_path = root / "result.json"
            response_path.write_text(json.dumps({
                "code": 0, "data": [{"id": "task-123", "status": "succeeded", "message": "",
                "outputs": [{"type": "video", "id": "video-123", "url": "https://cdn.example/video.mp4", "duration": "5"}]}]
            }), encoding="utf-8")
            result = subprocess.run([
                sys.executable, "-m", "tools.m04_task_result",
                "--response", str(response_path), "--task-id", "task-123", "--output", str(output_path)
            ], capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads(output_path.read_text())["generation_status"], "GENERATED")

    def test_processing_task_is_pending_not_generated(self):
        response = {"code": 0, "data": [{"id": "task-123", "status": "processing", "message": ""}]}
        report = parse_task_query_response(response, expected_task_id="task-123")
        self.assertEqual(report["generation_status"], "PENDING")
        self.assertEqual(report["video_outputs"], [])

    def test_failed_task_preserves_provider_failure_message(self):
        response = {"code": 0, "data": [{"id": "task-123", "status": "failed", "message": "content policy"}]}
        report = parse_task_query_response(response, expected_task_id="task-123")
        self.assertEqual(report["generation_status"], "FAILED")
        self.assertEqual(report["task_message"], "content policy")

    def test_task_query_requires_exactly_one_matching_id(self):
        response = {"code": 0, "data": [{"id": "another-task", "status": "succeeded"}]}
        with self.assertRaisesRegex(TaskResultError, "exactly one"):
            parse_task_query_response(response, expected_task_id="task-123")

    def test_succeeded_task_without_video_url_is_rejected(self):
        response = {"code": 0, "data": [{"id": "task-123", "status": "succeeded", "outputs": []}]}
        with self.assertRaisesRegex(TaskResultError, "no video output"):
            parse_task_query_response(response, expected_task_id="task-123")

    def test_nonzero_api_code_is_not_treated_as_task_failure_or_success(self):
        with self.assertRaisesRegex(TaskResultError, "response code is not 0"):
            parse_task_query_response({"code": 1001, "data": []}, expected_task_id="task-123")
