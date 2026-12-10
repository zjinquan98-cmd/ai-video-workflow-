"""State-machine tests for the per-shot video task queue; no provider calls."""
import json
import tempfile
import threading
import unittest
from pathlib import Path

from tools.video_task_queue import QueueError, create_queue, retry_task, transition_task, _read


class VideoTaskQueueTests(unittest.TestCase):
    def request(self, shot="shot-01", platform="muse"):
        return {"schema_version": "1.0.0", "project_id": "project-1",
                "shot_id": shot, "platform": platform, "prompt": "A continuous shot."}

    def test_create_queue_is_local_only_and_records_all_shots(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            data = create_queue(path, [self.request(), self.request("shot-02")])
            self.assertEqual(data["task_count"], 2)
            self.assertEqual([t["status"] for t in data["tasks"]], ["PENDING", "PENDING"])
            self.assertEqual([t["attempts"] for t in data["tasks"]], [0, 0])
            self.assertTrue(path.is_file())

    def test_rejects_duplicate_shot_and_existing_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            with self.assertRaisesRegex(QueueError, "duplicate"):
                create_queue(path, [self.request(), self.request()])
            create_queue(path, [self.request()])
            with self.assertRaisesRegex(QueueError, "already exists"):
                create_queue(path, [self.request()])

    def test_concurrent_queue_creation_is_serialized_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            barrier = threading.Barrier(2)
            outcomes = []

            def create(shot):
                barrier.wait()
                try:
                    create_queue(path, [self.request(shot)])
                    outcomes.append(("CREATED", shot))
                except QueueError:
                    outcomes.append(("REJECTED", shot))

            workers = [
                threading.Thread(target=create, args=("shot-01",)),
                threading.Thread(target=create, args=("shot-02",)),
            ]
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join(timeout=5)
            self.assertTrue(all(not worker.is_alive() for worker in workers))
            self.assertCountEqual([status for status, _ in outcomes], ["CREATED", "REJECTED"])
            winning_shot = next(shot for status, shot in outcomes if status == "CREATED")
            queue = _read(path)
            self.assertEqual(queue["task_count"], 1)
            self.assertEqual(queue["tasks"][0]["shot_id"], winning_shot)
            self.assertFalse(path.with_name(path.name + ".lock").exists())

    def test_queue_path_rejects_symlinked_parent_and_queue_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real"
            real.mkdir()
            linked = root / "linked"
            linked.symlink_to(real, target_is_directory=True)
            with self.assertRaisesRegex(QueueError, "symlink"):
                create_queue(linked / "queue.json", [self.request()])
            target = real / "target.json"
            create_queue(target, [self.request()])
            alias = real / "alias.json"
            alias.symlink_to(target)
            with self.assertRaisesRegex(QueueError, "symlink"):
                _read(alias)
            with self.assertRaisesRegex(QueueError, "symlink"):
                transition_task(alias, "project-1::shot-01", "SUBMITTING")

    def test_read_rejects_non_object_json_roots_as_queue_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            for payload in ("null", "[]", '"queue"', "42", "true"):
                with self.subTest(payload=payload):
                    path.write_text(payload, encoding="utf-8")
                    with self.assertRaisesRegex(QueueError, "malformed queue"):
                        _read(path)

    def test_read_rejects_malformed_task_entries_and_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            valid = create_queue(path, [self.request()])
            for tasks in (["not-an-object"], [{}], [valid["tasks"][0], valid["tasks"][0]]):
                with self.subTest(tasks=tasks):
                    malformed = dict(valid)
                    malformed["tasks"] = tasks
                    malformed["task_count"] = len(tasks)
                    path.write_text(json.dumps(malformed), encoding="utf-8")
                    with self.assertRaisesRegex(QueueError, "malformed queue task"):
                        _read(path)

    def test_read_rejects_invalid_task_state_and_field_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            valid = create_queue(path, [self.request()])
            malformed = dict(valid)
            for invalid_status in ("ALIEN", ["SUBMITTED"]):
                malformed["tasks"] = [dict(valid["tasks"][0], status=invalid_status)]
                path.write_text(json.dumps(malformed), encoding="utf-8")
                with self.subTest(status=invalid_status):
                    with self.assertRaisesRegex(QueueError, "invalid task field"):
                        _read(path)

    def test_read_rejects_inconsistent_queue_metadata_and_task_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            valid = create_queue(path, [self.request()])
            cases = []
            wrong_count = dict(valid)
            wrong_count["task_count"] = 2
            cases.append(wrong_count)
            wrong_identity = dict(valid)
            wrong_identity["tasks"] = [dict(valid["tasks"][0], shot_id="shot-02")]
            cases.append(wrong_identity)
            wrong_request = dict(valid)
            wrong_request["tasks"] = [dict(valid["tasks"][0], request=self.request("shot-02"))]
            cases.append(wrong_request)
            for malformed in cases:
                path.write_text(json.dumps(malformed), encoding="utf-8")
                with self.subTest(malformed=malformed):
                    with self.assertRaisesRegex(QueueError, "malformed queue"):
                        _read(path)

    def test_read_rejects_empty_or_impossible_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            valid = create_queue(path, [self.request()])
            invalid_histories = (
                [],
                [{"status": "PENDING", "at_utc": "now", "note": "queued"},
                 {"status": "SUCCEEDED", "at_utc": "now", "note": "impossible"}],
                [{"status": "FAILED", "at_utc": "now", "note": "wrong current state"}],
            )
            for history in invalid_histories:
                malformed = dict(valid)
                malformed["tasks"] = [dict(valid["tasks"][0], history=history)]
                path.write_text(json.dumps(malformed), encoding="utf-8")
                with self.subTest(history=history):
                    with self.assertRaisesRegex(QueueError, "malformed queue task"):
                        _read(path)

    def test_read_rejects_invalid_history_and_retry_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            valid = create_queue(path, [self.request()])
            for task in (
                dict(valid["tasks"][0], history=["bad-event"]),
                dict(valid["tasks"][0], retryable=True),
            ):
                malformed = dict(valid)
                malformed["tasks"] = [task]
                path.write_text(json.dumps(malformed), encoding="utf-8")
                with self.subTest(task=task):
                    with self.assertRaisesRegex(QueueError, "malformed queue task"):
                        _read(path)

    def test_queue_lock_rejects_symlinked_lock_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "queue.json"
            create_queue(path, [self.request()])
            target = root / "outside-lock"
            target.write_text("do not touch", encoding="utf-8")
            lock = path.with_name(path.name + ".lock")
            lock.symlink_to(target)
            with self.assertRaisesRegex(QueueError, "lock path.*symlink"):
                transition_task(path, "project-1::shot-01", "SUBMITTING")
            self.assertEqual(target.read_text(encoding="utf-8"), "do not touch")
            self.assertTrue(lock.is_symlink())

    def test_valid_lifecycle_requires_provider_id_and_verified_result_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            create_queue(path, [self.request(platform="jimeng_visual")])
            task_id = "project-1::shot-01"
            transition_task(path, task_id, "SUBMITTING")
            with self.assertRaisesRegex(QueueError, "provider_task_id"):
                transition_task(path, task_id, "SUBMITTED")
            transition_task(path, task_id, "SUBMITTED", provider_task_id="provider-123")
            transition_task(path, task_id, "RUNNING")
            with self.assertRaisesRegex(QueueError, "existing regular media file"):
                transition_task(path, task_id, "SUCCEEDED", result_path="missing.mp4")
            result_file = Path(tmp) / "shot-01.mp4"
            result_file.write_bytes(b"verified-file-placeholder")
            transition_task(path, task_id, "SUCCEEDED", result_path=str(result_file))
            self.assertEqual(_read(path)["tasks"][0]["status"], "SUCCEEDED")

    def test_concurrent_dispatch_claims_are_serialized_and_only_one_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            create_queue(path, [self.request()])
            barrier = threading.Barrier(2)
            outcomes = []

            def claim():
                barrier.wait()
                try:
                    transition_task(
                        path, "project-1::shot-01", "SUBMITTING",
                        note="concurrent dispatch claim", expected_status="PENDING"
                    )
                    outcomes.append("CLAIMED")
                except QueueError:
                    outcomes.append("REJECTED")

            workers = [threading.Thread(target=claim) for _ in range(2)]
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join(timeout=5)
            self.assertTrue(all(not worker.is_alive() for worker in workers))
            self.assertCountEqual(outcomes, ["CLAIMED", "REJECTED"])
            task = _read(path)["tasks"][0]
            self.assertEqual(task["status"], "SUBMITTING")
            self.assertEqual(task["attempts"], 1)
            self.assertEqual(
                sum(item["status"] == "SUBMITTING" for item in task["history"]), 1
            )
            self.assertFalse(path.with_name(path.name + ".lock").exists())

    def test_waits_briefly_for_active_lock_then_continues(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            create_queue(path, [self.request()])
            lock = path.with_name(path.name + ".lock")
            ready = threading.Event()

            def release_lock():
                lock.write_text('{"pid": 123}', encoding="utf-8")
                ready.set()
                threading.Event().wait(0.05)
                lock.unlink()

            worker = threading.Thread(target=release_lock)
            worker.start()
            self.assertTrue(ready.wait(timeout=1))
            updated = transition_task(
                path, "project-1::shot-01", "SUBMITTING",
                expected_status="PENDING"
            )
            worker.join(timeout=1)
            self.assertFalse(worker.is_alive())
            self.assertEqual(updated["status"], "SUBMITTING")

    def test_stale_or_active_queue_lock_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            create_queue(path, [self.request()])
            lock = path.with_name(path.name + ".lock")
            lock.write_text('{"pid": 123}', encoding="utf-8")
            with self.assertRaisesRegex(QueueError, "queue is locked"):
                transition_task(
                    path, "project-1::shot-01", "SUBMITTING",
                    expected_status="PENDING"
                )
            self.assertEqual(_read(path)["tasks"][0]["status"], "PENDING")

    def test_manual_handoff_must_not_claim_provider_submission(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            create_queue(path, [self.request()])
            task_id = "project-1::shot-01"
            transition_task(path, task_id, "SUBMITTING")
            transition_task(path, task_id, "MANUAL_HANDOFF", note="Prepared handoff package.")
            task = _read(path)["tasks"][0]
            self.assertIsNone(task["provider_task_id"])
            self.assertEqual(task["status"], "MANUAL_HANDOFF")

    def test_retry_requires_confirmed_no_task_and_is_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            create_queue(path, [self.request(platform="jimeng_visual")], max_attempts=2)
            task_id = "project-1::shot-01"
            transition_task(path, task_id, "SUBMITTING")
            transition_task(path, task_id, "FAILED", note="Local validation failed before request.", retryable=True)
            with self.assertRaisesRegex(QueueError, "explicit confirmation"):
                retry_task(path, task_id)
            retry_task(path, task_id, confirm_no_provider_task=True)
            transition_task(path, task_id, "SUBMITTING")
            transition_task(path, task_id, "FAILED", note="Again failed before submission.", retryable=True)
            with self.assertRaisesRegex(QueueError, "maximum attempts"):
                retry_task(path, task_id, confirm_no_provider_task=True)

    def test_ambiguous_failure_after_submit_cannot_be_retried_automatically(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "queue.json"
            create_queue(path, [self.request(platform="jimeng_visual")])
            task_id = "project-1::shot-01"
            transition_task(path, task_id, "SUBMITTING")
            transition_task(path, task_id, "FAILED", note="Network timeout; submission unknown.", retryable=False)
            with self.assertRaisesRegex(QueueError, "only confirmed pre-submission"):
                retry_task(path, task_id, confirm_no_provider_task=True)


if __name__ == "__main__":
    unittest.main()
