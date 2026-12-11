"""Tests for downloading and probing a provider-reported Kling video output."""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.m04_result_download import ResultDownloadError, download_kling_video
from tools.validate_artifact import validate


class KlingResultDownloadTests(unittest.TestCase):
    def _task_result(self):
        return {
            "result_version": "1.0.0", "provider": "Kling", "task_id": "task-1",
            "task_status": "succeeded", "task_message": "", "request_id": "req-1",
            "create_time_ms": 1790000000000, "update_time_ms": 1790000005000,
            "video_outputs": [{"provider_video_id": "video-1", "url": "https://cdn.example/video.mp4", "duration_seconds": "5", "watermark_url": None}],
            "generation_status": "GENERATED", "media_technical_qc_status": "NOT_RUN",
            "visual_continuity_review_status": "NOT_RUN",
            "review_boundary": "Provider task status only."
        }

    def test_downloads_and_ffprobes_completed_video(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "result.mp4"
            content = b"synthetic-mp4-container"
            def fake_run(command, **kwargs):
                if command[0] == "curl":
                    Path(command[command.index("--output") + 1]).write_bytes(content)
                    Path(command[command.index("--dump-header") + 1]).write_text("HTTP/2 200\\r\\ncontent-type: video/mp4\\r\\n\\r\\n")
                    return subprocess.CompletedProcess(command, 0, "200", "")
                return subprocess.CompletedProcess(command, 0, json.dumps({
                    "streams": [{"codec_type": "video", "codec_name": "h264", "width": 1280, "height": 720}],
                    "format": {"format_name": "mov,mp4", "duration": "5.0"}
                }), "")
            with patch("tools.m04_result_download._public_ip", return_value="93.184.216.34"), patch("tools.m04_result_download.subprocess.run", side_effect=fake_run):
                report = download_kling_video(self._task_result(), destination)
            self.assertTrue(destination.is_file())
            self.assertEqual(report["sha256"], hashlib.sha256(content).hexdigest())
            self.assertEqual(report["technical_qc_status"], "NOT_RUN")
            self.assertEqual(validate("kling_video_download", report), [])

    def test_download_blocks_non_success_task(self):
        result = self._task_result()
        result["task_status"] = "processing"
        result["generation_status"] = "PENDING"
        result["video_outputs"] = []
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ResultDownloadError, "only a provider-reported succeeded"):
                download_kling_video(result, Path(directory) / "result.mp4")

    def test_download_blocks_private_dns_and_existing_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "result.mp4"
            with patch("tools.m04_result_download._public_ip", side_effect=ResultDownloadError("non-public IP")):
                with self.assertRaisesRegex(ResultDownloadError, "non-public"):
                    download_kling_video(self._task_result(), destination)
            destination.write_bytes(b"do not overwrite")
            with patch("tools.m04_result_download._public_ip", return_value="93.184.216.34"):
                with self.assertRaisesRegex(ResultDownloadError, "already exists"):
                    download_kling_video(self._task_result(), destination)

    def test_download_blocks_non_mp4_content_type(self):
        with tempfile.TemporaryDirectory() as directory:
            def fake_run(command, **kwargs):
                if command[0] == "curl":
                    Path(command[command.index("--output") + 1]).write_bytes(b"video")
                    Path(command[command.index("--dump-header") + 1]).write_text("HTTP/2 200\\r\\ncontent-type: text/html\\r\\n\\r\\n")
                    return subprocess.CompletedProcess(command, 0, "200", "")
                raise AssertionError("ffprobe must not run for non-video content")
            with patch("tools.m04_result_download._public_ip", return_value="93.184.216.34"), patch("tools.m04_result_download.subprocess.run", side_effect=fake_run):
                with self.assertRaisesRegex(ResultDownloadError, "Content-Type"):
                    download_kling_video(self._task_result(), Path(directory) / "result.mp4")
