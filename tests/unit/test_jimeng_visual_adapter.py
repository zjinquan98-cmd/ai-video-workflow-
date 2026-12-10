"""Contract tests for the official Volcengine Visual SDK 即梦 adapter."""
import base64
import json
import tempfile
import unittest
from pathlib import Path

from adapters.jimeng_visual import (
    JimengAdapterError, download_video, query_video, sanitized_config, submit_video, wait_video,
)


class FakeVisualService:
    def __init__(self, responses):
        self.responses = list(responses)
        self.submitted = None
        self.queried = None
    def cv_sync2async_submit_task(self, form):
        self.submitted = form
        return self.responses.pop(0)
    def cv_sync2async_get_result(self, form):
        self.queried = form
        return self.responses.pop(0)


class JimengVisualAdapterTests(unittest.TestCase):
    def setUp(self):
        self.env = {"VOLCENGINE_ACCESS_KEY": "ak-test", "VOLCENGINE_SECRET_KEY": "sk-test", "JIMENG_VIDEO_REQ_KEY": "jimeng-test-enabled"}
    def factory_for(self, service):
        return lambda config: service

    def test_submit_text_prompt_and_normalize_task_id(self):
        service = FakeVisualService([{"code": 10000, "data": {"task_id": "task-1"}}])
        canonical_prompt = "  雨夜街头，手持镜头跟随人物\n保持原样。  "
        result = submit_video(canonical_prompt, environ=self.env,
                              service_factory=self.factory_for(service), allow_live_submit=True)
        self.assertEqual(result["provider_task_id"], "task-1")
        self.assertEqual(service.submitted["req_key"], "jimeng-test-enabled")
        self.assertEqual(service.submitted["prompt"], canonical_prompt)
        self.assertEqual(service.submitted["aspect_ratio"], "16:9")

    def test_submit_first_frame_image_as_base64(self):
        service = FakeVisualService([{"code": 10000, "data": {"task_id": "task-img"}}])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "first.png"
            raw = b"\x89PNG\r\n\x1a\n" + b"image-data"
            path.write_bytes(raw)
            submit_video("镜头缓慢推进", image_path=path, environ=self.env,
                         service_factory=self.factory_for(service), allow_live_submit=True)
        encoded = service.submitted["binary_data_base64"][0]
        self.assertEqual(base64.b64decode(encoded), raw)

    def test_query_maps_done_and_requires_video_url(self):
        service = FakeVisualService([{"code": 10000, "data": {
            "status": "done", "video_url": "https://media.example.test/v.mp4",
            "request_id": "req-1"}}])
        result = query_video("task-1", self.env, self.factory_for(service))
        self.assertEqual(result["status"], "SUCCEEDED")
        self.assertEqual(result["video_url"], "https://media.example.test/v.mp4")
        self.assertEqual(service.queried, {"req_key": "jimeng-test-enabled", "task_id": "task-1"})

    def test_wait_polls_to_terminal_state(self):
        service = FakeVisualService([
            {"code": 10000, "data": {"status": "generating"}},
            {"code": 10000, "data": {"status": "done", "video_url": "https://media.test/v.mp4"}},
        ])
        from unittest.mock import patch
        with patch("adapters.jimeng_visual.time.sleep"):
            result = wait_video("task-1", 0.01, 1, self.env, self.factory_for(service))
        self.assertEqual(result["status"], "SUCCEEDED")

    def test_rejects_invalid_prompt_ratio_seed_and_task_id(self):
        service = FakeVisualService([])
        factory = self.factory_for(service)
        with self.assertRaisesRegex(JimengAdapterError, "non-empty"):
            submit_video(" ", environ=self.env, service_factory=factory, allow_live_submit=True)
        with self.assertRaisesRegex(JimengAdapterError, "800-character"):
            submit_video("x" * 801, environ=self.env, service_factory=factory, allow_live_submit=True)
        with self.assertRaisesRegex(JimengAdapterError, "aspect_ratio"):
            submit_video("test", aspect_ratio="2:1", environ=self.env, service_factory=factory, allow_live_submit=True)
        with self.assertRaisesRegex(JimengAdapterError, "seed"):
            submit_video("test", seed=-2, environ=self.env, service_factory=factory, allow_live_submit=True)
        with self.assertRaisesRegex(JimengAdapterError, "task_id"):
            query_video("../bad", self.env, factory)

    def test_rejects_boolean_seed_and_non_string_ratio(self):
        service = FakeVisualService([])
        factory = self.factory_for(service)
        with self.assertRaisesRegex(JimengAdapterError, "seed"):
            submit_video("test", seed=True, environ=self.env, service_factory=factory, allow_live_submit=True)
        with self.assertRaisesRegex(JimengAdapterError, "aspect_ratio"):
            submit_video("test", aspect_ratio=["16:9"], environ=self.env, service_factory=factory, allow_live_submit=True)

    def test_rejects_symlinked_first_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "real.png"
            target.write_bytes(b"\\x89PNG\\r\\n\\x1a\\nimage-data")
            link = root / "linked.png"
            link.symlink_to(target)
            service = FakeVisualService([])
            with self.assertRaisesRegex(JimengAdapterError, "reference image not found"):
                submit_video("test", image_path=link, environ=self.env,
                             service_factory=self.factory_for(service), allow_live_submit=True)
            self.assertIsNone(service.submitted)

    def test_rejects_invalid_json_and_missing_task_id_responses(self):
        invalid_json = FakeVisualService(["not-json"])
        with self.assertRaisesRegex(JimengAdapterError, "invalid JSON"):
            submit_video("test", environ=self.env,
                         service_factory=self.factory_for(invalid_json), allow_live_submit=True)
        missing_id = FakeVisualService([{"code": 10000, "data": {}}])
        with self.assertRaisesRegex(JimengAdapterError, "task_id"):
            submit_video("test", environ=self.env,
                         service_factory=self.factory_for(missing_id), allow_live_submit=True)

    def test_download_writes_exact_hash_and_cleans_partial_file(self):
        import hashlib
        from unittest.mock import patch
        payload = b"jimeng-video-bytes"
        class Response:
            headers = {"Content-Length": str(len(payload))}
            def __init__(self): self.data = payload
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read(self, size=-1):
                chunk, self.data = self.data[:size], self.data[size:]
                return chunk
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "video.mp4"
            with patch("urllib.request.urlopen", return_value=Response()) as mocked:
                result = download_video("https://media.example.test/video.mp4", dest)
            self.assertIsNone(mocked.call_args.args[0].get_header("Authorization"))
            self.assertEqual(dest.read_bytes(), payload)
            self.assertEqual(result["size_bytes"], len(payload))
            self.assertEqual(result["sha256"], hashlib.sha256(payload).hexdigest())
            self.assertFalse(dest.with_name(dest.name + ".part").exists())

    def test_download_rejects_empty_body_and_oversized_content_length(self):
        from unittest.mock import patch
        class Response:
            def __init__(self, headers): self.headers = headers
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read(self, size=-1): return b""
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "video.mp4"
            with patch("urllib.request.urlopen", return_value=Response({})):
                with self.assertRaisesRegex(JimengAdapterError, "empty"):
                    download_video("https://media.example.test/empty.mp4", dest)
            self.assertFalse(dest.exists())
            self.assertFalse(dest.with_name(dest.name + ".part").exists())
            with patch("urllib.request.urlopen", return_value=Response(
                    {"Content-Length": str(500 * 1024 * 1024 + 1)})):
                with self.assertRaisesRegex(JimengAdapterError, "500 MiB"):
                    download_video("https://media.example.test/large.mp4", dest)
            self.assertFalse(dest.exists())
            self.assertFalse(dest.with_name(dest.name + ".part").exists())

    def test_download_preserves_preexisting_partial_file(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "video.mp4"
            partial = dest.with_name(dest.name + ".part")
            partial.write_bytes(b"belongs-to-another-run")
            with patch("urllib.request.urlopen") as mocked:
                with self.assertRaises(FileExistsError):
                    download_video("https://media.example.test/video.mp4", dest)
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
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "video.mp4"
            with patch("urllib.request.urlopen", return_value=InterruptedResponse()):
                with self.assertRaisesRegex(JimengAdapterError, "download failed"):
                    download_video("https://media.example.test/video.mp4", dest)
            self.assertFalse(dest.exists())
            self.assertFalse(dest.with_name(dest.name + ".part").exists())

    def test_config_redacts_ak_and_sk(self):
        result = sanitized_config(self.env)
        rendered = json.dumps(result)
        self.assertNotIn("ak-test", rendered)
        self.assertNotIn("sk-test", rendered)
        self.assertFalse(result["network_request_performed"])

    def test_paid_submit_requires_explicit_opt_in_before_provider_factory(self):
        factory = lambda config: self.fail("provider factory must not be called without opt-in")
        with self.assertRaisesRegex(JimengAdapterError, "paid video submission is disabled"):
            submit_video("test", environ=self.env, service_factory=factory)

    def test_model_req_key_must_be_explicitly_configured(self):
        env = dict(self.env)
        env.pop("JIMENG_VIDEO_REQ_KEY")
        with self.assertRaisesRegex(JimengAdapterError, "currently enabled product"):
            sanitized_config(env)

    def test_non_success_api_code_is_rejected(self):
        service = FakeVisualService([{"code": 20001, "message": "bad request", "request_id": "r1"}])
        with self.assertRaisesRegex(JimengAdapterError, "code=20001"):
            submit_video("test", environ=self.env, service_factory=self.factory_for(service), allow_live_submit=True)


if __name__ == "__main__":
    unittest.main()
