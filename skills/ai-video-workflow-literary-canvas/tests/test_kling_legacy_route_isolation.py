"""Architecture guard: Literary Canvas Kling paid execution must stay on its dedicated gate.

This is deliberately a scoped guard. The frozen legacy adapter/router remain available
to the original workflow, but Literary Canvas runtime code must never call them as a
paid-submission shortcut.
"""
from pathlib import Path
import unittest


SKILL_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = SKILL_ROOT / "tools"


class KlingLegacyRouteIsolationTests(unittest.TestCase):
    def test_literary_canvas_runtime_does_not_import_legacy_paid_entrypoints(self):
        forbidden_markers = (
            "tools.video_generation_router",
            "tools.video_task_worker",
            "from adapters.kling_video import submit_video",
            "adapters.kling_video.submit_video",
            "allow_live_submit",
            "--allow-live-submit",
        )
        runtime_files = sorted(TOOLS_DIR.glob("*.py"))
        self.assertTrue(runtime_files, "Literary Canvas runtime tools must exist")

        violations = []
        for path in runtime_files:
            source = path.read_text(encoding="utf-8")
            for marker in forbidden_markers:
                if marker in source:
                    violations.append(f"{path.name}: {marker}")

        self.assertEqual(
            violations,
            [],
            "Literary Canvas must not reach the legacy direct paid-submit path",
        )

    def test_paid_gate_uses_frozen_adapter_only_as_transport_not_submit_shortcut(self):
        gate_source = (TOOLS_DIR / "kling_paid_gate.py").read_text(encoding="utf-8")
        cli_source = (TOOLS_DIR / "kling_paid_gate_cli.py").read_text(encoding="utf-8")
        skill_text = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")

        # Reuse the frozen adapter's authenticated HTTP primitives, but never its
        # public submit_video() opt-in, which is the legacy bypass being isolated.
        self.assertIn('ROOT / "adapters" / "kling_video.py"', gate_source)
        self.assertIn("ADAPTER._request(", gate_source)
        self.assertNotIn("ADAPTER.submit_video(", gate_source)
        self.assertIn("kling_paid_gate.py", cli_source)
        self.assertIn("never use that path for Literary Canvas", skill_text)


if __name__ == "__main__":
    unittest.main()
