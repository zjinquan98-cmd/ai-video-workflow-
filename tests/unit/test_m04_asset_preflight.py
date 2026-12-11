"""Tests for real-file Kling asset preflight with deterministic ffprobe evidence."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.m04_asset_preflight import AssetPreflightError, inspect_asset
from tools.m04_asset_delivery import AssetDeliveryError, verify_remote_asset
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

    def _delivery_preflight(self):
        from datetime import datetime, timezone
        import hashlib
        content = b"same source and remote bytes"
        return {
            "preflight_version": "1.0.0", "asset_id": "character-ref-01", "asset_kind": "image",
            "file_name": "portrait.jpg", "file_extension": ".jpg", "mime_type": "image/jpeg",
            "sha256": hashlib.sha256(content).hexdigest(),
            "metadata": {"width": 1024, "height": 1024, "size_bytes": len(content), "container_format": "image2", "codec": "mjpeg"},
            "inspected_at_utc": datetime.now(timezone.utc).isoformat(),
            "provider_upload_status": "NOT_RUN", "provider_accessibility_status": "NOT_VERIFIED",
            "review_boundary": "Local file inspection only."
        }

    def test_remote_delivery_verifies_downloaded_bytes_and_mime(self):
        preflight = self._delivery_preflight()
        content = b"same source and remote bytes"
        with patch("tools.m04_asset_delivery._resolve_public_address", return_value="93.184.216.34"), \\
             patch("tools.m04_asset_delivery.subprocess.run") as run:
            def fake_curl(command, **kwargs):
                body = Path(command[command.index("--output") + 1])
                headers = Path(command[command.index("--dump-header") + 1])
                body.write_bytes(content)
                headers.write_text("HTTP/2 200\\r\\ncontent-type: image/jpeg\\r\\ncontent-length: 28\\r\\n\\r\\n")
                return subprocess.CompletedProcess(command, 0, "200", "")
            run.side_effect = fake_curl
            report = verify_remote_asset(preflight, "https://cdn.example.test/portrait.jpg")
        self.assertEqual(report["remote_sha256"], preflight["sha256"])
        self.assertEqual(report["provider_acceptance_status"], "NOT_VERIFIED")
        self.assertEqual(validate("kling_asset_delivery", report), [])

    def test_remote_delivery_blocks_content_type_mismatch(self):
        preflight = self._delivery_preflight()
        with patch("tools.m04_asset_delivery._resolve_public_address", return_value="93.184.216.34"), \\
             patch("tools.m04_asset_delivery.subprocess.run") as run:
            def fake_curl(command, **kwargs):
                Path(command[command.index("--output") + 1]).write_bytes(b"same source and remote bytes")
                Path(command[command.index("--dump-header") + 1]).write_text("HTTP/2 200\\r\\ncontent-type: application/octet-stream\\r\\n\\r\\n")
                return subprocess.CompletedProcess(command, 0, "200", "")
            run.side_effect = fake_curl
            with self.assertRaisesRegex(AssetDeliveryError, "Content-Type mismatch"):
                verify_remote_asset(preflight, "https://cdn.example.test/portrait.jpg")

    def test_remote_delivery_blocks_hash_mismatch(self):
        preflight = self._delivery_preflight()
        with patch("tools.m04_asset_delivery._resolve_public_address", return_value="93.184.216.34"), \\
             patch("tools.m04_asset_delivery.subprocess.run") as run:
            def fake_curl(command, **kwargs):
                Path(command[command.index("--output") + 1]).write_bytes(b"different bytes")
                Path(command[command.index("--dump-header") + 1]).write_text("HTTP/2 200\\r\\ncontent-type: image/jpeg\\r\\n\\r\\n")
                return subprocess.CompletedProcess(command, 0, "200", "")
            run.side_effect = fake_curl
            with self.assertRaisesRegex(AssetDeliveryError, "SHA-256"):
                verify_remote_asset(preflight, "https://cdn.example.test/portrait.jpg")

    def test_remote_delivery_blocks_ip_literal_host(self):
        preflight = self._delivery_preflight()
        with self.assertRaisesRegex(AssetDeliveryError, "DNS hostname"):
            verify_remote_asset(preflight, "https://93.184.216.34/portrait.jpg")

    def test_remote_delivery_blocks_private_network_destination(self):
        preflight = self._delivery_preflight()
        with patch("tools.m04_asset_delivery._resolve_public_address", side_effect=AssetDeliveryError("private IP blocked")):
            with self.assertRaisesRegex(AssetDeliveryError, "private IP"):
                verify_remote_asset(preflight, "https://localhost/portrait.jpg")

    def test_remote_delivery_rejects_http_and_nonstandard_ports(self):
        preflight = self._delivery_preflight()
        with self.assertRaisesRegex(AssetDeliveryError, "HTTPS"):
            verify_remote_asset(preflight, "http://cdn.example.test/portrait.jpg")
        with self.assertRaisesRegex(AssetDeliveryError, "port 443"):
            verify_remote_asset(preflight, "https://cdn.example.test:8443/portrait.jpg")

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
