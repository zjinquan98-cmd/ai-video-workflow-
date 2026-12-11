"""Run the repository's official artifact CLI against real intake-derived records."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = (
    ("kling_asset_preflight", "tests/fixtures/production-intake/in-001-kling-asset-preflight.json"),
    ("media_technical_qc_report", "tests/fixtures/production-intake/in-001-media-technical-qc-report.json"),
    ("media_frame_evidence", "tests/fixtures/production-intake/in-002-media-frame-evidence.json"),
    ("frame_sample_plan", "tests/fixtures/production-intake/in-002-frame-sample-plan.json"),
    ("clip_prefix_similarity_report", "tests/fixtures/production-intake/in-003-in-009-prefix-similarity.json"),
    ("clip_prefix_similarity_report", "tests/fixtures/production-intake/in-003-in-010-prefix-similarity.json"),
)
CORE_FIXTURE_COUNT = 4
CORE_SCHEMAS = {
    "kling_asset_preflight",
    "media_technical_qc_report",
    "media_frame_evidence",
    "frame_sample_plan",
}


class ProductionIntakeArtifactCliTests(unittest.TestCase):
    def test_fixture_inventory_preserves_declared_core_coverage(self):
        core_fixtures = [
            (schema, path)
            for schema, path in FIXTURES
            if schema in CORE_SCHEMAS
        ]
        self.assertEqual(
            len(core_fixtures),
            CORE_FIXTURE_COUNT,
            "Core production-intake CLI coverage must not silently shrink.",
        )
        self.assertEqual({schema for schema, _ in core_fixtures}, CORE_SCHEMAS)
        for _, relative_path in FIXTURES:
            self.assertTrue(
                (ROOT / relative_path).is_file(),
                f"Declared CLI fixture is missing: {relative_path}",
            )

    def test_real_intake_records_pass_official_validate_artifact_cli(self):
        for schema, relative_path in FIXTURES:
            with self.subTest(schema=schema, artifact=relative_path):
                result = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "tools.validate_artifact",
                        "--schema",
                        schema,
                        "--input",
                        str(ROOT / relative_path),
                    ],
                    cwd=ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(
                    result.returncode,
                    0,
                    msg=f"stdout:\\n{result.stdout}\\nstderr:\\n{result.stderr}",
                )
                self.assertIn("PASS:", result.stdout)


if __name__ == "__main__":
    unittest.main()
