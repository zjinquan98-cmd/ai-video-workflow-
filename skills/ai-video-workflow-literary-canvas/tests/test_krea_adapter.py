"""Krea adapter: catalog mapping, gates, idempotency (fake transport)."""
import importlib.util
import unittest
import tempfile
import multiprocessing
from datetime import datetime, timedelta, timezone
from copy import deepcopy
from unittest.mock import patch
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]

try:
    from tests.fixtures import valid_source
except ImportError:  # discover run from repo root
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
KREA = _load("krea_adapter")
ROUTING = _load("routing")
CFG = {"project_id": "p"}


class FakeTransport:
    def __init__(self, fail=False, barrier=None, authorized=True, price_verified=True, expired=False):
        self.calls = []
        self.fail = fail
        self.barrier = barrier
        self.authorized = authorized
        self.price_verified = price_verified
        self.expired = expired

    def preflight(self, request):
        if self.barrier is not None:
            self.barrier.wait(timeout=10)
        return {
            "provider": "krea",
            "model_id": request["model_id"],
            "authorized": self.authorized,
            "price_verified": self.price_verified,
            "quote_id": "quote-1",
            "quoted_credits": 10,
            "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=(-5 if self.expired else 5))).isoformat(),
        }

    def submit(self, request, *, quote_id, idempotency_key):
        self.calls.append((deepcopy(request), quote_id, idempotency_key))
        if self.fail:
            raise RuntimeError("connection dropped")
        return {"job_id": "job-1", "status": "submitted",
                "result": {"url": "https://example.invalid/out.png"}}

    def get_job(self, job_id):
        return {"job_id": job_id, "status": "completed",
                "result": {"url": "https://example.invalid/out.png"}}


def _report():
    return ENGINE.audit(valid_source(), CFG)


def _request():
    return KREA.build_request(
        "google/nano-banana-3", "人物站在门边。",
        {"aspect_ratio": "3:4", "resolution": "1K"})


def _cross_process_submit(report, ledger_root, barrier, results):
    KREA.LEDGER_ROOT = Path(ledger_root)
    request = _request()
    estimated, cap, shot_id = 10, 20, "S1"
    approval_hash = KREA.provider_approval_digest(
        report["plan_hash"], shot_id, request, estimated, cap)

    class ProcessTransport:
        def preflight(self, _request):
            barrier.wait(timeout=15)
            return {
                "provider": "krea", "model_id": request["model_id"],
                "authorized": True, "price_verified": True,
                "quote_id": "process-quote", "quoted_credits": 10,
                "expires_at": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
            }

        def submit(self, _request, *, quote_id, idempotency_key):
            results.put(("provider_call", quote_id, idempotency_key))
            return {"job_id": "process-job", "status": "submitted", "result": {}}

    try:
        KREA.submit(
            report, phrase="确认执行阶段B", plan_hash=report["plan_hash"],
            provider_confirmation=KREA.PROVIDER_CONFIRMATION_PHRASE,
            provider_approval_hash=approval_hash,
            shot_id=shot_id, request=request, transport=ProcessTransport(),
            estimated_credits=estimated, credits_cap=cap,
            ledger=KREA.Ledger(KREA.ledger_path_for_plan(report["plan_hash"])),
        )
        results.put(("result", "submitted"))
    except Exception as exc:
        results.put(("error", type(exc).__name__, str(exc)))


class CatalogTests(unittest.TestCase):
    def test_catalog_models_and_status(self):
        status = KREA.catalog_status()
        self.assertEqual(status["verification"], "CATALOG_VERIFIED")
        self.assertFalse(status["live_tested"])
        for model_id in ("google/nano-banana-3", "google/nano-banana-2.1",
                         "openai/gpt-image-2.5-flare",
                         "openai/gpt-image-2.5-sunburst",
                         "alibaba/happywan", "alibaba/happywan-prime",
                         "bytedance/seedance-2-5",
                         "bytedance/seedance-2-5-flash",
                         "bytedance/seedance-2"):
            self.assertIn(model_id, KREA.CATALOG)

    def test_happywan_purpose_mismatch_recorded(self):
        req = KREA.build_request("alibaba/happywan", "style prompt",
                                 {"duration": 5})
        self.assertEqual(req["category"], "video")
        self.assertIn("purpose_mismatch", req)

    def test_unknown_model_and_params_rejected(self):
        with self.assertRaises(ValueError):
            KREA.build_request("invented/model", "x")
        with self.assertRaises(ValueError):
            KREA.build_request("google/nano-banana-3", "x",
                               {"seed": 1})
        with self.assertRaises(ValueError):
            KREA.build_request("openai/gpt-image-2.5-flare", "x")
        with self.assertRaises(ValueError):
            KREA.build_request("google/nano-banana-3", "x",
                               {"aspect_ratio": "7:3"})
        with self.assertRaises(ValueError):
            KREA.build_request("google/nano-banana-3", "x",
                               {"api_key": "nope"})

    def test_routing_config_catalog_bindings(self):
        config = ROUTING.load_default_routing()
        self.assertEqual(ROUTING.validate_routing(config)["status"], "PASS")
        routes = {r["capability"]: r for r in config["routes"]}
        self.assertEqual(routes["video"]["provider_model_id"],
                         "bytedance/seedance-2-5")
        self.assertEqual(routes["scene_mood"]["verification"], "UNVERIFIED")
        self.assertIsNone(routes["scene_mood"]["provider_model_id"])
        resolved = ROUTING.resolve_route(config, "video")
        self.assertEqual(resolved["provider"], "krea")
        self.assertEqual(resolved["verification"], "CATALOG_VERIFIED")

    def test_config_cannot_self_claim_live_tested(self):
        config = ROUTING.load_default_routing()
        config["routes"][0]["verification"] = "LIVE_TESTED"
        self.assertEqual(ROUTING.validate_routing(config)["status"], "FAIL")
        config = ROUTING.load_default_routing()
        config["routes"][0]["provider_model_id"] = "invented/id"
        self.assertEqual(ROUTING.validate_routing(config)["status"], "FAIL")


class SubmitGateTests(unittest.TestCase):
    def _new_ledger(self, plan_hash):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        patcher = patch.object(KREA, "LEDGER_ROOT", Path(directory.name) / "ledger-root")
        patcher.start()
        self.addCleanup(patcher.stop)
        return KREA.Ledger(KREA.ledger_path_for_plan(plan_hash))

    def _submit(self, report, transport, **overrides):
        request = overrides.get("request", _request())
        shot_id = overrides.get("shot_id", "S1")
        estimated = overrides.get("estimated_credits", 10)
        cap = overrides.get("credits_cap", 20)
        kwargs = dict(
            phrase="确认执行阶段B",
            plan_hash=report["plan_hash"],
            provider_confirmation=KREA.PROVIDER_CONFIRMATION_PHRASE,
            provider_approval_hash=KREA.provider_approval_digest(
                report["plan_hash"], shot_id, request, estimated, cap),
            shot_id=shot_id,
            request=request,
            transport=transport,
            estimated_credits=estimated,
            credits_cap=cap,
        )
        if "ledger" not in overrides:
            kwargs["ledger"] = self._new_ledger(report["plan_hash"])
        kwargs.update(overrides)
        return KREA.submit(report, **kwargs)

    def test_happy_path_and_idempotent_replay(self):
        report, transport = _report(), FakeTransport()
        ledger = self._new_ledger(report["plan_hash"])
        first = self._submit(report, transport, ledger=ledger)
        self.assertEqual(first["job_id"], "job-1")
        self.assertFalse(first["idempotent_replay"])
        self.assertEqual(transport.calls[0][1], "quote-1")
        self.assertEqual(transport.calls[0][2], first["idempotency_key"])
        second = self._submit(report, transport, ledger=ledger)
        self.assertTrue(second["idempotent_replay"])
        self.assertEqual(len(transport.calls), 1)

    def test_separate_provider_confirmation_is_required(self):
        transport = FakeTransport()
        with self.assertRaisesRegex(PermissionError, "separate exact Krea"):
            self._submit(_report(), transport, provider_confirmation="确认执行阶段B")
        self.assertEqual(transport.calls, [])

    def test_provider_approval_digest_binds_request_and_budget(self):
        transport = FakeTransport()
        with self.assertRaisesRegex(PermissionError, "approval digest"):
            self._submit(_report(), transport, provider_approval_hash="0" * 64)
        self.assertEqual(transport.calls, [])

    def test_provider_prompt_must_match_audited_shot_candidate(self):
        request = KREA.build_request(
            "google/nano-banana-3", "an unapproved prompt",
            {"aspect_ratio": "3:4", "resolution": "1K"})
        transport = FakeTransport()
        with self.assertRaisesRegex(PermissionError, "not an exact prompt"):
            self._submit(_report(), transport, request=request)
        self.assertEqual(transport.calls, [])

    def test_wrong_phrase_never_reaches_transport(self):
        transport = FakeTransport()
        with self.assertRaises(PermissionError):
            self._submit(_report(), transport, phrase="好的")
        self.assertEqual(transport.calls, [])

    def test_credits_cap_enforced(self):
        transport = FakeTransport()
        with self.assertRaises(PermissionError):
            self._submit(_report(), transport, estimated_credits=30)
        with self.assertRaises(PermissionError):
            self._submit(_report(), transport, credits_cap=None)
        self.assertEqual(transport.calls, [])

    def test_unknown_outcome_blocks_resubmit_until_resolved(self):
        report = _report()
        ledger = self._new_ledger(report["plan_hash"])
        failing = FakeTransport(fail=True)
        with self.assertRaises(PermissionError):
            self._submit(report, failing, ledger=ledger)
        key = next(iter(ledger.entries))
        self.assertEqual(ledger.entries[key]["status"], "unknown")
        with self.assertRaises(PermissionError):
            self._submit(report, FakeTransport(), ledger=ledger)
        # No job_id was recorded, so automatic resolution is refused.
        with self.assertRaises(PermissionError):
            KREA.refresh_job(ledger, key, FakeTransport())

    def test_tampered_model_metadata_is_rejected_before_preflight(self):
        request = _request()
        request["model_id"] = "bytedance/seedance-2-5"
        transport = FakeTransport()
        with self.assertRaises(ValueError):
            self._submit(_report(), transport, request=request)
        self.assertEqual(transport.calls, [])

    def test_unrouted_catalog_model_is_rejected(self):
        request = KREA.build_request(
            "bytedance/seedance-2-5-flash", "video prompt",
            {"duration": 5, "aspect_ratio": "16:9", "resolution": "720p"})
        transport = FakeTransport()
        with self.assertRaisesRegex(PermissionError, "not approved"):
            self._submit(_report(), transport, request=request)
        self.assertEqual(transport.calls, [])

    def test_provider_preflight_must_verify_account_and_price(self):
        for transport in (FakeTransport(authorized=False),
                          FakeTransport(price_verified=False)):
            with self.subTest(transport=transport):
                with self.assertRaisesRegex(PermissionError, "not verified"):
                    self._submit(_report(), transport)
                self.assertEqual(transport.calls, [])

    def test_expired_provider_quote_never_submits(self):
        transport = FakeTransport(expired=True)
        with self.assertRaisesRegex(PermissionError, "expired"):
            self._submit(_report(), transport)
        self.assertEqual(transport.calls, [])

    def test_missing_provider_preflight_fails_closed(self):
        transport = FakeTransport()
        transport.preflight = None
        with self.assertRaisesRegex(PermissionError, "preflight is required"):
            self._submit(_report(), transport)
        self.assertEqual(transport.calls, [])

    def test_provider_preflight_quote_must_fit_cap_and_estimate(self):
        transport = FakeTransport()
        with self.assertRaises(PermissionError):
            self._submit(_report(), transport, estimated_credits=5)
        with self.assertRaises(PermissionError):
            self._submit(_report(), transport, credits_cap=5)
        self.assertEqual(transport.calls, [])

    def test_plan_credits_cap_cannot_change_between_submissions(self):
        report, transport = _report(), FakeTransport()
        ledger = self._new_ledger(report["plan_hash"])
        self._submit(report, transport, ledger=ledger, shot_id="S1", credits_cap=15)
        shot_two_request = KREA.build_request(
            "google/nano-banana-3", "人物仍站在门边。",
            {"aspect_ratio": "3:4", "resolution": "1K"})
        with self.assertRaisesRegex(PermissionError, "share one credits cap"):
            self._submit(report, transport, ledger=ledger, shot_id="S2",
                         request=shot_two_request, credits_cap=20)
        self.assertEqual(len(transport.calls), 1)

    def test_current_routing_symlink_is_rejected_before_preflight(self):
        report = _report()
        transport = FakeTransport()
        with tempfile.TemporaryDirectory() as directory:
            link = Path(directory) / "routing.json"
            link.symlink_to(ROUTING.DEFAULT_ROUTING_PATH)
            with patch.object(KREA.ROUTING, "DEFAULT_ROUTING_PATH", link):
                with self.assertRaises(OSError):
                    self._submit(report, transport)
        self.assertEqual(transport.calls, [])

    def test_plan_credits_cap_is_aggregate_across_shots(self):
        report, transport = _report(), FakeTransport()
        ledger = self._new_ledger(report["plan_hash"])
        self._submit(report, transport, ledger=ledger, shot_id="S1", credits_cap=15)
        shot_two_request = KREA.build_request(
            "google/nano-banana-3", "人物仍站在门边。",
            {"aspect_ratio": "3:4", "resolution": "1K"})
        with self.assertRaisesRegex(PermissionError, "aggregate plan credits"):
            self._submit(report, transport, ledger=ledger, shot_id="S2",
                         request=shot_two_request, credits_cap=15)
        self.assertEqual(len(transport.calls), 1)

    def test_two_processes_cannot_submit_same_key_concurrently(self):
        report = _report()
        with tempfile.TemporaryDirectory() as directory:
            ledger_root = Path(directory) / "ledger-root"
            patcher = patch.object(KREA, "LEDGER_ROOT", ledger_root)
            patcher.start()
            self.addCleanup(patcher.stop)
            context = multiprocessing.get_context("fork")
            barrier = context.Barrier(2)
            results = context.Queue()
            processes = [
                context.Process(
                    target=_cross_process_submit,
                    args=(report, str(ledger_root), barrier, results),
                )
                for _ in range(2)
            ]
            for process in processes:
                process.start()
            for process in processes:
                process.join(timeout=20)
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

    def test_ledger_rejects_symlinked_parent_and_final_path(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            real_parent = root / "real"
            real_parent.mkdir()
            parent_link = root / "parent-link"
            parent_link.symlink_to(real_parent, target_is_directory=True)
            with self.assertRaises(OSError):
                KREA.Ledger(parent_link / "ledger.json")
            target = real_parent / "target.json"
            target.write_text('{"kind":"literary-canvas-krea-ledger","entries":{}}', encoding="utf-8")
            final_link = real_parent / "ledger.json"
            final_link.symlink_to(target)
            with self.assertRaises(OSError):
                KREA.Ledger(final_link)
            lock_path = real_parent / "locked-ledger.json"
            (real_parent / "locked-ledger.json.lock").symlink_to(target)
            with self.assertRaises(OSError):
                KREA.Ledger(lock_path)

    def test_provider_write_back_rejects_cross_plan_and_unresolved_entries(self):
        report, transport = _report(), FakeTransport()
        ledger = self._new_ledger(report["plan_hash"])
        entry = self._submit(report, transport, ledger=ledger)
        queue = ENGINE.dispatch(
            report, "确认执行阶段B", report["plan_hash"],
            current_routing=KREA.CLI.read(ROUTING.DEFAULT_ROUTING_PATH))
        wrong_plan = deepcopy(entry)
        wrong_plan["plan_hash"] = "f" * 64
        with self.assertRaisesRegex(PermissionError, "different plan"):
            KREA.write_back(queue, wrong_plan)
        unresolved = deepcopy(entry)
        unresolved["status"] = "unknown"
        with self.assertRaisesRegex(PermissionError, "unresolved"):
            KREA.write_back(queue, unresolved)
        no_job_id = deepcopy(entry)
        no_job_id["job_id"] = None
        with self.assertRaisesRegex(PermissionError, "no confirmed"):
            KREA.write_back(queue, no_job_id)
        bad_digest = deepcopy(entry)
        bad_digest["request_digest"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "idempotency key"):
            KREA.write_back(queue, bad_digest)
        bad_approval = deepcopy(entry)
        bad_approval["provider_approval_hash"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "paid-approval digest"):
            KREA.write_back(queue, bad_approval)

    def test_submit_rejects_noncanonical_ledger_path(self):
        report = _report()
        with tempfile.TemporaryDirectory() as directory:
            patcher = patch.object(KREA, "LEDGER_ROOT", Path(directory) / "canonical")
            patcher.start()
            self.addCleanup(patcher.stop)
            other = KREA.Ledger(Path(directory) / "other" / "ledger.json")
            with self.assertRaisesRegex(PermissionError, "canonical per-plan"):
                self._submit(report, FakeTransport(), ledger=other)

    def test_refresh_and_write_back(self):
        report, transport = _report(), FakeTransport()
        ledger = self._new_ledger(report["plan_hash"])
        entry = self._submit(report, transport, ledger=ledger)
        refreshed = KREA.refresh_job(
            ledger, entry["idempotency_key"], transport)
        self.assertEqual(refreshed["status"], "completed")
        import json as _json
        queue = ENGINE.dispatch(
            report, "确认执行阶段B", report["plan_hash"],
            current_routing=KREA.CLI.read(KREA.ROUTING.DEFAULT_ROUTING_PATH))
        updated = KREA.write_back(queue, refreshed)
        job = next(j for j in updated["jobs"] if j["shot_id"] == "S1")
        self.assertTrue(job["provider_submission"])
        self.assertEqual(job["provider_job_id"], "job-1")
        # Original queue is not mutated.
        original = next(j for j in queue["jobs"] if j["shot_id"] == "S1")
        self.assertFalse(original["provider_submission"])


if __name__ == "__main__":
    unittest.main()
