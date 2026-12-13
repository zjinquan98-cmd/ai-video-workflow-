import importlib.util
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


STYLE = load("style")
ENGINE = load("engine")


def custom_skill(skill_id, **overrides):
    skill = {
        "id": skill_id, "version": "2.0.0", "scope": "test",
        "aesthetic": f"{skill_id} aesthetic",
        "color_lighting": f"{skill_id} light",
        "negative_space": "留白",
        "emotional_register": "克制",
        "prompt_template": "{subject}",
        "forbidden_expressions": [],
        "conflict_policy": "downgrade style",
    }
    skill.update(overrides)
    return skill


class StyleTests(unittest.TestCase):
    def test_default_registry_loads_and_validates(self):
        registry = STYLE.build_registry({})
        self.assertIn("literary-realism", registry)
        for skill in registry.values():
            for field in STYLE.REQUIRED_SKILL_FIELDS:
                self.assertTrue(skill[field], (skill["id"], field))

    def test_invalid_skill_missing_fields_rejected(self):
        with self.assertRaises(ValueError):
            STYLE.validate_style_skill({"id": "x"})

    def test_layer_priority_and_provenance(self):
        cfg = {
            "style_registry": {"skills": [
                custom_skill("proj"), custom_skill("epi"),
                custom_skill("scene"), custom_skill("group"),
            ]},
            "style_mounts": {"project": "proj", "episode": "epi"},
        }
        source = {
            "scene_styles": {"SC-001": "scene"},
            "shot_group_styles": {"SG-001": "group"},
        }
        shot = {"scene_id": "SC-001", "shot_group_id": "SG-001",
                "style_overrides": {"aesthetic": "shot inline"}}
        result = STYLE.resolve_style(cfg, source, shot)
        self.assertEqual(result["profile"]["aesthetic"], "shot inline")
        self.assertEqual(result["profile"]["color_lighting"], "group light")
        prov = {p["field_path"]: p for p in result["provenance"]}
        self.assertEqual(prov["aesthetic"]["layer"], "shot")
        self.assertEqual(prov["color_lighting"]["skill_id"], "group")
        self.assertEqual(prov["color_lighting"]["overrides"]["skill_id"], "scene")
        self.assertEqual(
            [m["layer"] for m in result["mounts"]],
            ["project", "episode", "scene", "shot_group"],
        )

    def test_inline_same_layer_beats_mount_but_not_higher_layer(self):
        # Documented rule: inline at the same layer is more specific and
        # wins there; a higher layer still wins over both.
        cfg = {"style_registry": {"skills": [custom_skill("group"),
                                             custom_skill("epi")]}}
        source = {"shot_group_styles": {
            "SG-001": {"skill_id": "group",
                       "overrides": {"aesthetic": "group inline"}}}}
        shot = {"scene_id": "SC-001", "shot_group_id": "SG-001"}
        result = STYLE.resolve_style(cfg, source, shot)
        self.assertEqual(result["profile"]["aesthetic"], "group inline")
        shot["style_overrides"] = {"aesthetic": "shot wins"}
        result = STYLE.resolve_style(cfg, source, shot)
        self.assertEqual(result["profile"]["aesthetic"], "shot wins")

    def test_nested_and_alias_protected_fields_rejected(self):
        for bad in (
            {"nested": {"camera_path": "x"}},
            {"look": [{"eye-line": "left"}]},
            {"deep": {"propOwner": "C02"}},
            {"storyboard-order": 9},
            {"wardrobe": {"outfit_id": "X"}},
            {"focalLengthMm": 85},
        ):
            with self.assertRaises(ValueError, msg=str(bad)):
                STYLE.resolve_style({}, {}, {"style_overrides": bad})

    def test_protected_in_mounted_skill_rejected(self):
        cfg = {"style_registry": {"skills": [
            custom_skill("bad", aesthetic={"axis_line": "flip"})]},
            "style_mounts": {"project": "bad"}}
        with self.assertRaises(ValueError):
            STYLE.resolve_style(cfg, {}, {})

    def test_unknown_mount_rejected(self):
        with self.assertRaises(ValueError):
            STYLE.resolve_style({"style_mounts": {"project": "nope"}}, {}, {})

    def test_timing_conflict_downgraded_not_applied(self):
        shot = {"style_overrides": {"duration_seconds": 99,
                                    "characters_per_minute": 300,
                                    "aesthetic": "ok"}}
        result = STYLE.resolve_style({}, {}, shot,
                                     timing={"total_shot_seconds": 6})
        self.assertNotIn("duration_seconds", result["profile"])
        self.assertNotIn("characters_per_minute", result["profile"])
        self.assertEqual(
            result["profile"]["_timing_authority"]["total_shot_seconds"], 6)
        self.assertEqual(
            {c["type"] for c in result["conflicts"]},
            {"timing_conflict_downgrade"})

    def test_forbidden_expression_downgraded(self):
        cfg = {"style_registry": {"skills": [
            custom_skill("s", forbidden_expressions=["绝美"])]},
            "style_mounts": {"project": "s"}}
        shot = {"style_overrides": {"aesthetic": "绝美画面"}}
        result = STYLE.resolve_style(cfg, {}, shot)
        self.assertNotIn("绝美", result["profile"]["aesthetic"])
        self.assertTrue(any(
            c["type"] == "forbidden_expression_downgrade"
            for c in result["conflicts"]))

    def test_engine_audit_carries_style_provenance(self):
        source = valid_source()
        source["scene_styles"] = {"SC-001": "cold-present"}
        report = ENGINE.audit(source, {"project_id": "p",
                                       "style_mounts": {"project": "literary-realism"}})
        node = report["plan"]["nodes"][0]
        self.assertEqual(
            [m["skill_id"] for m in node["style_mounts"]],
            ["literary-realism", "cold-present"])
        self.assertTrue(node["style_provenance"])
        self.assertIn("冷蓝", node["style_profile"]["color_lighting"])


if __name__ == "__main__":
    unittest.main()
