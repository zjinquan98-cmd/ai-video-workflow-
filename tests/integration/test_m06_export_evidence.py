"""End-to-end M06 export evidence test using a real FFmpeg-generated MP4."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.m06_export_evidence import build_m06_export_evidence
from tools.module_executor import ModuleExecutionError, _validate_m06_media_delivery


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

            # Exercise the same PASS gate used by execute_module, not just the
            # evidence builder: the manifest must bind the exact artifact ID
            # and the current bytes on disk must still match size and SHA-256.
            video_id = "edited-video-artifact-1"
            manifest_id = "export-manifest-artifact-1"
            envelope = {"status": "PASS", "artifacts": [
                {"artifact_id": video_id, "artifact_type": "edited_video"},
                {"artifact_id": manifest_id, "artifact_type": "export_manifest"},
            ]}
            payloads = {video_id: edited, manifest_id: manifest}
            request = {"module_id": "M06", "project_id": "integration-project"}
            _validate_m06_media_delivery(envelope, payloads, request, workspace)

            # A post-measurement byte change must invalidate the PASS claim.
            with video.open("ab") as handle:
                handle.write(b"tampered")
            with self.assertRaisesRegex(ModuleExecutionError, "size_bytes does not match"):
                _validate_m06_media_delivery(envelope, payloads, request, workspace)


if __name__ == "__main__":
    unittest.main()
