"""Stage 3 acceptance: behaviour and negative tests for ISO/R items.

Every test exercises real behaviour (audit/dispatch/freeze/routing/canvas)
rather than asserting that a file exists or a string appears.
"""
import copy
import io
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TEST_FILE = Path(__file__).resolve()
SKILL_DIR = TEST_FILE.parents[1]
REPO_ROOT = SKILL_DIR.parents[1]
sys.path.insert(0, str(TEST_FILE.parent))
from fixtures import mutated, valid_source  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(
        f"literary_canvas_stage3_{name}", SKILL_DIR / "tools" / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ENGINE = load("engine")
CLI = load("cli")
FREEZE = load("freeze")
CANVAS = load("canvas")
ROUTING = load("routing")
CFG = {"project_id": "p"}


def dispatch(report, phrase, plan_hash):
    routing = (report.get("audit_inputs") or {}).get("routing")
    return ENGINE.dispatch(
        report, phrase, plan_hash, current_routing=routing
    )


def example(name):
    return json.loads((SKILL_DIR / "examples" / name).read_text(encoding="utf-8"))


def default_cfg():
    return json.loads(
        (SKILL_DIR / "config/project.default.json").read_text(encoding="utf-8")
    )


class FreezeBehaviour(unittest.TestCase):
    def test_iso01_tampered_manifest_cannot_self_certify(self):
        files = FREEZE.inventory(REPO_ROOT)
        tampered = {"original_commit": FREEZE.ORIGINAL_COMMIT,
                    "files": copy.deepcopy(files)}
        victim = sorted(files)[0]
        tampered["files"][victim]["sha256"] = "0" * 64
        result = FREEZE.verify(REPO_ROOT, tampered)
        self.assertFalse(result["passed"])
        self.assertFalse(result["manifest_matches_frozen_commit"])

    def test_iso01_wrong_manifest_commit_rejected(self):
        files = FREEZE.inventory(REPO_ROOT)
        result = FREEZE.verify(
            REPO_ROOT, {"original_commit": "f" * 40, "files": files}
        )
        self.assertFalse(result["passed"])
        self.assertFalse(result["manifest_original_commit_ok"])

    def test_iso05_clean_tree_passes_and_counts(self):
        files = FREEZE.inventory(REPO_ROOT)
        result = FREEZE.verify(
            REPO_ROOT,
            {"original_commit": FREEZE.ORIGINAL_COMMIT, "files": files},
        )
        self.assertEqual(result["checked"], 198)
        self.assertEqual(
            (result["modified"], result["deleted"], result["unexpected_added"]),
            (0, 0, 0),
        )
        self.assertTrue(result["passed"], msg=result["original_dirty_status"])

    def test_freeze_rename_status_paths_expanded(self):
        paths = FREEZE._status_paths(["R  old/name.py -> new/name.py", " M a.py"])
        self.assertEqual(paths, ["old/name.py", "new/name.py", "a.py"])


class IsoBehaviour(unittest.TestCase):
    def test_iso02_copies_byte_identical(self):
        a = (SKILL_DIR / "SKILL.md").read_bytes()
        b = (REPO_ROOT / ".agents/skills/ai-video-workflow-literary-canvas"
             / "SKILL.md").read_bytes()
        self.assertEqual(hashlib.sha256(a).hexdigest(),
                         hashlib.sha256(b).hexdigest())

    def test_iso03_namespace_enforced_by_routing_validation(self):
        config = ROUTING.load_default_routing()
        self.assertEqual(ROUTING.validate_routing(config)["status"], "PASS")
        for field, bad in (("namespace", "other"),
                           ("environment_variable_prefix", "XX_"),
                           ("output_root", "runs/other/")):
            broken = copy.deepcopy(config)
            broken[field] = bad
            self.assertEqual(
                ROUTING.validate_routing(broken)["status"], "FAIL", field
            )
        plan = ENGINE.audit(valid_source(), CFG)["plan"]
        self.assertEqual(plan["namespace"], "ai_video_workflow_literary_canvas")
        self.assertEqual(plan["environment_variable_prefix"], "AVW_LC_")
        self.assertEqual(plan["output_root"], "runs/literary-canvas/")

    def test_iso04_audit_does_not_mutate_input(self):
        source = valid_source()
        snapshot = copy.deepcopy(source)
        ENGINE.audit(source, CFG)
        self.assertEqual(source, snapshot)

    def test_iso06_phase_a_never_dispatches(self):
        report = ENGINE.audit(valid_source(), CFG)
        self.assertFalse(report["dispatch_performed"])
        self.assertFalse(report["plan"]["dispatch"]["provider_submission_enabled"])

    def test_iso07_hash_changes_with_plan_content(self):
        a = ENGINE.audit(valid_source(), CFG)
        changed = valid_source()
        changed["shots"][0]["dialogue"] = "完全不同的台词。"
        b = ENGINE.audit(changed, CFG)
        self.assertNotEqual(a["plan_hash"], b["plan_hash"])
        self.assertEqual(a["plan_hash"], ENGINE.digest(a["plan"]))

    def test_iso08_unverified_provider_cannot_claim_live(self):
        config = ROUTING.load_default_routing()
        broken = copy.deepcopy(config)
        broken["provider_verification"]["live_connection"] = True
        self.assertEqual(ROUTING.validate_routing(broken)["status"], "FAIL")
        broken = copy.deepcopy(config)
        broken["routes"][0]["provider_model_id"] = "invented-id"
        self.assertEqual(ROUTING.validate_routing(broken)["status"], "FAIL")


class ConfirmationGate(unittest.TestCase):
    def setUp(self):
        self.report = ENGINE.audit(valid_source(), CFG)
        self.hash = self.report["plan_hash"]

    def test_exact_phrases_dispatch_local_queue_only(self):
        for phrase in ("确认执行阶段B", "确认执行方案 1"):
            queue = dispatch(self.report, phrase, self.hash)
            self.assertFalse(queue["provider_submission_enabled"])
            self.assertTrue(all(not j["provider_submission"]
                                for j in queue["jobs"]))
            self.assertTrue(all(j["execution"] == "LOCAL_QUEUE_ONLY"
                                for j in queue["jobs"]))

    def test_ambiguous_phrases_rejected(self):
        for phrase in ("好的", "确认", "继续", "确认执行方案 2", ""):
            with self.assertRaises(PermissionError, msg=phrase):
                dispatch(self.report, phrase, self.hash)

    def test_stale_hash_after_plan_change_rejected(self):
        changed = copy.deepcopy(self.report)
        changed["plan"]["nodes"][0]["status"] = "approved"
        with self.assertRaises(ValueError):
            dispatch(changed, "确认执行阶段B", self.hash)
        with self.assertRaises(ValueError):
            dispatch(self.report, "确认执行阶段B", "0" * 64)

    def test_flagged_hold_blocks_even_with_exact_phrase(self):
        report = ENGINE.audit(example("risk-hit.json"), default_cfg())
        self.assertEqual(report["plan"]["nodes"][0]["status"], "flagged_hold")
        with self.assertRaises(PermissionError):
            dispatch(report, "确认执行阶段B", report["plan_hash"])

    def test_hard_validation_failure_blocks_dispatch(self):
        report = ENGINE.audit(
            example("hard-validation-failure.json"), default_cfg()
        )
        self.assertEqual(
            report["plan"]["continuity_validation"]["status"], "FAIL"
        )
        with self.assertRaises(PermissionError):
            dispatch(report, "确认执行阶段B", report["plan_hash"])


class RuleBehaviour(unittest.TestCase):
    def test_r01_axis_flip_caught_by_original_engine(self):
        report = ENGINE.audit(
            mutated(lambda s: s["continuity_sequence"]["shot_contexts"][1]
                    .update(camera_side="B")),
            CFG,
        )
        codes = {e["code"] for e in
                 report["plan"]["continuity_validation"]["errors"]}
        self.assertIn("LC-CONT-AXIS", codes)

    def test_r02_nested_and_alias_protected_style_rejected(self):
        for bad in ({"nested": {"camera_position": "x"}},
                    {"cameraPosition": "x"},
                    {"prop_owner": "x"}):
            with self.assertRaises(ValueError, msg=str(bad)):
                ENGINE.merge_style({}, bad)

    def test_r03_timing_rate_and_silent_shot(self):
        report = ENGINE.audit(example("silent-shot.json"), default_cfg())
        timing = report["plan"]["nodes"][0]["dialogue_timing"]
        self.assertEqual(timing["dialogue"]["spoken_unit_count"], 0)
        self.assertGreater(timing["silent_shot"]["silent_action_seconds"], 0)
        self.assertGreater(timing["total_shot_seconds"],
                           timing["silent_shot"]["silent_action_seconds"])
        spoken = ENGINE.speech_time("字" * 130, {})
        self.assertAlmostEqual(spoken["recommended_read_seconds"], 60.0,
                               delta=2.0)

    def test_r04_illegal_transition_and_flagged_hold_guard(self):
        node = {"shot_id": "S1", "storyboard_order": 1,
                "status": "flagged_hold"}
        with self.assertRaises(ValueError):
            CANVAS.transition(node, "approved")
        with self.assertRaises(ValueError):
            CANVAS.transition(node, "pending_confirm")
        ok = CANVAS.transition(
            node, "pending_confirm",
            {"rewrite_completed": True, "reaudit_passed": True},
        )
        self.assertEqual(ok["status"], "pending_confirm")
        with self.assertRaises(ValueError):
            CANVAS.transition({"status": "bogus"}, "approved")

    def test_r05_risk_rewrite_draft_before_notice(self):
        report = ENGINE.audit(example("risk-hit.json"), default_cfg())
        notice = report["risk_notice"][0]
        self.assertTrue(notice["draft_created_before_notice"])
        self.assertTrue(notice["rewrite_draft"])
        self.assertNotIn("血浆", notice["rewrite_draft"])

    def test_r06_routing_degradation_never_invents_model(self):
        config = ROUTING.load_default_routing()
        video = ROUTING.resolve_route(
            config, "video", unavailable_models=("Seedance 2.5",)
        )
        self.assertEqual(video["model"], "Seedance 2.0")
        exhausted = ROUTING.resolve_route(
            config, "video",
            unavailable_models=("Seedance 2.5", "Seedance 2.0"),
        )
        self.assertIsNone(exhausted["model"])
        self.assertIn(exhausted["mode"],
                      ("manual_handoff", "pause_for_confirmation"))
        self.assertIsNone(exhausted["provider_model_id"])


class ExamplesBehaviour(unittest.TestCase):
    def audit_example(self, name):
        return ENGINE.audit(example(name), default_cfg())

    def test_normal_example_dispatchable(self):
        report = self.audit_example("storyboard.json")
        self.assertEqual(
            report["plan"]["continuity_validation"]["status"], "PASS"
        )
        queue = dispatch(report, "确认执行阶段B", report["plan_hash"])
        self.assertEqual(len(queue["jobs"]), len(report["plan"]["nodes"]))

    def test_style_conflict_example_downgrades(self):
        node = self.audit_example("style-conflict.json")["plan"]["nodes"][0]
        types = {c["type"] for c in node["style_conflicts"]}
        self.assertIn("timing_conflict_downgrade", types)
        self.assertIn("forbidden_expression_downgrade", types)
        self.assertNotIn("characters_per_minute", node["style_profile"])

    def test_state_transition_example_executes(self):
        scenario = example("state-transition.json")
        node = scenario["node"]
        for step in scenario["steps"]:
            if step["action"] == "transition":
                evidence = {}
                if step.get("rewrite_and_reaudit"):
                    evidence = {"rewrite_completed": True,
                                "reaudit_passed": True}
                if step["expect"] == "rejected":
                    with self.assertRaises(ValueError):
                        CANVAS.transition(node, step["to"], evidence)
                else:
                    node = CANVAS.transition(node, step["to"], evidence)
                    self.assertEqual(node["status"], step["to"])
            else:
                node = CANVAS.modify_node(node, step["changes"])
                self.assertEqual(node["status"], step["expect_status"])

    def test_cli_audit_and_dispatch_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit"
            run = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tools/cli.py"), "audit",
                 "--input",
                 "skills/ai-video-workflow-literary-canvas/examples/storyboard.json",
                 "--output-dir", str(out)],
                cwd=REPO_ROOT, text=True, capture_output=True, check=False,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            payload = json.loads(run.stdout)
            self.assertFalse(payload["dispatch"])
            queue_path = Path(tmp) / "queue.json"
            run = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tools/cli.py"), "dispatch",
                 "--audit", str(out / "audit.json"),
                 "--confirmation", "确认执行阶段B",
                 "--plan-hash", payload["plan_hash"],
                 "--output", str(queue_path)],
                cwd=REPO_ROOT, text=True, capture_output=True, check=False,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            queue = json.loads(queue_path.read_text(encoding="utf-8"))
            self.assertFalse(queue["provider_submission_enabled"])
            # Ambiguous confirmation must fail at the CLI too.
            run = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tools/cli.py"), "dispatch",
                 "--audit", str(out / "audit.json"),
                 "--confirmation", "好的",
                 "--plan-hash", payload["plan_hash"],
                 "--output", str(queue_path)],
                cwd=REPO_ROOT, text=True, capture_output=True, check=False,
            )
            self.assertNotEqual(run.returncode, 0)

    def test_confirmation_stdin_keeps_terminal_interaction(self):
        class TerminalInput(io.StringIO):
            def isatty(self):
                return True

        self.assertEqual(
            CLI.read_confirmation_stdin(TerminalInput("确认执行阶段B\n")),
            "确认执行阶段B",
        )
        with self.assertRaises(PermissionError):
            CLI.read_confirmation_stdin(TerminalInput("x" * 65 + "\n"))


    def test_cli_confirmation_stdin_is_bounded_and_single_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "audit"
            audit_run = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tools/cli.py"), "audit",
                 "--input",
                 "skills/ai-video-workflow-literary-canvas/examples/storyboard.json",
                 "--output-dir", str(out)],
                cwd=REPO_ROOT, text=True, capture_output=True, check=False,
            )
            self.assertEqual(audit_run.returncode, 0, audit_run.stderr)
            payload = json.loads(audit_run.stdout)

            valid_queue = Path(tmp) / "stdin-valid-queue.json"
            valid = subprocess.run(
                [sys.executable, str(SKILL_DIR / "tools/cli.py"), "dispatch",
                 "--audit", str(out / "audit.json"),
                 "--confirmation-stdin",
                 "--plan-hash", payload["plan_hash"],
                 "--output", str(valid_queue)],
                cwd=REPO_ROOT, text=True, input="确认执行阶段B\n",
                capture_output=True, check=False,
            )
            self.assertEqual(valid.returncode, 0, valid.stderr)
            self.assertTrue(valid_queue.is_file())
            self.assertFalse(json.loads(valid.stdout)["provider_submission"])

            invalid_inputs = (
                "",
                "\n",
                "确认执行阶段B\n额外内容\n",
                "确认执行阶段B\n\n",
                "x" * 65,
            )
            for index, stdin_text in enumerate(invalid_inputs):
                with self.subTest(stdin_text=repr(stdin_text)):
                    output = Path(tmp) / f"stdin-invalid-{index}.json"
                    rejected = subprocess.run(
                        [sys.executable, str(SKILL_DIR / "tools/cli.py"),
                         "dispatch", "--audit", str(out / "audit.json"),
                         "--confirmation-stdin",
                         "--plan-hash", payload["plan_hash"],
                         "--output", str(output)],
                        cwd=REPO_ROOT, text=True, input=stdin_text,
                        capture_output=True, check=False,
                    )
                    self.assertNotEqual(rejected.returncode, 0)
                    self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
