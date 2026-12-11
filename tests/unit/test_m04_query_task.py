"""Tests for safe single-task Kling query and exact task-ID parsing."""
from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from tools.m04_query_task import (
    KlingTaskQueryError, fetch_kling_task_response, parse_kling_task_response
)


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = json.dumps(payload).encode("utf-8")
        self.status = status
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, size=-1):
        return self.payload[:size]


class FakeOpener:
    def __init__(self, response):
        self.response = response
        self.calls = 0
        self.request = None
    def open(self, request, timeout):
        self.calls += 1
        self.request = request
        return self.response


class KlingTaskQueryTests(unittest.TestCase):
    def test_queries_exact_task_id_using_api_key_without_creating_task(self):
        opener = FakeOpener(FakeResponse({
            "code": 0, "data": [{"id": "task-123", "status": "processing", "message": ""}]
        }))
        with patch("tools.m04_query_task.urllib.request.build_opener", return_value=opener):
            status, raw = fetch_kling_task_response("task-123", "secret")
        self.assertEqual(status, 200)
        self.assertEqual(opener.calls, 1)
        self.assertEqual(opener.request.get_method(), "GET")
        self.assertIn("task_ids=task-123", opener.request.full_url)
        self.assertEqual(opener.request.get_header("Authorization"), "Bearer secret")
        report = parse_kling_task_response(raw, "task-123")
        self.assertEqual(report["generation_status"], "PENDING")
        self.assertEqual(report["task_id"], "task-123")

    def test_parser_rejects_response_without_exact_matching_task_id(self):
        raw = json.dumps({"code": 0, "data": [{"id": "other-task", "status": "processing"}]}).encode()
        with self.assertRaisesRegex(KlingTaskQueryError, "exactly one"):
            parse_kling_task_response(raw, "task-123")

    def test_query_requires_api_key_and_valid_task_id(self):
        with self.assertRaisesRegex(KlingTaskQueryError, "API_KEY"):
            fetch_kling_task_response("task-123", "")
        with self.assertRaisesRegex(KlingTaskQueryError, "non-empty"):
            fetch_kling_task_response("", "secret")

    def test_query_transport_failure_is_not_retried(self):
        import urllib.error
        class BrokenOpener:
            calls = 0
            def open(self, request, timeout):
                self.calls += 1
                raise urllib.error.URLError("offline")
        opener = BrokenOpener()
        with patch("tools.m04_query_task.urllib.request.build_opener", return_value=opener):
            with self.assertRaisesRegex(KlingTaskQueryError, "transport failed"):
                fetch_kling_task_response("task-123", "secret")
        self.assertEqual(opener.calls, 1)
