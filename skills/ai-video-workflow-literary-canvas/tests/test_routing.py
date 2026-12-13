from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import unittest

TEST_FILE = Path(__file__).resolve()
SKILL_DIR = TEST_FILE.parents[1]
sys.path.insert(0, str(TEST_FILE.parent))
from fixtures import valid_source  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(
        f"lc_test_{name}", SKILL_DIR / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ROUTING = load("routing")
ENGINE = load("engine")


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.config = ROUTING.load_default_routing()

    def test_default_config_valid_and_names_verbatim(self):
        result = ROUTING.validate_routing(self.config)
        self.assertEqual(result["status"], "PASS", result["errors"])
        text = (SKILL_DIR / "config/model-routing.json").read_text(encoding="utf-8")
        for expected in ROUTING.EXPECTED.values():
            self.assertIn(expected["display_name"], text)
        for route in self.config["routes"]:
            want = ROUTING.EXPECTED_PROVIDER[route["capability"]]
            self.assertEqual(
                (route["provider"], route["provider_model_id"],
                 route["verification"]), want)
            self.assertTrue(route["fallback"])
            self.assertEqual(route["fallback"][-1]["mode"], "manual_handoff")

    def test_video_degrades_to_seedance_20_then_manual(self):
        chosen = ROUTING.resolve_route(self.config, "video", ["Seedance 2.5"])
        self.assertEqual(chosen["model"], "Seedance 2.0")
        self.assertEqual(chosen["mode"], "model_degrade")
        manual = ROUTING.resolve_route(
            self.config, "video", ["Seedance 2.5", "Seedance 2.0"])
        self.assertEqual(manual["mode"], "manual_handoff")
        self.assertIsNone(manual["model"])

    def test_non_video_variant_degrade_then_manual(self):
        chosen = ROUTING.resolve_route(self.config, "scene_mood", ["GPT-6"])
        self.assertEqual(chosen["model"], "GPT-6 Pro")
        manual = ROUTING.resolve_route(
            self.config, "scene_mood", ["GPT-6", "GPT-6 Pro", "GPT-6 Sol"])
        self.assertEqual(manual["mode"], "manual_handoff")

    def test_invalid_configs_rejected(self):
        cases = []

        cfg = deepcopy(self.config)
        del cfg["routes"][0]["human_handoff"]
        cases.append(cfg)

        cfg = deepcopy(self.config)
        cfg["routes"][0]["surprise"] = True
        cases.append(cfg)

        cfg = deepcopy(self.config)
        cfg["routes"].append(deepcopy(cfg["routes"][0]))
        cases.append(cfg)

        cfg = deepcopy(self.config)
        cfg["routes"][1]["fallback"] = []
        cases.append(cfg)

        cfg = deepcopy(self.config)
        cfg["routes"][1]["provider_model_id"] = "gpt-6-real-id"
        cases.append(cfg)

        cfg = deepcopy(self.config)
        cfg["routes"][1]["primary_model"] = "GPT-7"
        cases.append(cfg)

        cfg = deepcopy(self.config)
        cfg["routes"][1]["fallback"][0]["model"] = "InventedModel"
        cases.append(cfg)

        cfg = deepcopy(self.config)
        cfg["provider_verification"]["live_connection"] = True
        cases.append(cfg)

        cfg = deepcopy(self.config)
        cfg["evolution"]["adapter"]["submit_enabled"] = True
        cases.append(cfg)

        for cfg in cases:
            result = ROUTING.validate_routing(cfg)
            self.assertEqual(result["status"], "FAIL", cfg)
            self.assertTrue(result["errors"])

    def test_malformed_nested_types_fail_closed_without_runtime_errors(self):
        mutations = (
            lambda cfg: cfg["routes"][0]["fallback"].__setitem__(-1, "not-an-object"),
            lambda cfg: cfg["routes"][0]["fallback"][0].__setitem__("mode", []),
            lambda cfg: cfg["routes"][0].__setitem__("capability", []),
            lambda cfg: cfg.__setitem__("provider_verification", []),
            lambda cfg: cfg.__setitem__("evolution", []),
            lambda cfg: cfg["routes"][0].__setitem__("input", ["valid", []]),
            lambda cfg: cfg["routes"][0].__setitem__(42, True),
            lambda cfg: cfg["routes"][0]["fallback"][0].__setitem__(42, True),
        )
        for mutate in mutations:
            broken = deepcopy(self.config)
            mutate(broken)
            result = ROUTING.validate_routing(broken)
            self.assertEqual(result["status"], "FAIL", broken)
            self.assertTrue(result["errors"])
            with self.assertRaises(ValueError):
                ROUTING.resolve_route(broken, "video")

    def test_unavailable_models_must_be_string_collection(self):
        for invalid in (None, 7, ["Seedance 2.5", []]):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    ROUTING.resolve_route(self.config, "video", invalid)

    def test_helper_validator_matches_authoritative_schema(self):
        mutations = (
            lambda cfg: cfg["provider_verification"].pop("account_permissions"),
            lambda cfg: cfg["routes"][0]["fallback"][0].pop("trigger"),
            lambda cfg: cfg["routes"][0]["defaults"].__setitem__("unexpected", True),
            lambda cfg: cfg["routes"][0]["input"].append(cfg["routes"][0]["input"][0]),
            lambda cfg: cfg["evolution"]["adapter"].pop("contract"),
        )
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                broken = deepcopy(self.config)
                mutate(broken)
                result = ROUTING.validate_routing(broken)
                self.assertEqual(result["status"], "FAIL", result)
                self.assertTrue(result["errors"])
                with self.assertRaises(ValueError):
                    ROUTING.resolve_route(broken, "video")

    def test_extremely_large_numeric_values_fail_closed(self):
        broken = deepcopy(self.config)
        broken["routes"][5]["defaults"]["duration_seconds"] = 10 ** 10000
        result = ROUTING.validate_routing(broken)
        self.assertEqual(result["status"], "FAIL", result)
        self.assertTrue(result["errors"])
        with self.assertRaises(ValueError):
            ROUTING.resolve_route(broken, "video")

        with self.assertRaises(ValueError):
            ENGINE.audit(
                valid_source(),
                {"project_id": "p",
                 "dialogue_timing": {"characters_per_minute": 10 ** 10000}},
            )


    def test_engine_audit_routing_and_dispatch_gate(self):
        report = ENGINE.audit(valid_source(), {"project_id": "p"})
        self.assertEqual(
            report["plan"]["model_routing"]["validation"]["status"], "PASS")
        bad = deepcopy(self.config)
        bad["routes"][0]["fallback"] = []
        with self.assertRaises(ValueError):
            ENGINE.audit(
                valid_source(), {"project_id": "p", "model_routing": bad})
        report = ENGINE.audit(valid_source(), {"project_id": "p"})
        queue = ENGINE.dispatch(
            report, "确认执行阶段B", report["plan_hash"],
            current_routing=self.config)
        self.assertFalse(queue.get("provider_submission", False))


if __name__ == "__main__":
    unittest.main()
