"""Krea adapter: catalog mapping, gates, idempotency (fake transport)."""
import importlib.util
import os
import tempfile
import unittest
from copy import deepcopy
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
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def submit(self, request):
        self.calls.append(deepcopy(request))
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
        "google/nano-banana-3", "character anchor sheet",
        {"aspect_ratio": "3:4", "resolution": "1K"})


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


class LedgerHardeningTests(unittest.TestCase):
    def test_persistent_ledger_roundtrip_uses_private_atomic_file(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "private" / "ledger.json"
            ledger = KREA.Ledger(path)
            self.assertEqual(ledger.entries, {})
            ledger.put("job-key", {"status": "submitted", "job_id": "job-1"})
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            loaded = KREA.Ledger(path)
            self.assertEqual(
                loaded.entries["job-key"]["job_id"], "job-1"
            )

    def test_persistent_ledger_rejects_symlinked_file_and_parent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outside = root / "outside"
            outside.mkdir()
            target = outside / "target.json"
            target.write_text('{"kind":"ledger","entries":{}}', encoding="utf-8")

            file_link = root / "ledger-link.json"
            file_link.symlink_to(target)
            with self.assertRaises(OSError):
                KREA.Ledger(file_link)
            self.assertEqual(
                target.read_text(encoding="utf-8"),
                '{"kind":"ledger","entries":{}}',
            )

            parent_link = root / "parent-link"
            parent_link.symlink_to(outside, target_is_directory=True)
            with self.assertRaises(OSError):
                KREA.Ledger(parent_link / "ledger.json")
            self.assertFalse((outside / "ledger.json").exists())

    def test_persistent_ledger_rejects_fifo_without_blocking(self):
        with tempfile.TemporaryDirectory() as temp:
            fifo = Path(temp) / "ledger.fifo"
            os.mkfifo(fifo)
            with self.assertRaises(ValueError):
                KREA.Ledger(fifo)

    def test_persistent_ledger_rejects_untrusted_shared_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            shared = Path(temp) / "shared"
            shared.mkdir()
            shared.chmod(0o777)
            with self.assertRaises(PermissionError):
                KREA.Ledger(shared / "ledger.json")
            self.assertEqual(list(shared.iterdir()), [])

    def test_persistent_ledger_allows_sticky_shared_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            sticky = Path(temp) / "sticky"
            sticky.mkdir()
            sticky.chmod(0o1777)
            path = sticky / "ledger.json"
            ledger = KREA.Ledger(path)
            ledger.put("job-key", {"status": "submitted", "job_id": "job-2"})
            self.assertEqual(
                KREA.Ledger(path).entries["job-key"]["job_id"], "job-2"
            )



class SubmitGateTests(unittest.TestCase):
    def _submit(self, report, transport, **overrides):
        kwargs = dict(phrase="确认执行阶段B", plan_hash=report["plan_hash"],
                      shot_id="S1", request=_request(), transport=transport,
                      estimated_credits=10, credits_cap=20,
                      ledger=KREA.Ledger())
        kwargs.update(overrides)
        return KREA.submit(report, **kwargs)

    def test_happy_path_and_idempotent_replay(self):
        report, transport, ledger = _report(), FakeTransport(), KREA.Ledger()
        first = self._submit(report, transport, ledger=ledger)
        self.assertEqual(first["job_id"], "job-1")
        self.assertFalse(first["idempotent_replay"])
        second = self._submit(report, transport, ledger=ledger)
        self.assertTrue(second["idempotent_replay"])
        self.assertEqual(len(transport.calls), 1)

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

    def test_request_metadata_must_match_exact_catalog_builder_output(self):
        transport = FakeTransport()
        request = _request()
        request["display_model"] = "spoofed display model"
        with self.assertRaisesRegex(ValueError, "exact catalog-validated"):
            self._submit(_report(), transport, request=request)
        self.assertEqual(transport.calls, [])

    def test_non_object_request_is_rejected_before_transport(self):
        transport = FakeTransport()
        with self.assertRaisesRegex(ValueError, "request must be an object"):
            self._submit(_report(), transport, request=[])
        self.assertEqual(transport.calls, [])

    def test_extremely_large_credit_values_fail_closed(self):
        transport = FakeTransport()
        with self.assertRaises(PermissionError):
            self._submit(_report(), transport, estimated_credits=10 ** 10000)
        with self.assertRaises(PermissionError):
            self._submit(_report(), transport, credits_cap=10 ** 10000)
        self.assertEqual(transport.calls, [])

    def test_transport_interface_is_checked_before_ledger_or_submit(self):
        class SubmitOnly:
            def submit(self, request):
                raise AssertionError("must not be called")

        ledger = KREA.Ledger()
        with self.assertRaisesRegex(ValueError, "submit and get_job"):
            self._submit(_report(), SubmitOnly(), ledger=ledger)
        self.assertEqual(ledger.entries, {})


    def test_unknown_outcome_blocks_resubmit_until_resolved(self):
        report, ledger = _report(), KREA.Ledger()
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

    def test_refresh_and_write_back(self):
        report, transport, ledger = _report(), FakeTransport(), KREA.Ledger()
        entry = self._submit(report, transport, ledger=ledger)
        refreshed = KREA.refresh_job(
            ledger, entry["idempotency_key"], transport)
        self.assertEqual(refreshed["status"], "completed")
        import json as _json
        queue = ENGINE.dispatch(
            report, "确认执行阶段B", report["plan_hash"],
            current_routing=_json.loads(
                KREA.ROUTING.DEFAULT_ROUTING_PATH.read_text(
                    encoding="utf-8")))
        updated = KREA.write_back(queue, refreshed)
        job = next(j for j in updated["jobs"] if j["shot_id"] == "S1")
        self.assertTrue(job["provider_submission"])
        self.assertEqual(job["provider_job_id"], "job-1")
        # Original queue is not mutated.
        original = next(j for j in queue["jobs"] if j["shot_id"] == "S1")
        self.assertFalse(original["provider_submission"])


if __name__ == "__main__":
    unittest.main()
