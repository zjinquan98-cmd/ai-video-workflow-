"""Kling 4.0 paid gate: pricing, approval, reconciliation and durable locking."""
import importlib.util
import multiprocessing
import tempfile
import io
import json
import struct
import zlib
import binascii
from contextlib import redirect_stdout, redirect_stderr
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
try:
    from tests.fixtures import valid_source
except ImportError:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from fixtures import valid_source


def _load(name):
    path = SKILL_DIR / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"lc_test_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ENGINE = _load("engine")
GATE = _load("kling_paid_gate")
CLI = _load("kling_paid_gate_cli")


def _png(width, height):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", binascii.crc32(kind + data) & 0xFFFFFFFF))
    rows = b"".join(b"\x00" + b"\x00" * (width * 3) for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows))
            + chunk(b"IEND", b""))


def _report(prompt_override=None):
    source = valid_source()
    if prompt_override is not None:
        source["shots"][0]["candidate"]["visual_prompt"] = prompt_override
    return ENGINE.audit(source, {"project_id": "p"})


def _request(report, shot_id="S1", options=None):
    node = next(item for item in report["plan"]["nodes"] if item["shot_id"] == shot_id)
    if options is None:
        options = {"duration": 10, "resolution": "1080p"}
    return GATE.build_request(node["active_candidate"]["visual_prompt"], options)


def _approval(report, request, shot_id="S1", plan_cap=100, account_cap=200,
              balance=200, timestamp=None):
    timestamp = timestamp or datetime.now(timezone.utc).isoformat()
    period = datetime.now(timezone.utc).strftime("%Y-%m")
    digest = GATE.approval_digest(
        report["plan_hash"], shot_id, request, plan_cap, account_cap,
        period, balance, timestamp)
    return {
        "provider_confirmation": GATE.CONFIRMATION_PHRASE,
        "approval_hash": digest,
        "plan_budget_cap_units": plan_cap,
        "account_budget_cap_units": account_cap,
        "budget_period": period,
        "account_units_attested": balance,
        "account_attestation_timestamp": timestamp,
    }


class AssetQualityCliTests(unittest.TestCase):
    def setUp(self):
        report = _report()
        self.request = _request(report, options={"duration": 10, "resolution": "1080p", "aspect_ratio": "16:9"})
        self.request_record = {"request": self.request}
        self.entry = {
            "idempotency_key": "a" * 64, "status": "succeeded",
            "provider": GATE.PROVIDER, "model_id": "kling-4.0",
            "job_id": "provider-task-1", "external_task_id": "external-1",
            "plan_hash": report["plan_hash"], "shot_id": "S1",
            "request_digest": self.request["request_digest"],
            "estimated_units": self.request["estimated_units"],
            "approval_hash": "d" * 64,
            "actual_duration": 10, "usage": {"seconds": 10},
            "billing": [{"units": 15}],
        }

    def _request_patch(self):
        patcher = patch.object(CLI, "_read_json", return_value=self.request_record)
        patcher.start()
        self.addCleanup(patcher.stop)
        return patcher

    def _report_patch(self):
        patcher = patch.object(CLI.GATE.CLI, "write_text_secure")
        mock_writer = patcher.start()
        self.addCleanup(patcher.stop)
        return mock_writer

    def _ledger_patches(self):
        ledger = patch.object(CLI.GATE, "Ledger")
        validator = patch.object(CLI.GATE, "validate_ledger_entry")
        ledger_mock = ledger.start()
        validator_mock = validator.start()
        ledger_mock.return_value.get.return_value = self.entry
        self.addCleanup(ledger.stop)
        self.addCleanup(validator.stop)
        return ledger_mock, validator_mock

    def test_quality_cli_is_offline_and_returns_pass(self):
        expected = {"status": "PASS", "sha256": "c" * 64, "failed_checks": [],
                    "findings": [{"status": "PASS"}], "media_path": "/tmp/clip.mp4",
                    "manifest_path": "/tmp/clip.mp4.asset.json", "provenance": {}}
        output = io.StringIO()
        ledger, validator = self._ledger_patches()
        self._request_patch()
        report_writer = self._report_patch()
        with patch.object(CLI.ASSET_QUALITY, "evaluate_asset", return_value=expected) as evaluate, \
             patch.object(CLI.GATE, "KlingAPITransport", side_effect=AssertionError("quality must not contact provider")), \
             redirect_stdout(output):
            result = CLI.main([
                "quality", "--idempotency-key", self.entry["idempotency_key"],
                "--input", "/tmp/clip.mp4", "--request", "/tmp/prepared-request.json",
                "--report", "/tmp/quality-report.json",
                "--expected-width", "1920",
                "--expected-height", "1080", "--expected-fps", "24",
                "--audio-policy", "required",
            ])
        self.assertEqual(result, 0)
        self.assertEqual(json.loads(output.getvalue())["status"], "PASS")
        self.assertEqual(evaluate.call_args.kwargs["expected_duration"], 10)
        self.assertEqual(evaluate.call_args.kwargs["expected_resolution"], "1080p")
        self.assertEqual(evaluate.call_args.kwargs["expected_aspect_ratio"], "16:9")
        self.assertEqual(evaluate.call_args.kwargs["expected_width"], 1920)
        self.assertEqual(evaluate.call_args.kwargs["audio_policy"], "required")
        self.assertEqual(evaluate.call_args.kwargs["expected_provenance"]["job_id"], "provider-task-1")
        ledger.return_value.update_if_matches.assert_called_once()
        expected_state = ledger.return_value.update_if_matches.call_args.args[1]
        self.assertEqual(expected_state["status"], "succeeded")
        self.assertEqual(expected_state["request_digest"], self.entry["request_digest"])
        self.assertIn("quality_report_path", expected_state)
        self.assertIn("quality_failed_checks", expected_state)
        self.assertEqual(ledger.return_value.update_if_matches.call_args.kwargs["quality_status"], "PASS")
        self.assertEqual(ledger.return_value.update_if_matches.call_args.kwargs["delivery_status"], "NOT_ACCEPTED")
        self.assertEqual(ledger.return_value.update_if_matches.call_args.kwargs["human_review_status"], "PENDING")
        self.assertIsNone(ledger.return_value.update_if_matches.call_args.kwargs["human_reviewer"])
        self.assertEqual(report_writer.call_args.kwargs["replace"], False)
        self.assertEqual(report_writer.call_args.args[0], "/tmp/quality-report.json")
        self.assertEqual(ledger.call_count, 2)
        validator.assert_called_once_with(self.entry["idempotency_key"], self.entry)

    def test_quality_cli_rejects_stale_ledger_snapshot_after_media_scan(self):
        ledger, _ = self._ledger_patches()
        self._request_patch()
        self._report_patch()
        ledger.return_value.update_if_matches.side_effect = CLI.GATE.KlingGateError(
            "Kling ledger changed during release validation: delivery_status"
        )
        output = io.StringIO()
        expected = {"status": "PASS", "sha256": "c" * 64, "failed_checks": [],
                    "findings": [{"status": "PASS"}], "media_path": "/tmp/clip.mp4",
                    "manifest_path": "/tmp/clip.mp4.asset.json", "provenance": {}}
        with patch.object(CLI.ASSET_QUALITY, "evaluate_asset", return_value=expected), \
             redirect_stderr(output):
            result = CLI.main([
                "quality", "--idempotency-key", self.entry["idempotency_key"],
                "--input", "/tmp/clip.mp4", "--request", "/tmp/prepared-request.json",
                "--report", "/tmp/quality-report.json",
            ])
        self.assertEqual(result, 2)
        self.assertIn("changed during release validation", output.getvalue())
        ledger.return_value.update_if_matches.assert_called_once()

    def test_quality_cli_returns_nonzero_for_failed_media_checks(self):
        output = io.StringIO()
        self._ledger_patches()
        self._request_patch()
        self._report_patch()
        with patch.object(CLI.ASSET_QUALITY, "evaluate_asset",
                          return_value={"status": "FAIL", "sha256": "c" * 64,
                                        "failed_checks": ["black_frames"],
                                        "findings": [{"status": "FAIL"}]}) as evaluate, \
             patch.object(CLI.GATE, "KlingAPITransport", side_effect=AssertionError("quality must not contact provider")), \
             redirect_stdout(output):
            result = CLI.main([
                "quality", "--idempotency-key", self.entry["idempotency_key"],
                "--input", "/tmp/clip.mp4", "--request", "/tmp/prepared-request.json",
                "--report", "/tmp/quality-report.json",
            ])
        self.assertEqual(result, 3)
        self.assertEqual(json.loads(output.getvalue())["status"], "FAIL")
        self.assertEqual(evaluate.call_args.kwargs["expected_duration"], 10)
        self.assertEqual(evaluate.call_args.kwargs["expected_resolution"], "1080p")

    def test_quality_cli_rejects_request_digest_drift_before_scanning(self):
        self._ledger_patches()
        self._request_patch()
        self.request_record["request"]["settings"]["resolution"] = "720p"
        output = io.StringIO()
        with patch.object(CLI.ASSET_QUALITY, "evaluate_asset",
                          side_effect=AssertionError("unapproved request must not be scanned")), \
             redirect_stderr(output):
            result = CLI.main([
                "quality", "--idempotency-key", self.entry["idempotency_key"],
                "--input", "/tmp/clip.mp4", "--request", "/tmp/prepared-request.json",
                "--report", "/tmp/quality-report.json",
            ])
        self.assertEqual(result, 2)
        self.assertIn("digest", output.getvalue())

    def test_quality_cli_rejects_manual_duration_conflicting_with_approved_request(self):
        self._ledger_patches()
        self._request_patch()
        output = io.StringIO()
        with patch.object(CLI.ASSET_QUALITY, "evaluate_asset",
                          side_effect=AssertionError("conflicting duration must not scan")), \
             redirect_stderr(output):
            result = CLI.main([
                "quality", "--idempotency-key", self.entry["idempotency_key"],
                "--input", "/tmp/clip.mp4", "--request", "/tmp/prepared-request.json",
                "--report", "/tmp/quality-report.json", "--expected-duration", "8",
            ])
        self.assertEqual(result, 2)
        self.assertIn("conflicts with the approved", output.getvalue())

    def test_quality_cli_rejects_unfinished_task_before_scanning(self):
        entry = dict(self.entry, status="processing")
        ledger, _ = self._ledger_patches()
        ledger.return_value.get.return_value = entry
        output = io.StringIO()
        with patch.object(CLI.ASSET_QUALITY, "evaluate_asset",
                          side_effect=AssertionError("unfinished task must not be scanned")), \
             redirect_stderr(output):
            result = CLI.main([
                "quality", "--idempotency-key", self.entry["idempotency_key"],
                "--input", "/tmp/clip.mp4", "--request", "/tmp/prepared-request.json",
                "--report", "/tmp/quality-report.json",
            ])
        self.assertEqual(result, 2)
        self.assertIn("succeeded Kling 4.0", output.getvalue())


class FakeTransport:
    def __init__(self, fail_submit=False, barrier=None, results=None):
        self.fail_submit = fail_submit
        self.barrier = barrier
        self.results = results
        self.preflight_calls = 0
        self.submit_calls = []
        self.job_status = "processing"
        self.video_url = None
        self.usage = {}
        self.billing = []

    def preflight(self, estimated_units):
        self.preflight_calls += 1
        if self.barrier:
            self.barrier.wait(timeout=15)
        return {"status": "PASS", "source": "test fixture",
                "remaining_quantity_is_delayed": True,
                "eligible_packages": [{"resource_pack_id": "pack-1",
                                       "remaining_quantity": "500"}]}

    def submit(self, request, *, external_task_id):
        self.submit_calls.append((request["request_digest"], external_task_id))
        if self.results is not None:
            self.results.put(("provider_call", external_task_id))
        if self.fail_submit:
            raise TimeoutError("connection dropped after request may have reached provider")
        return {"job_id": "kling-job-1", "external_task_id": external_task_id,
                "status": "submitted", "request_id": "request-1"}

    def get_job(self, external_task_id):
        return {"job_id": "kling-job-1",
                "external_task_id": external_task_id, "status": self.job_status,
                "video_url": self.video_url, "usage": self.usage,
                "billing": self.billing}


def _process_submit(report, request, approval, ledger_path, barrier, results):
    ledger = GATE.Ledger(Path(ledger_path))
    transport = FakeTransport(barrier=barrier, results=results)
    try:
        GATE.submit(
            report, phase_b_phrase="确认执行阶段B",
            plan_hash=report["plan_hash"], shot_id="S1",
            request=request, transport=transport, ledger=ledger,
            **approval)
        results.put(("result", "submitted"))
    except Exception as exc:
        results.put(("error", type(exc).__name__, str(exc)))


class CliPreparationTests(unittest.TestCase):
    def test_prepare_command_is_offline_and_emits_bound_approval(self):
        report = _report()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            audit_path = root / "audit.json"
            audit_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
            options_path = root / "options.json"
            options_path.write_text('{"duration": 5, "resolution": "720p"}', encoding="utf-8")
            timestamp = datetime.now(timezone.utc).isoformat()
            output = io.StringIO()
            with redirect_stdout(output):
                result = CLI.main([
                    "prepare", "--audit", str(audit_path), "--shot-id", "S1",
                    "--options-json", str(options_path),
                    "--plan-budget-cap-units", "20",
                    "--account-budget-cap-units", "100",
                    "--account-units-attested", "100",
                    "--account-attestation-timestamp", timestamp,
                ])
            payload = json.loads(output.getvalue())
            self.assertEqual(result, 0)
            self.assertEqual(payload["status"], "PREPARED_NOT_SUBMITTED")
            self.assertEqual(payload["request"]["estimated_units"], "5.00")
            self.assertEqual(payload["approval"]["provider_confirmation_phrase"],
                             GATE.CONFIRMATION_PHRASE)
            self.assertEqual(payload["plan_hash"], report["plan_hash"])

    def test_status_cli_uses_read_only_poll_and_never_submits(self):
        transport = FakeTransport()
        output = io.StringIO()
        with patch.object(CLI.GATE, "KlingAPITransport", return_value=transport):
            with patch.object(CLI.GATE, "Ledger", return_value=GATE.Ledger(Path("/tmp/kling-status-test-ledger.json"))):
                with patch.object(CLI.GATE, "poll_task", return_value={"status": "succeeded", "billing": []}) as poll:
                    with redirect_stdout(output):
                        result = CLI.main(["status", "--idempotency-key", "a" * 64])
        self.assertEqual(result, 0)
        poll.assert_called_once()
        self.assertEqual(transport.submit_calls, [])
        self.assertIn('"POLLED"', output.getvalue())


class AssetDownloadCliTests(unittest.TestCase):
    @staticmethod
    def _entry(status):
        timestamp = datetime.now(timezone.utc).isoformat()
        fields = {
            "plan_hash": "a" * 64, "shot_id": "S1",
            "request_digest": "b" * 64, "model_id": GATE.MODEL_ID,
            "estimated_units": "15.00", "budget_period": datetime.now(timezone.utc).strftime("%Y-%m"),
            "plan_budget_cap_units": "100", "account_budget_cap_units": "200",
            "account_units_attested": "200", "account_attestation_timestamp": timestamp,
            "approval_hash": "c" * 64,
        }
        key = GATE._canonical_hash(fields)
        return {
            **fields, "provider": GATE.PROVIDER, "idempotency_key": key,
            "external_task_id": key, "model_id": GATE.MODEL_ID,
            "status": status, "job_id": "provider-job-1",
            "video_url": "https://cdn.example/clip.mp4",
            "actual_duration": "10", "usage": {"output_duration": 10},
            "billing": [{"amount": "15"}],
        }

    def test_download_requires_succeeded_task_and_never_constructs_api_transport(self):
        entry = self._entry("processing")
        class LedgerStub:
            def get(self, key):
                return entry

        error = io.StringIO()
        with patch.object(CLI.GATE, "Ledger", return_value=LedgerStub()), \
             patch.object(CLI.GATE, "KlingAPITransport", side_effect=AssertionError("download must not call API")), \
             redirect_stderr(error):
            result = CLI.main(["download", "--idempotency-key", entry["idempotency_key"],
                               "--output", "/tmp/not-used.mp4"])
        self.assertEqual(result, 2)
        self.assertIn("requires a succeeded task", error.getvalue())

    def test_download_uses_recorded_succeeded_url_and_emits_verification(self):
        entry = self._entry("succeeded")
        class LedgerStub:
            def get(self, key):
                self.key = key
                return entry

        ledger = LedgerStub()
        output = io.StringIO()
        expected = {"path": "/tmp/clip.mp4", "sha256": "d" * 64}
        with patch.object(CLI.GATE, "Ledger", return_value=ledger), \
             patch.object(CLI.GATE, "KlingAPITransport", side_effect=AssertionError("download must not call API")), \
             patch.object(CLI.ASSET, "download_verified_video", return_value=expected) as download, \
             redirect_stdout(output):
            result = CLI.main(["download", "--idempotency-key", entry["idempotency_key"],
                               "--output", "/tmp/clip.mp4"])
        self.assertEqual(result, 0)
        self.assertEqual(ledger.key, entry["idempotency_key"])
        download.assert_called_once()
        args, kwargs = download.call_args
        self.assertEqual(args[0], entry["video_url"])
        self.assertEqual(kwargs["provenance"]["plan_hash"], entry["plan_hash"])
        self.assertEqual(kwargs["provenance"]["billing"], entry["billing"])
        self.assertIn("DOWNLOADED_VERIFIED", output.getvalue())

    def test_download_rejects_tampered_approval_identity(self):
        entry = self._entry("succeeded")
        entry["plan_hash"] = "e" * 64
        with tempfile.TemporaryDirectory() as tmp:
            class LedgerStub:
                def get(self, key):
                    return entry
            error = io.StringIO()
            with patch.object(CLI.GATE, "Ledger", return_value=LedgerStub()), \
                 patch.object(CLI.ASSET, "download_verified_video", side_effect=AssertionError("must not download")), \
                 redirect_stderr(error):
                result = CLI.main(["download", "--idempotency-key", entry["idempotency_key"],
                                   "--output", str(Path(tmp) / "clip.mp4")])
            self.assertEqual(result, 2)
            self.assertIn("idempotency evidence", error.getvalue())

class PricingTests(unittest.TestCase):
    def test_official_tariff_estimates_for_text_or_first_frame_input(self):
        self.assertEqual(GATE.estimate_units({"duration": 10, "resolution": "720p"}), 10)
        self.assertEqual(GATE.estimate_units({"duration": 10, "resolution": "1080p"}), 15)
        self.assertEqual(GATE.estimate_units({"duration": 10, "resolution": "4k"}), 35)
        self.assertEqual(GATE.estimate_units({"duration": 10, "resolution": "1080p",
                                             "dynamic_range": "hdr"}), 18)
        self.assertEqual(GATE.estimate_units({"duration": 10, "resolution": "4k",
                                             "dynamic_range": "hdr"}), 40)

    def test_first_frame_image_to_video_rejects_explicit_aspect_ratio(self):
        report = _report()
        node = report["plan"]["nodes"][0]
        with tempfile.TemporaryDirectory() as tmp:
            frame = Path(tmp) / "first.png"
            frame.write_bytes(_png(300, 300))
            with self.assertRaisesRegex(GATE.KlingGateError, "inherits aspect ratio"):
                GATE.build_request(
                    node["active_candidate"]["visual_prompt"],
                    {"duration": 10, "resolution": "1080p", "aspect_ratio": "16:9"},
                    frame)

    def test_first_frame_images_must_meet_provider_dimensions_and_ratio(self):
        report = _report()
        prompt = report["plan"]["nodes"][0]["active_candidate"]["visual_prompt"]
        with tempfile.TemporaryDirectory() as tmp:
            small = Path(tmp) / "small.png"
            small.write_bytes(_png(256, 256))
            with self.assertRaisesRegex(GATE.KlingGateError, "at least 300x300"):
                GATE.build_request(prompt, {"duration": 10, "resolution": "1080p"}, small)
            wide = Path(tmp) / "wide.png"
            wide.write_bytes(_png(300, 1000))
            with self.assertRaisesRegex(GATE.KlingGateError, "aspect ratio"):
                GATE.build_request(prompt, {"duration": 10, "resolution": "1080p"}, wide)

    def test_audio_mode_overrides_are_rejected(self):
        with self.assertRaisesRegex(GATE.KlingGateError, "audio-mode overrides"):
            GATE.estimate_units({"duration": 5, "resolution": "1080p",
                                 "generate_audio": True})

    def test_explicit_duration_and_resolution_are_required(self):
        with self.assertRaisesRegex(GATE.KlingGateError, "explicit settings.duration"):
            GATE.estimate_units({"resolution": "1080p"})
        with self.assertRaisesRegex(GATE.KlingGateError, "explicit settings.resolution"):
            GATE.estimate_units({"duration": 10})

    def test_invalid_duration_and_hdr_combinations_are_rejected(self):
        for options in ({"duration": 2}, {"duration": 31},
                        {"resolution": "720p", "dynamic_range": "hdr"}):
            with self.subTest(options=options), self.assertRaises(GATE.KlingGateError):
                GATE.estimate_units(options)


class ApprovalTests(unittest.TestCase):
    def _submit(self, report, request, transport, ledger, **overrides):
        kwargs = _approval(report, request)
        kwargs.update(overrides)
        return GATE.submit(
            report, phase_b_phrase="确认执行阶段B",
            plan_hash=report["plan_hash"], shot_id="S1",
            request=request, transport=transport, ledger=ledger, **kwargs)

    def test_exact_dual_confirmation_and_prompt_binding(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            transport = FakeTransport()
            kwargs = _approval(report, request)
            kwargs["provider_confirmation"] = "确认"
            with self.assertRaisesRegex(PermissionError, "separate exact"):
                GATE.submit(report, phase_b_phrase="确认执行阶段B",
                            plan_hash=report["plan_hash"], shot_id="S1",
                            request=request, transport=transport, ledger=ledger, **kwargs)
            self.assertEqual(transport.preflight_calls, 0)

            altered = GATE.build_request(
                "not the audited storyboard prompt",
                {"duration": 10, "resolution": "1080p"})
            with self.assertRaisesRegex(PermissionError, "exactly match"):
                self._submit(report, altered, transport, ledger)
            self.assertEqual(transport.preflight_calls, 0)

    def test_phase_a_phrase_plan_hash_and_approval_hash_are_mandatory(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            transport = FakeTransport()
            kwargs = _approval(report, request)
            kwargs["approval_hash"] = "0" * 64
            with self.assertRaisesRegex(PermissionError, "approval digest"):
                GATE.submit(report, phase_b_phrase="确认执行阶段B",
                            plan_hash=report["plan_hash"], shot_id="S1",
                            request=request, transport=transport, ledger=ledger, **kwargs)
            with self.assertRaisesRegex(GATE.KlingGateError, "plan_hash"):
                GATE.submit(report, phase_b_phrase="确认执行阶段B",
                            plan_hash="bad", shot_id="S1",
                            request=request, transport=transport, ledger=ledger,
                            **_approval(report, request))

    def test_fresh_balance_attestation_and_budget_caps_are_required(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            transport = FakeTransport()
            stale = "2020-01-01T00:00:00+00:00"
            kwargs = _approval(report, request)
            kwargs["account_attestation_timestamp"] = stale
            with self.assertRaisesRegex(GATE.KlingGateError, "15 minutes"):
                self._submit(report, request, transport, ledger, **kwargs)
            kwargs = _approval(report, request, plan_cap=1)
            with self.assertRaisesRegex(PermissionError, "approved cap"):
                self._submit(report, request, transport, ledger, **kwargs)
            self.assertEqual(transport.preflight_calls, 0)

    def test_request_tampering_is_detected(self):
        report = _report()
        request = _request(report)
        request["settings"]["resolution"] = "4k"
        with tempfile.TemporaryDirectory() as tmp:
            transport = FakeTransport()
            with self.assertRaisesRegex(GATE.KlingGateError, "request digest"):
                self._submit(report, request, transport,
                             GATE.Ledger(Path(tmp) / "kling.json"))
            self.assertEqual(transport.submit_calls, [])

    def test_settings_schema_rejects_tampering_even_with_recomputed_digest(self):
        report = _report()
        request = _request(report)
        request["settings"]["unexpected"] = "provider override"
        material = {key: request[key] for key in (
            "provider", "model_id", "prompt", "settings",
            "first_frame_sha256", "tariff_version")}
        request["request_digest"] = GATE._canonical_hash(material)
        with tempfile.TemporaryDirectory() as tmp:
            transport = FakeTransport()
            kwargs = _approval(report, request)
            with self.assertRaisesRegex(GATE.KlingGateError, "unsupported or non-canonical"):
                GATE.submit(report, phase_b_phrase="确认执行阶段B",
                            plan_hash=report["plan_hash"], shot_id="S1",
                            request=request, transport=transport,
                            ledger=GATE.Ledger(Path(tmp) / "kling.json"), **kwargs)
            self.assertEqual(transport.preflight_calls, 0)

    def test_budget_period_cannot_be_changed_to_bypass_monthly_cap(self):
        report = _report()
        request = _request(report)
        with self.assertRaisesRegex(GATE.KlingGateError, "current UTC"):
            GATE.approval_digest(
                report["plan_hash"], "S1", request, 100, 200,
                "2099-01", 200, datetime.now(timezone.utc).isoformat())

    def test_plan_budget_cap_cannot_exceed_attested_balance(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            transport = FakeTransport()
            kwargs = _approval(report, request, plan_cap=150,
                               account_cap=500, balance=100)
            with self.assertRaisesRegex(PermissionError, "plan budget cap cannot exceed"):
                GATE.submit(report, phase_b_phrase="确认执行阶段B",
                            plan_hash=report["plan_hash"], shot_id="S1",
                            request=request, transport=transport,
                            ledger=GATE.Ledger(Path(tmp) / "kling.json"), **kwargs)
            self.assertEqual(transport.preflight_calls, 0)

    def test_plan_budget_cap_cannot_exceed_monthly_cap(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            transport = FakeTransport()
            kwargs = _approval(report, request, plan_cap=100,
                               account_cap=50, balance=200)
            with self.assertRaisesRegex(PermissionError, "monthly account budget cap"):
                GATE.submit(report, phase_b_phrase="确认执行阶段B",
                            plan_hash=report["plan_hash"], shot_id="S1",
                            request=request, transport=transport,
                            ledger=GATE.Ledger(Path(tmp) / "kling.json"), **kwargs)
            self.assertEqual(transport.preflight_calls, 0)

    def test_preflight_failure_never_submits(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            class Denied(FakeTransport):
                def preflight(self, estimated_units):
                    return {"status": "FAIL"}
            transport = Denied()
            with self.assertRaisesRegex(PermissionError, "preflight"):
                self._submit(report, request, transport,
                             GATE.Ledger(Path(tmp) / "kling.json"))
            self.assertEqual(transport.submit_calls, [])

    def test_success_persists_external_id_and_replay_does_not_submit_again(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            transport = FakeTransport()
            first = self._submit(report, request, transport, ledger)
            second = self._submit(report, request, transport, ledger)
            self.assertEqual(first["job_id"], "kling-job-1")
            self.assertEqual(first["external_task_id"], first["idempotency_key"])
            self.assertTrue(second["idempotent_replay"])
            self.assertEqual(len(transport.submit_calls), 1)

    def test_unknown_submit_outcome_is_reconciled_not_retried(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            transport = FakeTransport(fail_submit=True)
            approval = _approval(report, request)
            with self.assertRaisesRegex(PermissionError, "outcome is unknown"):
                GATE.submit(
                    report, phase_b_phrase="确认执行阶段B",
                    plan_hash=report["plan_hash"], shot_id="S1",
                    request=request, transport=transport, ledger=ledger,
                    **approval)
            persisted = json.loads(ledger.path.read_text(encoding="utf-8"))
            key = persisted["entries"][0]["idempotency_key"]
            entry = ledger.get(key)
            self.assertEqual(entry["status"], "unknown")
            recovered = GATE.reconcile_unknown(key, transport=transport, ledger=ledger)
            self.assertEqual(recovered["job_id"], "kling-job-1")
            self.assertEqual(recovered["status"], "processing")
            replay = self._submit(report, request, transport, ledger)
            self.assertTrue(replay["idempotent_replay"])
            self.assertEqual(len(transport.submit_calls), 1)

    def test_poll_task_records_terminal_status_video_url_and_billing(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            transport = FakeTransport()
            submitted = self._submit(report, request, transport, ledger)
            transport.job_status = "succeeded"
            transport.video_url = "https://media.example/kling-output.mp4"
            transport.usage = {"output_duration": 10}
            transport.billing = [{"unit": "credit", "quantity": 15}]
            polled = GATE.poll_task(
                submitted["idempotency_key"], transport=transport, ledger=ledger)
            self.assertEqual(polled["status"], "succeeded")
            self.assertEqual(polled["video_url"], transport.video_url)
            self.assertEqual(polled["billing"], transport.billing)
            self.assertEqual(len(transport.submit_calls), 1)

    def test_late_submit_timeout_returns_concurrently_reconciled_success(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            class ReconciledThenTimeout(FakeTransport):
                def submit(self, request, *, external_task_id):
                    self.submit_calls.append((request["request_digest"], external_task_id))
                    ledger.update(
                        external_task_id, status="succeeded", job_id="kling-job-1",
                        video_url="https://media.example/final.mp4",
                        usage={"output_duration": 10}, billing=[{"amount": "15"}])
                    raise TimeoutError("response lost after reconciliation observed success")
            transport = ReconciledThenTimeout()
            result = self._submit(report, request, transport, ledger)
            self.assertEqual(result["status"], "succeeded")
            self.assertEqual(result["video_url"], "https://media.example/final.mp4")
            self.assertEqual(ledger.get(result["idempotency_key"])["status"], "succeeded")

    def test_poll_never_regresses_processing_when_provider_replica_is_stale(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            transport = FakeTransport()
            submitted = self._submit(report, request, transport, ledger)
            ledger.update(submitted["idempotency_key"], status="processing")
            transport.job_status = "submitted"
            polled = GATE.poll_task(
                submitted["idempotency_key"], transport=transport, ledger=ledger)
            self.assertEqual(polled["status"], "processing")
            self.assertEqual(ledger.get(submitted["idempotency_key"])["status"], "processing")

    def test_poll_terminal_status_can_refresh_delayed_output_metadata(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            transport = FakeTransport()
            submitted = self._submit(report, request, transport, ledger)
            ledger.update(submitted["idempotency_key"], status="succeeded",
                          video_url=None, billing=[])
            transport.job_status = "succeeded"
            transport.video_url = "https://media.example/final.mp4"
            transport.billing = [{"amount": "15"}]
            result = GATE.poll_task(
                submitted["idempotency_key"], transport=transport, ledger=ledger)
            self.assertEqual(result["status"], "succeeded")
            self.assertEqual(result["video_url"], "https://media.example/final.mp4")
            self.assertEqual(result["billing"], transport.billing)

    def test_poll_cannot_regress_a_terminal_status_from_stale_provider_data(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            transport = FakeTransport()
            submitted = self._submit(report, request, transport, ledger)
            ledger.update(submitted["idempotency_key"], status="succeeded",
                          video_url="https://media.example/final.mp4")
            transport.job_status = "processing"
            result = GATE.poll_task(
                submitted["idempotency_key"], transport=transport, ledger=ledger)
            self.assertEqual(result["status"], "succeeded")
            self.assertEqual(result["video_url"], "https://media.example/final.mp4")

    def test_late_submit_response_cannot_overwrite_reconciled_success(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            class ReconciledDuringPost(FakeTransport):
                def submit(self, request, *, external_task_id):
                    self.submit_calls.append((request["request_digest"], external_task_id))
                    key = external_task_id
                    ledger.update(
                        key, status="succeeded", job_id="kling-job-1",
                        video_url="https://media.example/final.mp4",
                        usage={"output_duration": 10}, billing=[{"amount": "15"}])
                    return {"job_id": "kling-job-1", "external_task_id": external_task_id,
                            "status": "submitted", "request_id": "late-post-response"}
            transport = ReconciledDuringPost()
            result = self._submit(report, request, transport, ledger)
            self.assertEqual(result["status"], "succeeded")
            self.assertEqual(result["video_url"], "https://media.example/final.mp4")
            self.assertEqual(ledger.get(result["idempotency_key"])["status"], "succeeded")

    def test_plan_and_account_period_caps_are_aggregate(self):
        report = _report()
        first = _request(report, "S1", {"duration": 10, "resolution": "1080p"})
        second = _request(report, "S2", {"duration": 10, "resolution": "1080p"})
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            transport = FakeTransport()
            approval1 = _approval(report, first, "S1", plan_cap=20, account_cap=100)
            GATE.submit(report, phase_b_phrase="确认执行阶段B",
                        plan_hash=report["plan_hash"], shot_id="S1",
                        request=first, transport=transport, ledger=ledger, **approval1)
            approval2 = _approval(report, second, "S2", plan_cap=20, account_cap=100)
            with self.assertRaisesRegex(PermissionError, "plan budget cap"):
                GATE.submit(report, phase_b_phrase="确认执行阶段B",
                            plan_hash=report["plan_hash"], shot_id="S2",
                            request=second, transport=transport, ledger=ledger, **approval2)
            self.assertEqual(len(transport.submit_calls), 1)

    def test_attested_balance_reservation_spans_multiple_plans(self):
        report_one = _report()
        report_two = _report("人物改为站在窗边。")
        self.assertNotEqual(report_one["plan_hash"], report_two["plan_hash"])
        request_one = _request(report_one, "S1")
        request_two = _request(report_two, "S1")
        timestamp = datetime.now(timezone.utc).isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            transport = FakeTransport()
            approval_one = _approval(
                report_one, request_one, "S1", plan_cap=20,
                account_cap=500, balance=20, timestamp=timestamp)
            GATE.submit(
                report_one, phase_b_phrase="确认执行阶段B",
                plan_hash=report_one["plan_hash"], shot_id="S1",
                request=request_one, transport=transport, ledger=ledger,
                **approval_one)
            approval_two = _approval(
                report_two, request_two, "S1", plan_cap=20,
                account_cap=500, balance=20, timestamp=timestamp)
            with self.assertRaisesRegex(PermissionError, "since the balance attestation"):
                GATE.submit(
                    report_two, phase_b_phrase="确认执行阶段B",
                    plan_hash=report_two["plan_hash"], shot_id="S1",
                    request=request_two, transport=transport, ledger=ledger,
                    **approval_two)
            self.assertEqual(len(transport.submit_calls), 1)

    def test_write_back_requires_matching_plan_and_idempotency_evidence(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "kling.json")
            entry = self._submit(report, request, FakeTransport(), ledger)
            queue = ENGINE.dispatch(report, "确认执行阶段B", report["plan_hash"],
                                    current_routing=report["audit_inputs"]["routing"])
            written = GATE.write_back(queue, entry)
            self.assertTrue(written["jobs"][0]["provider_submission"])
            tampered = dict(entry, external_task_id="wrong")
            with self.assertRaisesRegex(GATE.KlingGateError, "idempotency evidence"):
                GATE.write_back(queue, tampered)
            other_plan = dict(queue, plan_hash="f" * 64)
            with self.assertRaisesRegex(GATE.KlingGateError, "plan hash"):
                GATE.write_back(other_plan, entry)


class OfficialTransportContractTests(unittest.TestCase):
    def _transport(self):
        return GATE.KlingAPITransport({
            "KLING_API_KEY": "fake-test-key",
            "KLING_VIDEO_MODEL": "kling-4.0",
            "KLING_API_BASE_URL": "http://127.0.0.1:8765",
        })

    def test_account_preflight_checks_kling_package_and_marks_balance_staleness(self):
        payload = {"code": 0, "data": {"resource_pack_subscribe_infos": [{
            "resource_pack_id": "pack-1",
            "resource_pack_name": "Kling 4.0 resource pack",
            "resource_pack_applicable_models": "Available only for Kling 4.0 and Kling 4.0 Flash",
            "remaining_quantity": 50,
            "status": "online",
        }]}}
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(GATE, "ROOT", Path(tmp)):
                transport = self._transport()
                with patch.object(GATE.ADAPTER, "_request", return_value=payload) as request:
                    with patch.object(GATE.time, "sleep") as sleep:
                        result = transport.preflight(GATE.Decimal("15"))
        self.assertEqual(result["status"], "PASS")
        self.assertTrue(result["remaining_quantity_is_delayed"])
        self.assertEqual(result["eligible_packages"][0]["resource_pack_id"], "pack-1")
        self.assertIn("/account/costs?", request.call_args.args[1])
        sleep.assert_called_once_with(1.05)

    def test_transport_rejects_flash_model_for_kling_4_gate(self):
        with self.assertRaisesRegex(GATE.KlingGateError, "only permits"):
            GATE.KlingAPITransport({
                "KLING_API_KEY": "fake-test-key",
                "KLING_VIDEO_MODEL": "kling-4.0-flash",
                "KLING_API_BASE_URL": "http://127.0.0.1:8765",
            })

    def test_submit_sends_deterministic_external_task_id_without_real_network(self):
        transport = self._transport()
        report = _report()
        request = _request(report)
        external_id = "a" * 64
        response = {"code": 0, "request_id": "req-1",
                    "data": {"id": "provider-task-1", "status": "submitted"}}
        with patch.object(GATE.ADAPTER, "_request", return_value=response) as call:
            result = transport.submit(request, external_task_id=external_id)
        method, url, config, body = call.call_args.args
        self.assertEqual(method, "POST")
        self.assertTrue(url.endswith("/text-to-video/kling-4.0"))
        self.assertEqual(body["options"]["external_task_id"], external_id)
        self.assertEqual(result["job_id"], "provider-task-1")

    def test_first_frame_uses_official_kling_4_image_endpoint(self):
        report = _report()
        node = report["plan"]["nodes"][0]
        with tempfile.TemporaryDirectory() as tmp:
            frame = Path(tmp) / "frame.png"
            frame.write_bytes(_png(300, 300))
            request = GATE.build_request(
                node["active_candidate"]["visual_prompt"],
                {"duration": 10, "resolution": "1080p"},
                frame)
            transport = self._transport()
            response = {"code": 0, "request_id": "req-image",
                        "data": {"id": "provider-task-image", "status": "submitted"}}
            with patch.object(GATE.ADAPTER, "_request", return_value=response) as call:
                result = transport.submit(request, external_task_id="c" * 64)
            method, url, config, body = call.call_args.args
            self.assertEqual(method, "POST")
            self.assertTrue(url.endswith("/image-to-video/kling-4.0"))
            self.assertEqual(body["contents"][1]["type"], "first_frame")
            self.assertNotIn("aspect_ratio", body["settings"])
            self.assertEqual(result["job_id"], "provider-task-image")

    def test_external_task_id_query_recovers_provider_task(self):
        transport = self._transport()
        external_id = "b" * 64
        external_response = {"code": 0, "data": [{"id": "provider-task-2",
                    "external_id": external_id, "status": "processing"}]}
        task_response = {"code": 0, "data": [{"id": "provider-task-2",
                    "status": "processing", "outputs": [{"type": "video", "url": "https://media.example/out.mp4"}],
                    "usage": {"output_duration": 10}, "billing": [{"quantity": 15}]}]}
        with patch.object(GATE.ADAPTER, "_request",
                          side_effect=[external_response, task_response]) as call:
            result = transport.get_job(external_id)
        self.assertIn("external_task_ids=", call.call_args_list[0].args[1])
        self.assertIn("task_ids=", call.call_args_list[1].args[1])
        self.assertEqual(result["job_id"], "provider-task-2")
        self.assertEqual(result["external_task_id"], external_id)
        self.assertEqual(result["video_url"], "https://media.example/out.mp4")
        self.assertEqual(result["billing"], [{"quantity": 15}])


class LedgerSecurityTests(unittest.TestCase):
    def test_ledger_rejects_symlinked_file_and_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "target.json"
            target.write_text('{"schema":"kling-paid-ledger/1","entries":[]}')
            link = root / "ledger.json"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable")
            with self.assertRaises(OSError):
                GATE.Ledger(link).get("x")
            real_parent = root / "real"
            real_parent.mkdir()
            parent_link = root / "linked"
            parent_link.symlink_to(real_parent, target_is_directory=True)
            with self.assertRaises(OSError):
                GATE.Ledger(parent_link / "ledger.json").get("x")

    def test_ledger_rejects_estimate_or_month_tampering(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.json"
            ledger = GATE.Ledger(path)
            GATE.submit(
                report, phase_b_phrase="确认执行阶段B",
                plan_hash=report["plan_hash"], shot_id="S1",
                request=request, transport=FakeTransport(), ledger=ledger,
                **_approval(report, request))
            data = json.loads(path.read_text(encoding="utf-8"))
            data["entries"][0]["estimated_units"] = "0.00"
            path.write_text(json.dumps(data), encoding="utf-8")
            path.chmod(0o600)
            with self.assertRaisesRegex(GATE.KlingGateError, "idempotency evidence"):
                ledger.get(data["entries"][0]["idempotency_key"])

    def test_ledger_compare_and_update_rejects_stale_release_state(self):
        report = _report()
        request = _request(report)
        with tempfile.TemporaryDirectory() as tmp:
            ledger = GATE.Ledger(Path(tmp) / "ledger.json")
            submitted = GATE.submit(
                report, phase_b_phrase="确认执行阶段B",
                plan_hash=report["plan_hash"], shot_id="S1",
                request=request, transport=FakeTransport(), ledger=ledger,
                **_approval(report, request))
            key = submitted["idempotency_key"]
            ledger.update_if_matches(key, {"status": "submitted"},
                                     quality_status="PASS", delivery_status="NOT_ACCEPTED")
            with self.assertRaisesRegex(GATE.KlingGateError, "changed during release validation"):
                ledger.update_if_matches(
                    key, {"status": "submitted", "quality_status": "FAIL"},
                    delivery_status="ACCEPTED_FOR_DELIVERY")

    def test_two_processes_cannot_reserve_or_submit_same_key_twice(self):
        try:
            context = multiprocessing.get_context("fork")
        except ValueError:
            self.skipTest("fork multiprocessing is unavailable")
        report = _report()
        request = _request(report)
        approval = _approval(report, request)
        with tempfile.TemporaryDirectory() as tmp:
            barrier = context.Barrier(2)
            results = context.Queue()
            path = str(Path(tmp) / "ledger.json")
            processes = [
                context.Process(target=_process_submit,
                                args=(report, request, approval, path, barrier, results))
                for _ in range(2)
            ]
            for process in processes:
                process.start()
            for process in processes:
                process.join(timeout=25)
            self.assertTrue(all(not process.is_alive() for process in processes))
            self.assertTrue(all(process.exitcode == 0 for process in processes))
            outcomes = [results.get(timeout=5) for _ in range(3)]
            self.assertEqual(sum(item[0] == "provider_call" for item in outcomes), 1)
            decisions = [item for item in outcomes if item[0] != "provider_call"]
            self.assertEqual(len(decisions), 2)
            self.assertIn(sum(item[0] == "result" for item in decisions), (1, 2))
            errors = [item for item in decisions if item[0] == "error"]
            self.assertLessEqual(len(errors), 1)
            if errors:
                self.assertEqual(errors[0][1], "PermissionError")


if __name__ == "__main__":
    unittest.main()
