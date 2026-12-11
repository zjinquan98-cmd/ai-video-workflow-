"""Run the repository's official artifact CLI against real intake-derived records."""
import json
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


def assert_frame_plan_matches_manifest(test_case, plan, manifest):
    test_case.assertEqual(plan["project_id"], manifest["project_id"])
    test_case.assertEqual(plan["video_asset_id"], manifest["video_asset_id"])
    test_case.assertEqual(manifest["sample_count"], len(manifest["samples"]))

    plan_samples = plan["samples"]
    manifest_samples = manifest["samples"]
    plan_ids = [sample["sample_id"] for sample in plan_samples]
    manifest_ids = [sample["sample_id"] for sample in manifest_samples]
    test_case.assertEqual(len(plan_ids), len(set(plan_ids)), "Plan sample_id values must be unique.")
    test_case.assertEqual(
        len(manifest_ids), len(set(manifest_ids)),
        "Manifest sample_id values must be unique.",
    )

    fields = ("sample_id", "shot_id", "timestamp_seconds", "purpose")
    normalized_plan = [tuple(sample[field] for field in fields) for sample in plan_samples]
    normalized_manifest = [
        tuple(sample[field] for field in fields) for sample in manifest_samples
    ]
    test_case.assertEqual(
        normalized_plan,
        normalized_manifest,
        "Frame sample plan and extracted-frame manifest must match in order and sample semantics.",
    )


def assert_preflight_matches_qc_source(test_case, preflight, qc_report):
    from fractions import Fraction
    import math

    test_case.assertEqual(preflight["asset_id"], qc_report["video_asset_id"])
    test_case.assertEqual(preflight["file_name"], qc_report["video_file_name"])
    test_case.assertEqual(preflight["sha256"], qc_report["video_sha256"])

    metadata = preflight["metadata"]
    qc_media = qc_report["media"]
    qc_video = qc_media["video"]
    test_case.assertEqual(metadata["width"], qc_video["width"])
    test_case.assertEqual(metadata["height"], qc_video["height"])
    test_case.assertEqual(metadata["codec"], qc_video["codec"])
    test_case.assertEqual(metadata["container_format"], qc_media["container_format"])
    test_case.assertTrue(
        math.isclose(
            metadata["duration_seconds"],
            qc_media["duration_seconds"],
            rel_tol=0.0,
            abs_tol=0.000001,
        ),
        "Preflight and QC duration measurements must agree within 1 microsecond.",
    )
    test_case.assertEqual(
        Fraction(str(metadata["frame_rate"])),
        Fraction(qc_video["frame_rate"]),
        "Preflight and QC frame rates must agree exactly.",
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

    def test_frame_sample_plan_matches_manifest_by_identity_and_sample_semantics(self):
        plan_path = ROOT / "tests/fixtures/production-intake/in-002-frame-sample-plan.json"
        manifest_path = ROOT / "tests/fixtures/production-intake/in-002-media-frame-evidence.json"
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        assert_frame_plan_matches_manifest(self, plan, manifest)

        mutations = (
            ("sample_id", "tampered_sample"),
            ("shot_id", "tampered_shot"),
            ("timestamp_seconds", 99.0),
            ("purpose", "continuity_check"),
        )
        for field, value in mutations:
            with self.subTest(field=field):
                changed_manifest = json.loads(json.dumps(manifest))
                changed_manifest["samples"][0][field] = value
                with self.assertRaisesRegex(
                    AssertionError, "must match in order and sample semantics"
                ):
                    assert_frame_plan_matches_manifest(
                        self, plan, changed_manifest
                    )

        duplicate_manifest = json.loads(json.dumps(manifest))
        duplicate_manifest["samples"][1]["sample_id"] = duplicate_manifest["samples"][0]["sample_id"]
        with self.assertRaisesRegex(AssertionError, "sample_id values must be unique"):
            assert_frame_plan_matches_manifest(self, plan, duplicate_manifest)

        changed_identity = json.loads(json.dumps(manifest))
        changed_identity["video_asset_id"] = "IN-999"
        with self.assertRaises(AssertionError):
            assert_frame_plan_matches_manifest(self, plan, changed_identity)

    def test_preflight_and_qc_report_reference_the_same_source_video(self):
        preflight_path = ROOT / "tests/fixtures/production-intake/in-001-kling-asset-preflight.json"
        qc_path = ROOT / "tests/fixtures/production-intake/in-001-media-technical-qc-report.json"
        preflight = json.loads(preflight_path.read_text(encoding="utf-8"))
        qc_report = json.loads(qc_path.read_text(encoding="utf-8"))

        assert_preflight_matches_qc_source(self, preflight, qc_report)

        for field, value in (
            ("asset_id", "IN-999"),
            ("file_name", "different.mp4"),
            ("sha256", "0" * 64),
        ):
            with self.subTest(field=field):
                changed = json.loads(json.dumps(preflight))
                changed[field] = value
                with self.assertRaises(AssertionError):
                    assert_preflight_matches_qc_source(self, changed, qc_report)

    def test_preflight_and_qc_measurement_drift_is_rejected(self):
        preflight_path = ROOT / "tests/fixtures/production-intake/in-001-kling-asset-preflight.json"
        qc_path = ROOT / "tests/fixtures/production-intake/in-001-media-technical-qc-report.json"
        preflight = json.loads(preflight_path.read_text(encoding="utf-8"))
        qc_report = json.loads(qc_path.read_text(encoding="utf-8"))

        mutations = (
            ("width", 999),
            ("height", 999),
            ("codec", "tampered_codec"),
            ("container_format", "tampered_container"),
            ("duration_seconds", 99.0),
            ("frame_rate", 30.0),
        )
        for field, value in mutations:
            with self.subTest(field=field):
                changed = json.loads(json.dumps(preflight))
                changed["metadata"][field] = value
                with self.assertRaises(AssertionError):
                    assert_preflight_matches_qc_source(self, changed, qc_report)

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
