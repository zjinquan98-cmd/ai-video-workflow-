"""End-to-end tests for the strict M06 FFmpeg timeline renderer."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.render_timeline import RenderError, render_timeline
from tools.validate_artifact import validate


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg/FFprobe required")
class M06TimelineRendererIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.assets = self.root / "assets"
        self.assets.mkdir()
        self.video = self.assets / "picture.mp4"
        self.audio = self.assets / "music.wav"
        self._run([
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc=size=160x90:rate=24:duration=2",
            "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(self.video),
        ])
        self._run([
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2",
            "-c:a", "pcm_s16le", str(self.audio),
        ])
        self.timeline = {
            "project_id": "renderer-test",
            "timeline_id": "timeline-001",
            "timeline_version": "1.0.0",
            "timebase": {"unit": "seconds"},
            "tracks": [
                {
                    "track_id": "video-main",
                    "track_type": "video",
                    "clips": [{
                        "clip_id": "video-clip-1",
                        "source_asset_id": "picture",
                        "source_asset_version": "1.0.0",
                        "source_in": 0.0,
                        "source_out": 2.0,
                        "timeline_start": 0.0,
                        "timeline_end": 2.0,
                        "transition_in": "cut",
                        "transition_out": "cut",
                    }],
                },
                {
                    "track_id": "music-main",
                    "track_type": "music",
                    "clips": [{
                        "clip_id": "music-clip-1",
                        "source_asset_id": "music",
                        "source_asset_version": "1.0.0",
                        "source_in": 0.0,
                        "source_out": 1.5,
                        "timeline_start": 0.25,
                        "timeline_end": 1.75,
                    }],
                },
            ],
            "delivery": {
                "container": "mp4",
                "video_codec": "h264",
                "audio_codec": "aac",
                "resolution": "160x90",
                "frame_rate_fps": 24,
                "audio_sample_rate_hz": 48000,
                "channel_count": 2,
            },
        }
        self.asset_map = {
            "project_id": "renderer-test",
            "assets": [
                self._asset("picture", "video_clip", self.video),
                self._asset("music", "audio_asset", self.audio),
            ],
        }

    def tearDown(self):
        self.temp.cleanup()

    def _run(self, command):
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def _asset(self, asset_id, asset_type, path):
        return {
            "asset_id": asset_id,
            "version": "1.0.0",
            "asset_type": asset_type,
            "content_ref": path.name,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }

    def _destinations(self):
        return (
            self.root / "rendered.mp4",
            self.root / "export-manifest.json",
            self.root / "render-evidence.json",
        )

    def test_render_emits_schema_validated_manifest_and_sample_accurate_audio_delay(self):
        output, manifest_path, evidence_path = self._destinations()
        manifest = render_timeline(
            self.timeline, self.asset_map, self.assets,
            output, manifest_path, evidence_path,
        )
        self.assertTrue(output.is_file())
        self.assertEqual(validate("export_manifest", manifest), [])
        self.assertEqual(manifest["actual_output"]["video_codec"], "h264")
        self.assertEqual(manifest["actual_output"]["audio_codec"], "aac")
        self.assertEqual(manifest["actual_output"]["frame_count"], 48)
        self.assertAlmostEqual(manifest["actual_output"]["duration_seconds"], 2.0, delta=0.05)
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        filter_graph = evidence["command"][evidence["command"].index("-filter_complex") + 1]
        self.assertIn("adelay=12000S:all=1", filter_graph)
        self.assertEqual(evidence["output_sha256"], manifest["actual_output"]["sha256"])

    def test_rejects_source_out_beyond_media_duration(self):
        self.timeline["tracks"][0]["clips"][0]["source_out"] = 2.5
        self.timeline["tracks"][0]["clips"][0]["timeline_end"] = 2.5
        with self.assertRaisesRegex(RenderError, "exceeds the video stream duration"):
            render_timeline(
                self.timeline, self.asset_map, self.assets, *self._destinations()
            )

    def test_rejects_output_that_would_overwrite_a_source_asset(self):
        with self.assertRaisesRegex(RenderError, "must not overwrite source assets"):
            render_timeline(
                self.timeline, self.asset_map, self.assets,
                self.video, self.root / "manifest.json", self.root / "evidence.json",
            )

    def test_rejects_colliding_manifest_and_evidence_destinations(self):
        output, manifest_path, _ = self._destinations()
        with self.assertRaisesRegex(RenderError, "three distinct paths"):
            render_timeline(
                self.timeline, self.asset_map, self.assets,
                output, manifest_path, manifest_path,
            )

    def test_rejects_audio_transitions_instead_of_silently_ignoring_them(self):
        self.timeline["tracks"][1]["clips"][0]["transition_in"] = "crossfade"
        with self.assertRaisesRegex(RenderError, "audio clip music-clip-1 uses unsupported transition_in"):
            render_timeline(
                self.timeline, self.asset_map, self.assets, *self._destinations()
            )

    def test_rejects_explicit_failed_continuity_review(self):
        self.timeline["tracks"][0]["clips"][0]["continuity_review_status"] = "FAIL"
        with self.assertRaisesRegex(RenderError, "continuity review status 'FAIL'"):
            render_timeline(
                self.timeline, self.asset_map, self.assets, *self._destinations()
            )

    def test_rejects_odd_yuv420p_delivery_dimensions(self):
        self.timeline["delivery"]["resolution"] = "161x90"
        with self.assertRaisesRegex(RenderError, "requires even dimensions"):
            render_timeline(
                self.timeline, self.asset_map, self.assets, *self._destinations()
            )

    def test_rejects_asset_hash_substitution_before_render(self):
        self.asset_map["assets"][0]["sha256"] = "0" * 64
        with self.assertRaisesRegex(RenderError, "SHA-256 does not match"):
            render_timeline(
                self.timeline, self.asset_map, self.assets, *self._destinations()
            )


if __name__ == "__main__":
    unittest.main()
