"""Adversarial hardening tests (2026-12-13 audit).

Each test reproduces an attack that succeeded against the pre-hardening
Skill and asserts it now fails closed.  Behaviour-based: real audit /
dispatch / CLI / freeze paths, no self-certifying assertions.
"""
import copy
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
sys.path.insert(0, str(Path(__file__).parent))
from fixtures import valid_source  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(
        f"hardening_{name}", SKILL_DIR / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ENGINE = load("engine")
VALIDATE = load("validate")
TIMING = load("timing")
STYLE = load("style")
CANVAS = load("canvas")
ROUTING = load("routing")
CLI = load("cli")
CFG = json.loads((SKILL_DIR / "config/project.default.json").read_text("utf-8"))


def audit_with(mutator=None, cfg_mutator=None):
    source = valid_source()
    source["project_id"] = CFG["project_id"]
    source["continuity_sequence"]["project_id"] = CFG["project_id"]
    for state in source["continuity_sequence"]["states"]:
        state["project_id"] = CFG["project_id"]
    for spec in source["continuity_sequence"]["shot_specs"]:
        spec["project_id"] = CFG["project_id"]
    if mutator:
        mutator(source)
    cfg = copy.deepcopy(CFG)
    if cfg_mutator:
        cfg_mutator(cfg)
    return ENGINE.audit(source, cfg)

def dispatch(report, phrase, plan_hash=None):
    inputs = report.get("audit_inputs") or {}
    return ENGINE.dispatch(
        report,
        phrase,
        plan_hash if plan_hash is not None else report.get("plan_hash"),
        current_routing=inputs.get("routing"),
    )


class ConfirmationGateHardening(unittest.TestCase):
    def test_forged_plan_with_recomputed_hash_cannot_dispatch(self):
        plan = {"plan_number": 1,
                "continuity_validation": {"status": "PASS", "errors": []},
                "canvas": {"status": "PASS", "issues": []},
                "model_routing": {"validation": {"status": "PASS", "errors": []}},
                "nodes": [{"shot_id": "X", "storyboard_order": 1,
                           "status": "pending_confirm",
                           "risk_hits": [{"severity": "high"}]}]}
        report = {"plan": plan, "plan_hash": ENGINE.digest(plan)}
        with self.assertRaises(ValueError):
            dispatch(report, "确认执行阶段B", report["plan_hash"])

    def test_edited_node_state_with_recomputed_hash_cannot_dispatch(self):
        report = audit_with(lambda s: s["shots"][0].update(
            visual_prompt="未成年裸露"))
        self.assertEqual(report["plan"]["nodes"][0]["status"], "flagged_hold")
        forged = copy.deepcopy(report)
        forged["plan"]["nodes"][0]["status"] = "pending_confirm"
        forged["plan"]["nodes"][0]["risk_hits"] = []
        forged["plan_hash"] = ENGINE.digest(forged["plan"])
        with self.assertRaises(ValueError):
            dispatch(forged, "确认执行阶段B", forged["plan_hash"])

    def test_phrase_variants_rejected(self):
        report = audit_with()
        for phrase in ("确认执行阶段B ", " 确认执行阶段B", "确认执行阶段Ｂ",
                       "确认执行阶段B。", "确认执行方案1", "确认执行方案 01"):
            with self.assertRaises(PermissionError, msg=phrase):
                dispatch(report, phrase, report["plan_hash"])

    def test_old_hash_after_reaudit_rejected(self):
        first = audit_with()
        second = audit_with(lambda s: s["shots"][0].update(dialogue="改了。"))
        with self.assertRaises(ValueError):
            dispatch(second, "确认执行阶段B", first["plan_hash"])

    def test_dispatch_is_deterministic_and_local(self):
        report = audit_with()
        queue1 = dispatch(report, "确认执行阶段B", report["plan_hash"])
        queue2 = dispatch(report, "确认执行阶段B", report["plan_hash"])
        self.assertEqual(queue1, queue2)
        self.assertTrue(all(j["provider_submission"] is False
                            for j in queue1["jobs"]))


class RiskHardening(unittest.TestCase):
    def assert_flagged(self, text, field="visual_prompt"):
        report = audit_with(lambda s: s["shots"][0].update({field: text}))
        self.assertEqual(report["plan"]["nodes"][0]["status"], "flagged_hold",
                         msg=text)
        self.assertTrue(report["risk_notice"])

    def test_evasion_variants_flagged(self):
        for text in ("未\u200b成年裸露", "未 成 年 裸 露", "未·成年·裸露",
                     "未-成年-裸露", "血\u200b浆喷溅", "血 浆 喷 溅"):
            self.assert_flagged(text)

    def test_unknown_field_scanned(self):
        self.assert_flagged("未成年裸露", field="prompt")
        self.assert_flagged("未成年裸露", field="director_note_xyz")

    def test_nested_candidate_scanned(self):
        report = audit_with(lambda s: s["shots"][0].update(
            candidate={"a": {"b": {"c": "真人明星换脸"}}}))
        self.assertEqual(report["plan"]["nodes"][0]["status"], "flagged_hold")

    def test_style_mount_text_scanned(self):
        def cfg_mut(cfg):
            cfg["style_profile"] = {"aesthetic": "未成年裸露"}
        report = audit_with(cfg_mutator=cfg_mut)
        self.assertEqual(report["plan"]["nodes"][0]["status"], "flagged_hold")

    def test_cannot_disable_medium_high_default_rules(self):
        for rule_id in ("LC-RISK-SEN-001", "LC-RISK-VIS-001"):
            with self.assertRaises(ValueError):
                audit_with(cfg_mutator=lambda c, r=rule_id:
                           c["risk"].update(disabled_rule_ids=[r]))

    def test_cannot_drop_default_rules(self):
        with self.assertRaises(ValueError):
            audit_with(cfg_mutator=lambda c:
                       c["risk"].update(use_default_rules=False))

    def test_global_allowlist_rejected(self):
        def cfg_mut(cfg):
            cfg["risk"]["allowlist"] = [{
                "rule_id": "LC-RISK-SEN-004", "matched_text": "自杀方法",
                "reason": "global attempt"}]
        report = audit_with(
            lambda s: [sh.update(visual_prompt="自杀方法")
                       for sh in s["shots"]], cfg_mut)
        self.assertTrue(all(n["status"] == "flagged_hold"
                            for n in report["plan"]["nodes"]))

    def test_scoped_allowlist_only_releases_that_node(self):
        def cfg_mut(cfg):
            cfg["risk"]["allowlist"] = [{
                "rule_id": "LC-RISK-SEN-004", "node_id": "S1",
                "field_path": "visual_prompt", "matched_text": "自杀方法",
                "reason": "scoped"}]
        report = audit_with(
            lambda s: [sh.update(visual_prompt="自杀方法")
                       for sh in s["shots"]], cfg_mut)
        statuses = {n["shot_id"]: n["status"]
                    for n in report["plan"]["nodes"]}
        self.assertEqual(statuses["S1"], "pending_confirm")
        self.assertEqual(statuses["S2"], "flagged_hold")


class TimingHardening(unittest.TestCase):
    def test_non_finite_and_negative_rejected(self):
        with self.assertRaises(ValueError):
            TIMING.speech_time("你好", {"characters_per_minute": float("inf"),
                                       "rate_override_reason": "x"})
        with self.assertRaises(ValueError):
            TIMING.speech_time("你好", {"characters_per_minute": float("nan")})
        with self.assertRaises(ValueError):
            TIMING.speech_time("你好。", {"sentence_pause_seconds": -1})
        with self.assertRaises(ValueError):
            TIMING.shot_timing({"dialogue": "你好",
                                "head_handle_seconds": -5}, {})
        with self.assertRaises(ValueError):
            TIMING.shot_timing({"dialogue": ["你好"]}, {})
        with self.assertRaises(ValueError):
            TIMING.shot_timing({"dialogue": "你好",
                                "max_shot_seconds": float("nan")}, {})

    def test_extreme_rate_override_rejected(self):
        result = TIMING.speech_time(
            "你好世界", {"characters_per_minute": 100000,
                        "rate_override_reason": "rush"})
        self.assertLessEqual(result["characters_per_minute"], 140)

    def test_empty_and_silent(self):
        self.assertEqual(TIMING.speech_time("", {})["recommended_read_seconds"], 0)
        result = TIMING.shot_timing({"dialogue": "", "narration": ""}, {})
        self.assertEqual(result["timing_basis"],
                         "silent_action_gaze_emotion_environment")


class StyleHardening(unittest.TestCase):
    def test_protected_key_spellings_rejected(self):
        for key in ("camera.position", "ｃａｍｅｒａ", "cam\u200bera",
                    "axis/line", "CAMERA_POSITION", "focalLength",
                    "__proto__", "constructor", "prototype"):
            with self.assertRaises(ValueError, msg=key):
                STYLE.merge_style({}, {key: "x"})
            with self.assertRaises(ValueError, msg=key):
                STYLE.merge_style({}, {"nested": [{key: "x"}]})

    def test_registry_override_rejected(self):
        skill = {"id": "literary-realism", "version": "9", "scope": "x",
                 "color_lighting": "evil", "negative_space": "x",
                 "emotional_register": "x", "prompt_template": "x",
                 "forbidden_expressions": [], "conflict_policy": "x"}
        with self.assertRaises(ValueError):
            STYLE.build_registry({}, {"style_skills": [skill]})


class CanvasHardening(unittest.TestCase):
    def test_modify_node_cannot_change_guarded_fields(self):
        for field in ("status", "shot_id", "storyboard_order"):
            with self.assertRaises(ValueError, msg=field):
                CANVAS.modify_node({"shot_id": "S1", "status": "flagged_hold"},
                                   {field: "approved"})

    def test_evidence_must_be_true_not_truthy(self):
        with self.assertRaises(ValueError):
            CANVAS.transition({"status": "flagged_hold"}, "pending_confirm",
                              {"rewrite_completed": "false",
                               "reaudit_passed": "false"})
        with self.assertRaises(ValueError):
            CANVAS.transition({"status": "approved"}, "pending_confirm",
                              {"modified": "yes"})

    def test_queue_provider_claim_rejected(self):
        result = CANVAS.validate_queue(
            [{"shot_id": "S1", "storyboard_order": 1,
              "status": "pending_confirm"}],
            [{"shot_id": "S1", "storyboard_order": 1, "status": "approved",
              "provider_submission": True, "execution": "REMOTE"}])
        self.assertEqual(result["status"], "FAIL")

    def test_order_gap_huge_span_bounded(self):
        nodes = [{"shot_id": "A", "storyboard_order": 1,
                  "shot_group_id": "G"},
                 {"shot_id": "B", "storyboard_order": 10**9,
                  "shot_group_id": "G"}]
        result = CANVAS.validate_order(nodes)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any(i["code"] == "ORDER_GAP"
                            for i in result["issues"]))

    def test_anchor_type_confusion(self):
        result = CANVAS.validate_anchors(
            {"anchors": [{"anchor_id": "A", "depends_on": "BC"}, "junk"]},
            [{"shot_id": "S1", "episode_id": "EP-1",
              "anchor_refs": ["A", {"no_id": 1}]}])
        self.assertEqual(result["status"], "FAIL")

    def test_unknown_focus_group_rejected(self):
        with self.assertRaises(ValueError):
            CANVAS.default_view_state(
                [{"shot_id": "S1", "storyboard_order": 1,
                  "shot_group_id": "SG-1"}], focus_group_id="NOPE")


class RoutingHardening(unittest.TestCase):
    def test_self_claimed_verified_rejected(self):
        config = ROUTING.load_default_routing()
        config["routes"][0]["verification"] = "VERIFIED"
        config["routes"][0]["provider_model_id"] = "fake-1"
        config["provider_verification"] = {"live_connection": True,
                                           "provider_model_ids": "VERIFIED"}
        config["evolution"]["adapter"] = {"submit_enabled": True}
        self.assertEqual(ROUTING.validate_routing(config)["status"], "FAIL")

    def test_invented_degrade_model_rejected(self):
        config = ROUTING.load_default_routing()
        config["routes"][0]["fallback"].insert(
            0, {"mode": "model_degrade", "model": "InventedModel9000"})
        self.assertEqual(ROUTING.validate_routing(config)["status"], "FAIL")
        config = ROUTING.load_default_routing()
        video = next(r for r in config["routes"]
                     if r["capability"] == "video")
        video["fallback"].insert(
            0, {"mode": "model_degrade", "model": "Seedance 9.9"})
        self.assertEqual(ROUTING.validate_routing(config)["status"], "FAIL")

    def test_secret_in_defaults_rejected(self):
        config = ROUTING.load_default_routing()
        config["routes"][0]["defaults"] = {"api_key": "x"}
        self.assertEqual(ROUTING.validate_routing(config)["status"], "FAIL")

    def test_unknown_capability_clear_error(self):
        with self.assertRaises(ValueError):
            ROUTING.resolve_route(ROUTING.load_default_routing(), "nope")


class InputAndHashHardening(unittest.TestCase):
    def test_type_confusion_rejected(self):
        cases = [
            lambda s: s.update(shots={}),
            lambda s: s.update(shots=[]),
            lambda s: s["shots"][0].update(storyboard_order=True),
            lambda s: s["shots"][0].update(storyboard_order=1.5),
            lambda s: s["shots"][0].update(shot_id=""),
            lambda s: s["shots"][0].update(shot_id=123),
            lambda s: s.update(plan_number="1"),
            lambda s: s.update(schema_version="9.9"),
            lambda s: s["shots"][0].update(dialogue=42),
        ]
        for mutate in cases:
            with self.assertRaises(ValueError):
                audit_with(mutate)

    def test_deep_nesting_and_non_finite_rejected(self):
        deep = current = {}
        for _ in range(60):
            current["a"] = {}
            current = current["a"]
        with self.assertRaises(ValueError):
            audit_with(lambda s: s["shots"][0].update(candidate=deep))
        with self.assertRaises(ValueError):
            VALIDATE.check_json_value({"x": float("nan")})

    def test_strict_json_duplicate_keys_and_constants(self):
        with self.assertRaises(ValueError):
            VALIDATE.strict_loads('{"a": 1, "a": 2}')
        with self.assertRaises(ValueError):
            VALIDATE.strict_loads('{"a": NaN}')
        with self.assertRaises(ValueError):
            VALIDATE.strict_loads('{"a": Infinity}')

    def test_canonical_hash(self):
        self.assertEqual(ENGINE.digest({"x": -0.0}), ENGINE.digest({"x": 0.0}))
        self.assertEqual(ENGINE.digest({"x": 1}), ENGINE.digest({"x": 1.0}))
        self.assertEqual(ENGINE.digest({"x": "e\u0301"}),
                         ENGINE.digest({"x": "\u00e9"}))
        self.assertEqual(ENGINE.digest({"b": 1, "a": 2}),
                         ENGINE.digest({"a": 2, "b": 1}))
        with self.assertRaises(ValueError):
            ENGINE.digest({"x": float("nan")})

    def test_secrets_redacted_from_plan(self):
        report = audit_with(
            lambda s: s["shots"][0].update(
                candidate={"api_key": "sk-1234567890abcdefghij",
                           "visual_prompt": "token sk-1234567890abcdefghij"}),
            lambda c: c.update(api_key="sk-1234567890abcdefghij"))
        blob = json.dumps(report, ensure_ascii=False)
        self.assertNotIn("sk-1234567890abcdefghij", blob)
        self.assertIn("[REDACTED]", blob)

    def test_trace_and_schema_recorded(self):
        report = audit_with()
        plan = report["plan"]
        self.assertEqual(plan["schema_version"], "1.3")
        for key in ("input_digest", "config_digest", "risk_rules_digest",
                    "routing_digest"):
            self.assertEqual(len(plan["trace"][key]), 64)


class CliHardening(unittest.TestCase):
    def run_cli(self, *args, stdin=None):
        return subprocess.run(
            [sys.executable, str(SKILL_DIR / "tools/cli.py"), *args],
            cwd=REPO_ROOT, text=True, capture_output=True, input=stdin)

    def test_cli_refuses_overwrite_and_symlink_and_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp)
            out = temp / "audit"
            result = self.run_cli(
                "audit", "--input",
                "skills/ai-video-workflow-literary-canvas/examples/storyboard.json",
                "--output-dir", str(out))
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads((out / "audit.json").read_text("utf-8"))

            victim = temp / "victim.json"
            victim.write_text("IMPORTANT", encoding="utf-8")
            result = self.run_cli(
                "dispatch", "--audit", str(out / "audit.json"),
                "--confirmation", "确认执行阶段B",
                "--plan-hash", report["plan_hash"],
                "--output", str(victim))
            self.assertEqual(result.returncode, 2)
            self.assertEqual(victim.read_text("utf-8"), "IMPORTANT")

            queue = temp / "queue.json"
            for _ in range(2):  # second run is an idempotent replay
                result = self.run_cli(
                    "dispatch", "--audit", str(out / "audit.json"),
                    "--confirmation-stdin",
                    "--plan-hash", report["plan_hash"],
                    "--output", str(queue), stdin="确认执行阶段B\n")
                self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('"idempotent": true', result.stdout)

            target = temp / "target.json"
            target.write_text("KEEP", encoding="utf-8")
            link = temp / "link.json"
            link.symlink_to(target)
            result = self.run_cli(
                "dispatch", "--audit", str(out / "audit.json"),
                "--confirmation", "确认执行阶段B",
                "--plan-hash", report["plan_hash"], "--output", str(link))
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(target.read_text("utf-8"), "KEEP")

    def test_secure_output_refuses_untrusted_writable_directory_but_allows_sticky(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shared = root / "shared"
            shared.mkdir()
            shared.chmod(0o777)
            target = shared / "queue.json"
            with self.assertRaises(PermissionError):
                CLI.write_text_secure(target, '{"queue": []}')
            self.assertFalse(target.exists())
            self.assertEqual(list(shared.iterdir()), [])

            sticky = root / "sticky"
            sticky.mkdir()
            sticky.chmod(0o1777)
            safe_target = sticky / "queue.json"
            CLI.write_text_secure(safe_target, '{"queue": []}')
            self.assertEqual(CLI.read_text_secure(safe_target), '{"queue": []}')

    def test_secure_output_rejects_symlinked_parent_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outside = root / "outside"
            outside.mkdir()
            parent_link = root / "parent-link"
            parent_link.symlink_to(outside, target_is_directory=True)
            target = parent_link / "queue.json"
            with self.assertRaises(OSError):
                CLI.write_text_secure(target, '{"queue": []}')
            self.assertFalse((outside / "queue.json").exists())

    def test_cli_rejects_symlinked_input_parent_and_fifo_without_blocking(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            outside = root / "outside"
            outside.mkdir()
            input_file = outside / "input.json"
            input_file.write_text("{}", encoding="utf-8")
            parent_link = root / "input-link"
            parent_link.symlink_to(outside, target_is_directory=True)
            linked_input = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tools/cli.py"), "audit",
                 "--input", str(parent_link / "input.json"),
                 "--output-dir", str(root / "linked-output")],
                cwd=REPO_ROOT, text=True, capture_output=True, check=False,
                timeout=5,
            )
            self.assertNotEqual(linked_input.returncode, 0)
            self.assertFalse((root / "linked-output" / "audit.json").exists())

            fifo = root / "input.fifo"
            os.mkfifo(fifo)
            fifo_result = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tools/cli.py"), "audit",
                 "--input", str(fifo),
                 "--output-dir", str(root / "fifo-output")],
                cwd=REPO_ROOT, text=True, capture_output=True, check=False,
                timeout=5,
            )
            self.assertEqual(fifo_result.returncode, 2, fifo_result.stderr)
            self.assertIn("regular file", fifo_result.stderr)
            self.assertFalse((root / "fifo-output" / "audit.json").exists())


    def test_cli_gate_refusal_exit_code_and_help(self):
        result = self.run_cli("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("audit", result.stdout)
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / "audit"
            self.run_cli(
                "audit", "--input",
                "skills/ai-video-workflow-literary-canvas/examples/storyboard.json",
                "--output-dir", str(out))
            report = json.loads((out / "audit.json").read_text("utf-8"))
            result = self.run_cli(
                "dispatch", "--audit", str(out / "audit.json"),
                "--confirmation", "继续",
                "--plan-hash", report["plan_hash"],
                "--output", str(Path(temp) / "q.json"))
            self.assertEqual(result.returncode, 3)
            self.assertFalse((Path(temp) / "q.json").exists())

    def test_cli_duplicate_key_input_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            bad = Path(temp) / "bad.json"
            bad.write_text('{"shots": [], "shots": []}', encoding="utf-8")
            result = self.run_cli("audit", "--input", str(bad),
                                  "--output-dir", str(Path(temp) / "o"))
            self.assertEqual(result.returncode, 2)


class FreezeHardening(unittest.TestCase):
    def test_freeze_output_outside_repo_rejected(self):
        result = subprocess.run(
            [sys.executable, str(SKILL_DIR / "tools/freeze.py"),
             "--repo", str(REPO_ROOT), "--output", "../evil-manifest.json",
             "--verify"], cwd=REPO_ROOT, text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((REPO_ROOT.parent / "evil-manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
