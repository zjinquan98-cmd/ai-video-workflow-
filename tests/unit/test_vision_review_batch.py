"""Tests for durable, explicit, resumable vision-review batch orchestration."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.vision_review_batch import VisionBatchError, run_batch_review


class VisionReviewBatchTests(unittest.TestCase):
    def make_packet(self, root: Path, frame_count: int = 10) -> Path:
        frames = []
        for index in range(frame_count):
            filename = f"frame{index:02d}.jpg"
            data = (f"fixture-image-{index:02d}").encode("ascii")
            (root / filename).write_bytes(data)
            frames.append({
                "sample_id": f"sample-{index:02d}",
                "shot_id": f"shot-{index:02d}",
                "timestamp_seconds": float(index),
                "purpose": "visual_event",
                "image_file": filename,
                "sha256": hashlib.sha256(data).hexdigest(),
                "file_size_bytes": len(data),
                "width": 64,
                "height": 48,
                "expected_continuity": {},
            })
        packet = {
            "project_id": "project-01",
            "video_asset_id": "video-01",
            "model_instructions": "Candidate observations only.",
            "review_categories": ["wardrobe"],
            "candidate_response_schema": {
                "type": "object",
                "additionalProperties": False,
                "required": ["findings", "unobservable_categories"],
                "properties": {
                    "findings": {"type": "array", "items": {"type": "object"}},
                    "unobservable_categories": {"type": "array", "items": {"type": "object"}},
                },
            },
            "frames": frames,
        }
        path = root / "source-packet.json"
        path.write_text(json.dumps(packet), encoding="utf-8")
        return path

    def test_partitions_ten_frames_and_prepares_without_transmission(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            packet = self.make_packet(root)
            workspace = root / "review-run"
            with patch("tools.vision_review_batch.prepare_vision_request", return_value=([], {})) as prepare:
                manifest = run_batch_review(packet, workspace)
            self.assertEqual(manifest["status"], "READY_OR_IN_PROGRESS")
            self.assertEqual(manifest["batch_count"], 2)
            self.assertEqual([item["frame_count"] for item in manifest["batches"]], [8, 2])
            self.assertFalse(manifest["provider_submission_performed"])
            self.assertEqual(prepare.call_count, 2)
            self.assertTrue((workspace / "run-manifest.json").is_file())
            self.assertFalse((workspace / "combined-candidate-findings.json").exists())

    def test_successful_batches_are_combined_and_not_resent_on_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            packet = self.make_packet(root)
            workspace = root / "review-run"
            candidate = {"findings": [], "unobservable_categories": []}
            metadata = {"provider_response_id": "response-1", "model": "mock-vision", "usage": {"total_tokens": 100}}
            with patch("tools.vision_review_batch.prepare_vision_request", return_value=([], {})):
                with patch("tools.vision_review_batch.call_vision_review", return_value=(candidate, metadata)) as submit:
                    manifest = run_batch_review(packet, workspace, submit=True)
                    self.assertEqual(manifest["status"], "SUCCEEDED")
                    self.assertEqual(submit.call_count, 2)
                    combined = json.loads((workspace / "combined-candidate-findings.json").read_text())
                    self.assertEqual(combined, candidate)
                    self.assertTrue((workspace / "deduplicated-candidate-findings.json").is_file())
                    self.assertTrue((workspace / "candidate-review-index.json").is_file())
                    self.assertTrue((workspace / "human-decision-template.json").is_file())
                    template = json.loads((workspace / "human-decision-template.json").read_text())
                    self.assertIn("REQUIRES_HUMAN_ASSESSMENT", json.dumps(template))
                    self.assertEqual(manifest["human_decision_template_sha256"], hashlib.sha256(
                        (workspace / "human-decision-template.json").read_bytes()
                    ).hexdigest())
                    self.assertEqual(manifest["deduplicated_candidate_sha256"], hashlib.sha256(
                        (workspace / "deduplicated-candidate-findings.json").read_bytes()
                    ).hexdigest())
                    resumed = run_batch_review(packet, workspace, submit=True, resume=True)
                    self.assertEqual(resumed["status"], "SUCCEEDED")
                    self.assertEqual(submit.call_count, 2)

    def test_ambiguous_failure_is_not_resent_without_explicit_duplicate_charge_consent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            packet = self.make_packet(root, frame_count=2)
            workspace = root / "review-run"
            candidate = {"findings": [], "unobservable_categories": []}
            with patch("tools.vision_review_batch.prepare_vision_request", return_value=([], {})):
                with patch("tools.vision_review_batch.call_vision_review", side_effect=TimeoutError("read timeout")) as submit:
                    first = run_batch_review(packet, workspace, submit=True)
                    self.assertEqual(first["batches"][0]["status"], "UNKNOWN")
                    resumed = run_batch_review(packet, workspace, submit=True, resume=True)
                    self.assertEqual(resumed["batches"][0]["status"], "UNKNOWN")
                    self.assertEqual(submit.call_count, 1)
                    with self.assertRaisesRegex(VisionBatchError, "duplicate"):
                        run_batch_review(
                            packet, workspace, submit=True, resume=True,
                            retry_batch="batch-0001",
                        )
                    self.assertEqual(submit.call_count, 1)
                    with patch("tools.vision_review_batch.call_vision_review", return_value=(candidate, {})) as retry:
                        completed = run_batch_review(
                            packet, workspace, submit=True, resume=True,
                            retry_batch="batch-0001",
                            confirm_possible_duplicate_charge=True,
                        )
                        self.assertEqual(completed["status"], "SUCCEEDED")
                        retry.assert_called_once()
            self.assertEqual(submit.call_count, 1)

    def test_existing_workspace_lock_blocks_second_worker(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            packet = self.make_packet(root, frame_count=1)
            workspace = root / "review-run"
            lock = root / ".review-run.vision-review.lock"
            lock.write_text('{"pid":123}', encoding="utf-8")
            with self.assertRaisesRegex(VisionBatchError, "another run owns"):
                run_batch_review(packet, workspace)
            self.assertFalse(workspace.exists())
            self.assertEqual(lock.read_text(encoding="utf-8"), '{"pid":123}')

    def test_source_packet_change_blocks_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            packet = self.make_packet(root, frame_count=1)
            workspace = root / "review-run"
            with patch("tools.vision_review_batch.prepare_vision_request", return_value=([], {})):
                run_batch_review(packet, workspace)
                payload = json.loads(packet.read_text())
                payload["model_instructions"] = "changed"
                packet.write_text(json.dumps(payload), encoding="utf-8")
                with self.assertRaisesRegex(VisionBatchError, "source packet changed"):
                    run_batch_review(packet, workspace, resume=True)


    def test_successful_batches_auto_generate_offline_html_when_exact_manifest_is_supplied(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            packet = self.make_packet(root, frame_count=2)
            manifest_path = root / "frame-manifest.json"
            manifest_path.write_text(json.dumps({
                "project_id": "project-01", "video_asset_id": "video-01"
            }), encoding="utf-8")
            packet_data = json.loads(packet.read_text(encoding="utf-8"))
            packet_data["frame_manifest_sha256"] = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
            packet.write_text(json.dumps(packet_data), encoding="utf-8")
            workspace = root / "review-run"
            candidate = {"findings": [], "unobservable_categories": []}
            with patch("tools.vision_review_batch.prepare_vision_request", return_value=([], {})):
                with patch("tools.vision_review_batch.call_vision_review", return_value=(candidate, {})):
                    with patch("tools.vision_review_batch.validate_artifact", return_value=[]):
                        with patch("tools.vision_review_batch.build_review_html", return_value="<html>offline review</html>") as build:
                            manifest = run_batch_review(
                                packet, workspace, submit=True, frame_manifest_path=manifest_path
                            )
            self.assertEqual(build.call_count, 1)
            self.assertEqual(manifest["human_review_workspace_status"], "READY")
            self.assertEqual(manifest["human_review_workspace_file"], "human-review-workspace.html")
            html_path = workspace / "human-review-workspace.html"
            self.assertEqual(html_path.read_text(encoding="utf-8"), "<html>offline review</html>")
            self.assertEqual(manifest["human_review_workspace_sha256"], hashlib.sha256(html_path.read_bytes()).hexdigest())
            self.assertEqual(build.call_count, 1)
            with patch("tools.vision_review_batch.prepare_vision_request", return_value=([], {})):
                with patch("tools.vision_review_batch.validate_artifact", return_value=[]):
                    resumed = run_batch_review(
                        packet, workspace, resume=True, frame_manifest_path=manifest_path
                    )
            self.assertEqual(resumed["human_review_workspace_status"], "READY")

    def test_auto_html_generation_requires_manifest_hash_to_match_packet(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            packet = self.make_packet(root, frame_count=1)
            manifest_path = root / "frame-manifest.json"
            manifest_path.write_text(json.dumps({
                "project_id": "project-01", "video_asset_id": "video-01"
            }), encoding="utf-8")
            workspace = root / "review-run"
            candidate = {"findings": [], "unobservable_categories": []}
            with patch("tools.vision_review_batch.prepare_vision_request", return_value=([], {})):
                with patch("tools.vision_review_batch.validate_artifact", return_value=[]):
                    with patch("tools.vision_review_batch.call_vision_review") as submit:
                        with self.assertRaisesRegex(VisionBatchError, "frame_manifest_sha256"):
                            run_batch_review(
                                packet, workspace, submit=True, frame_manifest_path=manifest_path
                            )
                        submit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
