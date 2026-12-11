"""Tests for real-file Kling asset preflight with deterministic ffprobe evidence."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.m04_asset_preflight import AssetPreflightError, inspect_asset
from tools.validate_artifact import validate


class AssetPreflightTests(unittest.TestCase):
    def _probe(self, *, kind="image", width=1024, height=1024, duration="5.0", rate="30/1", codec=None, fmt=None):
        codec = codec or ("mjpeg" if kind == "image" else "h264")
        fmt = fmt or ("image2" if kind == "image" else "mov,mp4,m4a,3gp,3g2,mj2")
        stream = {"codec_type": "video", "codec_name": codec, "width": width, "height": height}
        if kind == "video":
            stream.update({"duration": duration, "avg_frame_rate": rate})
        return {"streams": [stream], "format": {"format_name": fmt, "duration": duration}}

    def test_image_preflight_hashes_real_bytes_and_reports_provider_upload_not_run(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "portrait.jpg"
            path.write_bytes(b"image-bytes-fixture")
            with patch("tools.m04_asset_preflight._probe", return_value=self._probe()):
                report = inspect_asset(path, "character-ref-01", "image")
        self.assertEqual(report["asset_id"], "character-ref-01")
        self.assertEqual(len(report["sha256"]), 64)
        self.assertEqual(report["metadata"]["width"], 1024)
        self.assertEqual(report["provider_upload_status"], "NOT_RUN")
        self.assertEqual(report["provider_accessibility_status"], "NOT_VERIFIED")

    def test_video_preflight_measures_duration_and_frame_rate(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "action.mp4"
            path.write_bytes(b"video-bytes-fixture")
            with patch("tools.m04_asset_preflight._probe", return_value=self._probe(kind="video", width=1280, height=720)):
                report = inspect_asset(path, "action-ref-01", "video")
        self.assertEqual(report["metadata"]["duration_seconds"], 5.0)
        self.assertEqual(report["metadata"]["frame_rate"], 30.0)
        self.assertEqual(report["mime_type"], "video/mp4")

    def test_preflight_report_passes_registered_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "portrait.jpg"
            path.write_bytes(b"image-bytes-fixture")
            with patch("tools.m04_asset_preflight._probe", return_value=self._probe()):
                report = inspect_asset(path, "character-ref-01", "image")
        self.assertEqual(validate("kling_asset_preflight", report), [])

    def test_video_preflight_blocks_out_of_range_frame_rate(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "action.mp4"
            path.write_bytes(b"video-bytes-fixture")
            with patch("tools.m04_asset_preflight._probe", return_value=self._probe(kind="video", rate="15/1")):
                with self.assertRaisesRegex(AssetPreflightError, "frame rate"):
                    inspect_asset(path, "action-ref-01", "video")

    def test_image_preflight_blocks_extension_codec_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "portrait.png"
            path.write_bytes(b"not-a-png")
            with patch("tools.m04_asset_preflight._probe", return_value=self._probe(codec="mjpeg")):
                with self.assertRaisesRegex(AssetPreflightError, "does not match"):
                    inspect_asset(path, "character-ref-01", "image")

    def test_image_preflight_blocks_invalid_dimensions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "portrait.jpg"
            path.write_bytes(b"image-bytes-fixture")
            with patch("tools.m04_asset_preflight._probe", return_value=self._probe(width=200, height=200)):
                with self.assertRaisesRegex(AssetPreflightError, "at least 300"):
                    inspect_asset(path, "character-ref-01", "image")
