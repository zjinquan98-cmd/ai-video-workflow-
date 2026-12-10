"""Tests for guarded queue dispatch; all provider calls are mocked."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.video_task_queue import create_queue, _read
from tools.video_task_worker import WorkerError, dispatch_queued_task


class VideoTaskWorkerTests(unittest.TestCase):
    def request(self, platform):
        return {"schema_version": "1.0.0", "project_id": "p1", "shot_id": "s1",
                "platform": platform, "prompt": "A continuous shot."}

    def test_muse_dispatch_creates_handoff_without_live_provider_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("muse")])
            record = {"result": {"status": "MANUAL_HANDOFF", "provider_task_id": None}}
            with patch("tools.video_task_worker.dispatch_request", return_value=record) as dispatch:
                result = dispatch_queued_task(queue, "p1::s1", root / "handoffs")
            dispatch.assert_called_once()
            self.assertEqual(result["task"]["status"], "MANUAL_HANDOFF")
            self.assertIsNone(_read(queue)["tasks"][0]["provider_task_id"])

    def test_paid_provider_dispatch_is_blocked_without_explicit_opt_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("jimeng_visual")])
            with patch("tools.video_task_worker.dispatch_request") as dispatch:
                with self.assertRaisesRegex(WorkerError, "live generation is disabled"):
                    dispatch_queued_task(queue, "p1::s1", root / "out")
            dispatch.assert_not_called()
            self.assertEqual(_read(queue)["tasks"][0]["status"], "PENDING")

    def test_paid_provider_dispatch_requires_and_records_real_task_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("volcengine_ark")])
            record = {"result": {"status": "SUBMITTED", "provider_task_id": "provider-42"}}
            with patch("tools.video_task_worker.dispatch_request", return_value=record):
                result = dispatch_queued_task(queue, "p1::s1", root / "out", allow_live_submit=True)
            self.assertEqual(result["task"]["status"], "SUBMITTED")
            self.assertEqual(_read(queue)["tasks"][0]["provider_task_id"], "provider-42")

    def test_dispatch_exception_is_not_automatically_retryable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("jimeng_visual")])
            with patch("tools.video_task_worker.dispatch_request", side_effect=TimeoutError("timeout")):
                with self.assertRaises(TimeoutError):
                    dispatch_queued_task(queue, "p1::s1", root / "out", allow_live_submit=True)
            task = _read(queue)["tasks"][0]
            self.assertEqual(task["status"], "FAILED")
            self.assertFalse(task["retryable"])


if __name__ == "__main__":
    unittest.main()
