"""Real FFmpeg/ffprobe integration test for offline review worksheet image embedding."""
import base64
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.visual_review_html import build_review_html


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg/ffprobe required")
class VisualReviewHtmlIntegrationTests(unittest.TestCase):
    def test_real_ffmpeg_jpeg_is_decoded_verified_and_embedded_byte_exactly(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "frame01.jpg"
            subprocess.run([
                "ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                "color=c=red:s=160x120", "-frames:v", "1", "-q:v", "2",
                "-y", str(image),
            ], check=True, capture_output=True)
            image_bytes = image.read_bytes()
            digest = hashlib.sha256(image_bytes).hexdigest()
            manifest = {
                "manifest_version": "1.0.0", "project_id": "p1", "video_asset_id": "v1",
                "video_file_name": "source.mp4", "generated_at_utc": "2026-12-10T00:00:00+00:00",
                "media": {
                    "tool_versions": {"ffmpeg": "integration", "ffprobe": "integration"},
                    "container_format": "mp4", "duration_seconds": 2.0,
                    "codec": "h264", "width": 160, "height": 120,
                    "frame_rate": "25/1", "time_base": "1/1",
                },
                "sample_count": 1,
                "samples": [{
                    "sample_id": "s01", "shot_id": "shot01", "timestamp_seconds": 1.0,
                    "purpose": "visual_event", "image_file": image.name, "sha256": digest,
                    "file_size_bytes": len(image_bytes), "width": 160, "height": 120,
                }],
                "review_boundary": "integration test",
                "video_sha256": "b" * 64,
            }
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            empty_schema = {
                "type": "object", "additionalProperties": False,
                "required": ["findings", "unobservable_categories"],
                "properties": {
                    "findings": {"type": "array", "items": {"type": "object"}},
                    "unobservable_categories": {"type": "array", "items": {"type": "object"}},
                },
            }
            packet = {
                "packet_version": "1.0.0", "project_id": "p1", "video_asset_id": "v1",
                "frame_manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
                "frame_count": 1,
                "frames": [{
                    "sample_id": "s01", "shot_id": "shot01", "timestamp_seconds": 1.0,
                    "purpose": "visual_event", "image_file": image.name,
                    "image_path": str(image.resolve()), "sha256": digest,
                    "file_size_bytes": len(image_bytes), "width": 160, "height": 120,
                }],
                "candidate_response_schema": empty_schema,
            }
            packet_path = root / "packet.json"
            packet_path.write_text(json.dumps(packet), encoding="utf-8")
            candidates_path = root / "candidates.json"
            candidates_path.write_text(json.dumps({
                "findings": [], "unobservable_categories": [],
            }), encoding="utf-8")

            page = build_review_html(packet_path, candidates_path, manifest_path)
            match = re.search(
                r'<script id="review-data" type="application/json">(.*?)</script>',
                page, re.DOTALL,
            )
            self.assertIsNotNone(match)
            payload = json.loads(match.group(1))
            embedded = payload["frames"]["s01"]["image_data_url"].split(",", 1)[1]
            self.assertEqual(base64.b64decode(embedded), image_bytes)
            self.assertEqual(payload["frames"]["s01"]["sha256"], digest)
            self.assertIn("default-src 'none'", page)
            self.assertNotIn("https://", page)


if __name__ == "__main__":
    unittest.main()
