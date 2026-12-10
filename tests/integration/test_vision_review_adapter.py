"""Integration test: real FFmpeg JPEG validation plus local mocked vision endpoint."""
import base64
import hashlib
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from adapters.openai_compatible_vision_review import call_vision_review


class LocalVisionEndpoint(BaseHTTPRequestHandler):
    captured = None

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        type(self).captured = json.loads(self.rfile.read(length).decode("utf-8"))
        response = {
            "id": "local-integration",
            "model": "fixture/vision",
            "choices": [{"message": {"content": json.dumps({
                "findings": [], "unobservable_categories": []
            })}}],
        }
        data = json.dumps(response).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        return


class VisionReviewAdapterIntegrationTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools are required")
    def test_real_jpeg_is_decoded_and_transmitted_only_to_local_mock(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "frame01.jpg"
            generated = subprocess.run([
                "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi",
                "-i", "color=c=blue:s=64x48:d=1", "-frames:v", "1", "-q:v", "2",
                str(image)
            ], capture_output=True, text=True, check=False)
            self.assertEqual(generated.returncode, 0, generated.stderr)
            raw = image.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            packet = {
                "project_id": "integration-project",
                "video_asset_id": "integration-video",
                "model_instructions": "Candidate observations only.",
                "review_categories": ["wardrobe"],
                "candidate_response_schema": {
                    "type": "object", "additionalProperties": False,
                    "required": ["findings", "unobservable_categories"],
                    "properties": {"findings": {"type": "array"}, "unobservable_categories": {"type": "array"}}
                },
                "frames": [{
                    "sample_id": "frame01", "shot_id": "shot01",
                    "timestamp_seconds": 0.5, "purpose": "visual_event",
                    "image_file": image.name, "sha256": digest,
                    "file_size_bytes": len(raw), "width": 64, "height": 48,
                    "expected_continuity": {}
                }]
            }
            packet_path = root / "packet.json"
            packet_path.write_text(json.dumps(packet), encoding="utf-8")

            server = HTTPServer(("127.0.0.1", 0), LocalVisionEndpoint)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                result, metadata = call_vision_review(packet_path, {
                    "AI_VIDEO_API_KEY": "local-test-key",
                    "AI_VIDEO_MODEL": "fixture/vision",
                    "AI_VIDEO_API_BASE_URL": f"http://127.0.0.1:{server.server_port}/v1",
                })
            finally:
                server.shutdown()
                thread.join(timeout=2)
                server.server_close()

            content = LocalVisionEndpoint.captured["messages"][1]["content"]
            image_parts = [part for part in content if part.get("type") == "image_url"]
            self.assertEqual(len(image_parts), 1)
            self.assertEqual(
                image_parts[0]["image_url"]["url"],
                "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii")
            )
            self.assertEqual(result, {"findings": [], "unobservable_categories": []})
            self.assertTrue(metadata["images_transmitted"])


if __name__ == "__main__":
    unittest.main()
