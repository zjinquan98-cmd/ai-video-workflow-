"""Run the repository's official artifact CLI against real intake-derived records."""
from pathlib import Path
import subprocess
import sys
import tempfile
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


def assert_fixture_directory_inventory(test_case, fixture_directory, declared_paths):
    test_case.assertFalse(
        fixture_directory.is_symlink(),
        "The production-intake fixture directory must not be a symlink.",
    )
    actual_entries = set(fixture_directory.iterdir())
    for path in declared_paths | actual_entries:
        test_case.assertFalse(
            path.is_symlink(),
            f"Production-intake fixture paths must not be symlinks: {path}",
        )
    for path in actual_entries:
        test_case.assertTrue(
            path.is_file(),
            f"Production-intake fixture entries must be regular files: {path}",
        )
        test_case.assertEqual(
            path.suffix,
            ".json",
            f"Production-intake fixture entries must be JSON files: {path}",
        )
    test_case.assertEqual(
        actual_entries,
        declared_paths,
        "The production-intake fixture directory must contain exactly the "
        "declared JSON files and no unlisted entries.",
    )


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

    def test_fixture_directory_contains_only_declared_json_records(self):
        fixture_directory = ROOT / "tests/fixtures/production-intake"
        declared_paths = {
            ROOT / relative_path
            for _, relative_path in FIXTURES
        }
        assert_fixture_directory_inventory(self, fixture_directory, declared_paths)

    def test_fixture_inventory_rejects_unlisted_and_missing_json_files(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            fixture_directory = Path(temporary_directory) / "fixtures"
            fixture_directory.mkdir()
            declared = fixture_directory / "declared.json"
            declared.write_text("{}", encoding="utf-8")
            extra = fixture_directory / "unlisted.json"
            extra.write_text("{}", encoding="utf-8")

            with self.assertRaisesRegex(AssertionError, "exactly the declared JSON files"):
                assert_fixture_directory_inventory(
                    self, fixture_directory, {declared}
                )

            extra.unlink()
            declared.unlink()
            directory_entry = fixture_directory / "directory.json"
            directory_entry.mkdir()
            with self.assertRaisesRegex(AssertionError, "must be regular files"):
                assert_fixture_directory_inventory(
                    self, fixture_directory, set()
                )
            directory_entry.rmdir()
            nested_directory = fixture_directory / "nested"
            nested_directory.mkdir()
            (nested_directory / "hidden.json").write_text(
                "{}", encoding="utf-8"
            )
            with self.assertRaisesRegex(
                AssertionError, "must be regular files"
            ):
                assert_fixture_directory_inventory(
                    self, fixture_directory, set()
                )
            (nested_directory / "hidden.json").unlink()
            nested_directory.rmdir()
            missing = fixture_directory / "missing.json"
            with self.assertRaisesRegex(AssertionError, "exactly the declared JSON files"):
                assert_fixture_directory_inventory(
                    self, fixture_directory, {missing}
                )

    def test_fixture_inventory_rejects_symlinked_files_and_directories(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_root = Path(temporary_directory)
            fixture_directory = temporary_root / "fixtures"
            fixture_directory.mkdir()
            target = temporary_root / "target.json"
            target.write_text("{}", encoding="utf-8")
            linked_file = fixture_directory / "unlisted.json"
            linked_file.symlink_to(target)
            with self.assertRaisesRegex(AssertionError, "must not be symlinks"):
                assert_fixture_directory_inventory(self, fixture_directory, set())
            linked_file.unlink()

            linked_directory = temporary_root / "linked-fixtures"
            linked_directory.symlink_to(fixture_directory, target_is_directory=True)
            with self.assertRaisesRegex(AssertionError, "directory must not be a symlink"):
                assert_fixture_directory_inventory(self, linked_directory, set())

    def test_cli_reports_invalid_json_and_schema_errors_without_tracebacks(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            temporary_root = Path(temporary_directory)
            invalid_json = temporary_root / "invalid.json"
            invalid_json.write_text("{not valid JSON", encoding="utf-8")
            invalid_root = temporary_root / "invalid-root.json"
            invalid_root.write_text("[]", encoding="utf-8")
            missing_file = temporary_root / "missing.json"

            cases = (
                (invalid_json, 2, "ERROR:"),
                (invalid_root, 1, "FAIL:"),
                (missing_file, 2, "ERROR:"),
                (temporary_root, 2, "ERROR:"),  # Directory passed as an input file.
            )
            for input_path, expected_returncode, expected_output in cases:
                with self.subTest(input=input_path.name):
                    result = subprocess.run(
                        [
                            sys.executable,
                            "-m",
                            "tools.validate_artifact",
                            "--schema",
                            "frame_sample_plan",
                            "--input",
                            str(input_path),
                        ],
                        cwd=ROOT,
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(
                        result.returncode,
                        expected_returncode,
                        msg=f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}",
                    )
                    combined_output = result.stdout + result.stderr
                    self.assertIn(expected_output, combined_output)
                    self.assertNotIn("Traceback", combined_output)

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
                    msg=f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}",
                )
                self.assertIn("PASS:", result.stdout)


if __name__ == "__main__":
    unittest.main()
