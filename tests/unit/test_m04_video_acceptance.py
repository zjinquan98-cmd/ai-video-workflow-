"""Unit tests for the post-download Kling acceptance evidence binder."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.m04_video_acceptance import VideoAcceptanceError, prepare_acceptance_bundle


class KlingVideoAcceptanceTests(unittest.TestCase):
    def _fixtures(self, root: Path):
        video = root / "final.mp4"
        video.write_bytes(b"synthetic video bytes")
        digest = hashlib.sha256(video.read_bytes()).hexdigest()
        task = {
            "result_version": "1.0.0", "provider": "Kling", "task_id": "task-1",
            "task_status": "succeeded", "task_message": "", "request_id": "req-1",
            "create_time_ms": 1790000000000, "update_time_ms": 1790000005000,
            "video_outputs": [{"provider_video_id": "video-1", "url": "https://cdn.example/video.mp4", "duration_seconds": "5", "watermark_url": None}],
            "usage": None, "usage_status": "NOT_RETURNED", "billing": [], "billing_status": "NOT_RETURNED",
            "generation_status": "GENERATED", "media_technical_qc_status": "NOT_RUN",
            "visual_continuity_review_status": "NOT_RUN", "review_boundary": "provider status only"
        }
        download = {
            "download_version": "1.0.0", "provider": "Kling", "task_id": "task-1",
            "provider_video_id": "video-1", "source_url": "https://cdn.example/video.mp4",
            "local_file_name": "final.mp4", "local_path": str(video.resolve()),
            "sha256": digest, "size_bytes": video.stat().st_size, "content_type": "video/mp4",
            "container_format": "mov,mp4", "duration_seconds": 5.0, "video_stream_count": 1,
            "downloaded_at_utc": "2026-12-11T00:00:00+00:00",
            "download_status": "DOWNLOADED_AND_PROBED", "technical_qc_status": "NOT_RUN",
            "visual_continuity_review_status": "NOT_RUN", "review_boundary": "download only"
        }
        plan = {"project_id": "p1", "video_asset_id": "v1", "samples": [{
            "sample_id": "s1", "shot_id": "shot-1", "timestamp_seconds": 1.0, "purpose": "shot_midpoint"
        }]}
        paths = []
        for name, payload in (("task.json", task), ("download.json", download), ("plan.json", plan)):
            path = root / name
            path.write_text(json.dumps(payload), encoding="utf-8")
            paths.append(path)
        return video, *paths

    def test_blocks_modified_video_after_download_report(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video, task, download, plan = self._fixtures(root)
            video.write_bytes(b"tampered after download")
            with self.assertRaisesRegex(VideoAcceptanceError, "SHA-256"):
                prepare_acceptance_bundle(task, download, video, plan, root / "out", project_id="p1", video_asset_id="v1")

    def test_blocks_mismatched_provider_video_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video, task, download, plan = self._fixtures(root)
            payload = json.loads(download.read_text())
            payload["provider_video_id"] = "different-video"
            download.write_text(json.dumps(payload))
            with self.assertRaisesRegex(VideoAcceptanceError, "does not bind"):
                prepare_acceptance_bundle(task, download, video, plan, root / "out", project_id="p1", video_asset_id="v1")

    def test_blocks_wrong_project_or_asset_in_frame_plan(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video, task, download, plan = self._fixtures(root)
            payload = json.loads(plan.read_text())
            payload["video_asset_id"] = "other-asset"
            plan.write_text(json.dumps(payload))
            with self.assertRaisesRegex(VideoAcceptanceError, "IDs do not match"):
                prepare_acceptance_bundle(task, download, video, plan, root / "out", project_id="p1", video_asset_id="v1")

    def test_blocks_nonempty_output_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video, task, download, plan = self._fixtures(root)
            output = root / "out"
            output.mkdir()
            (output / "existing.txt").write_text("keep")
            with self.assertRaisesRegex(VideoAcceptanceError, "not empty"):
                prepare_acceptance_bundle(task, download, video, plan, output, project_id="p1", video_asset_id="v1")
