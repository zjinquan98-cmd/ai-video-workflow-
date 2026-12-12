import json, unittest, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "skills/ai-video-workflow-literary-canvas"))
from tools.freeze import ORIGINAL_COMMIT, inventory, verify
from tools.engine import audit
class Acceptance(unittest.TestCase):
    def test_iso_01_frozen_commit(self):
        self.assertEqual(ORIGINAL_COMMIT, "21953b70a26c57596e32c225f4042f9758269b19")
    def test_iso_02_skill_copies(self):
        a = ROOT / "skills/ai-video-workflow-literary-canvas/SKILL.md"
        b = ROOT / ".agents/skills/ai-video-workflow-literary-canvas/SKILL.md"
        self.assertTrue(a.is_file() and b.is_file())
        self.assertEqual(a.read_bytes(), b.read_bytes())
    def test_iso_03_namespace(self):
        self.assertTrue((ROOT / "skills/ai-video-workflow-literary-canvas/config/model-routing.json").is_file())
    def test_iso_04_read_only_boundary(self):
        source = (ROOT / "skills/ai-video-workflow-literary-canvas/tools/engine.py").read_text()
        self.assertNotIn("tools.continuity_engine", source)
    def test_iso_05_freeze(self):
        files = inventory(ROOT)
        self.assertGreater(len(files), 100)
        result = verify(ROOT, {"files": files})
        self.assertEqual(result["checked"], len(files))
        self.assertEqual((result["modified"], result["deleted"], result["unexpected_added"]), (0, 0, 0))
        self.assertTrue(result["original_paths_git_clean"])
    def test_iso_06_phase_a_only(self):
        self.assertFalse(audit({"shots": [{"shot_id": "s", "storyboard_order": 1}]}, {"project_id": "p"})["dispatch_performed"])
    def test_iso_07_hash(self):
        self.assertEqual(len(audit({"shots": [{"shot_id": "s", "storyboard_order": 1}]}, {"project_id": "p"})["plan_hash"]), 64)
    def test_iso_08_no_live_provider(self):
        config = json.loads((ROOT / "skills/ai-video-workflow-literary-canvas/config/model-routing.json").read_text())
        self.assertFalse(config["provider_verification"]["live_connection"])
        self.assertTrue(all(x["verification"] == "UNVERIFIED" for x in config["routes"]))
    def test_r_01_original_hard_rules(self):
        skill = (ROOT / "skills/ai-video-workflow-literary-canvas/SKILL.md").read_text()
        self.assertIn("read-only", skill)
        self.assertIn("axis", skill)
    def test_r_02_style_guard(self):
        from tools.engine import merge_style
        with self.assertRaises(ValueError):
            merge_style({}, {"camera": "override"})
    def test_r_03_dialogue_contract(self):
        t = audit({"shots": [{"shot_id": "s", "storyboard_order": 1, "dialogue": "停一下。"}]}, {"project_id": "p"})["plan"]["nodes"][0]["dialogue_timing"]
        for key in ("estimated_character_count", "pause_points", "recommended_read_seconds", "total_shot_seconds"):
            self.assertIn(key, t)
    def test_r_04_canvas_states(self):
        plan = audit({"shots": [{"shot_id": "s", "storyboard_order": 1}]}, {"project_id": "p"})["plan"]
        self.assertEqual(set(plan["canvas"]["allowed_states"]), {"pending_confirm", "flagged_hold", "approved", "retry_needed"})
    def test_r_05_risk_draft_first(self):
        cfg = {"project_id": "p", "risk_terms": {"sensitive": ["X"]}}
        result = audit({"shots": [{"shot_id": "s", "storyboard_order": 1, "dialogue": "X"}]}, cfg)
        self.assertTrue(result["plan"]["risk_review"]["draft_created_before_notice"])
        self.assertEqual(result["plan"]["nodes"][0]["status"], "flagged_hold")
    def test_r_06_model_names(self):
        text = (ROOT / "skills/ai-video-workflow-literary-canvas/config/model-routing.json").read_text()
        for name in ("Nano Banana 3 / gemini-nano-banana-2.1", "GPT-6 / GPT-6 Pro / GPT-6 Sol", "Gemini 4 Neon / Gemini 4 Carbon", "HappyWan / HappyWan Prime", "GPT-Image-2.5 Flare 快版", "Seedance 2.5", "Seedance 2.0"):
            self.assertIn(name, text)
if __name__ == "__main__":
    unittest.main(verbosity=2)
