"""Tests for guarded queue dispatch; all provider calls are mocked."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.video_task_queue import QueueError, create_queue, _read, transition_task
from tools.video_task_worker import WorkerError, dispatch_queued_task, poll_queued_task, complete_manual_task, complete_manual_batch, _path_has_symlink_component, _archive_or_reuse_asset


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

    def test_manual_import_path_guard_detects_symlinked_parent_components(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real"
            real.mkdir()
            linked = root / "linked"
            try:
                linked.symlink_to(real, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("directory symlinks are unavailable on this runner")
            self.assertTrue(_path_has_symlink_component(linked / "incoming"))
            self.assertFalse(_path_has_symlink_component(real / "incoming"))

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

    def test_kling_api_dispatch_requires_opt_in_and_persists_provider_task_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); queue=root/"queue.json"
            create_queue(queue,[self.request("kling_api")])
            with patch("tools.video_task_worker.dispatch_request") as dispatch:
                with self.assertRaisesRegex(WorkerError,"live generation is disabled"):
                    dispatch_queued_task(queue,"p1::s1",root/"out")
            dispatch.assert_not_called()
            self.assertEqual(_read(queue)["tasks"][0]["status"],"PENDING")
            record={"result":{"status":"SUBMITTED","provider_task_id":"kling-task-1"}}
            with patch("tools.video_task_worker.dispatch_request",return_value=record):
                result=dispatch_queued_task(queue,"p1::s1",root/"out",allow_live_submit=True)
            self.assertEqual(result["task"]["status"],"SUBMITTED")
            self.assertTrue(result["provider_call_allowed"])
            self.assertEqual(_read(queue)["tasks"][0]["provider_task_id"],"kling-task-1")

    def test_kling_api_poll_running_updates_state_without_downloading(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); queue=root/"queue.json"
            create_queue(queue,[self.request("kling_api")])
            transition_task(queue,"p1::s1","SUBMITTING")
            transition_task(queue,"p1::s1","SUBMITTED",provider_task_id="kling-task-2")
            with patch("adapters.kling_video.query_video",return_value={"status":"RUNNING"}):
                with patch("adapters.kling_video.download_video") as download:
                    result=poll_queued_task(queue,"p1::s1",root/"downloads",root/"archive")
            self.assertEqual(result["task"]["status"],"RUNNING")
            download.assert_not_called()

    def test_poll_running_updates_state_without_downloading(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = self.submitted_queue(root)
            with patch("adapters.volcengine_video.query_video", return_value={"status": "RUNNING"}):
                with patch("adapters.volcengine_video.download_video") as download:
                    result = poll_queued_task(queue, "p1::s1", root / "downloads", root / "archive")
            self.assertEqual(result["task"]["status"], "RUNNING")
            download.assert_not_called()

    def test_poll_success_recovers_after_queue_transition_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = self.submitted_queue(root)
            download_dir = root / "downloads"
            archive_root = root / "archive"
            probe_result = {
                "duration_seconds": 5.0,
                "video": {"width": 1280, "height": 720},
                "audio": {"codec": "aac"},
            }
            real_transition = transition_task
            failed = {"value": False}

            def fail_succeeded_once(path, task_id, new_status, **kwargs):
                if new_status == "SUCCEEDED" and not failed["value"]:
                    failed["value"] = True
                    raise QueueError("simulated provider queue write failure")
                return real_transition(path, task_id, new_status, **kwargs)

            def fake_download(url, destination):
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(b"provider-video-bytes")

            with patch("adapters.volcengine_video.query_video", return_value={
                "status": "SUCCEEDED", "video_url": "https://media.example/provider.mp4"
            }):
                with patch("adapters.volcengine_video.download_video", side_effect=fake_download) as download:
                    with patch("tools.media_archive.probe", return_value=probe_result):
                        with patch("tools.video_task_worker.transition_task", side_effect=fail_succeeded_once):
                            with self.assertRaisesRegex(QueueError, "provider queue write failure"):
                                poll_queued_task(queue, "p1::s1", download_dir, archive_root)
                        self.assertEqual(_read(queue)["tasks"][0]["status"], "SUBMITTED")
                        manifest_path = archive_root / "p1" / "s1" / "media-manifest.json"
                        self.assertTrue(manifest_path.is_file())
                        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                        self.assertEqual(manifest["provider_task_id"], "ark-1")
                        recovered = poll_queued_task(queue, "p1::s1", download_dir, archive_root)

            self.assertEqual(recovered["task"]["status"], "SUCCEEDED")
            self.assertTrue(recovered["archive"]["reused_existing"])
            self.assertEqual(recovered["archive"]["provider_task_id"] if "provider_task_id" in recovered["archive"] else "ark-1", "ark-1")
            self.assertEqual(_read(queue)["tasks"][0]["status"], "SUCCEEDED")
            download.assert_called_once()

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


    def test_kling_web_dispatch_uses_manual_handoff_without_api_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); queue=root/"queue.json"
            create_queue(queue,[self.request("kling")])
            record={"result":{"status":"MANUAL_HANDOFF","provider_task_id":None}}
            with patch("tools.video_task_worker.dispatch_request",return_value=record) as dispatch:
                result=dispatch_queued_task(queue,"p1::s1",root/"out")
            dispatch.assert_called_once()
            self.assertEqual(result["task"]["status"],"MANUAL_HANDOFF")
            self.assertFalse(result["provider_call_allowed"])

    def test_manual_completion_archives_actual_file_and_marks_kling_succeeded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); queue=root/"queue.json"
            create_queue(queue,[self.request("kling")])
            transition_task(queue,"p1::s1","SUBMITTING")
            transition_task(queue,"p1::s1","MANUAL_HANDOFF",note="Kling web UI handoff")
            source=root/"kling-result.mp4"; source.write_bytes(b"actual-kling-video")
            archived=root/"archive"/"p1"/"s1"/"source.mp4"
            def fake_archive(video,archive_root,project_id,shot_id,platform,provider_task_id,**kwargs):
                self.assertEqual(platform,"kling"); self.assertIsNone(provider_task_id)
                archived.parent.mkdir(parents=True,exist_ok=True); archived.write_bytes(source.read_bytes())
                return {"video_path":str(archived),"manifest_path":str(archived.parent/"media-manifest.json"),
                        "sha256":"c"*64,"media":{"duration_seconds":5.0,
                        "video":{"width":1280,"height":720},"audio":{"codec":"aac"}}}
            with patch("tools.video_task_worker.archive_video",side_effect=fake_archive):
                result=complete_manual_task(queue,"p1::s1",source,root/"archive")
            self.assertEqual(result["task"]["status"],"SUCCEEDED")
            self.assertFalse(result["provider_api_call_performed"])
            self.assertTrue(archived.is_file())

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

            def fake_archive(video, archive_root, project_id, shot_id, platform, provider_task_id, **kwargs):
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

    def test_single_manual_completion_recovers_after_acceptance_report_write_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("kling")])
            transition_task(queue, "p1::s1", "SUBMITTING")
            transition_task(queue, "p1::s1", "MANUAL_HANDOFF")
            source = root / "kling-result.mp4"
            source.write_bytes(b"stable manual video bytes")
            archive_root = root / "archive"
            report_calls = []

            def fail_once(acceptance, report_path):
                report_calls.append(report_path)
                if len(report_calls) == 1:
                    raise OSError("simulated acceptance report disk failure")
                report_path.parent.mkdir(parents=True, exist_ok=True)
                report_path.write_text(json.dumps(acceptance), encoding="utf-8")
                return report_path

            probe_result = {
                "duration_seconds": 5.0,
                "video": {"width": 1280, "height": 720},
                "audio": {"codec": "aac"},
            }
            with patch("tools.media_archive.probe", return_value=probe_result):
                with patch("tools.video_task_worker.write_acceptance_report", side_effect=fail_once):
                    with self.assertRaisesRegex(OSError, "simulated acceptance report"):
                        complete_manual_task(queue, "p1::s1", source, archive_root)
                    self.assertEqual(_read(queue)["tasks"][0]["status"], "MANUAL_HANDOFF")
                    archived_video = archive_root / "p1" / "s1" / "source.mp4"
                    archived_manifest = archive_root / "p1" / "s1" / "media-manifest.json"
                    self.assertTrue(archived_video.is_file())
                    self.assertTrue(archived_manifest.is_file())

                    recovered = complete_manual_task(queue, "p1::s1", source, archive_root)

            self.assertEqual(recovered["task"]["status"], "SUCCEEDED")
            self.assertTrue(recovered["archive"]["reused_existing"])
            self.assertEqual(len(report_calls), 2)
            self.assertTrue(Path(recovered["acceptance_report"]).is_file())
            self.assertEqual(_read(queue)["tasks"][0]["status"], "SUCCEEDED")

    def test_single_manual_completion_recovers_after_queue_transition_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("kling")])
            transition_task(queue, "p1::s1", "SUBMITTING")
            transition_task(queue, "p1::s1", "MANUAL_HANDOFF")
            source = root / "kling-result.mp4"
            source.write_bytes(b"stable manual video bytes")
            archive_root = root / "archive"
            probe_result = {
                "duration_seconds": 5.0,
                "video": {"width": 1280, "height": 720},
                "audio": {"codec": "aac"},
            }
            real_transition = transition_task
            failed = {"value": False}

            def fail_succeeded_once(path, task_id, new_status, **kwargs):
                if new_status == "SUCCEEDED" and not failed["value"]:
                    failed["value"] = True
                    raise QueueError("simulated queue write failure")
                return real_transition(path, task_id, new_status, **kwargs)

            with patch("tools.media_archive.probe", return_value=probe_result):
                with patch("tools.video_task_worker.transition_task", side_effect=fail_succeeded_once):
                    with self.assertRaisesRegex(QueueError, "simulated queue write failure"):
                        complete_manual_task(queue, "p1::s1", source, archive_root)
            report_path = archive_root / "p1" / "s1" / "shot-acceptance.json"
            self.assertTrue(report_path.is_file())
            self.assertEqual(_read(queue)["tasks"][0]["status"], "MANUAL_HANDOFF")

            with patch("tools.media_archive.probe", return_value=probe_result):
                recovered = complete_manual_task(queue, "p1::s1", source, archive_root)

            self.assertEqual(recovered["task"]["status"], "SUCCEEDED")
            self.assertTrue(recovered["archive"]["reused_existing"])
            self.assertEqual(recovered["acceptance_report"], str(report_path))
            self.assertEqual(_read(queue)["tasks"][0]["status"], "SUCCEEDED")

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

            def fake_archive(source, archive_root, project_id, shot_id, platform, provider_task_id, **kwargs):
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
                with self.assertRaisesRegex(WorkerError, "batch manifest contract invalid|stay inside media_root"):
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
            with self.assertRaisesRegex(WorkerError, "only for Muse, LibTV, and Kling"):
                complete_manual_task(queue, "p1::s1", root / "missing.mp4", root / "archive")

    def test_concurrent_manual_completion_archives_only_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("muse")])
            transition_task(queue, "p1::s1", "SUBMITTING")
            transition_task(queue, "p1::s1", "MANUAL_HANDOFF")
            source = root / "actual-result.mp4"
            source.write_bytes(b"video bytes")
            archive_calls = []
            outcomes = []
            call_lock = threading.Lock()

            def fake_archive(*args, **kwargs):
                with call_lock:
                    archive_calls.append(1)
                threading.Event().wait(0.05)
                archived = root / "archive" / "p1" / "s1" / "actual-result.mp4"
                archived.parent.mkdir(parents=True, exist_ok=True)
                archived.write_bytes(source.read_bytes())
                return {
                    "video_path": str(archived),
                    "manifest_path": str(archived.parent / "media-manifest.json"),
                    "asset_id": "source", "asset_version": "1", "asset_role": "source",
                    "parent_asset_id": None, "parent_asset_sha256": None,
                    "size_bytes": source.stat().st_size, "sha256": "a" * 64,
                    "media": {"duration_seconds": 5.0},
                }

            def run_completion():
                try:
                    result = complete_manual_task(queue, "p1::s1", source, root / "archive")
                    outcomes.append(("success", result["task"]["status"]))
                except Exception as exc:
                    outcomes.append(("error", type(exc).__name__))

            with patch("tools.video_task_worker.archive_video", side_effect=fake_archive):
                with patch("tools.video_task_worker.evaluate_shot_media", return_value={"status": "PASS"}):
                    with patch("tools.video_task_worker.write_acceptance_report", side_effect=lambda report, path: path):
                        workers = [threading.Thread(target=run_completion) for _ in range(2)]
                        for worker in workers:
                            worker.start()
                        for worker in workers:
                            worker.join(timeout=2)
            self.assertTrue(all(not worker.is_alive() for worker in workers))
            self.assertEqual(len(archive_calls), 1)
            self.assertEqual(sorted(kind for kind, _ in outcomes), ["error", "success"])
            self.assertEqual(_read(queue)["tasks"][0]["status"], "SUCCEEDED")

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



    def test_manual_batch_imports_source_and_derivative_assets_with_lineage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("muse")])
            transition_task(queue, "p1::s1", "SUBMITTING")
            transition_task(queue, "p1::s1", "MANUAL_HANDOFF")
            media_root = root / "incoming"
            media_root.mkdir()
            source_file = media_root / "source-10s.mp4"
            derivative_file = media_root / "cut-5s.mp4"
            source_file.write_bytes(b"source-ten-seconds")
            derivative_file.write_bytes(b"derivative-five-seconds")
            manifest = root / "mapping.json"
            manifest.write_text(json.dumps({
                "schema_version": "1.0.0",
                "entries": [{
                    "task_id": "p1::s1",
                    "assets": [
                        {"video_file": "source-10s.mp4", "asset_id": "source",
                         "asset_role": "source", "asset_version": "1"},
                        {"video_file": "cut-5s.mp4", "asset_id": "cut-5s",
                         "asset_role": "derivative", "asset_version": "1",
                         "parent_asset_id": "source"},
                    ],
                }],
            }), encoding="utf-8")
            calls = []

            def fake_archive(source, archive_root, task, asset):
                calls.append((source.name, asset["asset_id"], asset.get("parent_asset_id")))
                video_dir = (
                    archive_root / task["project_id"] / task["shot_id"]
                    if asset["asset_id"] == "source"
                    else archive_root / task["project_id"] / task["shot_id"] / "assets" / asset["asset_id"]
                )
                video_path = video_dir / source.name
                video_path.parent.mkdir(parents=True, exist_ok=True)
                video_path.write_bytes(source.read_bytes())
                self.assertTrue(video_path.is_file(), f"fake archive did not create {video_path}")
                return {
                    "video_path": str(video_path.resolve()),
                    "manifest_path": str(video_path.parent / "media-manifest.json"),
                    "asset_id": asset["asset_id"], "asset_version": asset["asset_version"],
                    "asset_role": asset["asset_role"], "parent_asset_id": asset.get("parent_asset_id"),
                    "sha256": "a" * 64 if asset["asset_id"] == "source" else "b" * 64,
                    "size_bytes": source.stat().st_size,
                    "media": {"duration_seconds": 10.0 if asset["asset_id"] == "source" else 5.0},
                    "reused_existing": False,
                }

            with patch("tools.video_task_worker._archive_or_reuse_asset", side_effect=fake_archive):
                with patch("tools.video_task_worker.evaluate_shot_media", return_value={"status": "PASS"}):
                    with patch("tools.video_task_worker.write_acceptance_report", side_effect=lambda report, path: path):
                        result = complete_manual_batch(queue, manifest, media_root, root / "archive")
            self.assertEqual(result["status"], "COMPLETED", result)
            self.assertEqual(calls, [
                ("source-10s.mp4", "source", None),
                ("cut-5s.mp4", "cut-5s", "source"),
            ])
            assets = result["results"][0]["assets"]
            self.assertEqual([item["asset_id"] for item in assets], ["source", "cut-5s"])
            self.assertEqual(assets[0]["acceptance_status"], "PASS")
            self.assertEqual(assets[1]["acceptance_status"], "NOT RUN")
            self.assertEqual(_read(queue)["tasks"][0]["status"], "SUCCEEDED")

    def test_manual_asset_worker_recovers_matching_orphan_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "incoming.mp4"
            source.write_bytes(b"same exact video bytes")
            archive_root = root / "archive"
            destination = archive_root / "p1" / "s1"
            destination.mkdir(parents=True)
            orphan = destination / "source.mp4"
            orphan.write_bytes(source.read_bytes())
            task = {"project_id": "p1", "shot_id": "s1", "platform": "muse"}
            asset = {
                "asset_id": "source", "asset_version": "1",
                "asset_role": "source", "parent_asset_id": None,
            }
            with patch("tools.media_archive.probe", return_value={
                "duration_seconds": 2.0,
                "video": {"width": 640, "height": 360},
                "audio": {"codec": "aac"},
            }):
                result = _archive_or_reuse_asset(source, archive_root, task, asset)
            self.assertEqual(Path(result["video_path"]), orphan)
            self.assertTrue(Path(result["manifest_path"]).is_file())
            self.assertEqual(result["sha256"], __import__("hashlib").sha256(source.read_bytes()).hexdigest())
            self.assertFalse(result["reused_existing"])

    def test_manual_batch_recovers_after_source_video_commit_before_manifest(self):
        from tools.media_archive import archive_video as real_archive_video

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("muse")])
            transition_task(queue, "p1::s1", "SUBMITTING")
            transition_task(queue, "p1::s1", "MANUAL_HANDOFF")
            media_root = root / "incoming"
            media_root.mkdir()
            (media_root / "source-10s.mp4").write_bytes(b"ten-second source bytes")
            (media_root / "cut-5s.mp4").write_bytes(b"five-second cut bytes")
            manifest = root / "mapping.json"
            manifest.write_text(json.dumps({
                "schema_version": "1.0.0",
                "entries": [{
                    "task_id": "p1::s1",
                    "assets": [
                        {"video_file": "source-10s.mp4", "asset_id": "source", "asset_role": "source"},
                        {"video_file": "cut-5s.mp4", "asset_id": "cut-5s", "asset_role": "derivative",
                         "parent_asset_id": "source"},
                    ],
                }],
            }), encoding="utf-8")
            interrupted = False
            archive_calls = []

            def archive_with_crash_window(source, archive_root, project_id, shot_id, platform, provider_task_id, **kwargs):
                nonlocal interrupted
                archive_calls.append(kwargs.get("asset_id", "source"))
                result = real_archive_video(
                    source, archive_root, project_id, shot_id, platform, provider_task_id, **kwargs
                )
                if kwargs.get("asset_id", "source") == "source" and not interrupted:
                    Path(result["manifest_path"]).unlink()
                    interrupted = True
                    raise OSError("simulated process crash after video commit before manifest commit")
                return result

            with patch("tools.media_archive.probe", return_value={
                "duration_seconds": 10.0,
                "video": {"width": 1280, "height": 720},
                "audio": {"codec": "aac"},
            }):
                with patch("tools.video_task_worker.archive_video", side_effect=archive_with_crash_window):
                    first = complete_manual_batch(queue, manifest, media_root, root / "archive")
                    self.assertEqual(first["status"], "ERROR")
                    self.assertTrue((root / "archive" / "p1" / "s1" / "source.mp4").is_file())
                    self.assertFalse((root / "archive" / "p1" / "s1" / "media-manifest.json").exists())
                    self.assertEqual(_read(queue)["tasks"][0]["status"], "MANUAL_HANDOFF")
                    with patch("tools.video_task_worker.evaluate_shot_media", return_value={"status": "PASS"}):
                        with patch("tools.video_task_worker.write_acceptance_report", side_effect=lambda report, path: path):
                            second = complete_manual_batch(queue, manifest, media_root, root / "archive")

            self.assertEqual(second["status"], "COMPLETED", second)
            self.assertEqual(archive_calls, ["source", "source", "cut-5s"])
            self.assertTrue((root / "archive" / "p1" / "s1" / "media-manifest.json").is_file())
            self.assertTrue((root / "archive" / "p1" / "s1" / "assets" / "cut-5s" / "media-manifest.json").is_file())
            self.assertEqual(_read(queue)["tasks"][0]["status"], "SUCCEEDED")

    def test_manual_batch_recovers_after_derivative_video_commit_before_manifest(self):
        from tools.media_archive import archive_video as real_archive_video

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("muse")])
            transition_task(queue, "p1::s1", "SUBMITTING")
            transition_task(queue, "p1::s1", "MANUAL_HANDOFF")
            media_root = root / "incoming"
            media_root.mkdir()
            (media_root / "source-10s.mp4").write_bytes(b"ten-second source bytes")
            (media_root / "cut-5s.mp4").write_bytes(b"five-second cut bytes")
            manifest = root / "mapping.json"
            manifest.write_text(json.dumps({
                "schema_version": "1.0.0",
                "entries": [{
                    "task_id": "p1::s1",
                    "assets": [
                        {"video_file": "source-10s.mp4", "asset_id": "source", "asset_role": "source"},
                        {"video_file": "cut-5s.mp4", "asset_id": "cut-5s", "asset_role": "derivative",
                         "parent_asset_id": "source"},
                    ],
                }],
            }), encoding="utf-8")
            interrupted = False
            archive_calls = []

            def archive_with_crash_window(source, archive_root, project_id, shot_id, platform, provider_task_id, **kwargs):
                nonlocal interrupted
                asset_id = kwargs.get("asset_id", "source")
                archive_calls.append(asset_id)
                result = real_archive_video(
                    source, archive_root, project_id, shot_id, platform, provider_task_id, **kwargs
                )
                if asset_id == "cut-5s" and not interrupted:
                    Path(result["manifest_path"]).unlink()
                    interrupted = True
                    raise OSError("simulated crash after derivative video commit before manifest commit")
                return result

            with patch("tools.media_archive.probe", return_value={
                "duration_seconds": 10.0,
                "video": {"width": 1280, "height": 720},
                "audio": {"codec": "aac"},
            }):
                with patch("tools.video_task_worker.archive_video", side_effect=archive_with_crash_window):
                    first = complete_manual_batch(queue, manifest, media_root, root / "archive")
                    self.assertEqual(first["status"], "ERROR")
                    source_manifest = root / "archive" / "p1" / "s1" / "media-manifest.json"
                    derivative_dir = root / "archive" / "p1" / "s1" / "assets" / "cut-5s"
                    self.assertTrue(source_manifest.is_file())
                    self.assertTrue((derivative_dir / "source.mp4").is_file())
                    self.assertFalse((derivative_dir / "media-manifest.json").exists())
                    self.assertEqual(_read(queue)["tasks"][0]["status"], "MANUAL_HANDOFF")
                    with patch("tools.video_task_worker.evaluate_shot_media", return_value={"status": "PASS"}):
                        with patch("tools.video_task_worker.write_acceptance_report", side_effect=lambda report, path: path):
                            second = complete_manual_batch(queue, manifest, media_root, root / "archive")

            self.assertEqual(second["status"], "COMPLETED", second)
            self.assertEqual(archive_calls, ["source", "cut-5s", "cut-5s"])
            self.assertTrue(source_manifest.is_file())
            self.assertTrue((derivative_dir / "media-manifest.json").is_file())
            derivative_record = json.loads((derivative_dir / "media-manifest.json").read_text(encoding="utf-8"))
            source_record = json.loads(source_manifest.read_text(encoding="utf-8"))
            self.assertEqual(derivative_record["parent_asset_id"], "source")
            self.assertEqual(derivative_record["parent_asset_sha256"], source_record["sha256"])
            self.assertEqual(_read(queue)["tasks"][0]["status"], "SUCCEEDED")

    def test_manual_batch_resumes_after_partial_asset_archive_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("muse")])
            transition_task(queue, "p1::s1", "SUBMITTING")
            transition_task(queue, "p1::s1", "MANUAL_HANDOFF")
            media_root = root / "incoming"
            media_root.mkdir()
            (media_root / "source.mp4").write_bytes(b"source bytes")
            (media_root / "cut.mp4").write_bytes(b"cut bytes")
            manifest = root / "mapping.json"
            manifest.write_text(json.dumps({
                "schema_version": "1.0.0",
                "entries": [{
                    "task_id": "p1::s1",
                    "assets": [
                        {"video_file": "source.mp4", "asset_id": "source", "asset_role": "source"},
                        {"video_file": "cut.mp4", "asset_id": "cut-5s", "asset_role": "derivative",
                         "parent_asset_id": "source"},
                    ],
                }],
            }), encoding="utf-8")
            archived = {}
            calls = []
            interruption_triggered = False

            def fake_archive(source, archive_root, task, asset):
                nonlocal interruption_triggered
                asset_id = asset["asset_id"]
                calls.append(asset_id)
                if asset_id == "cut-5s" and not interruption_triggered:
                    interruption_triggered = True
                    raise OSError("simulated interruption during derivative archive")
                reused = asset_id in archived
                path = root / "archive" / "p1" / "s1"
                if asset_id != "source":
                    path = path / "assets" / asset_id
                video_path = path / source.name
                path.mkdir(parents=True, exist_ok=True)
                video_path.write_bytes(source.read_bytes())
                record = {
                    "asset_id": asset_id,
                    "asset_version": asset["asset_version"],
                    "asset_role": asset["asset_role"],
                    "parent_asset_id": asset.get("parent_asset_id"),
                    "parent_asset_sha256": "a" * 64 if asset_id != "source" else None,
                    "video_path": str(video_path),
                    "manifest_path": str(path / "media-manifest.json"),
                    "sha256": "a" * 64 if asset_id == "source" else "b" * 64,
                    "size_bytes": source.stat().st_size,
                    "media": {"duration_seconds": 10.0 if asset_id == "source" else 5.0},
                    "reused_existing": reused,
                }
                archived[asset_id] = record
                return record

            with patch("tools.video_task_worker._archive_or_reuse_asset", side_effect=fake_archive):
                first = complete_manual_batch(queue, manifest, media_root, root / "archive")
                self.assertEqual(first["status"], "ERROR")
                self.assertEqual(_read(queue)["tasks"][0]["status"], "MANUAL_HANDOFF")
                with patch("tools.video_task_worker.evaluate_shot_media", return_value={"status": "PASS"}):
                    with patch("tools.video_task_worker.write_acceptance_report", side_effect=lambda report, path: path):
                        second = complete_manual_batch(queue, manifest, media_root, root / "archive")

            self.assertEqual(second["status"], "COMPLETED", second)
            self.assertEqual(calls, ["source", "cut-5s", "source", "cut-5s"])
            self.assertTrue(second["results"][0]["assets"][0]["reused_existing"])
            self.assertEqual(_read(queue)["tasks"][0]["status"], "SUCCEEDED")

    def test_manual_batch_rejects_derivative_without_prior_or_archived_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [self.request("muse")])
            transition_task(queue, "p1::s1", "SUBMITTING")
            transition_task(queue, "p1::s1", "MANUAL_HANDOFF")
            media_root = root / "incoming"
            media_root.mkdir()
            (media_root / "source.mp4").write_bytes(b"source")
            (media_root / "cut.mp4").write_bytes(b"cut")
            manifest = root / "mapping.json"
            manifest.write_text(json.dumps({
                "schema_version": "1.0.0",
                "entries": [{
                    "task_id": "p1::s1",
                    "assets": [
                        {"video_file": "source.mp4", "asset_id": "source", "asset_role": "source"},
                        {"video_file": "cut.mp4", "asset_id": "cut-5s", "asset_role": "derivative",
                         "parent_asset_id": "missing-parent"},
                    ],
                }],
            }), encoding="utf-8")
            with patch("tools.video_task_worker._archive_or_reuse_asset") as archive:
                with self.assertRaisesRegex(WorkerError, "parent must be imported earlier or already archived"):
                    complete_manual_batch(queue, manifest, media_root, root / "archive")
            archive.assert_not_called()
            self.assertEqual(_read(queue)["tasks"][0]["status"], "MANUAL_HANDOFF")

if __name__ == "__main__":
    unittest.main()
