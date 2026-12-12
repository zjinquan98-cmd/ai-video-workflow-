import importlib.util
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
        self.assertEqual(x["estimated_character_count"], 10)
        self.assertEqual(len(x["pause_points"]), 2)

    def test_protected_style(self):
        with self.assertRaises(ValueError):
            merge_style({}, {"camera_path": "x"})

    def test_canvas(self):
        n = audit(SRC, CFG)["plan"]["nodes"][0]
        self.assertIn("active_candidate", n)
        self.assertIn("history_versions", n)
        self.assertEqual(n["status"], "pending_confirm")

    def test_duplicate_order(self):
        src = {"shots": [
            {"shot_id": "a", "storyboard_order": 1},
            {"shot_id": "b", "storyboard_order": 1},
        ]}
        with self.assertRaises(ValueError):
            audit(src, CFG)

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

    def test_exact_confirmation(self):
        r = audit(SRC, CFG)
        q = dispatch(r, "确认执行阶段B", r["plan_hash"])
        self.assertFalse(q["provider_submission_enabled"])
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
