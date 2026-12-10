"""Local HTTP contract tests for the OpenAI-compatible provider adapter."""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from adapters.openai_compatible_chat import AdapterError, call_chat_completions, sanitized_config


class MockHandler(BaseHTTPRequestHandler):
    captured = {}

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        type(self).captured = {
            "authorization": self.headers.get("Authorization"),
            "body": json.loads(body.decode("utf-8")),
            "path": self.path,
            "referer": self.headers.get("HTTP-Referer"),
            "title": self.headers.get("X-Title"),
        }
        module_result = {
            "envelope": {"project_id": "p1", "module_id": "M01"},
            "artifact_payloads": {"a1": {"story": "fixture"}}
        }
        response = {"choices": [{"message": {"role": "assistant", "content": json.dumps(module_result)}}]}
        encoded = json.dumps(response).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format, *args):
        return


class ProviderAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), MockHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=2)
        cls.server.server_close()

    def test_posts_json_mode_request_and_returns_provider_metadata(self):
        result = call_chat_completions(
            {"request": {"module_id": "M01"}, "skill": {"instructions": "test"}},
            {
                "AI_VIDEO_API_KEY": "test-secret",
                "AI_VIDEO_MODEL": "test/model",
                "AI_VIDEO_API_BASE_URL": self.base_url,
                "AI_VIDEO_HTTP_REFERER": "https://example.test",
                "AI_VIDEO_APP_TITLE": "AI Video Workflow",
            },
        )
        captured = MockHandler.captured
        self.assertEqual(captured["authorization"], "Bearer test-secret")
        self.assertEqual(captured["path"], "/v1/chat/completions")
        self.assertEqual(captured["referer"], "https://example.test")
        self.assertEqual(captured["title"], "AI Video Workflow")
        self.assertEqual(captured["body"]["response_format"], {"type": "json_object"})
        self.assertEqual(result["adapter_metadata"]["model"], "test/model")
        self.assertEqual(result["envelope"]["module_id"], "M01")

    def test_missing_key_fails_without_network_request(self):
        with self.assertRaisesRegex(AdapterError, "AI_VIDEO_API_KEY"):
            call_chat_completions({}, {"AI_VIDEO_MODEL": "test/model"})

    def test_missing_model_fails_without_network_request(self):
        with self.assertRaisesRegex(AdapterError, "AI_VIDEO_MODEL"):
            call_chat_completions({}, {"AI_VIDEO_API_KEY": "secret"})

    def test_config_check_is_redacted_and_performs_no_network_request(self):
        result = sanitized_config({
            "AI_VIDEO_API_KEY":"super-secret",
            "AI_VIDEO_MODEL":"provider/model-x",
            "AI_VIDEO_API_BASE_URL":"https://api.example.test/v1"
        })
        self.assertTrue(result["api_key_present"])
        self.assertEqual(result["api_key_display"],"REDACTED")
        self.assertNotIn("super-secret",json.dumps(result))
        self.assertFalse(result["network_request_performed"])

    def test_example_placeholder_key_is_rejected(self):
        with self.assertRaisesRegex(AdapterError,"placeholder"):
            sanitized_config({
                "AI_VIDEO_API_KEY":"replace-with-your-key",
                "AI_VIDEO_MODEL":"provider/model-x"
            })

    def test_non_https_remote_base_url_is_rejected(self):
        with self.assertRaisesRegex(AdapterError, "HTTPS"):
            call_chat_completions(
                {}, {
                    "AI_VIDEO_API_KEY": "secret",
                    "AI_VIDEO_MODEL": "test/model",
                    "AI_VIDEO_API_BASE_URL": "http://example.com/v1",
                }
            )


if __name__ == "__main__":
    unittest.main()
