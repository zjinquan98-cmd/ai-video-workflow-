"""Tests for evidence-linked multimodal visual-review packet compilation."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.visual_review_assistant_pack import build_packet, write_packet, VisualReviewPackError


class VisualReviewAssistantPackTests(unittest.TestCase):
    def make_inputs(self, root: Path):
        image = root / "frame01.jpg"
        image.write_bytes(b"frame-bytes-for-packet")
        continuity = json.loads(
            (Path(__file__).resolve().parents[2] / "examples/continuity-sequence.example.json").read_text(encoding="utf-8")
        )
        continuity["project_id"] = "continuity-demo"
        continuity_path = root / "continuity.json"
        continuity_path.write_text(json.dumps(continuity), encoding="utf-8")
        manifest = {
            "manifest_version": "1.0.0",
            "project_id": "continuity-demo",
            "video_asset_id": "video-demo",
            "video_file_name": "render.mp4",
            "video_sha256": "b" * 64,
            "generated_at_utc": "2026-12-10T00:00:00+00:00",
            "media": {
                "tool_versions": {"ffmpeg": "test", "ffprobe": "test"},
                "container_format": "mp4",
                "duration_seconds": 2.0,
                "codec": "h264",
                "width": 160,
                "height": 120,
                "frame_rate": "25/1",
                "time_base": "1/1",
            },
            "sample_count": 1,
            "samples": [{
                "sample_id": "s01",
                "shot_id": "SH01",
                "timestamp_seconds": 1.0,
                "purpose": "shot_midpoint",
                "image_file": image.name,
                "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
                "file_size_bytes": image.stat().st_size,
                "width": 160,
                "height": 120,
            }],
            "review_boundary": "test fixture",
        }
        manifest_path = root / "manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        return manifest_path, continuity_path, image

    def test_packet_binds_frames_to_expected_shot_context_and_forbids_ai_verdict(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest, continuity, _ = self.make_inputs(Path(directory))
            packet = build_packet(manifest, continuity)
        self.assertEqual(packet["frame_count"], 1)
        frame = packet["frames"][0]
        self.assertEqual(frame["sample_id"], "s01")
        self.assertEqual(frame["shot_id"], "SH01")
        self.assertTrue(frame["expected_continuity"]["character_and_prop_states"])
        self.assertIn("Never emit PASS, FAIL", packet["model_instructions"])
        self.assertFalse(packet["acceptance_boundary"].find("does not call a vision model") < 0)
        self.assertNotIn("status", packet["candidate_response_schema"]["properties"])

    def test_packet_rejects_tampered_frame_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest, continuity, image = self.make_inputs(Path(directory))
            image.write_bytes(b"X" * len(image.read_bytes()))
            with self.assertRaisesRegex(VisualReviewPackError, "SHA-256 mismatch"):
                build_packet(manifest, continuity)

    def test_packet_writer_refuses_overwrite_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest, continuity, _ = self.make_inputs(root)
            packet = build_packet(manifest, continuity)
            output = root / "packet.json"
            write_packet(packet, output)
            with self.assertRaisesRegex(VisualReviewPackError, "already exists"):
                write_packet(packet, output)


if __name__ == "__main__":
    unittest.main()
