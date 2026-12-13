import importlib.util
import json
from pathlib import Path
import sys
import unittest

TEST_FILE = Path(__file__).resolve()
SKILL_DIR = TEST_FILE.parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
sys.path.insert(0, str(TEST_FILE.parent))
from fixtures import mutated, valid_source  # noqa: E402


def load_from_path(module_name, file_path):
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ENGINE = load_from_path("literary_canvas_stage1_engine", SKILL_DIR / "tools" / "engine.py")
CFG = json.loads((SKILL_DIR / "config" / "project.default.json").read_text(encoding="utf-8"))
CFG["project_id"] = "p"


def codes(report):
    return {item["code"] for item in report["plan"]["continuity_validation"]["errors"]}


class ContinuityAdapterTests(unittest.TestCase):
    def test_valid_complete_sequence_passes_and_dispatches_locally(self):
        report = ENGINE.audit(valid_source(), CFG)
        self.assertEqual(report["plan"]["continuity_validation"]["status"], "PASS")
        self.assertEqual(
            report["plan"]["continuity_validation"]["coverage_status"],
            "COMPLETE_STRUCTURED",
        )
        queue = ENGINE.dispatch(
            report, "确认执行阶段B", report["plan_hash"],
            current_routing=report["audit_inputs"]["routing"],
        )
        self.assertEqual([job["status"] for job in queue["jobs"]], ["approved", "approved"])
        self.assertFalse(queue["provider_submission_enabled"])

    def test_missing_continuity_fails_closed(self):
        source = valid_source()
        del source["continuity_sequence"]
        report = ENGINE.audit(source, CFG)
        self.assertIn("LC-CONT-MISSING", codes(report))
        self.assertTrue(all(n["status"] == "retry_needed" for n in report["plan"]["nodes"]))
        with self.assertRaises(PermissionError):
            ENGINE.dispatch(
                report, "确认执行阶段B", report["plan_hash"],
                current_routing=report["audit_inputs"]["routing"],
            )

    def test_axis_crossing_is_rejected_by_original_engine(self):
        report = ENGINE.audit(
            mutated(lambda s: s["continuity_sequence"]["shot_contexts"][1].update(camera_side="B")),
            CFG,
        )
        self.assertIn("LC-CONT-AXIS", codes(report))

    def test_camera_path_is_rejected_by_original_engine(self):
        def mutate(source):
            movement = source["continuity_sequence"]["shot_specs"][1]["camera"]["movement"]
            movement["path_m"][0] = {"x": 3, "y": 1.5, "z": -4}

        report = ENGINE.audit(mutated(mutate), CFG)
        self.assertIn("LC-CONT-CAMERA", codes(report))

    def test_screen_direction_change_is_rejected(self):
        def mutate(source):
            source["continuity_sequence"]["shot_contexts"][1]["screen_direction"]["C01"] = "right_to_left"

        report = ENGINE.audit(mutated(mutate), CFG)
        self.assertIn("LC-CONT-DIRECTION", codes(report))

    def test_eyeline_change_is_rejected(self):
        def mutate(source):
            source["continuity_sequence"]["shot_contexts"][1]["eyelines"][0]["relation"] = "screen_left"

        report = ENGINE.audit(mutated(mutate), CFG)
        self.assertIn("LC-CONT-EYELINE", codes(report))

    def test_prop_owner_change_without_event_is_rejected(self):
        def mutate(source):
            source["continuity_sequence"]["states"][1]["props"][0]["owner_character_id"] = "C02"

        report = ENGINE.audit(mutated(mutate), CFG)
        self.assertIn("LC-CONT-PROP", codes(report))

    def test_shot_order_mismatch_is_rejected(self):
        report = ENGINE.audit(
            mutated(lambda s: s["continuity_sequence"].update(shot_order=["S2", "S1"])),
            CFG,
        )
        self.assertIn("LC-CONT-ORDER", codes(report))

    def test_partial_coverage_fails_closed(self):
        def mutate(source):
            del source["continuity_sequence"]["shot_specs"]
            del source["continuity_sequence"]["shot_contexts"]

        report = ENGINE.audit(mutated(mutate), CFG)
        self.assertIn("LC-CONT-INCOMPLETE", codes(report))
        with self.assertRaises(PermissionError):
            ENGINE.dispatch(
                report, "确认执行阶段B", report["plan_hash"],
                current_routing=report["audit_inputs"]["routing"],
            )


class RiskTests(unittest.TestCase):
    def test_default_rules_are_nonempty_in_all_categories(self):
        _, meta = ENGINE.RISK.resolve_rules(CFG)
        self.assertGreater(meta["rule_count"], 0)
        self.assertTrue(all(meta["categories"].values()))

    def test_nested_candidate_hit_has_specific_rewrite(self):
        source = valid_source()
        source["shots"][0]["candidate"] = {"nested": {"visual_prompt": "人物手指融合，站在门边"}}
        report = ENGINE.audit(source, CFG)
        self.assertEqual(report["plan"]["nodes"][0]["status"], "flagged_hold")
        hit = report["risk_notice"][0]["hits"][0]
        self.assertEqual(hit["field_path"], "candidate.nested.visual_prompt")
        self.assertIn("人物结构完整", hit["rewrite_draft"])
        self.assertNotIn("手指融合", hit["rewrite_draft"])
        self.assertIn("S2", hit["affected_node_ids"])

    def test_allowlist_requires_reason_and_cannot_release_high_risk(self):
        cfg = json.loads(json.dumps(CFG))
        cfg["risk"]["allowlist"] = [
            {
                "rule_id": "LC-RISK-VIS-004",
                "node_id": "S1",
                "field_path": "visual_prompt",
                "matched_text": "物体穿模",
                "reason": "项目术语表已确认该处为后期检查标签",
            },
            {
                "rule_id": "LC-RISK-SEN-001",
                "node_id": "S2",
                "field_path": "visual_prompt",
                "matched_text": "未成年裸露",
                "reason": "attempted override",
            },
        ]
        source = valid_source()
        source["shots"][0]["visual_prompt"] = "检查物体穿模"
        source["shots"][1]["visual_prompt"] = "未成年裸露"
        report = ENGINE.audit(source, cfg)
        self.assertEqual(report["plan"]["nodes"][0]["status"], "pending_confirm")
        self.assertEqual(len(report["plan"]["nodes"][0]["suppressed_allowlist_hits"]), 1)
        self.assertEqual(report["plan"]["nodes"][1]["status"], "flagged_hold")
        self.assertIn(
            "high-severity",
            report["risk_notice"][0]["hits"][0]["allowlist_rejected_reason"],
        )

    def test_project_rule_disable_and_regex_safety(self):
        cfg = json.loads(json.dumps(CFG))
        cfg["risk"]["disabled_rule_ids"] = ["LC-RISK-VIS-004"]
        source = valid_source()
        source["shots"][0]["visual_prompt"] = "物体穿模"
        self.assertEqual(ENGINE.audit(source, cfg)["risk_notice"], [])
        cfg["risk"]["additional_rules"] = [
            {
                "rule_id": "PROJECT-BAD-REGEX",
                "category": "visual_breakdown",
                "severity": "medium",
                "match_type": "regex",
                "pattern": "(a+)+$",
                "description": "bad",
                "rewrite_strategy": "bad",
                "replacement": "safe",
                "alternative_direction": "safe",
                "requires_human_confirmation": True,
            }
        ]
        with self.assertRaises(ValueError):
            ENGINE.audit(source, cfg)

    def test_rewrite_then_reaudit_changes_hash(self):
        source = valid_source()
        source["shots"][0]["visual_prompt"] = "人物手指融合"
        first = ENGINE.audit(source, CFG)
        source["shots"][0]["visual_prompt"] = first["risk_notice"][0]["hits"][0]["rewrite_draft"]
        second = ENGINE.audit(source, CFG)
        self.assertNotEqual(first["plan_hash"], second["plan_hash"])
        self.assertEqual(second["plan"]["nodes"][0]["status"], "pending_confirm")


class TimingTests(unittest.TestCase):
    def test_rate_boundaries_and_clamp_warning(self):
        for rate in (120, 130, 140):
            result = ENGINE.speech_time("一二三四五六", {"characters_per_minute": rate})
            self.assertEqual(result["characters_per_minute"], rate)
            self.assertEqual(result["warnings"], [])
        clamped = ENGINE.speech_time("一二三", {"characters_per_minute": 240})
        self.assertEqual(clamped["characters_per_minute"], 140)
        self.assertTrue(clamped["warnings"])

    def test_punctuation_is_pause_not_spoken_unit(self):
        result = ENGINE.speech_time(
            "等一下，我们再说。",
            {"characters_per_minute": 130, "comma_pause_seconds": 0.25, "sentence_pause_seconds": 0.5},
        )
        self.assertEqual(result["estimated_character_count"], 7)
        self.assertEqual(result["punctuation_count"], 2)
        self.assertEqual(len(result["pause_points"]), 2)

    def test_dialogue_and_narration_are_separate(self):
        timing = ENGINE.shot_timing(
            {"dialogue": "你好。", "narration": "风停了。"},
            CFG["dialogue_timing"],
        )
        self.assertGreater(timing["dialogue"]["recommended_read_seconds"], 0)
        self.assertGreater(timing["narration"]["recommended_read_seconds"], 0)
        self.assertAlmostEqual(
            timing["recommended_read_seconds"],
            timing["dialogue"]["recommended_read_seconds"]
            + timing["narration"]["recommended_read_seconds"],
            places=3,
        )

    def test_silent_shot_uses_action_gaze_emotion_environment(self):
        timing = ENGINE.shot_timing(
            {
                "dialogue": "",
                "narration": "",
                "action_scale": "large",
                "gaze_shift_count": 2,
                "emotional_pause_seconds": 1.0,
                "environmental_rhythm_seconds": 0.6,
            },
            CFG["dialogue_timing"],
        )
        self.assertEqual(timing["timing_basis"], "silent_action_gaze_emotion_environment")
        self.assertGreater(timing["silent_shot"]["silent_action_seconds"], 4)

    def test_long_speech_split_concatenates_exactly(self):
        text = "第一句话说得很慢，我们停下来听风。" * 8
        timing = ENGINE.shot_timing(
            {"dialogue": text, "max_shot_seconds": 5},
            CFG["dialogue_timing"],
        )
        suggestion = timing["split_suggestion"]
        self.assertTrue(suggestion["required"])
        self.assertTrue(suggestion["dialogue_concatenation_matches_source"])
        self.assertEqual(
            "".join(item["text"] for item in suggestion["dialogue_segments"]),
            text,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
