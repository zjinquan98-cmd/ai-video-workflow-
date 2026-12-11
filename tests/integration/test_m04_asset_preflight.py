"""FFmpeg-backed integration tests using generated synthetic media fixtures."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.m04_asset_preflight import inspect_asset


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg/FFprobe required")
class AssetPreflightIntegrationTests(unittest.TestCase):
    def _ffmpeg(self, args):
        result = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-y", *args],
            capture_output=True, text=True, timeout=120, check=False,
        )
        if result.returncode:
            self.fail(f"FFmpeg fixture generation failed: {result.stderr}")

    def test_inspects_real_generated_jpeg_bytes_and_dimensions(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "reference.jpg"
            self._ffmpeg(["-f", "lavfi", "-i", "color=c=red:s=640x640", "-frames:v", "1", str(image)])
            report = inspect_asset(image, "synthetic-image-01", "image")
        self.assertEqual(report["metadata"]["width"], 640)
        self.assertEqual(report["metadata"]["height"], 640)
        self.assertEqual(len(report["sha256"]), 64)
        self.assertEqual(report["provider_upload_status"], "NOT_RUN")

    def test_inspects_real_generated_mp4_duration_dimensions_and_frame_rate(self):
        with tempfile.TemporaryDirectory() as directory:
            video = Path(directory) / "reference.mp4"
            self._ffmpeg([
                "-f", "lavfi", "-i", "color=c=blue:s=720x720:r=24:d=3",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(video),
            ])
            report = inspect_asset(video, "synthetic-video-01", "video")
        self.assertEqual(report["metadata"]["width"], 720)
        self.assertEqual(report["metadata"]["height"], 720)
        self.assertGreaterEqual(report["metadata"]["duration_seconds"], 3)
        self.assertEqual(report["metadata"]["frame_rate"], 24.0)
        self.assertEqual(report["provider_accessibility_status"], "NOT_VERIFIED")
