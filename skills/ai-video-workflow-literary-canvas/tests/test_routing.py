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
