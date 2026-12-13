import importlib.util
import json
from pathlib import Path
import unittest

TEST_FILE = Path(__file__).resolve()
SKILL_DIR = TEST_FILE.parents[1]
REPO_ROOT = SKILL_DIR.parents[1]


def load_from_path(module_name: str, file_path: Path):
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {module_name} from {file_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ENGINE = load_from_path("literary_canvas_test_engine", SKILL_DIR / "tools" / "engine.py")
audit = ENGINE.audit
dispatch = ENGINE.dispatch
merge_style = ENGINE.merge_style
dialogue_time = ENGINE.dialogue_time

CFG = {
    "project_id": "p",
    "style_profile": {"aesthetic": "写实"},
    "dialogue_timing": {
        "characters_per_minute": 240,
        "comma_pause_seconds": .25,
        "sentence_pause_seconds": .5,
        "emotional_pause_seconds": .8,
        "breath_pause_seconds": .3,
        "head_handle_seconds": .4,
        "tail_handle_seconds": .4,
        "reaction_seconds": .7,
        "environmental_silence_seconds": .5,
    },
    "risk_terms": {
        "sensitive": ["敏感词"],
        "prohibited_generation": ["拒生词"],
        "visual_breakdown": ["崩坏词"],
    },
}
SRC = {
    "shots": [{
        "shot_id": "S1",
        "storyboard_order": 1,
        "dialogue": "等一下，我们再说。",
        "candidate": {},
    }]
}


class Tests(unittest.TestCase):
    def test_module_paths_resolve_from_test_file(self):
        self.assertEqual(SKILL_DIR, REPO_ROOT / "skills" / "ai-video-workflow-literary-canvas")
        self.assertTrue((SKILL_DIR / "tools" / "engine.py").is_file())

    def test_timing(self):
        x = dialogue_time("等一下，我们再说。", CFG["dialogue_timing"])
        self.assertEqual(x["estimated_character_count"], 9)
        self.assertEqual(len(x["pause_points"]), 2)

    def test_protected_style(self):
        with self.assertRaises(ValueError):
            merge_style({}, {"camera_path": "x"})

    def test_canvas(self):
        n = audit(SRC, CFG)["plan"]["nodes"][0]
        self.assertIn("active_candidate", n)
        self.assertIn("history_versions", n)
        self.assertEqual(n["status"], "pending_confirm")

    def test_visual_prompt_must_be_a_string(self):
        for value in ([], {}, 7, True):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "visual_prompt must be a string"):
                    audit({"shots": [{
                        "shot_id": "s", "storyboard_order": 1,
                        "visual_prompt": value,
                    }]}, CFG)

    def test_duplicate_shot_ids_are_rejected(self):
        src = {"shots": [
            {"shot_id": "same", "storyboard_order": 1},
            {"shot_id": "same", "storyboard_order": 2},
        ]}
        with self.assertRaisesRegex(ValueError, "duplicate shot_id"):
            audit(src, CFG)

    def test_nested_continuity_fields_cannot_be_overridden_by_style(self):
        for style in (
            {"camera": {"position": "new"}},
            {"lighting": {"prop_state": "changed"}},
            {"nested": [{"axis_line": "changed"}]},
        ):
            with self.subTest(style=style):
                with self.assertRaisesRegex(ValueError, "continuity fields"):
                    merge_style({}, style)

    def test_project_style_cannot_override_continuity_fields(self):
        for style in (
            {"camera": {"position": "new"}},
            {"lighting": {"prop_state": "changed"}},
            {"nested": [{"axis_line": "changed"}]},
            {"Camera": {"position": "new"}},
            {"CAMERA": {"position": "new"}},
            {"CAMERA_POSITION": "new"},
            {"Camera_Position": "new"},
            {"camera  position": "new"},
            {"camera\tposition": "new"},
            {"cameraPosition": "new"},
            {"axis-line": "changed"},
        ):
            with self.subTest(style=style):
                with self.assertRaisesRegex(ValueError, "continuity fields"):
                    merge_style(style, {})

    def test_audit_rejects_protected_fields_from_both_config_and_source_styles(self):
        cfg = dict(CFG)
        cfg["style_profile"] = {"Camera": {"position": "new"}}
        with self.assertRaisesRegex(ValueError, "continuity fields"):
            audit(SRC, cfg)

        source = dict(SRC)
        source["episode_style"] = {"nested": [{"cameraPosition": "new"}]}
        with self.assertRaisesRegex(ValueError, "continuity fields"):
            audit(source, CFG)

    def test_invalid_timing_values_are_rejected(self):
        for value in (-0.1, float("nan"), float("inf"), True):
            with self.subTest(value=value):
                cfg = dict(CFG)
                cfg["dialogue_timing"] = dict(CFG["dialogue_timing"])
                cfg["dialogue_timing"]["head_handle_seconds"] = value
                with self.assertRaises(ValueError):
                    audit(SRC, cfg)

    def test_invalid_shot_contract_is_rejected(self):
        invalid_sources = (
            {"shots": [{"shot_id": "s", "storyboard_order": True}]},
            {"shots": [{"shot_id": " ", "storyboard_order": 1}]},
            {"shots": [{"shot_id": "s", "storyboard_order": 1, "candidate": []}]},
            {"shots": []},
        )
        for source in invalid_sources:
            with self.subTest(source=source):
                with self.assertRaises(ValueError):
                    audit(source, CFG)

    def test_risk_terms_must_be_nonempty_strings(self):
        cfg = dict(CFG)
        cfg["risk_terms"] = {"sensitive": ["valid", ""]}
        with self.assertRaisesRegex(ValueError, "risk_terms"):
            audit(SRC, cfg)

    def test_duplicate_order(self):
        src = {"shots": [
            {"shot_id": "a", "storyboard_order": 1},
            {"shot_id": "b", "storyboard_order": 1},
        ]}
        with self.assertRaises(ValueError):
            audit(src, CFG)

    def test_risk_terms_reject_values_empty_after_normalization(self):
        for term in ("   ", "\u200b", "\ufeff"):
            with self.subTest(term=term):
                cfg = dict(CFG)
                cfg["risk_terms"] = {"sensitive": [term]}
                with self.assertRaisesRegex(ValueError, "non-empty normalized strings"):
                    audit(SRC, cfg)

    def test_risk_matching_normalizes_compatibility_forms(self):
        cfg = dict(CFG)
        cfg["risk_terms"] = {"sensitive": ["ＡＢＣ"]}
        result = audit({
            "shots": [{
                "shot_id": "nfkc",
                "storyboard_order": 1,
                "dialogue": "abc",
            }]
        }, cfg)
        self.assertEqual(result["plan"]["nodes"][0]["status"], "flagged_hold")

    def test_risk_matching_ignores_invisible_format_controls(self):
        result = audit({
            "shots": [{
                "shot_id": "format-control",
                "storyboard_order": 1,
                "dialogue": "拒\u200b生词",
            }]
        }, CFG)
        self.assertEqual(result["plan"]["nodes"][0]["status"], "flagged_hold")

    def test_risk_hold(self):
        r = audit({
            "shots": [{
                "shot_id": "x",
                "storyboard_order": 1,
                "dialogue": "敏感词 拒生词 崩坏词",
            }]
        }, CFG)
        self.assertEqual(r["plan"]["nodes"][0]["status"], "flagged_hold")
        self.assertTrue(r["risk_notice"][0]["rewrite_draft"])

    def test_ambiguous_confirmation(self):
        r = audit(SRC, CFG)
        for phrase in ("好的", "确认", "继续"):
            with self.assertRaises(PermissionError):
                dispatch(r, phrase, r["plan_hash"])

    def test_model_routing_rejects_unknown_schema_keys(self):
        routing = json.loads(
            (SKILL_DIR / "config" / "model-routing.json").read_text(encoding="utf-8")
        )
        mutations = []

        top_level = json.loads(json.dumps(routing))
        top_level["provider_submission_enabled"] = True
        mutations.append((top_level, "model routing config has invalid keys"))

        route_level = json.loads(json.dumps(routing))
        route_level["routes"][0]["provider_submit"] = True
        mutations.append((route_level, "routes[0] has invalid keys"))

        defaults_level = json.loads(json.dumps(routing))
        defaults_level["routes"][0]["defaults"]["execute"] = True
        mutations.append((defaults_level, "routes[0].defaults has invalid keys"))

        fallback_level = json.loads(json.dumps(routing))
        fallback_level["routes"][-1]["fallback"]["provider_id"] = "unverified"
        mutations.append((fallback_level, "routes[5].fallback has invalid keys"))

        adapter_level = json.loads(json.dumps(routing))
        adapter_level["evolution"]["adapter"]["endpoint"] = "https://example.invalid"
        mutations.append((adapter_level, "evolution.adapter has invalid keys"))

        for invalid, message in mutations:
            with self.subTest(message=message):
                with self.assertRaises(ValueError) as caught:
                    ENGINE.validate_model_routing(invalid)
                self.assertIn(message, str(caught.exception))

    def test_model_routing_rejects_unhashable_capability_values(self):
        routing = json.loads(
            (SKILL_DIR / "config" / "model-routing.json").read_text(encoding="utf-8")
        )
        routing["routes"][0]["capability"] = ["character_anchors"]
        with self.assertRaisesRegex(ValueError, "unique non-empty string capabilities"):
            ENGINE.validate_model_routing(routing)

    def test_model_routing_rejects_unhashable_mode_values(self):
        routing = json.loads(
            (SKILL_DIR / "config" / "model-routing.json").read_text(encoding="utf-8")
        )
        routing["routes"][0]["defaults"]["mode"] = ["planning_only"]
        with self.assertRaisesRegex(ValueError, "defaults.mode must be planning_only or disabled"):
            ENGINE.validate_model_routing(routing)

    def test_model_routing_rejects_unverified_evolution_stage_changes(self):
        routing = json.loads(
            (SKILL_DIR / "config" / "model-routing.json").read_text(encoding="utf-8")
        )
        routing["evolution"]["stage_4"] = "automated_call_enabled"
        with self.assertRaisesRegex(
            ValueError, "evolution.stage_4 must remain automated_call_after_verification"
        ):
            ENGINE.validate_model_routing(routing)

    def test_model_routing_rejects_invalid_execution_defaults(self):
        routing = json.loads(
            (SKILL_DIR / "config" / "model-routing.json").read_text(encoding="utf-8")
        )
        invalid_count = json.loads(json.dumps(routing))
        invalid_count["routes"][4]["defaults"]["n"] = True
        with self.assertRaisesRegex(ValueError, "defaults.n must be a positive integer"):
            ENGINE.validate_model_routing(invalid_count)

        invalid_duration = json.loads(json.dumps(routing))
        invalid_duration["routes"][5]["defaults"]["duration_seconds"] = 0
        with self.assertRaisesRegex(ValueError, "defaults.duration_seconds must be positive"):
            ENGINE.validate_model_routing(invalid_duration)

    def test_phase_b_binds_and_revalidates_model_routing_snapshot(self):
        source = {"shots": [{"shot_id": "s", "storyboard_order": 1}]}
        routing = json.loads(
            (SKILL_DIR / "config" / "model-routing.json").read_text(encoding="utf-8")
        )
        report = ENGINE.audit(source, {}, routing)
        self.assertEqual(report["model_routing_hash"], ENGINE.digest(routing))
        self.assertEqual(report["audit_inputs"]["routing"], routing)
        queue = ENGINE.dispatch(
            report, "确认执行阶段B", report["plan_hash"],
            current_routing=routing,
        )
        self.assertFalse(queue["provider_submission_enabled"])
        self.assertEqual(queue["audit_report_hash"], ENGINE.digest(report))
        self.assertEqual(queue["model_routing_hash"], ENGINE.digest(routing))
        changed = json.loads(json.dumps(routing))
        changed["routes"][0]["primary_model"] = "Unreviewed model"
        with self.assertRaisesRegex(ValueError, "model routing config changed"):
            ENGINE.dispatch(
                report, "确认执行阶段B", report["plan_hash"],
                current_routing=changed,
            )
        with self.assertRaisesRegex(ValueError, "current model routing config is required"):
            ENGINE.dispatch(report, "确认执行阶段B", report["plan_hash"])
        forged_snapshot = json.loads(json.dumps(report))
        forged_snapshot["audit_inputs"]["routing"]["routes"][0]["primary_model"] = "Forged"
        forged_current = json.loads(json.dumps(routing))
        forged_current["routes"][0]["primary_model"] = "Forged"
        with self.assertRaisesRegex(ValueError, "model routing hash"):
            ENGINE.dispatch(
                forged_snapshot, "确认执行阶段B", forged_snapshot["plan_hash"],
                current_routing=forged_current,
            )

    def test_exact_confirmation(self):
        r = audit(SRC, CFG)
        q = dispatch(r, "确认执行阶段B", r["plan_hash"])
        self.assertFalse(q["provider_submission_enabled"])
        self.assertEqual(q["audit_report_hash"], ENGINE.digest(r))
        self.assertIsNone(q["model_routing_hash"])
        self.assertEqual(len(q["jobs"]), 1)

    def test_hash_mutation(self):
        r = audit(SRC, CFG)
        r["plan"]["nodes"][0]["status"] = "approved"
        with self.assertRaises(ValueError):
            dispatch(r, "确认执行阶段B", r["plan_hash"])

    def test_risk_hold_cannot_dispatch(self):
        r = audit({
            "shots": [{
                "shot_id": "x",
                "storyboard_order": 1,
                "dialogue": "拒生词",
            }]
        }, CFG)
        with self.assertRaises(PermissionError):
            dispatch(r, "确认执行阶段B", r["plan_hash"])


if __name__ == "__main__":
    unittest.main()
