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


CANVAS = load("canvas")
ENGINE = load("engine")


def node(shot_id, order, group="SG-001", status="pending_confirm", **kw):
    base = {
        "shot_id": shot_id, "storyboard_order": order,
        "episode_id": "EP-001", "scene_id": "SC-001",
        "shot_group_id": group, "status": status,
        "character_anchor_ids": ["CHAR-001"],
        "scene_anchor_id": "SCENE-001",
        "keyframe_anchor_id": f"{shot_id}-KF",
        "active_candidate": {"visual_prompt": "x"},
        "active_version_id": "v1", "history_versions": [],
        "anchor_refs": [{"anchor_id": "CHAR-001", "delta": "unchanged"}],
    }
    base.update(kw)
    return base


class CanvasTests(unittest.TestCase):
    def test_group_tree_and_default_focus_expansion(self):
        nodes = [node("S1", 1, "SG-001"), node("S2", 2, "SG-001"),
                 node("S3", 3, "SG-002")]
        canvas = CANVAS.validate_canvas({}, nodes, focus_group_id="SG-002")
        self.assertEqual(canvas["status"], "PASS")
        self.assertEqual(
            canvas["group_tree"]["EP-001"]["SC-001"]["SG-001"]["node_ids"],
            ["S1", "S2"])
        view = canvas["view_state"]
        self.assertEqual(view["expanded_groups"], ["SG-002"])
        self.assertEqual(view["collapsed_groups"], ["SG-001"])
        self.assertEqual(view["focus_group_id"], "SG-002")

    def test_collapse_approved_keeps_focus_and_expansion(self):
        nodes = [node("S1", 1, status="approved"), node("S2", 2)]
        view = CANVAS.default_view_state(nodes, focus_node_id="S2")
        collapsed = CANVAS.collapse_approved(nodes, view)
        self.assertEqual(collapsed["collapsed_approved_node_ids"], ["S1"])
        self.assertEqual(collapsed["focus_node_id"], "S2")
        self.assertEqual(collapsed["expanded_groups"], view["expanded_groups"])

    def test_promote_candidate_preserves_history(self):
        original = node("S1", 1, status="approved",
                        confirmation_hash="abc")
        updated = CANVAS.promote_candidate(
            original, {"visual_prompt": "y"}, "v2")
        self.assertEqual(updated["active_version_id"], "v2")
        self.assertEqual(updated["history_versions"][0]["version_id"], "v1")
        self.assertEqual(
            updated["history_versions"][0]["candidate"]["visual_prompt"], "x")
        # Approved node changed -> back to pending, confirmation invalidated.
        self.assertEqual(updated["status"], "pending_confirm")
        self.assertIsNone(updated["confirmation_hash"])
        self.assertTrue(updated["confirmation_invalidated"])
        with self.assertRaises(ValueError):
            CANVAS.promote_candidate(updated, {}, "v1")

    def test_state_machine_guards(self):
        held = node("S1", 1, status="flagged_hold")
        with self.assertRaises(ValueError):
            CANVAS.transition(held, "pending_confirm")
        with self.assertRaises(ValueError):
            CANVAS.transition(held, "approved",
                              {"rewrite_completed": True, "reaudit_passed": True})
        freed = CANVAS.transition(
            held, "pending_confirm",
            {"rewrite_completed": True, "reaudit_passed": True})
        self.assertEqual(freed["status"], "pending_confirm")
        approved = node("S1", 1, status="approved")
        with self.assertRaises(ValueError):
            CANVAS.transition(approved, "pending_confirm")
        changed = CANVAS.modify_node(approved, {"note": "edit"})
        self.assertEqual(changed["status"], "pending_confirm")
        invalid = CANVAS.modify_node(approved, {"note": "edit"}, invalid=True)
        self.assertEqual(invalid["status"], "retry_needed")
        with self.assertRaises(ValueError):
            CANVAS.transition(node("S1", 1), "bogus_state")

    def test_anchor_orphan_cycle_cross_episode_and_type_conflict(self):
        orphan = CANVAS.validate_canvas(
            {}, [node("S1", 1, anchor_refs=[{"anchor_id": "NOPE", "delta": "x"}])])
        self.assertIn("ANCHOR_ORPHAN_REFERENCE",
                      {i["code"] for i in orphan["issues"]})

        source = {"anchors": [
            {"anchor_id": "A", "type": "asset", "depends_on": ["B"]},
            {"anchor_id": "B", "type": "asset", "depends_on": ["A"]},
            {"anchor_id": "EP2-ONLY", "type": "asset", "episode_id": "EP-002"},
        ]}
        cyclic = CANVAS.validate_canvas(source, [node(
            "S1", 1, anchor_refs=[{"anchor_id": "EP2-ONLY", "delta": "x"}])])
        codes = {i["code"] for i in cyclic["issues"]}
        self.assertIn("ANCHOR_CYCLE", codes)
        self.assertIn("ANCHOR_CROSS_EPISODE", codes)

        conflict = CANVAS.validate_canvas({}, [
            node("S1", 1, scene_anchor_id="CHAR-001")])
        self.assertIn("ANCHOR_TYPE_CONFLICT",
                      {i["code"] for i in conflict["issues"]})

    def test_order_gap_duplicate_and_cross_group_conflict(self):
        gap = CANVAS.validate_order([node("S1", 1), node("S3", 3)])
        self.assertIn("ORDER_GAP", {i["code"] for i in gap["issues"]})
        dup = CANVAS.validate_order([node("S1", 1), node("S2", 1)])
        self.assertIn("ORDER_DUPLICATE", {i["code"] for i in dup["issues"]})
        interleaved = CANVAS.validate_order([
            node("S1", 1, "SG-001"), node("S2", 2, "SG-002"),
            node("S3", 3, "SG-001")])
        self.assertIn("ORDER_CROSS_GROUP_CONFLICT",
                      {i["code"] for i in interleaved["issues"]})

    def test_queue_consistency(self):
        nodes = [node("S1", 1), node("S2", 2, status="flagged_hold")]
        bad = CANVAS.validate_queue(nodes, [
            {"shot_id": "S1", "storyboard_order": 1, "status": "approved"},
            {"shot_id": "S2", "storyboard_order": 2, "status": "approved"},
        ])
        self.assertEqual(bad["status"], "FAIL")
        missing = CANVAS.validate_queue(nodes, [
            {"shot_id": "S1", "storyboard_order": 1, "status": "approved"}])
        self.assertEqual(missing["status"], "FAIL")

    def test_engine_audit_canvas_and_dispatch_queue(self):
        report = ENGINE.audit(valid_source(), {"project_id": "p"})
        canvas = report["plan"]["canvas"]
        self.assertEqual(canvas["status"], "PASS")
        self.assertEqual(canvas["view_state"]["expanded_groups"], ["SG-001"])
        queue = ENGINE.dispatch(
            report, "确认执行阶段B", report["plan_hash"],
            current_routing=report["audit_inputs"]["routing"],
        )
        self.assertEqual(queue["queue_validation"]["status"], "PASS")
        self.assertEqual(queue["jobs"][0]["scene_anchor_id"], "SCENE-001")

    def test_engine_dispatch_blocked_by_canvas_failure(self):
        source = valid_source()
        source["shots"][0]["anchor_refs"] = [{"anchor_id": "MISSING", "delta": "x"}]
        report = ENGINE.audit(source, {"project_id": "p"})
        self.assertEqual(report["plan"]["canvas"]["status"], "FAIL")
        with self.assertRaises(PermissionError):
            ENGINE.dispatch(
                report, "确认执行阶段B", report["plan_hash"],
                current_routing=report["audit_inputs"]["routing"],
            )


if __name__ == "__main__":
    unittest.main()
