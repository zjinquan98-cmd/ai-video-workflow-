import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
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


ENGINE = load_from_path("literary_canvas_acceptance_engine", SKILL_DIR / "tools" / "engine.py")
FREEZE = load_from_path("literary_canvas_acceptance_freeze", SKILL_DIR / "tools" / "freeze.py")
audit = ENGINE.audit


class Acceptance(unittest.TestCase):

    def test_cli_relative_paths_are_repository_root_anchored(self):
        with tempfile.TemporaryDirectory() as outside_cwd:
            output_dir = Path(outside_cwd) / "audit-output"
            result = subprocess.run(
                [
                    sys.executable,
                    str(SKILL_DIR / "tools" / "cli.py"),
                    "audit",
                    "--input",
                    "skills/ai-video-workflow-literary-canvas/examples/storyboard.json",
                    "--output-dir",
                    str(output_dir),
                ],
                cwd=outside_cwd,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, msg=result.stderr)
            payload = json.loads(result.stdout)
            self.assertFalse(payload["dispatch"])
            self.assertTrue((output_dir / "audit.json").is_file())
            self.assertTrue((output_dir / "audit.md").is_file())

    def test_ci_never_dispatches_phase_b_or_uploads_local_queue(self):
        workflow_path = REPO_ROOT / ".github" / "workflows" / "literary-canvas-ci.yml"
        workflow = workflow_path.read_text(encoding="utf-8")
        self.assertNotIn("cli.py dispatch", workflow)
        self.assertNotIn("--confirmation", workflow)
        self.assertNotIn("local-queue.json", workflow)
        self.assertIn("      - main", workflow)
        self.assertIn("      - feature/literary-canvas-chatgpt", workflow)

    def test_cli_phase_b_requires_exact_confirmation_and_stays_local(self):
        with tempfile.TemporaryDirectory() as temp:
            output_dir = Path(temp) / "audit"
            queue_path = Path(temp) / "queue.json"
            base = [
                sys.executable,
                str(SKILL_DIR / "tools" / "cli.py"),
            ]
            audit_result = subprocess.run(
                base + [
                    "audit",
                    "--input",
                    "skills/ai-video-workflow-literary-canvas/examples/storyboard.json",
                    "--output-dir",
                    str(output_dir),
                ],
                cwd=REPO_ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(audit_result.returncode, 0, msg=audit_result.stderr)
            report = json.loads(
                (output_dir / "audit.json").read_text(encoding="utf-8")
            )

            rejected = subprocess.run(
                base + [
                    "dispatch",
                    "--audit", str(output_dir / "audit.json"),
                    "--confirmation", "继续",
                    "--plan-hash", report["plan_hash"],
                    "--output", str(queue_path),
                ],
                cwd=REPO_ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertFalse(queue_path.exists())

            approved = subprocess.run(
                base + [
                    "dispatch",
                    "--audit", str(output_dir / "audit.json"),
                    "--confirmation", "确认执行阶段B",
                    "--plan-hash", report["plan_hash"],
                    "--output", str(queue_path),
                ],
                cwd=REPO_ROOT,
                text=True,
                capture_output=True,
                check=False,
            )
            self.assertEqual(approved.returncode, 0, msg=approved.stderr)
            queue = json.loads(queue_path.read_text(encoding="utf-8"))
            self.assertFalse(queue["provider_submission_enabled"])
            self.assertTrue(
                all(job["provider_submission"] is False for job in queue["jobs"])
            )
            self.assertTrue(
                all(job["execution"] == "LOCAL_QUEUE_ONLY" for job in queue["jobs"])
            )

    def test_iso_01_frozen_commit(self):
        self.assertEqual(FREEZE.ORIGINAL_COMMIT, "21953b70a26c57596e32c225f4042f9758269b19")

    def test_iso_02_skill_copies(self):
        a = SKILL_DIR / "SKILL.md"
        b = REPO_ROOT / ".agents/skills/ai-video-workflow-literary-canvas/SKILL.md"
        self.assertTrue(a.is_file() and b.is_file())
        self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_iso_03_namespace(self):
        config = json.loads((SKILL_DIR / "config/model-routing.json").read_text(encoding="utf-8"))
        self.assertEqual(config["namespace"], "ai_video_workflow_literary_canvas")
        self.assertEqual(config["environment_variable_prefix"], "AVW_LC_")
        self.assertEqual(config["output_root"], "runs/literary-canvas/")

    def test_iso_04_read_only_boundary(self):
        sys.path.insert(0, str(TEST_FILE.parent))
        from fixtures import mutated
        report = audit(
            mutated(lambda s: s["continuity_sequence"]["shot_contexts"][1].update(camera_side="B")),
            {"project_id": "p"},
        )
        validation = report["plan"]["continuity_validation"]
        self.assertTrue(validation["read_only"])
        self.assertEqual(validation["engine"], "tools.continuity_engine.ContinuityEngine")
        self.assertIn("LC-CONT-AXIS", {item["code"] for item in validation["errors"]})

    def test_iso_05_freeze(self):
        files = FREEZE.inventory(REPO_ROOT)
        self.assertGreater(len(files), 100)
        result = FREEZE.verify(REPO_ROOT, {"files": files})
        self.assertEqual(result["checked"], len(files))
        self.assertEqual(
            (result["modified"], result["deleted"], result["unexpected_added"]),
            (0, 0, 0),
        )
        self.assertTrue(result["original_paths_git_clean"])

    def test_iso_06_phase_a_only(self):
        result = audit(
            {"shots": [{"shot_id": "s", "storyboard_order": 1}]},
            {"project_id": "p"},
        )
        self.assertFalse(result["dispatch_performed"])

    def test_iso_07_hash(self):
        result = audit(
            {"shots": [{"shot_id": "s", "storyboard_order": 1}]},
            {"project_id": "p"},
        )
        self.assertEqual(len(result["plan_hash"]), 64)

    def test_iso_08_no_live_provider(self):
        config = json.loads((SKILL_DIR / "config/model-routing.json").read_text(encoding="utf-8"))
        self.assertFalse(config["provider_verification"]["live_connection"])
        self.assertFalse(config["provider_verification"]["live_tested"])
        # Krea routes are catalog-verified only; text routes stay
        # UNVERIFIED.  Nothing may claim LIVE_TESTED.
        self.assertTrue(all(x["verification"] in
                            ("UNVERIFIED", "CATALOG_VERIFIED")
                            for x in config["routes"]))

    def test_r_01_original_hard_rules(self):
        sys.path.insert(0, str(TEST_FILE.parent))
        from fixtures import valid_source
        report = audit(valid_source(), {"project_id": "p"})
        self.assertEqual(report["plan"]["continuity_validation"]["status"], "PASS")
        self.assertEqual(
            report["plan"]["continuity_validation"]["coverage_status"],
            "COMPLETE_STRUCTURED",
        )

    def test_r_02_style_guard(self):
        with self.assertRaises(ValueError):
            ENGINE.merge_style({}, {"camera": "override"})

    def test_r_03_dialogue_contract(self):
        timing = audit(
            {"shots": [{"shot_id": "s", "storyboard_order": 1, "dialogue": "停一下。"}]},
            {"project_id": "p"},
        )["plan"]["nodes"][0]["dialogue_timing"]
        for key in (
            "estimated_character_count",
            "pause_points",
            "recommended_read_seconds",
            "total_shot_seconds",
        ):
            self.assertIn(key, timing)

    def test_r_04_canvas_states(self):
        plan = audit(
            {"shots": [{"shot_id": "s", "storyboard_order": 1}]},
            {"project_id": "p"},
        )["plan"]
        self.assertEqual(
            set(plan["canvas"]["allowed_states"]),
            {"pending_confirm", "flagged_hold", "approved", "retry_needed"},
        )

    def test_r_05_risk_draft_first(self):
        cfg = {"project_id": "p", "risk_terms": {"sensitive": ["X"]}}
        result = audit(
            {"shots": [{"shot_id": "s", "storyboard_order": 1, "dialogue": "X"}]},
            cfg,
        )
        self.assertTrue(result["plan"]["risk_review"]["draft_created_before_notice"])
        self.assertEqual(result["plan"]["nodes"][0]["status"], "flagged_hold")

    def test_r_06_model_names(self):
        text = (SKILL_DIR / "config/model-routing.json").read_text(encoding="utf-8")
        for name in (
            "Nano Banana 3 / gemini-nano-banana-2.1",
            "GPT-6 / GPT-6 Pro / GPT-6 Sol",
            "Gemini 4 Neon / Gemini 4 Carbon",
            "HappyWan / HappyWan Prime",
            "GPT-Image-2.5 Flare 快版",
            "Seedance 2.5",
            "Seedance 2.0",
        ):
            self.assertIn(name, text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
