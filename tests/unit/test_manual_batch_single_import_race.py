"""Concurrency regression test for batch vs single manual media import."""
import json
import multiprocessing
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.video_task_queue import create_queue, transition_task, _read
from tools.video_task_worker import complete_manual_batch, complete_manual_task
from tools.media_archive import archive_video as real_archive_video
from tools.video_task_queue import _queue_lock


class ManualBatchSingleImportRaceTests(unittest.TestCase):
    def test_batch_and_single_import_share_one_task_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [{
                "schema_version": "1.0.0",
                "project_id": "p1",
                "shot_id": "s1",
                "platform": "muse",
                "prompt": "A continuous shot.",
            }])
            transition_task(queue, "p1::s1", "SUBMITTING")
            transition_task(queue, "p1::s1", "MANUAL_HANDOFF")

            media_root = root / "incoming"
            media_root.mkdir()
            source = media_root / "result.mp4"
            source.write_bytes(b"one actual imported media payload")
            manifest = root / "mapping.json"
            manifest.write_text(json.dumps({
                "schema_version": "1.0.0",
                "entries": [{"task_id": "p1::s1", "video_file": "result.mp4"}],
            }), encoding="utf-8")

            archive_calls = []
            archive_guard = threading.Lock()

            def fake_archive(source_path, archive_root, task, asset):
                with archive_guard:
                    archive_calls.append(source_path)
                # Hold the per-task lock long enough for the competing worker
                # to reach the same import operation.
                time.sleep(0.08)
                archived_video = root / "archive" / "p1" / "s1" / "source.mp4"
                archived_video.parent.mkdir(parents=True, exist_ok=True)
                archived_video.write_bytes(source_path.read_bytes())
                return {
                    "video_path": str(archived_video),
                    "manifest_path": str(root / "archive" / "p1" / "s1" / "media-manifest.json"),
                    "asset_id": "source",
                    "asset_version": "1",
                    "asset_role": "source",
                    "parent_asset_id": None,
                    "parent_asset_sha256": None,
                    "sha256": "a" * 64,
                    "size_bytes": source_path.stat().st_size,
                    "media": {
                        "duration_seconds": 5.0,
                        "video": {"width": 1280, "height": 720},
                        "audio": {"codec": "aac"},
                    },
                    "reused_existing": False,
                    "provider_task_id": None,
                }

            start = threading.Barrier(3)
            outcomes = []
            outcome_guard = threading.Lock()

            def run_batch():
                start.wait()
                try:
                    result = complete_manual_batch(queue, manifest, media_root, root / "archive")
                    outcome = ("batch", result["status"])
                except Exception as exc:
                    outcome = ("batch", type(exc).__name__)
                with outcome_guard:
                    outcomes.append(outcome)

            def run_single():
                start.wait()
                try:
                    result = complete_manual_task(queue, "p1::s1", source, root / "archive")
                    outcome = ("single", result["task"]["status"])
                except Exception as exc:
                    outcome = ("single", type(exc).__name__)
                with outcome_guard:
                    outcomes.append(outcome)

            with patch("tools.video_task_worker._archive_or_reuse_asset", side_effect=fake_archive):
                with patch("tools.video_task_worker.evaluate_shot_media", return_value={"status": "PASS"}):
                    with patch("tools.video_task_worker.write_acceptance_report", side_effect=lambda report, path: path):
                        workers = [
                            threading.Thread(target=run_batch),
                            threading.Thread(target=run_single),
                        ]
                        for worker in workers:
                            worker.start()
                        start.wait()
                        for worker in workers:
                            worker.join(timeout=5)
                        self.assertTrue(all(not worker.is_alive() for worker in workers))

            self.assertEqual(len(archive_calls), 1, "the same task media must be archived only once")
            self.assertEqual(_read(queue)["tasks"][0]["status"], "SUCCEEDED")
            successful = [item for item in outcomes if item[1] in {"COMPLETED", "SUCCEEDED"}]
            self.assertEqual(len(successful), 1, outcomes)


    def test_multi_asset_batch_and_single_import_share_one_task_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [{
                "schema_version": "1.0.0",
                "project_id": "p1",
                "shot_id": "s1",
                "platform": "muse",
                "prompt": "A continuous shot.",
            }])
            transition_task(queue, "p1::s1", "SUBMITTING")
            transition_task(queue, "p1::s1", "MANUAL_HANDOFF")

            media_root = root / "incoming"
            media_root.mkdir()
            source = media_root / "source-10s.mp4"
            derivative = media_root / "cut-5s.mp4"
            source.write_bytes(b"source-ten-seconds")
            derivative.write_bytes(b"derivative-five-seconds")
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

            archive_calls = []
            archive_guard = threading.Lock()

            def fake_archive(source_path, archive_root, task, asset):
                asset_id = (asset or {}).get("asset_id", "source")
                asset_role = (asset or {}).get("asset_role", "source")
                with archive_guard:
                    archive_calls.append(asset_id)
                time.sleep(0.08)
                if asset_id == "source":
                    archived_video = root / "archive" / "p1" / "s1" / "source.mp4"
                    sha256 = "a" * 64
                else:
                    archived_video = root / "archive" / "p1" / "s1" / "assets" / asset_id / source_path.name
                    sha256 = "b" * 64
                archived_video.parent.mkdir(parents=True, exist_ok=True)
                archived_video.write_bytes(source_path.read_bytes())
                return {
                    "video_path": str(archived_video.resolve()),
                    "manifest_path": str(archived_video.parent / "media-manifest.json"),
                    "asset_id": asset_id,
                    "asset_version": (asset or {}).get("asset_version", "1"),
                    "asset_role": asset_role,
                    "parent_asset_id": (asset or {}).get("parent_asset_id"),
                    "parent_asset_sha256": None,
                    "sha256": sha256,
                    "size_bytes": source_path.stat().st_size,
                    "media": {"duration_seconds": 10.0 if asset_id == "source" else 5.0},
                    "reused_existing": False,
                    "provider_task_id": None,
                }

            start = threading.Barrier(3)
            outcomes = []
            outcome_guard = threading.Lock()

            def record_outcome(kind, call):
                start.wait()
                try:
                    result = call()
                    outcome = (kind, result["status"] if kind == "batch" else result["task"]["status"])
                except Exception as exc:
                    outcome = (kind, type(exc).__name__)
                with outcome_guard:
                    outcomes.append(outcome)

            workers = [
                threading.Thread(target=record_outcome, args=(
                    "batch", lambda: complete_manual_batch(queue, manifest, media_root, root / "archive")
                )),
                threading.Thread(target=record_outcome, args=(
                    "single", lambda: complete_manual_task(queue, "p1::s1", source, root / "archive")
                )),
            ]

            with patch("tools.video_task_worker._archive_or_reuse_asset", side_effect=fake_archive):
                with patch("tools.video_task_worker.evaluate_shot_media", return_value={"status": "PASS"}):
                    with patch("tools.video_task_worker.write_acceptance_report", side_effect=lambda report, path: path):
                        for worker in workers:
                            worker.start()
                        start.wait()
                        for worker in workers:
                            worker.join(timeout=5)
                        self.assertTrue(all(not worker.is_alive() for worker in workers))

            self.assertEqual(_read(queue)["tasks"][0]["status"], "SUCCEEDED")
            self.assertEqual(archive_calls.count("source"), 1, archive_calls)
            self.assertLessEqual(archive_calls.count("cut-5s"), 1, archive_calls)
            successful = [item for item in outcomes if item[1] in {"COMPLETED", "SUCCEEDED"}]
            self.assertEqual(len(successful), 1, outcomes)
            if "cut-5s" in archive_calls:
                self.assertEqual(dict(outcomes)["batch"], "COMPLETED")
                self.assertNotEqual(dict(outcomes)["single"], "SUCCEEDED")
            else:
                self.assertEqual(dict(outcomes)["single"], "SUCCEEDED")
                self.assertNotEqual(dict(outcomes)["batch"], "COMPLETED")


def _acquire_lock_in_child(lock_target, acquired):
    """Child-process target used to verify OS-visible task lock exclusion."""
    from tools.video_task_queue import _queue_lock
    with _queue_lock(lock_target):
        acquired.set()


class ManualImportProcessAndRecoveryTests(unittest.TestCase):
    def test_task_import_lock_serializes_separate_processes(self):
        context = multiprocessing.get_context("fork")
        with tempfile.TemporaryDirectory() as tmp:
            queue = Path(tmp) / "queue.json"
            task_id = "p1::s1"
            token = __import__("hashlib").sha256(task_id.encode("utf-8")).hexdigest()[:16]
            lock_target = queue.with_name(queue.name + f".{token}.manual-import")
            acquired = context.Event()
            child = context.Process(
                target=_acquire_lock_in_child,
                args=(lock_target, acquired),
            )
            with _queue_lock(lock_target):
                child.start()
                self.assertFalse(
                    acquired.wait(0.2),
                    "a second process entered while the task import lock was held",
                )
            child.join(timeout=5)
            self.assertFalse(child.is_alive(), "child process remained blocked after lock release")
            self.assertEqual(child.exitcode, 0)
            self.assertTrue(acquired.is_set())

    def test_multi_asset_batch_recovers_after_derivative_archive_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            queue = root / "queue.json"
            create_queue(queue, [{
                "schema_version": "1.0.0",
                "project_id": "p1",
                "shot_id": "s1",
                "platform": "muse",
                "prompt": "A continuous shot.",
            }])
            transition_task(queue, "p1::s1", "SUBMITTING")
            transition_task(queue, "p1::s1", "MANUAL_HANDOFF")

            media_root = root / "incoming"
            media_root.mkdir()
            source = media_root / "source-10s.mp4"
            derivative = media_root / "cut-5s.mp4"
            source.write_bytes(b"verified-source-video-bytes")
            derivative.write_bytes(b"verified-derivative-video-bytes")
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

            def fake_probe(path):
                return {
                    "duration_seconds": 10.0 if path.name == source.name else 5.0,
                    "video": {"width": 1280, "height": 720},
                    "audio": {"codec": "aac"},
                }

            original_archive = real_archive_video
            failed_once = {"value": False}

            def fail_derivative_once(*args, **kwargs):
                if kwargs.get("asset_role") == "derivative" and not failed_once["value"]:
                    failed_once["value"] = True
                    raise RuntimeError("simulated derivative archive interruption")
                return original_archive(*args, **kwargs)

            archive_root = root / "archive"
            with patch("tools.media_archive.probe", side_effect=fake_probe):
                with patch("tools.video_task_worker.archive_video", side_effect=fail_derivative_once):
                    with patch("tools.video_task_worker.evaluate_shot_media", return_value={"status": "PASS"}):
                        first = complete_manual_batch(queue, manifest, media_root, archive_root)

                self.assertEqual(first["status"], "ERROR")
                self.assertEqual(_read(queue)["tasks"][0]["status"], "MANUAL_HANDOFF")
                source_manifest = archive_root / "p1" / "s1" / "media-manifest.json"
                derivative_manifest = (
                    archive_root / "p1" / "s1" / "assets" / "cut-5s" / "media-manifest.json"
                )
                self.assertTrue(source_manifest.is_file())
                self.assertFalse(derivative_manifest.exists())

                with patch("tools.video_task_worker.evaluate_shot_media", return_value={"status": "PASS"}):
                    second = complete_manual_batch(queue, manifest, media_root, archive_root)

            self.assertEqual(second["status"], "COMPLETED")
            self.assertEqual(_read(queue)["tasks"][0]["status"], "SUCCEEDED")
            self.assertTrue(derivative_manifest.is_file())
            self.assertTrue(second["results"][0]["assets"][0]["reused_existing"])
            self.assertFalse(second["results"][0]["assets"][1]["reused_existing"])
            self.assertEqual(
                Path(second["results"][0]["assets"][0]["video_path"]).read_bytes(),
                source.read_bytes(),
            )
            self.assertEqual(
                Path(second["results"][0]["assets"][1]["video_path"]).read_bytes(),
                derivative.read_bytes(),
            )


if __name__ == "__main__":
    unittest.main()
