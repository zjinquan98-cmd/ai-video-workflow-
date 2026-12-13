"""Real ffprobe integration for the offline Kling asset recovery path."""
import json
import shutil
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[2] / "skills" / "ai-video-workflow-literary-canvas"
import importlib.util
spec = importlib.util.spec_from_file_location(
    "integration_kling_asset_recovery", SKILL_DIR / "tools" / "kling_asset_recovery.py"
)
ASSET = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ASSET)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
        self.offset = 0
        self.headers = {"Content-Type": "video/mp4", "Content-Length": str(len(payload))}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def geturl(self):
        return "https://cdn.example/generated.mp4"

    def read(self, size):
        chunk = self.payload[self.offset:self.offset + size]
        self.offset += len(chunk)
        return chunk


class FakeOpener:
    def __init__(self, response):
        self.response = response

    def open(self, request, timeout):
        return self.response


def public_dns(*args, **kwargs):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "ffmpeg and ffprobe are required for media integration")
class KlingAssetRecoveryMediaIntegrationTests(unittest.TestCase):
    def test_real_mp4_is_downloaded_probed_hashed_and_archived(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.mp4"
            subprocess.run([
                "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                "color=c=black:s=320x240:d=1", "-an", "-c:v", "libx264",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-y", str(source),
            ], check=True, capture_output=True, timeout=30)
            payload = source.read_bytes()
            destination = root / "archive" / "shot-S001.mp4"
            with patch.object(ASSET.socket, "getaddrinfo", side_effect=public_dns), \
                 patch.object(ASSET, "build_opener",
                              return_value=FakeOpener(FakeResponse(payload))):
                result = ASSET.download_verified_video(
                    "https://cdn.example/generated.mp4", destination,
                    provenance={"plan_hash": "a" * 64, "shot_id": "S001",
                                "job_id": "provider-task-1"},
                )
            self.assertEqual(destination.read_bytes(), payload)
            self.assertEqual(result["media"]["width"], 320)
            self.assertEqual(result["media"]["height"], 240)
            self.assertGreater(result["media"]["duration_seconds"], 0.8)
            self.assertTrue(Path(result["manifest_path"]).is_file())
            manifest = json.loads(Path(result["manifest_path"]).read_text())
            self.assertEqual(manifest["sha256"], result["sha256"])
            self.assertEqual(manifest["provenance"]["job_id"], "provider-task-1")


if __name__ == "__main__":
    unittest.main()
