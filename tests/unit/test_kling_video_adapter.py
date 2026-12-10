"""Tests for the official Kling 4.0 adapter; all network calls use local mocks."""
import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from adapters.kling_video import KlingAdapterError, download_video, query_video, sanitized_config, submit_video, wait_video


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
        self.headers = {}
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, size=-1):
        if isinstance(self.payload, bytes):
            data, self.payload = self.payload, b""
            return data
        data, self.payload = self.payload.encode("utf-8"), ""
        return data


class KlingVideoAdapterTests(unittest.TestCase):
    def env(self, **extra):
        return {"KLING_API_KEY":"test-secret","KLING_VIDEO_MODEL":"kling-4.0",
                "KLING_API_BASE_URL":"http://127.0.0.1:8765",**extra}

    def test_config_redacts_key_without_network(self):
        result=sanitized_config(self.env())
        self.assertEqual(result["api_key_display"],"REDACTED")
        self.assertFalse(result["network_request_performed"])

    def test_submit_requires_explicit_opt_in_before_network(self):
        with patch("adapters.kling_video.urlopen") as call:
            with self.assertRaisesRegex(KlingAdapterError,"paid video submission is disabled"):
                submit_video("A clip",environ=self.env())
        call.assert_not_called()

    def test_text_submit_uses_official_endpoint_auth_and_settings(self):
        response=FakeResponse(json.dumps({"code":0,"request_id":"r1","data":{"id":"task-1","status":"submitted"}}))
        canonical_prompt="  A continuous scene\nwith exact line breaks.  "
        with patch("adapters.kling_video.urlopen",return_value=response) as call:
            result=submit_video(canonical_prompt,{"duration":10,"resolution":"1080p",
                "aspect_ratio":"16:9","generate_audio":True,"dynamic_range":"sdr"},
                environ=self.env(),allow_live_submit=True)
        req=call.call_args.args[0]; body=json.loads(req.data.decode())
        self.assertEqual(req.full_url,"http://127.0.0.1:8765/text-to-video/kling-4.0")
        self.assertEqual(req.get_header("Authorization"),"Bearer test-secret")
        self.assertEqual(body["settings"]["audio"],"native")
        self.assertEqual(body["prompt"],canonical_prompt)
        self.assertEqual(result["provider_task_id"],"task-1")

    def test_image_submit_sends_base64_first_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            frame=Path(tmp)/"first.png"; frame.write_bytes(b"png-bytes")
            response=FakeResponse('{"code":0,"data":{"id":"image-task"}}')
            with patch("adapters.kling_video.urlopen",return_value=response) as call:
                result=submit_video("Animate this",{"duration":5},frame,environ=self.env(),allow_live_submit=True)
            req=call.call_args.args[0]; body=json.loads(req.data.decode())
            self.assertTrue(req.full_url.endswith("/image-to-video/kling-4.0"))
            self.assertEqual(base64.b64decode(body["contents"][1]["url"]),b"png-bytes")
            self.assertEqual(result["provider_task_id"],"image-task")

    def test_submit_rejects_missing_task_id_and_invalid_json(self):
        with patch("adapters.kling_video.urlopen", return_value=FakeResponse('{"code":0,"data":{}}')):
            with self.assertRaisesRegex(KlingAdapterError, "did not include a task id"):
                submit_video("test", environ=self.env(), allow_live_submit=True)
        with patch("adapters.kling_video.urlopen", return_value=FakeResponse("not-json")):
            with self.assertRaisesRegex(KlingAdapterError, "invalid JSON"):
                submit_video("test", environ=self.env(), allow_live_submit=True)

    def test_http_error_is_normalized_without_echoing_provider_body(self):
        from urllib.error import HTTPError
        import io
        error = HTTPError("https://api.example.test", 429, "rate limited", {}, io.BytesIO(b"private-body"))
        with patch("adapters.kling_video.urlopen", side_effect=error):
            with self.assertRaisesRegex(KlingAdapterError, "HTTP 429") as caught:
                submit_video("test", environ=self.env(), allow_live_submit=True)
        self.assertNotIn("private-body", str(caught.exception))

    def test_query_maps_success_and_preserves_usage_billing(self):
        payload={"code":0,"data":[{"id":"task-2","status":"succeeded",
            "outputs":[{"type":"video","url":"https://media.example/v.mp4","duration":"10"}],
            "usage":{"output_duration":"10"},"billing":[{"amount":"10"}]}]}
        with patch("adapters.kling_video.urlopen",return_value=FakeResponse(json.dumps(payload))) as call:
            result=query_video("task-2",self.env())
        self.assertTrue(call.call_args.args[0].full_url.endswith("/tasks?task_ids=task-2"))
        self.assertEqual(result["status"],"SUCCEEDED")
        self.assertEqual(result["video_url"],"https://media.example/v.mp4")
        self.assertEqual(result["billing"][0]["amount"],"10")

    def test_query_rejects_missing_task_and_unsafe_id(self):
        with patch("adapters.kling_video.urlopen",return_value=FakeResponse('{"code":0,"data":[]}')):
            with self.assertRaisesRegex(KlingAdapterError,"no matching task"): query_video("missing",self.env())
        with self.assertRaisesRegex(KlingAdapterError,"unsupported characters"): query_video("../task",self.env())

    def test_wait_polls_until_terminal_success(self):
        with patch("adapters.kling_video.query_video",side_effect=[{"status":"RUNNING"},{"status":"SUCCEEDED"}]) as query:
            with patch("adapters.kling_video.time.sleep"):
                result=wait_video("task-3",0.01,1,self.env())
        self.assertEqual(result["status"],"SUCCEEDED"); self.assertEqual(query.call_count,2)

    def test_invalid_model_and_settings_fail_closed(self):
        with self.assertRaisesRegex(KlingAdapterError,"must be kling-4.0"):
            sanitized_config(self.env(KLING_VIDEO_MODEL="unknown"))
        for opts,msg in [({"duration":2},"3 to 30"),({"resolution":"480p"},"720p, 1080p, or 4k"),
                         ({"resolution":"720p","dynamic_range":"hdr"},"HDR requires"),
                         ({"seed":1},"unsupported request option")]:
            with self.subTest(opts=opts),self.assertRaisesRegex(KlingAdapterError,msg):
                submit_video("A clip",opts,environ=self.env(),allow_live_submit=True)

    def test_rejects_non_object_options_and_non_string_enums(self):
        with self.assertRaisesRegex(KlingAdapterError, "JSON object"):
            submit_video("test", ["duration", 5], environ=self.env(), allow_live_submit=True)
        for options, message in [
            ({"aspect_ratio": ["16:9"]}, "aspect_ratio"),
            ({"resolution": ["1080p"]}, "resolution"),
            ({"dynamic_range": ["hdr"]}, "dynamic_range"),
        ]:
            with self.subTest(options=options), self.assertRaisesRegex(KlingAdapterError, message):
                submit_video("test", options, environ=self.env(), allow_live_submit=True)

    def test_image_to_video_rejects_explicit_aspect_ratio(self):
        with tempfile.TemporaryDirectory() as tmp:
            frame=Path(tmp)/"first.jpg"; frame.write_bytes(b"jpeg-bytes")
            with self.assertRaisesRegex(KlingAdapterError,"derives aspect ratio from the first frame"):
                submit_video("Animate",{"aspect_ratio":"16:9"},frame,
                             environ=self.env(),allow_live_submit=True)

    def test_flash_model_capabilities_are_enforced(self):
        env=self.env(KLING_VIDEO_MODEL="kling-4.0-flash")
        for opts,msg in [({"duration":21},"maximum duration of 20"),
                         ({"resolution":"1080p"},"720p only"),
]:
            with self.subTest(opts=opts),self.assertRaisesRegex(KlingAdapterError,msg):
                submit_video("A clip",opts,environ=env,allow_live_submit=True)

    def test_download_hashes_and_does_not_forward_api_key(self):
        payload=b"video-bytes"
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"video.mp4"
            with patch("adapters.kling_video.urlopen",return_value=FakeResponse(payload)) as call:
                result=download_video("https://media.example/v.mp4",dest,self.env())
            self.assertIsNone(call.call_args.args[0].get_header("Authorization"))
            self.assertEqual(result["sha256"],hashlib.sha256(payload).hexdigest())

    def test_download_rejects_empty_body_and_oversized_content_length(self):
        class Response:
            def __init__(self, headers): self.headers = headers
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def read(self, size=-1): return b""
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"video.mp4"
            with patch("adapters.kling_video.urlopen",return_value=Response({})):
                with self.assertRaisesRegex(KlingAdapterError,"empty"):
                    download_video("https://media.example/empty.mp4",dest,self.env())
            self.assertFalse(dest.exists())
            self.assertFalse(dest.with_name(dest.name+".part").exists())
            with patch("adapters.kling_video.urlopen",return_value=Response(
                    {"Content-Length":str(500*1024*1024+1)})):
                with self.assertRaisesRegex(KlingAdapterError,"500 MiB"):
                    download_video("https://media.example/large.mp4",dest,self.env())
            self.assertFalse(dest.exists())
            self.assertFalse(dest.with_name(dest.name+".part").exists())

    def test_download_preserves_preexisting_partial_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"video.mp4"
            partial=dest.with_name(dest.name+".part")
            partial.write_bytes(b"belongs-to-another-run")
            with patch("adapters.kling_video.urlopen") as mocked:
                with self.assertRaises(FileExistsError):
                    download_video("https://media.example/v.mp4",dest,self.env())
            mocked.assert_called_once()
            self.assertEqual(partial.read_bytes(),b"belongs-to-another-run")
            self.assertFalse(dest.exists())

    def test_interrupted_download_removes_partial_file_and_preserves_destination(self):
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
            dest=Path(tmp)/"video.mp4"
            with patch("adapters.kling_video.urlopen",return_value=InterruptedResponse()):
                with self.assertRaisesRegex(KlingAdapterError,"download failed"):
                    download_video("https://media.example/v.mp4",dest,self.env())
            self.assertFalse(dest.exists())
            self.assertFalse(dest.with_name(dest.name+".part").exists())

    def test_download_rejects_http_and_existing_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)/"video.mp4"
            with self.assertRaisesRegex(KlingAdapterError,"absolute HTTPS"): download_video("http://bad/v",dest,self.env())
            dest.write_bytes(b"x")
            with self.assertRaisesRegex(KlingAdapterError,"already exists"): download_video("https://good/v",dest,self.env())


if __name__=="__main__":
    unittest.main()
