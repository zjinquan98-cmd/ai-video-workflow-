"""Local HTTP contract tests for the Volcengine Ark video adapter."""
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from adapters.volcengine_video import (
    VideoAdapterError, download_video, query_video, sanitized_config, submit_video, wait_video,
)


class Handler(BaseHTTPRequestHandler):
    captured = {}
    status_body = {"id": "task-123", "status": "succeeded", "model": "seedance-test",
                   "content": {"video_url": "https://media.example.test/out.mp4"},
                   "duration": 5, "resolution": "720p", "ratio": "16:9",
                   "usage": {"completion_tokens": 100}}
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        Handler.captured = {"path": self.path, "auth": self.headers.get("Authorization"),
                            "body": json.loads(self.rfile.read(length).decode())}
        self._json({"id": "task-123", "model": "seedance-test"})
    def do_GET(self):
        Handler.captured = {"path": self.path, "auth": self.headers.get("Authorization")}
        if self.path.endswith(".mp4"):
            data = b"fake-video-bytes"
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            self._json(self.status_body)
    def _json(self, payload):
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def log_message(self, *_):
        pass


class VolcengineVideoAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}/api/v3"
        cls.env = {"VOLCENGINE_ARK_API_KEY": "local-test-secret",
                   "VOLCENGINE_VIDEO_MODEL": "seedance-test",
                   "VOLCENGINE_ARK_BASE_URL": cls.base}
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=2)
        cls.server.server_close()

    def test_submit_creates_async_task_and_sends_auth(self):
        canonical_prompt = "  一只猫在窗边打哈欠\n保持原样。  "
        result = submit_video(canonical_prompt, {"ratio": "16:9", "duration": 5, "seed": -1}, self.env, allow_live_submit=True)
        self.assertEqual(result["provider_task_id"], "task-123")
        self.assertEqual(result["status"], "SUBMITTED")
        self.assertEqual(Handler.captured["path"], "/api/v3/contents/generations/tasks")
        self.assertEqual(Handler.captured["auth"], "Bearer local-test-secret")
        self.assertEqual(Handler.captured["body"]["content"][0]["text"], canonical_prompt)
        self.assertEqual(Handler.captured["body"]["duration"], 5)
        self.assertEqual(Handler.captured["body"]["seed"], -1)

    def test_submit_rejects_success_response_without_task_id(self):
        from unittest.mock import patch
        class Response:
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read(self, *_): return b'{"model":"seedance-test"}'
        with patch("adapters.volcengine_video.urlopen", return_value=Response()):
            with self.assertRaisesRegex(VideoAdapterError, "task id"):
                submit_video("test", environ=self.env, allow_live_submit=True)

    def test_request_rejects_invalid_json_without_leaking_body(self):
        from unittest.mock import patch
        class Response:
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read(self, *_): return b"not-json"
        with patch("adapters.volcengine_video.urlopen", return_value=Response()):
            with self.assertRaisesRegex(VideoAdapterError, "invalid JSON"):
                query_video("task-123", self.env)

    def test_query_normalizes_terminal_status_and_media_metadata(self):
        result = query_video("task-123", self.env)
        self.assertEqual(result["status"], "SUCCEEDED")
        self.assertEqual(result["video_url"], "https://media.example.test/out.mp4")
        self.assertEqual(result["duration"], 5)

    def test_download_writes_file_and_hash(self):
        import hashlib
        url = self.base.replace("http://", "https://") + "/out.mp4"
        # Exercise downloader with a test-only URL opener by using a local HTTPS-free seam:
        # the production function intentionally rejects non-HTTPS media URLs.
        from unittest.mock import patch
        class Response:
            headers = {}
            def __init__(self): self.data = b"fake-video-bytes"
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read(self, size=-1):
                chunk, self.data = self.data[:size], self.data[size:]
                return chunk
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "video.mp4"
            with patch("adapters.volcengine_video.urlopen", return_value=Response()) as mocked:
                result = download_video("https://media.example.test/video.mp4", dest, self.env)
            request = mocked.call_args.args[0]
            self.assertIsNone(request.get_header("Authorization"),
                              "Ark bearer token must never be sent to the external media host")
            self.assertTrue(dest.exists())
            self.assertEqual(result["size_bytes"], len(b"fake-video-bytes"))
            self.assertEqual(result["sha256"], hashlib.sha256(b"fake-video-bytes").hexdigest())
            self.assertFalse(dest.with_name(dest.name + ".part").exists())

    def test_download_rejects_empty_body_and_oversized_content_length(self):
        from unittest.mock import patch
        class Response:
            def __init__(self, headers, data=b""):
                self.headers, self.data = headers, data
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read(self, size=-1):
                chunk, self.data = self.data[:size], self.data[size:]
                return chunk
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "empty.mp4"
            with patch("adapters.volcengine_video.urlopen", return_value=Response({})):
                with self.assertRaisesRegex(VideoAdapterError, "empty"):
                    download_video("https://media.example.test/empty.mp4", dest, self.env)
            self.assertFalse(dest.exists())
            self.assertFalse(dest.with_name(dest.name + ".part").exists())
            with patch("adapters.volcengine_video.urlopen",
                       return_value=Response({"Content-Length": str(500 * 1024 * 1024 + 1)})):
                with self.assertRaisesRegex(VideoAdapterError, "500 MiB"):
                    download_video("https://media.example.test/large.mp4", dest, self.env)
            self.assertFalse(dest.exists())
            self.assertFalse(dest.with_name(dest.name + ".part").exists())

    def test_download_preserves_preexisting_partial_file(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "video.mp4"
            partial = dest.with_name(dest.name + ".part")
            partial.write_bytes(b"belongs-to-another-run")
            with patch("adapters.volcengine_video.urlopen") as mocked:
                with self.assertRaises(FileExistsError):
                    download_video("https://media.example.test/video.mp4", dest, self.env)
            mocked.assert_called_once()
            self.assertEqual(partial.read_bytes(), b"belongs-to-another-run")
            self.assertFalse(dest.exists())

    def test_interrupted_download_removes_partial_file_and_preserves_destination(self):
        from unittest.mock import patch
        from urllib.error import URLError
        class InterruptedResponse:
            headers = {}
            def __init__(self): self.calls = 0
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read(self, size=-1):
                self.calls += 1
                if self.calls == 1: return b"partial-video"
                raise URLError("connection reset")
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "video.mp4"
            with patch("adapters.volcengine_video.urlopen", return_value=InterruptedResponse()):
                with self.assertRaisesRegex(VideoAdapterError, "download failed"):
                    download_video("https://media.example.test/video.mp4", dest, self.env)
            self.assertFalse(dest.exists())
            self.assertFalse(dest.with_name(dest.name + ".part").exists())

    def test_wait_polls_until_success_and_stops(self):
        from unittest.mock import patch
        queued = {"status": "RUNNING", "provider_task_id": "task-123"}
        done = {"status": "SUCCEEDED", "provider_task_id": "task-123"}
        with patch("adapters.volcengine_video.query_video", side_effect=[queued, done]) as query, \
             patch("adapters.volcengine_video.time.sleep"):
            result = wait_video("task-123", poll_interval_seconds=0.01,
                                max_wait_seconds=1, environ=self.env)
        self.assertEqual(result["status"], "SUCCEEDED")
        self.assertEqual(query.call_count, 2)

    def test_wait_rejects_nonpositive_limits(self):
        with self.assertRaisesRegex(VideoAdapterError, "must be positive"):
            wait_video("task-123", poll_interval_seconds=0, environ=self.env)

    def test_config_output_redacts_secret(self):
        result = sanitized_config(self.env)
        self.assertNotIn("local-test-secret", json.dumps(result))
        self.assertFalse(result["network_request_performed"])

    def test_paid_submit_requires_explicit_opt_in_before_network(self):
        with self.assertRaisesRegex(VideoAdapterError, "paid video submission is disabled"):
            submit_video("test", environ=self.env)

    def test_rejects_empty_prompt_and_unknown_options(self):
        with self.assertRaisesRegex(VideoAdapterError, "non-empty"):
            submit_video(" ", environ=self.env, allow_live_submit=True)
        with self.assertRaisesRegex(VideoAdapterError, "unsupported"):
            submit_video("test", {"imaginary_parameter": True}, self.env, allow_live_submit=True)

    def test_rejects_invalid_option_types_before_network(self):
        invalid = [
            ({"duration": True}, "positive integer"),
            ({"generate_audio": "yes"}, "boolean"),
            ({"seed": True}, "unsigned 64-bit integer"),
            ({"return_last_frame": 1}, "boolean"),
            (["not", "an", "object"], "JSON object"),
        ]
        for options, message in invalid:
            with self.subTest(options=options), self.assertRaisesRegex(VideoAdapterError, message):
                submit_video("test", options, self.env, allow_live_submit=True)

    def test_rejects_unsafe_task_id_and_non_https_media_url(self):
        with self.assertRaisesRegex(VideoAdapterError, "task_id"):
            query_video("../secret", self.env)
        with self.assertRaisesRegex(VideoAdapterError, "HTTPS"):
            download_video("http://example.test/a.mp4", Path("x.mp4"), self.env)


if __name__ == "__main__":
    unittest.main()
