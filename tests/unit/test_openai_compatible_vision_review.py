"""Local HTTP contract tests for multimodal visual-review inference."""
import base64
import contextlib
import io
import hashlib
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from adapters.openai_compatible_vision_review import (
    VisionReviewAdapterError, call_vision_review, prepare_vision_request, main
)


class VisionMockHandler(BaseHTTPRequestHandler):
    captured = {}
    response_payload = {"findings": [], "unobservable_categories": []}

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        type(self).captured = {
            "authorization": self.headers.get("Authorization"),
            "path": self.path,
            "body": json.loads(body.decode("utf-8")),
        }
        response = {
            "id": "vision-test-response",
            "model": "test/vision-model",
            "choices": [{"message": {"role": "assistant", "content": json.dumps(type(self).response_payload)}}],
            "usage": {"prompt_tokens": 123, "completion_tokens": 9},
        }
        encoded = json.dumps(response).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format, *args):
        return


class VisionReviewAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), VisionMockHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=2)
        cls.server.server_close()

    def make_packet(self, root: Path):
        image_bytes = b"mock-jpeg-bytes"
        image = root / "frame01.jpg"
        image.write_bytes(image_bytes)
        digest = hashlib.sha256(image_bytes).hexdigest()
        schema = {
            "type": "object", "additionalProperties": False,
            "required": ["findings", "unobservable_categories"],
            "properties": {
                "findings": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["sample_id", "category", "observation", "evidence_detail", "confidence", "human_confirmation_required"],
                    "properties": {
                        "sample_id": {"type": "string"},
                        "category": {"enum": ["wardrobe", "eyeline"]},
                        "observation": {"type": "string", "minLength": 1},
                        "evidence_detail": {"type": "string", "minLength": 1},
                        "confidence": {"enum": ["low", "medium", "high"]},
                        "human_confirmation_required": {"const": True}
                    }
                }},
                "unobservable_categories": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["sample_id", "category", "reason"],
                    "properties": {
                        "sample_id": {"type": "string"},
                        "category": {"enum": ["wardrobe", "eyeline"]},
                        "reason": {"type": "string", "minLength": 1}
                    }
                }}
            }
        }
        packet = {
            "project_id": "p1", "video_asset_id": "v1",
            "model_instructions": "Only candidate observations; no verdict.",
            "review_categories": ["wardrobe", "eyeline"],
            "candidate_response_schema": schema,
            "frames": [{
                "sample_id": "s01", "shot_id": "shot01", "timestamp_seconds": 1.0,
                "purpose": "visual_event", "image_file": image.name,
                "sha256": digest, "file_size_bytes": len(image_bytes),
                "width": 32, "height": 24, "expected_continuity": {"wardrobe": "blue jacket"}
            }]
        }
        packet_path = root / "packet.json"
        packet_path.write_text(json.dumps(packet), encoding="utf-8")
        return packet_path, image, image_bytes

    def test_transmits_actual_image_as_data_url_and_validates_candidate_response(self):
        with tempfile.TemporaryDirectory() as directory:
            packet, _, image_bytes = self.make_packet(Path(directory))
            with patch("adapters.openai_compatible_vision_review.probe_frame", return_value={"width": 32, "height": 24}):
                result, metadata = call_vision_review(packet, {
                    "AI_VIDEO_API_KEY": "test-secret",
                    "AI_VIDEO_MODEL": "test/vision-model",
                    "AI_VIDEO_API_BASE_URL": self.base_url,
                })
        captured = VisionMockHandler.captured
        self.assertEqual(captured["authorization"], "Bearer test-secret")
        self.assertEqual(captured["path"], "/v1/chat/completions")
        self.assertEqual(captured["body"]["response_format"], {"type": "json_object"})
        image_parts = [
            item for item in captured["body"]["messages"][1]["content"]
            if item["type"] == "image_url"
        ]
        self.assertEqual(len(image_parts), 1)
        self.assertEqual(
            image_parts[0]["image_url"]["url"],
            "data:image/jpeg;base64," + base64.b64encode(image_bytes).decode("ascii")
        )
        self.assertEqual(result, {"findings": [], "unobservable_categories": []})
        self.assertEqual(metadata["provider_response_id"], "vision-test-response")
        self.assertTrue(metadata["images_transmitted"])

    def test_frame_hash_mismatch_is_rejected_before_network_request(self):
        with tempfile.TemporaryDirectory() as directory:
            packet, image, _ = self.make_packet(Path(directory))
            image.write_bytes(b"X" * len(image.read_bytes()))
            with patch("adapters.openai_compatible_vision_review.probe_frame") as probe:
                with self.assertRaisesRegex(VisionReviewAdapterError, "SHA-256 mismatch"):
                    prepare_vision_request(packet)
                probe.assert_not_called()

    def test_model_cannot_reference_sample_outside_packet(self):
        with tempfile.TemporaryDirectory() as directory:
            packet, _, _ = self.make_packet(Path(directory))
            VisionMockHandler.response_payload = {
                "findings": [{
                    "sample_id": "s99", "category": "wardrobe",
                    "observation": "Possible mismatch", "evidence_detail": "Not present in this packet",
                    "confidence": "low", "human_confirmation_required": True
                }],
                "unobservable_categories": []
            }
            try:
                with patch("adapters.openai_compatible_vision_review.probe_frame", return_value={"width": 32, "height": 24}):
                    with self.assertRaisesRegex(VisionReviewAdapterError, "outside this packet"):
                        call_vision_review(packet, {
                            "AI_VIDEO_API_KEY": "test-secret",
                            "AI_VIDEO_MODEL": "test/vision-model",
                            "AI_VIDEO_API_BASE_URL": self.base_url,
                        })
            finally:
                VisionMockHandler.response_payload = {"findings": [], "unobservable_categories": []}

    def test_cli_refuses_to_transmit_without_explicit_submit_flag(self):
        with tempfile.TemporaryDirectory() as directory:
            packet, _, _ = self.make_packet(Path(directory))
            output = Path(directory) / "candidate.json"
            captured = io.StringIO()
            with patch("sys.argv", ["vision-review", "--packet", str(packet), "--output", str(output)]):
                with patch("adapters.openai_compatible_vision_review.call_vision_review") as submit:
                    with contextlib.redirect_stdout(captured):
                        code = main()
                    submit.assert_not_called()
            self.assertEqual(code, 2)
            self.assertIn("no request sent", captured.getvalue())
            self.assertFalse(output.exists())

    def test_more_than_eight_frames_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            packet, _, _ = self.make_packet(Path(directory))
            payload = json.loads(packet.read_text(encoding="utf-8"))
            payload["frames"] = payload["frames"] * 9
            for index, frame in enumerate(payload["frames"]):
                frame["sample_id"] = f"s{index:02d}"
            packet.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(VisionReviewAdapterError, "at most 8"):
                prepare_vision_request(packet)


if __name__ == "__main__":
    unittest.main()
