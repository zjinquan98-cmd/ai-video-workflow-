"""Failure-injection tests for production-intake publication rollback."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from tools.import_production_intake_fixtures import publish_staged_outputs


class ProductionIntakeImporterTransactionTests(unittest.TestCase):
    def _staged(self, root: Path):
        stage = root / "stage"
        stage.mkdir()
        fixture = stage / "fixture"
        fixture.mkdir()
        (fixture / "record.json").write_text('{"ok":true}', encoding="utf-8")
        manifest = stage / "manifest.json"
        manifest.write_text('{"manifest":true}', encoding="utf-8")
        test = stage / "test.py"
        test.write_text("# generated test\\n", encoding="utf-8")
        return fixture, manifest, test

    def _destinations(self, root: Path):
        repo = root / "repo"
        repo.mkdir()
        return (
            repo / "tests/fixtures/production-intake/full-inventory",
            repo / "tests/fixtures/production-intake/full-inventory-manifest.json",
            repo / "tests/integration/test_full_production_intake_inventory.py",
        )

    def test_failure_after_each_publish_step_rolls_back_every_output(self):
        for fail_label in ("fixture_directory", "manifest", "ci_test"):
            with self.subTest(failpoint=fail_label), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                staged = self._staged(root)
                destinations = self._destinations(root)

                def failpoint(label):
                    if label == fail_label:
                        raise RuntimeError(f"injected failure after {label}")

                with self.assertRaisesRegex(RuntimeError, "injected failure"):
                    publish_staged_outputs(*staged, *destinations, failpoint=failpoint)

                for destination in destinations:
                    self.assertFalse(destination.exists(), f"partial output remains: {destination}")
                    self.assertFalse(destination.is_symlink(), f"partial symlink remains: {destination}")

    def test_success_publishes_all_three_outputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staged = self._staged(root)
            destinations = self._destinations(root)
            publish_staged_outputs(*staged, *destinations)
            self.assertEqual((destinations[0] / "record.json").read_text(encoding="utf-8"), '{"ok":true}')
            self.assertEqual(destinations[1].read_text(encoding="utf-8"), '{"manifest":true}')
            self.assertEqual(destinations[2].read_text(encoding="utf-8"), "# generated test\\n")

    def test_existing_destination_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staged = self._staged(root)
            destinations = self._destinations(root)
            destinations[1].parent.mkdir(parents=True, exist_ok=True)
            destinations[1].write_text("keep-me", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                publish_staged_outputs(*staged, *destinations)
            self.assertEqual(destinations[1].read_text(encoding="utf-8"), "keep-me")
            self.assertFalse(destinations[0].exists())
            self.assertFalse(destinations[2].exists())


if __name__ == "__main__":
    unittest.main()
