"""Tests for guarded queue dispatch; all provider calls are mocked."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.video_task_queue import QueueError, create_queue, _read, transition_task
from tools.video_task_worker import WorkerError, dispatch_queued_task, poll_queued_task, complete_manual_task, complete_manual_batch


class VideoTaskWorkerTests(unittest.TestCase):
    def request(self, platform):
        return {"schema_version": "1.0.0", "project_id": "p1", "shot_id": "s1",
                "platform": platform, "prompt": "A continuous shot."}

    def submitted_queue(self, root):
        queue = root / "queue.json"
        create_queue(queue, [self.request("volcengine_ark")])
        transition_task(queue, "p1::s1", "SUBMITTING")
        transition_task(queue, "p1::s1", "SUBMITTED", provider_task_id="ark-1")
        return queue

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

    def test_two_workers_cannot_submit_the_same_manual_handoff_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("muse")])
            barrier = threading.Barrier(2)
            original_read = _read
            dispatch_record = {"result": {"status": "MANUAL_HANDOFF", "provider_task_id": None}}

            def synchronized_read(path):
                snapshot = original_read(path)
                barrier.wait(timeout=5)
                return snapshot

            outcomes = []
            with patch("tools.video_task_worker._read", side_effect=synchronized_read):
                with patch("tools.video_task_worker.dispatch_request", return_value=dispatch_record) as dispatch:
                    def run_worker():
                        try:
                            outcomes.append(dispatch_queued_task(queue, "p1::s1", root / "handoffs")["task"]["status"])
                        except WorkerError as exc:
                            outcomes.append(type(exc).__name__)
                        except QueueError as exc:
                            outcomes.append(type(exc).__name__)

                    workers = [threading.Thread(target=run_worker) for _ in range(2)]
                    for worker in workers:
                        worker.start()
                    for worker in workers:
                        worker.join(timeout=8)
                    self.assertTrue(all(not worker.is_alive() for worker in workers))
                    dispatch.assert_called_once()
            self.assertCountEqual(outcomes, ["MANUAL_HANDOFF", "QueueError"])
            self.assertEqual(_read(queue)["tasks"][0]["attempts"], 1)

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

    def test_poll_running_updates_state_without_downloading(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = self.submitted_queue(root)
            with patch("adapters.volcengine_video.query_video", return_value={"status": "RUNNING"}):
                with patch("adapters.volcengine_video.download_video") as download:
                    result = poll_queued_task(queue, "p1::s1", root / "downloads", root / "archive")
            self.assertEqual(result["task"]["status"], "RUNNING")
            download.assert_not_called()

    def test_poll_success_downloads_archives_and_marks_verified_file_succeeded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = self.submitted_queue(root)

            def fake_download(url, destination):
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(b"downloaded-video")

            archived_file = root / "archive" / "p1" / "s1" / "source.mp4"

            def fake_archive(*args, **kwargs):
                archived_file.parent.mkdir(parents=True, exist_ok=True)
                archived_file.write_bytes(b"downloaded-video")
                return {"video_path": str(archived_file), "manifest_path": str(archived_file.parent / "media-manifest.json"), "sha256": "a" * 64, "media": {"duration_seconds": 5.0, "video": {"width": 1280, "height": 720}, "audio": {"codec": "aac"}}}

            with patch("adapters.volcengine_video.query_video", return_value={
                "status": "SUCCEEDED", "video_url": "https://media.example/video.mp4"
            }):
                with patch("adapters.volcengine_video.download_video", side_effect=fake_download):
                    with patch("tools.video_task_worker.archive_video", side_effect=fake_archive):
                        result = poll_queued_task(queue, "p1::s1", root / "downloads", root / "archive")
            self.assertTrue(result["media_archived"])
            self.assertEqual(result["task"]["status"], "SUCCEEDED")
            self.assertEqual(result["acceptance"]["status"], "PASS")
            self.assertTrue(archived_file.is_file())


    def test_manual_completion_archives_actual_file_and_marks_muse_succeeded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("muse")])
            transition_task(queue, "p1::s1", "SUBMITTING")
            transition_task(queue, "p1::s1", "MANUAL_HANDOFF", note="handoff ready")
            source = root / "muse-result.mp4"
            source.write_bytes(b"actual-media-placeholder")
            archived = root / "archive" / "p1" / "s1" / "source.mp4"

            def fake_archive(video, archive_root, project_id, shot_id, platform, provider_task_id):
                self.assertEqual(video, source)
                self.assertEqual(platform, "muse")
                self.assertIsNone(provider_task_id)
                archived.parent.mkdir(parents=True, exist_ok=True)
                archived.write_bytes(source.read_bytes())
                return {"video_path": str(archived), "manifest_path": str(archived.parent / "media-manifest.json"), "sha256": "b" * 64, "media": {"duration_seconds": 5.0, "video": {"width": 1280, "height": 720}, "audio": {"codec": "aac"}}}

            with patch("tools.video_task_worker.archive_video", side_effect=fake_archive):
                result = complete_manual_task(queue, "p1::s1", source, root / "archive")
            self.assertEqual(result["task"]["status"], "SUCCEEDED")
            self.assertTrue(result["media_archived"])
            self.assertEqual(result["acceptance"]["status"], "PASS")
            self.assertFalse(result["provider_api_call_performed"])
            self.assertIsNone(_read(queue)["tasks"][0]["provider_task_id"])
            self.assertTrue(archived.is_file())

    def test_manual_batch_imports_multiple_real_files_and_preserves_shot_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            requests = [
                {"schema_version": "1.0.0", "project_id": "p1", "shot_id": shot,
                 "platform": platform, "prompt": "A continuous shot."}
                for shot, platform in [("s1", "muse"), ("s2", "libtv")]
            ]
            create_queue(queue, requests)
            for shot in ("s1", "s2"):
                transition_task(queue, f"p1::{shot}", "SUBMITTING")
                transition_task(queue, f"p1::{shot}", "MANUAL_HANDOFF")
            media_root = root / "incoming"
            media_root.mkdir()
            (media_root / "shot-01.mp4").write_bytes(b"video-one")
            (media_root / "shot-02.mp4").write_bytes(b"video-two")
            manifest = root / "mapping.json"
            manifest.write_text(json.dumps({
                "schema_version": "1.0.0",
                "entries": [
                    {"task_id": "p1::s1", "video_file": "shot-01.mp4"},
                    {"task_id": "p1::s2", "video_file": "shot-02.mp4"},
                ],
            }), encoding="utf-8")

            def fake_archive(source, archive_root, project_id, shot_id, platform, provider_task_id):
                target = archive_root / project_id / shot_id / "source.mp4"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(source.read_bytes())
                return {"video_path": str(target), "manifest_path": str(target.parent / "media-manifest.json"),
                        "sha256": "a" * 64, "media": {"duration_seconds": 5.0}}

            with patch("tools.video_task_worker.archive_video", side_effect=fake_archive):
                with patch("tools.video_task_worker.evaluate_shot_media", return_value={"status": "PASS"}):
                    with patch("tools.video_task_worker.write_acceptance_report", side_effect=lambda report, path: path):
                        result = complete_manual_batch(queue, manifest, media_root, root / "archive")
            self.assertEqual(result["status"], "COMPLETED")
            self.assertEqual(result["succeeded_count"], 2)
            self.assertEqual([item["task_id"] for item in result["results"]], ["p1::s1", "p1::s2"])
            self.assertFalse(result["provider_api_calls_performed"])
            self.assertFalse(result["provider_task_ids_created"])
            self.assertEqual([task["status"] for task in _read(queue)["tasks"]], ["SUCCEEDED", "SUCCEEDED"])

    def test_manual_batch_preflight_rejects_duplicate_or_outside_files_before_any_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            requests = [
                {"schema_version": "1.0.0", "project_id": "p1", "shot_id": shot,
                 "platform": "muse", "prompt": "A continuous shot."}
                for shot in ("s1", "s2")
            ]
            create_queue(queue, requests)
            for shot in ("s1", "s2"):
                transition_task(queue, f"p1::{shot}", "SUBMITTING")
                transition_task(queue, f"p1::{shot}", "MANUAL_HANDOFF")
            media_root = root / "incoming"
            media_root.mkdir()
            (media_root / "one.mp4").write_bytes(b"video")
            manifest = root / "mapping.json"
            manifest.write_text(json.dumps({
                "schema_version": "1.0.0",
                "entries": [
                    {"task_id": "p1::s1", "video_file": "one.mp4"},
                    {"task_id": "p1::s2", "video_file": "../outside.mp4"},
                ],
            }), encoding="utf-8")
            with patch("tools.video_task_worker.archive_video") as archive:
                with self.assertRaisesRegex(WorkerError, "stay inside media_root"):
                    complete_manual_batch(queue, manifest, media_root, root / "archive")
            archive.assert_not_called()
            self.assertEqual([task["status"] for task in _read(queue)["tasks"]], ["MANUAL_HANDOFF", "MANUAL_HANDOFF"])

    def test_manual_completion_rejects_non_handoff_or_direct_provider_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("muse")])
            with self.assertRaisesRegex(WorkerError, "MANUAL_HANDOFF"):
                complete_manual_task(queue, "p1::s1", root / "missing.mp4", root / "archive")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("jimeng_visual")])
            transition_task(queue, "p1::s1", "SUBMITTING")
            transition_task(queue, "p1::s1", "MANUAL_HANDOFF", note="invalid fixture state")
            with self.assertRaisesRegex(WorkerError, "only for Muse and LibTV"):
                complete_manual_task(queue, "p1::s1", root / "missing.mp4", root / "archive")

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
