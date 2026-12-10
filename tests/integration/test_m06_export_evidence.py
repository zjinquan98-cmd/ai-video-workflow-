"""End-to-end M06 export evidence test using a real FFmpeg-generated MP4."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.m06_export_evidence import build_m06_export_evidence


class M06ExportEvidenceIntegrationTests(unittest.TestCase):
    def test_real_ffmpeg_mp4_produces_hash_bound_m06_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            workspace = root / "workspace"
            workspace.mkdir()
            video = workspace / "rendered.mp4"
            command = [
                "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "color=c=black:s=320x240:r=24:d=1",
                "-an", "-c:v", "mpeg4", "-q:v", "5", str(video),
            ]
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            edited, manifest = build_m06_export_evidence(
                video, workspace, "integration-project", "rendered-video",
                "edited-video-artifact-1",
            )
            self.assertEqual(edited["sha256"], manifest["sha256"])
            self.assertEqual(edited["size_bytes"], video.stat().st_size)
            self.assertEqual(edited["file_path"], "rendered.mp4")
            self.assertEqual(manifest["edited_video_artifact_id"], "edited-video-artifact-1")
            self.assertEqual(manifest["delivery"]["width"], 320)
            self.assertEqual(manifest["delivery"]["height"], 240)
            self.assertAlmostEqual(manifest["delivery"]["duration_seconds"], 1.0, delta=0.1)
            self.assertGreater(manifest["delivery"]["frame_rate_fps"], 0)


if __name__ == "__main__":
    unittest.main()
