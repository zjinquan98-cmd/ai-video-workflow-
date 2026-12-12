"""Failure-injection tests for production-intake publication rollback."""
from __future__ import annotations

import hashlib
import json
import os
import stat
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path

from tools.import_production_intake_fixtures import CI_TEST_SOURCE, EXPECTED_COUNTS, EXPECTED_MANIFEST_SHA256, EXPECTED_IMPORTED_MANIFEST_SHA256, FIXTURE_REL, MANIFEST_REL, TEST_REL, _open_regular_file_nofollow, _render_ci_test_source, import_package, publish_staged_outputs, verify_package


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

    def _verify_synthetic(self, archive: Path, manifest_path: Path):
        digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        return verify_package(archive, manifest_path, expected_manifest_sha256=digest)

    def _synthetic_package(self, root: Path, symlink_first: bool = False, duplicate_first: bool = False, special_first: bool = False, asset_prefix: str = ""):
        archive = root / "records.zip"
        records = []
        with zipfile.ZipFile(archive, "w") as zf:
            for schema, count in EXPECTED_COUNTS.items():
                for index in range(count):
                    asset_id = f"{asset_prefix}{schema}-{index:02d}"
                    name = f"{schema}/{asset_id}.json"
                    identity_field = "asset_id" if schema == "kling_asset_preflight" else "video_asset_id"
                    raw = json.dumps({identity_field: asset_id}).encode("utf-8")
                    info = zipfile.ZipInfo(name)
                    if symlink_first and not records:
                        info.create_system = 3
                        info.external_attr = (stat.S_IFLNK | 0o777) << 16
                    if special_first and not records:
                        info.create_system = 3
                        info.external_attr = (stat.S_IFIFO | 0o600) << 16
                    zf.writestr(info, raw)
                    if duplicate_first and not records:
                        zf.writestr(info, raw)
                    records.append({
                        "archive_path": name,
                        "bytes": len(raw),
                        "sha256": hashlib.sha256(raw).hexdigest(),
                        "schema": schema,
                        "asset_id": asset_id,
                    })
        manifest = {
            "archive": {
                "bytes": archive.stat().st_size,
                "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
                "entry_count": 37,
            },
            "records": {
                "total": 37,
                "by_schema": EXPECTED_COUNTS,
                "files": records,
            },
        }
        manifest_path = root / "manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        return archive, manifest_path, manifest

    def test_generated_ci_uses_pinned_descriptor_reads_and_walks_for_fixtures(self):
        self.assertIn(
            "from tools.evidence_snapshot import open_directory_nofollow, read_file_at, read_file_snapshot",
            CI_TEST_SOURCE,
        )
        self.assertIn("read_file_snapshot(MANIFEST, max_bytes=1024 * 1024)", CI_TEST_SOURCE)
        self.assertIn("cls.fixture_root_fd = open_directory_nofollow(FIXTURE_ROOT)", CI_TEST_SOURCE)
        self.assertIn("read_file_at(cls.fixture_root_fd, rel, max_bytes=expected_bytes)", CI_TEST_SOURCE)
        self.assertIn('read_file_at(self.fixture_root_fd, rel, max_bytes=record["bytes"])', CI_TEST_SOURCE)
        self.assertIn("os.fwalk(", CI_TEST_SOURCE)
        self.assertIn("dir_fd=self.fixture_root_fd", CI_TEST_SOURCE)
        self.assertNotIn("os.walk(", CI_TEST_SOURCE)
        self.assertNotIn(".read_bytes()", CI_TEST_SOURCE)

    def test_generated_ci_test_module_compiles(self):
        compile(CI_TEST_SOURCE, "<generated-production-intake-ci-test>", "exec")

    def test_generated_ci_pins_staged_manifest_digest_before_json_parse(self):
        raw = b'{"trusted":true}\\n'
        rendered = _render_ci_test_source(raw)
        expected = hashlib.sha256(raw).hexdigest()
        self.assertIn(f'EXPECTED_IMPORTED_MANIFEST_SHA256 = "{expected}"', rendered)
        digest_check = "actual_manifest_hash = hashlib.sha256(manifest_raw).hexdigest()"
        manifest_parse = "cls.manifest = json.loads(manifest_raw)"
        self.assertIn(digest_check, rendered)
        self.assertIn("Imported manifest SHA-256 mismatch", rendered)
        self.assertLess(rendered.index(digest_check), rendered.index(manifest_parse))

    def test_generated_ci_rejects_manifest_tampering_before_json_parse(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "tests/integration").mkdir(parents=True)
            (root / "tests/fixtures/production-intake/full-inventory").mkdir(parents=True)
            manifest = root / "tests/fixtures/production-intake/full-inventory-manifest.json"
            original = b'{"records":{"files":[]}}'
            manifest.write_bytes(original)
            rendered = _render_ci_test_source(original)
            namespace = {"__file__": str(root / "tests/integration/generated.py")}
            exec(compile(rendered, "<generated-intake-ci>", "exec"), namespace)
            manifest.write_text('{"records":{"files":[],"tampered":true}}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Imported manifest SHA-256 mismatch"):
                namespace["FullProductionIntakeInventoryTests"].setUpClass()

    def test_generated_ci_rejects_manifest_paths_before_file_access(self):
        type_guard = 'if not isinstance(rel, str) or not rel:'
        path_parse = 'pure = PurePosixPath(rel)'
        filesystem_access = 'path = root.joinpath(*pure.parts)'
        raw_read = 'raw = read_file_at(cls.fixture_root_fd, rel, max_bytes=expected_bytes)'
        digest_check = 'actual_digest = hashlib.sha256(raw).hexdigest()'
        json_parse = 'payload = json.loads(raw)'
        self.assertIn(type_guard, CI_TEST_SOURCE)
        self.assertIn(path_parse, CI_TEST_SOURCE)
        self.assertIn(filesystem_access, CI_TEST_SOURCE)
        self.assertIn(raw_read, CI_TEST_SOURCE)
        self.assertIn(digest_check, CI_TEST_SOURCE)
        self.assertIn(json_parse, CI_TEST_SOURCE)
        self.assertLess(CI_TEST_SOURCE.index(type_guard), CI_TEST_SOURCE.index(path_parse))
        self.assertLess(CI_TEST_SOURCE.index(path_parse), CI_TEST_SOURCE.index(filesystem_access))
        self.assertLess(CI_TEST_SOURCE.index(filesystem_access), CI_TEST_SOURCE.index(raw_read))
        self.assertLess(CI_TEST_SOURCE.index(raw_read), CI_TEST_SOURCE.index(digest_check))
        self.assertLess(CI_TEST_SOURCE.index(digest_check), CI_TEST_SOURCE.index(json_parse))
        self.assertIn('if cursor.is_symlink():', CI_TEST_SOURCE)
        self.assertIn('cls.fixture_root_fd = open_directory_nofollow(FIXTURE_ROOT)', CI_TEST_SOURCE)

    def test_generated_ci_rejects_fixture_tampering_before_json_parse(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "tests/integration").mkdir(parents=True)
            fixture_root = root / "tests/fixtures/production-intake/full-inventory"
            (fixture_root / "media_frame_evidence").mkdir(parents=True)
            original = b'{"a":1}'
            record = {
                "archive_path": "media_frame_evidence/asset.json",
                "bytes": len(original),
                "sha256": hashlib.sha256(original).hexdigest(),
                "schema": "media_frame_evidence",
            }
            (fixture_root / record["archive_path"]).write_bytes(b"notjson")
            manifest_raw = json.dumps({"records": {"files": [record]}}).encode("utf-8")
            manifest = root / "tests/fixtures/production-intake/full-inventory-manifest.json"
            manifest.write_bytes(manifest_raw)
            rendered = _render_ci_test_source(manifest_raw)
            namespace = {"__file__": str(root / "tests/integration/generated.py")}
            exec(compile(rendered, "<generated-intake-ci>", "exec"), namespace)
            with self.assertRaisesRegex(ValueError, "Fixture SHA-256 mismatch before JSON parse"):
                namespace["FullProductionIntakeInventoryTests"].setUpClass()

    def test_generated_ci_rejects_symlinked_manifest_and_fixture_roots_before_read(self):
        manifest_guard = '_assert_no_symlink_path(MANIFEST, ROOT)'
        fixture_guard = '_assert_no_symlink_path(FIXTURE_ROOT, ROOT)'
        manifest_read = 'manifest_raw = read_file_snapshot(MANIFEST, max_bytes=1024 * 1024)'
        fixture_fd_open = 'cls.fixture_root_fd = open_directory_nofollow(FIXTURE_ROOT)'
        self.assertIn('def _assert_no_symlink_path(path, root):', CI_TEST_SOURCE)
        self.assertIn(manifest_guard, CI_TEST_SOURCE)
        self.assertIn(fixture_guard, CI_TEST_SOURCE)
        self.assertIn('if not MANIFEST.is_file():', CI_TEST_SOURCE)
        self.assertIn('if not FIXTURE_ROOT.is_dir():', CI_TEST_SOURCE)
        self.assertLess(CI_TEST_SOURCE.index(manifest_guard), CI_TEST_SOURCE.index(manifest_read))
        self.assertLess(CI_TEST_SOURCE.index(fixture_guard), CI_TEST_SOURCE.index(manifest_read))
        self.assertLess(CI_TEST_SOURCE.index(fixture_guard), CI_TEST_SOURCE.index(fixture_fd_open))

    def test_generated_ci_fixture_traversal_stays_anchored_after_root_path_replacement(self):
        from tools.evidence_snapshot import open_directory_nofollow, read_file_at

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "fixtures"
            moved = Path(temporary) / "fixtures-original"
            root.mkdir()
            (root / "original.json").write_text('{"source":"pinned"}', encoding="utf-8")
            pinned_fd = open_directory_nofollow(root)
            try:
                os.rename(root, moved)
                root.mkdir()
                (root / "replacement.json").write_text('{"source":"replacement"}', encoding="utf-8")
                observed = set()
                for directory, _, filenames, directory_fd in os.fwalk(
                    ".", follow_symlinks=False, dir_fd=pinned_fd
                ):
                    for filename in filenames:
                        info = os.stat(filename, dir_fd=directory_fd, follow_symlinks=False)
                        self.assertTrue(stat.S_ISREG(info.st_mode))
                        observed.add(Path(directory, filename).as_posix().removeprefix("./"))
                self.assertEqual(observed, {"original.json"})
                self.assertEqual(read_file_at(pinned_fd, "original.json"), b'{"source":"pinned"}')
                with self.assertRaises(OSError):
                    read_file_at(pinned_fd, "replacement.json")
            finally:
                os.close(pinned_fd)

    def test_generated_ci_symlink_path_guard_behavior(self):
        namespace = {"__file__": str(Path.cwd() / "tests/integration/test_full_production_intake_inventory.py")}
        exec(compile(CI_TEST_SOURCE, "<generated-intake-ci>", "exec"), namespace)
        guard = namespace["_assert_no_symlink_path"]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            regular = root / "regular"
            regular.mkdir()
            guard(regular, root)
            outside = root / "outside"
            outside.mkdir()
            link = root / "linked"
            link.symlink_to(outside, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "Symlinked path component"):
                guard(link / "fixture.json", root)

    @unittest.skipUnless(hasattr(os, "fork") and hasattr(os, "_exit"), "requires POSIX process termination")
    def test_recovery_refuses_to_move_destination_with_unexpected_inode(self):
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary) / "repo"
            repo.mkdir()
            stage = repo / ".production-intake-stage-identity"
            stage.mkdir(mode=0o700)
            (stage / "full-inventory").mkdir()
            (stage / "full-inventory-manifest.json").write_text("{}", encoding="utf-8")
            (stage / "test_full_production_intake_inventory.py").write_text("# staged", encoding="utf-8")

            stage_fd = os.open(stage, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                importer._write_publication_journal(stage_fd, "PREPARED")
            finally:
                os.close(stage_fd)

            destination_parent = repo / "tests/fixtures/production-intake"
            destination_parent.mkdir(parents=True)
            destination = destination_parent / "full-inventory"
            destination.mkdir()
            marker = destination / "attacker-owned.json"
            marker.write_text('{"keep":"outside transaction"}', encoding="utf-8")

            repository_fd = importer._open_directory_root_nofollow(repo)
            try:
                with self.assertRaisesRegex(OSError, "File identity mismatch"):
                    importer.recover_incomplete_publications(repository_fd)
            finally:
                os.close(repository_fd)

            self.assertEqual(marker.read_text(encoding="utf-8"), '{"keep":"outside transaction"}')
            self.assertTrue((stage / "full-inventory").is_dir())
            self.assertTrue((stage / ".publication-journal.json").is_file())

    def test_staging_cleanup_quarantines_and_refuses_replaced_directory(self):
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary) / "repo"
            repo.mkdir()
            stage = repo / ".production-intake-stage-race"
            stage.mkdir(mode=0o700)
            (stage / "owned.json").write_text('{"owner":"transaction"}', encoding="utf-8")
            stage_fd = os.open(stage, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                info = os.fstat(stage_fd)
                expected = (info.st_dev, info.st_ino)
            finally:
                os.close(stage_fd)

            moved = repo / ".production-intake-stage-original"
            os.rename(stage, moved)
            stage.mkdir(mode=0o700)
            marker = stage / "attacker-owned.json"
            marker.write_text('{"keep":"attacker"}', encoding="utf-8")

            repository_fd = importer._open_directory_root_nofollow(repo)
            try:
                with self.assertRaisesRegex(OSError, "identity changed before cleanup"):
                    importer._cleanup_staging_directory(repository_fd, stage.name, expected)
            finally:
                os.close(repository_fd)

            self.assertEqual(marker.read_text(encoding="utf-8"), '{"keep":"attacker"}')
            self.assertTrue(stage.is_dir())
            self.assertTrue((moved / "owned.json").is_file())

    def test_recovery_rejects_journal_paths_outside_fixed_publication_inventory(self):
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary) / "repo"
            repo.mkdir()
            stage = repo / ".production-intake-stage-forged"
            stage.mkdir(mode=0o700)
            outside = repo / "outside"
            outside.mkdir()
            victim = outside / "victim.json"
            victim.write_text('{"must":"stay"}', encoding="utf-8")
            records = []
            for label, staged, destination, kind in importer._PUBLICATION_OUTPUTS:
                records.append({
                    "label": label,
                    "staged": staged,
                    "destination": destination,
                    "kind": kind,
                    "device": 1,
                    "inode": 1,
                })
            records[0]["destination"] = "outside/victim.json"
            journal = {
                "schema": "production-intake-publication-journal/v1",
                "state": "PREPARED",
                "outputs": records,
            }
            journal_path = stage / ".publication-journal.json"
            journal_path.write_text(json.dumps(journal), encoding="utf-8")
            journal_path.chmod(0o600)

            repository_fd = importer._open_directory_root_nofollow(repo)
            try:
                with self.assertRaisesRegex(OSError, "paths do not match the fixed inventory"):
                    importer.recover_incomplete_publications(repository_fd)
            finally:
                os.close(repository_fd)

            self.assertEqual(victim.read_text(encoding="utf-8"), '{"must":"stay"}')
            self.assertTrue(journal_path.is_file())

    def test_new_publication_parent_directories_are_fsynced_when_created(self):
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary) / "repo"
            repo.mkdir()
            root_fd = importer._open_directory_root_nofollow(repo)
            synced = []
            real_sync = importer._sync_directory

            def record_sync(fd):
                synced.append(stat.S_IMODE(os.fstat(fd).st_mode))
                return real_sync(fd)

            try:
                with mock.patch.object(importer, "_sync_directory", side_effect=record_sync):
                    parent_fd, leaf = importer._open_directory_at(
                        root_fd, "new-parent/nested/output.json", create=True
                    )
                try:
                    self.assertEqual(leaf, "output.json")
                    self.assertTrue(stat.S_ISDIR(os.fstat(parent_fd).st_mode))
                finally:
                    os.close(parent_fd)
                self.assertEqual(len(synced), 4)
            finally:
                os.close(root_fd)

    @unittest.skipUnless(hasattr(os, "fork"), "requires POSIX process locking")
    def test_import_lock_serializes_independent_processes_on_repository_directory(self):
        import fcntl
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            repo = Path(temporary) / "repo"
            repo.mkdir()
            ready_read, ready_write = os.pipe()
            release_read, release_write = os.pipe()
            pid = os.fork()
            if pid == 0:
                try:
                    os.close(ready_read)
                    os.close(release_write)
                    child_fd = importer._open_directory_root_nofollow(repo)
                    importer._acquire_import_lock(child_fd)
                    os.write(ready_write, b"L")
                    if os.read(release_read, 1) != b"R":
                        os._exit(72)
                    fcntl.flock(child_fd, fcntl.LOCK_UN)
                    os.close(child_fd)
                    os._exit(0)
                except BaseException:
                    os._exit(73)

            os.close(ready_write)
            os.close(release_read)
            probe_fd = importer._open_directory_root_nofollow(repo)
            try:
                self.assertEqual(os.read(ready_read, 1), b"L")
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(probe_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                os.write(release_write, b"R")
                waited_pid, status = os.waitpid(pid, 0)
                self.assertEqual(waited_pid, pid)
                self.assertTrue(os.WIFEXITED(status))
                self.assertEqual(os.WEXITSTATUS(status), 0)
                fcntl.flock(probe_fd, fcntl.LOCK_EX)
                fcntl.flock(probe_fd, fcntl.LOCK_UN)
            finally:
                os.close(probe_fd)
                os.close(ready_read)
                os.close(release_write)

    def test_import_recovers_prepared_transaction_after_unexpected_process_exit(self):
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            archive, manifest_path, _ = self._synthetic_package(root)
            verified, manifest = self._verify_synthetic(archive, manifest_path)
            pid = os.fork()
            if pid == 0:
                try:
                    with mock.patch.object(importer, "verify_package", return_value=(verified, manifest)):
                        def terminate_after_first_rename(label):
                            if label == "fixture_directory":
                                os._exit(73)
                        import_package(repo, archive, manifest_path, failpoint=terminate_after_first_rename)
                except BaseException:
                    os._exit(74)
                os._exit(0)

            waited_pid, status = os.waitpid(pid, 0)
            self.assertEqual(waited_pid, pid)
            self.assertTrue(os.WIFEXITED(status))
            self.assertEqual(os.WEXITSTATUS(status), 73)
            self.assertTrue((repo / FIXTURE_REL).is_dir())
            self.assertFalse((repo / MANIFEST_REL).exists())
            self.assertFalse((repo / TEST_REL).exists())
            abandoned = list(repo.glob(".production-intake-stage-*"))
            self.assertEqual(len(abandoned), 1)
            self.assertTrue((abandoned[0] / ".publication-journal.json").is_file())

            with mock.patch.object(importer, "verify_package", return_value=(verified, manifest)):
                import_package(repo, archive, manifest_path)

            self.assertTrue((repo / FIXTURE_REL).is_dir())
            self.assertTrue((repo / MANIFEST_REL).is_file())
            self.assertTrue((repo / TEST_REL).is_file())
            self.assertEqual(list(repo.glob(".production-intake-stage-*")), [])
            self.assertFalse((repo / ".production-intake-import.lock").exists())

    def test_import_recovers_committed_stage_left_by_cleanup_failure(self):
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            archive, manifest_path, _ = self._synthetic_package(root)
            verified, manifest = self._verify_synthetic(archive, manifest_path)

            def fail_cleanup(*args, **kwargs):
                raise OSError("injected staging cleanup failure")
            fail_cleanup.avoids_symlink_attacks = True

            with mock.patch.object(importer, "verify_package", return_value=(verified, manifest)), \
                 mock.patch.object(importer.shutil, "rmtree", side_effect=fail_cleanup):
                with self.assertRaisesRegex(OSError, "Publication succeeded, but staging cleanup failed"):
                    import_package(repo, archive, manifest_path)

            stage = next(repo.glob(".production-intake-stage-*"))
            journal = json.loads((stage / ".publication-journal.json").read_text(encoding="utf-8"))
            self.assertEqual(journal["state"], "COMMITTED")

            repository_fd = importer._open_directory_root_nofollow(repo)
            try:
                recovered = importer.recover_incomplete_publications(repository_fd)
            finally:
                os.close(repository_fd)
            self.assertEqual(recovered, [stage.name])

            self.assertEqual(list(repo.glob(".production-intake-stage-*")), [])
            self.assertTrue((repo / FIXTURE_REL).is_dir())
            self.assertTrue((repo / MANIFEST_REL).is_file())
            self.assertTrue((repo / TEST_REL).is_file())

    def test_reimport_of_identical_committed_package_is_idempotent(self):
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            archive, manifest_path, _ = self._synthetic_package(root)
            verified, manifest = self._verify_synthetic(archive, manifest_path)
            with mock.patch.object(importer, "verify_package", return_value=(verified, manifest)):
                first = import_package(repo, archive, manifest_path)
            manifest_before = (repo / MANIFEST_REL).read_bytes()
            fixture_before = {
                path.relative_to(repo / FIXTURE_REL).as_posix(): path.read_bytes()
                for path in (repo / FIXTURE_REL).rglob("*.json")
            }

            with mock.patch.object(importer, "verify_package", return_value=(verified, manifest)):
                second = import_package(repo, archive, manifest_path)

            self.assertEqual(first, second)
            self.assertEqual((repo / MANIFEST_REL).read_bytes(), manifest_before)
            self.assertEqual(
                {
                    path.relative_to(repo / FIXTURE_REL).as_posix(): path.read_bytes()
                    for path in (repo / FIXTURE_REL).rglob("*.json")
                },
                fixture_before,
            )
            self.assertEqual(list(repo.glob(".production-intake-stage-*")), [])

    def test_reimport_of_different_package_fails_closed_without_overwriting_outputs(self):
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            first_root = root / "first"
            second_root = root / "second"
            first_root.mkdir()
            second_root.mkdir()
            archive1, manifest_path1, _ = self._synthetic_package(first_root)
            archive2, manifest_path2, _ = self._synthetic_package(second_root, asset_prefix="different-")
            verified1, manifest1 = self._verify_synthetic(archive1, manifest_path1)
            verified2, manifest2 = self._verify_synthetic(archive2, manifest_path2)
            with mock.patch.object(importer, "verify_package", return_value=(verified1, manifest1)):
                import_package(repo, archive1, manifest_path1)
            original_manifest = (repo / MANIFEST_REL).read_bytes()
            original_fixture = (repo / FIXTURE_REL / "media_frame_evidence/media_frame_evidence-00.json").read_bytes()

            with mock.patch.object(importer, "verify_package", return_value=(verified2, manifest2)):
                with self.assertRaisesRegex(FileExistsError, "differs from the requested package"):
                    import_package(repo, archive2, manifest_path2)

            self.assertEqual((repo / MANIFEST_REL).read_bytes(), original_manifest)
            self.assertEqual(
                (repo / FIXTURE_REL / "media_frame_evidence/media_frame_evidence-00.json").read_bytes(),
                original_fixture,
            )
            self.assertEqual(list(repo.glob(".production-intake-stage-*")), [])

    def test_partial_existing_publication_fails_closed_without_overwrite(self):
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            archive, manifest_path, _ = self._synthetic_package(root)
            verified, manifest = self._verify_synthetic(archive, manifest_path)
            existing_manifest = repo / MANIFEST_REL
            existing_manifest.parent.mkdir(parents=True)
            existing_manifest.write_bytes(b"operator-owned existing manifest")

            with mock.patch.object(importer, "verify_package", return_value=(verified, manifest)):
                with self.assertRaisesRegex(FileExistsError, "publication is incomplete"):
                    import_package(repo, archive, manifest_path)

            self.assertEqual(existing_manifest.read_bytes(), b"operator-owned existing manifest")
            self.assertFalse((repo / FIXTURE_REL).exists())
            self.assertFalse((repo / TEST_REL).exists())
            self.assertEqual(list(repo.glob(".production-intake-stage-*")), [])

    def test_import_staging_and_publication_stay_anchored_when_repo_path_is_replaced(self):
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            moved_repo = root / "repo-original-inode"
            archive, manifest_path, _ = self._synthetic_package(root)
            verified, manifest = self._verify_synthetic(archive, manifest_path)
            real_mkdtemp = tempfile.mkdtemp
            swapped = False

            def replace_repo_then_stage(*args, **kwargs):
                nonlocal swapped
                if not swapped:
                    os.rename(repo, moved_repo)
                    repo.mkdir()
                    swapped = True
                return real_mkdtemp(*args, **kwargs)

            with mock.patch.object(importer, "verify_package", return_value=(verified, manifest)), \
                 mock.patch.object(importer.tempfile, "mkdtemp", side_effect=replace_repo_then_stage):
                with self.assertRaisesRegex(OSError, "Repository path changed during publication"):
                    import_package(repo, archive, manifest_path)

            self.assertTrue(swapped)
            for output_root in (repo, moved_repo):
                self.assertFalse((output_root / FIXTURE_REL).exists())
                self.assertFalse((output_root / MANIFEST_REL).exists())
                self.assertFalse((output_root / TEST_REL).exists())
            self.assertEqual(list(moved_repo.glob(".production-intake-stage-*")), [])

    def test_import_rolls_back_if_repository_path_is_replaced_after_first_publish(self):
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            moved_repo = root / "repo-original-inode"
            archive, manifest_path, _ = self._synthetic_package(root)
            verified, manifest = self._verify_synthetic(archive, manifest_path)
            swapped = False

            def replace_after_first_publish(label):
                nonlocal swapped
                if label == "fixture_directory" and not swapped:
                    os.rename(repo, moved_repo)
                    repo.mkdir()
                    swapped = True

            with mock.patch.object(importer, "verify_package", return_value=(verified, manifest)):
                with self.assertRaisesRegex(OSError, "Repository path changed during publication"):
                    import_package(repo, archive, manifest_path, failpoint=replace_after_first_publish)

            self.assertTrue(swapped)
            for output_root in (repo, moved_repo):
                self.assertFalse((output_root / FIXTURE_REL).exists())
                self.assertFalse((output_root / MANIFEST_REL).exists())
                self.assertFalse((output_root / TEST_REL).exists())
            self.assertEqual(list(moved_repo.glob(".production-intake-stage-*")), [])

    def test_importer_rejects_symlinked_repo_archive_and_manifest_before_resolution(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            real_repo = root / "real-repo"
            real_repo.mkdir()
            repo_link = root / "repo-link"
            repo_link.symlink_to(real_repo, target_is_directory=True)
            archive = root / "records.zip"
            archive.write_bytes(b"not-a-zip")
            manifest = root / "manifest.json"
            manifest.write_text("{}", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "Symlinked input path component.*repository"):
                import_package(repo_link, archive, manifest)

            archive_link = root / "archive-link.zip"
            archive_link.symlink_to(archive)
            with self.assertRaisesRegex(ValueError, "Symlinked input path component.*archive"):
                import_package(real_repo, archive_link, manifest)
            with self.assertRaisesRegex(ValueError, "Symlinked input path component.*archive"):
                verify_package(archive_link, manifest)

            manifest_link = root / "manifest-link.json"
            manifest_link.symlink_to(manifest)
            with self.assertRaisesRegex(ValueError, "Symlinked input path component.*manifest"):
                import_package(real_repo, archive, manifest_link)
            with self.assertRaisesRegex(ValueError, "Symlinked input path component.*manifest"):
                verify_package(archive, manifest_link)

            linked_parent = root / "linked-parent"
            linked_parent.symlink_to(root, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "Symlinked input path component.*archive"):
                verify_package(linked_parent / archive.name, manifest)
            with self.assertRaisesRegex(ValueError, "Parent traversal is not permitted"):
                verify_package(root / "linked-parent" / ".." / archive.name, manifest)

    def test_verifier_bounds_manifest_and_archive_reads_to_trusted_sizes(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            archive, manifest_path, manifest = self._synthetic_package(Path(temporary))
            real_reader = importer._read_fd_once
            limits = []

            def record_limit(fd, *, label, max_bytes=None):
                limits.append((label, max_bytes))
                return real_reader(fd, label=label, max_bytes=max_bytes)

            with mock.patch(
                "tools.import_production_intake_fixtures._read_fd_once",
                side_effect=record_limit,
            ):
                self._verify_synthetic(archive, manifest_path)

            self.assertEqual(
                limits,
                [
                    ("manifest", 1024 * 1024),
                    ("archive", manifest["archive"]["bytes"]),
                ],
            )

    def test_importer_fd_reader_enforces_limit_plus_one(self):
        import os
        import tempfile
        from pathlib import Path
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "large.bin"
            path.write_bytes(b"x" * 4096)
            fd = os.open(path, os.O_RDONLY)
            real_read = importer.os.read
            requested_sizes = []

            def tracking_read(descriptor, size):
                requested_sizes.append(size)
                return real_read(descriptor, size)

            try:
                with mock.patch("tools.import_production_intake_fixtures.os.read", side_effect=tracking_read):
                    with self.assertRaisesRegex(ValueError, "exceeds 1024 byte limit"):
                        importer._read_fd_once(fd, label="archive", max_bytes=1024)
                self.assertEqual(requested_sizes, [1025])
            finally:
                os.close(fd)

    def test_verifier_rejects_non_regular_manifest_and_archive_inputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive = root / "archive.zip"
            archive.write_bytes(b"not-a-zip")
            manifest = root / "manifest.json"
            manifest.write_text("{}", encoding="utf-8")
            manifest_digest = hashlib.sha256(manifest.read_bytes()).hexdigest()

            manifest_fifo = root / "manifest.fifo"
            os.mkfifo(manifest_fifo)
            with self.assertRaisesRegex(ValueError, "Manifest input must be a regular file"):
                verify_package(archive, manifest_fifo, expected_manifest_sha256=manifest_digest)

            archive_fifo = root / "archive.fifo"
            os.mkfifo(archive_fifo)
            with self.assertRaisesRegex(ValueError, "Archive input must be a regular file"):
                verify_package(archive_fifo, manifest, expected_manifest_sha256=manifest_digest)

    def test_input_dirfd_survives_parent_replacement_before_final_open(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            parent = root / "input"
            parent.mkdir()
            target = parent / "archive.zip"
            target.write_bytes(b"original-object")
            outside = root / "outside"
            outside.mkdir()
            (outside / "archive.zip").write_bytes(b"attacker-object")
            moved = root / "moved-input"

            def replace_parent_path():
                parent.rename(moved)
                parent.symlink_to(outside, target_is_directory=True)

            with _open_regular_file_nofollow(
                target, label="archive", after_parent_open=replace_parent_path
            ) as fd:
                self.assertEqual(os.read(fd, 100), b"original-object")
            self.assertEqual((outside / "archive.zip").read_bytes(), b"attacker-object")

    def test_input_dirfd_rejects_final_symlink(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            real = root / "real.bin"
            real.write_bytes(b"safe")
            link = root / "linked.bin"
            link.symlink_to(real)
            with self.assertRaisesRegex(ValueError, "Symlinked input path component"):
                with _open_regular_file_nofollow(link, label="archive"):
                    pass

    def test_verifier_accepts_exact_synthetic_37_record_inventory(self):
        with tempfile.TemporaryDirectory() as temporary:
            archive, manifest_path, _ = self._synthetic_package(Path(temporary))
            verified, manifest = self._verify_synthetic(archive, manifest_path)
            self.assertEqual(len(verified), 37)
            self.assertEqual(manifest["records"]["total"], 37)

    def test_verifier_rejects_manifest_not_matching_pinned_handoff_digest(self):
        self.assertEqual(len(EXPECTED_MANIFEST_SHA256), 64)
        with tempfile.TemporaryDirectory() as temporary:
            archive, manifest_path, _ = self._synthetic_package(Path(temporary))
            with self.assertRaisesRegex(ValueError, "Manifest SHA-256 mismatch"):
                verify_package(archive, manifest_path)

    def test_verifier_rejects_manifest_payload_identity_mismatch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, manifest_path, manifest = self._synthetic_package(root)
            manifest["records"]["files"][0]["asset_id"] = "different-asset"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Asset identity mismatch"):
                self._verify_synthetic(archive, manifest_path)

    def test_verifier_rejects_non_string_schema_labels(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, manifest_path, manifest = self._synthetic_package(root)
            manifest["records"]["files"][0]["schema"] = ["not", "a", "schema"]
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "schema label must be a string"):
                self._verify_synthetic(archive, manifest_path)

    def test_verifier_rejects_archive_digest_and_record_digest_tampering(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, manifest_path, manifest = self._synthetic_package(root)
            manifest["archive"]["sha256"] = "0" * 64
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Archive SHA-256 mismatch"):
                self._verify_synthetic(archive, manifest_path)

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, manifest_path, manifest = self._synthetic_package(root)
            manifest["records"]["files"][0]["sha256"] = "0" * 64
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                self._verify_synthetic(archive, manifest_path)

    def test_verifier_rejects_unsafe_paths_symlinks_and_duplicate_zip_members(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, manifest_path, manifest = self._synthetic_package(root)
            manifest["records"]["files"][0]["archive_path"] = "../escape.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Unsafe archive path"):
                self._verify_synthetic(archive, manifest_path)

        with tempfile.TemporaryDirectory() as temporary:
            archive, manifest_path, _ = self._synthetic_package(Path(temporary), symlink_first=True)
            with self.assertRaisesRegex(ValueError, "symlink entries"):
                self._verify_synthetic(archive, manifest_path)

        with tempfile.TemporaryDirectory() as temporary:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                archive, manifest_path, _ = self._synthetic_package(Path(temporary), duplicate_first=True)
            with self.assertRaisesRegex(ValueError, "duplicate member names"):
                self._verify_synthetic(archive, manifest_path)

    def test_verifier_preflights_all_zip_sizes_before_opening_members(self):
        from unittest import mock

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, manifest_path, manifest = self._synthetic_package(root)
            manifest["records"]["files"][-1]["bytes"] += 1
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with mock.patch("zipfile.ZipFile.open", side_effect=AssertionError("member decompressed before preflight")):
                with self.assertRaisesRegex(ValueError, "ZIP member declared size mismatch"):
                    self._verify_synthetic(archive, manifest_path)

    def test_verifier_streams_members_with_manifest_limit_plus_one(self):
        from unittest import mock

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, manifest_path, manifest = self._synthetic_package(root)
            real_open = zipfile.ZipFile.open
            read_sizes = []

            class TrackingMember:
                def __init__(self, wrapped, expected_size):
                    self.wrapped = wrapped
                    self.expected_size = expected_size
                    self.total = 0

                def __enter__(self):
                    self.wrapped.__enter__()
                    return self

                def __exit__(self, *args):
                    return self.wrapped.__exit__(*args)

                def read(self, size=-1):
                    read_sizes.append((size, self.expected_size - self.total + 1))
                    chunk = self.wrapped.read(size)
                    self.total += len(chunk)
                    return chunk

            def tracking_open(zf, name, mode="r", pwd=None, *, force_zip64=False):
                info = name if isinstance(name, zipfile.ZipInfo) else zf.getinfo(name)
                return TrackingMember(
                    real_open(zf, name, mode, pwd, force_zip64=force_zip64),
                    info.file_size,
                )

            with mock.patch("zipfile.ZipFile.open", new=tracking_open):
                verified, _ = self._verify_synthetic(archive, manifest_path)

            self.assertEqual(len(verified), 37)
            self.assertTrue(read_sizes)
            self.assertTrue(all(size > 0 for size, _ in read_sizes))
            self.assertTrue(all(size <= min(1024 * 1024, remaining) for size, remaining in read_sizes))

    def test_verifier_rejects_encrypted_zip_members_before_opening(self):
        from unittest import mock

        with tempfile.TemporaryDirectory() as temporary:
            archive, manifest_path, _ = self._synthetic_package(Path(temporary))
            real_infolist = zipfile.ZipFile.infolist

            def encrypted_infolist(zf):
                infos = real_infolist(zf)
                infos[0].flag_bits |= 0x1
                return infos

            with mock.patch("zipfile.ZipFile.infolist", new=encrypted_infolist), \
                 mock.patch("zipfile.ZipFile.open", side_effect=AssertionError("encrypted member was opened")):
                with self.assertRaisesRegex(ValueError, "Encrypted ZIP members are not permitted"):
                    self._verify_synthetic(archive, manifest_path)

    def test_verifier_checks_member_crc_while_streaming_after_preflight(self):
        import struct

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            archive, manifest_path, manifest = self._synthetic_package(root)
            archive_raw = bytearray(archive.read_bytes())
            central_header = archive_raw.index(bytes((0x50, 0x4B, 0x01, 0x02)))
            crc_offset = central_header + 16
            original_crc = struct.unpack_from("<I", archive_raw, crc_offset)[0]
            struct.pack_into("<I", archive_raw, crc_offset, original_crc ^ 1)
            archive.write_bytes(archive_raw)
            manifest["archive"]["bytes"] = len(archive_raw)
            manifest["archive"]["sha256"] = hashlib.sha256(archive_raw).hexdigest()
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            with self.assertRaisesRegex(zipfile.BadZipFile, "Bad CRC-32"):
                self._verify_synthetic(archive, manifest_path)

    def test_verifier_rejects_non_regular_zip_members(self):
        with tempfile.TemporaryDirectory() as temporary:
            archive, manifest_path, _ = self._synthetic_package(
                Path(temporary), special_first=True
            )
            with self.assertRaisesRegex(ValueError, "non-regular file entries"):
                self._verify_synthetic(archive, manifest_path)

    def test_publish_parent_replacement_cannot_redirect_rename_or_rollback(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staged = self._staged(root)
            destinations = self._destinations(root)
            repo = destinations[0].parents[3]
            external = root / "outside"
            external.mkdir()
            held_parent = repo / "tests"
            # Ensure publication creates and holds the intended parent hierarchy.
            fired = False
            def swap_after_first_publish(label):
                nonlocal fired
                if label == "fixture_directory" and not fired:
                    fired = True
                    moved = repo / "tests-held"
                    held_parent.rename(moved)
                    held_parent.symlink_to(external, target_is_directory=True)
                    raise RuntimeError("injected parent replacement")
            with self.assertRaisesRegex(RuntimeError, "parent replacement"):
                publish_staged_outputs(*staged, *destinations, failpoint=swap_after_first_publish)
            self.assertTrue(fired)
            self.assertEqual(list(external.iterdir()), [])
            self.assertFalse((repo / "tests-held/fixtures/production-intake/full-inventory").exists())
            self.assertTrue(staged[0].exists())

    def test_publish_uses_noreplace_when_destination_appears_after_preflight(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staged = self._staged(root)
            destinations = self._destinations(root)
            original = destinations[1]
            def create_collision(label):
                if label == "fixture_directory":
                    original.parent.mkdir(parents=True, exist_ok=True)
                    original.write_text("attacker-owned", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                publish_staged_outputs(*staged, *destinations, failpoint=create_collision)
            self.assertEqual(original.read_text(encoding="utf-8"), "attacker-owned")
            self.assertFalse(destinations[0].exists())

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

    def test_publish_rejects_symlinked_or_wrong_type_staged_outputs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staged = list(self._staged(root))
            destinations = self._destinations(root)
            outside = root / "outside-manifest.json"
            outside.write_text('{"attacker":true}', encoding="utf-8")
            staged[1].unlink()
            staged[1].symlink_to(outside)
            with self.assertRaisesRegex(ValueError, "unsafe file type"):
                publish_staged_outputs(*staged, *destinations)
            self.assertEqual(outside.read_text(encoding="utf-8"), '{"attacker":true}')
            self.assertFalse(destinations[0].exists())
            self.assertFalse(destinations[1].exists())

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staged = list(self._staged(root))
            destinations = self._destinations(root)
            staged[0].rename(root / "fixture-held")
            staged[0].symlink_to(root / "fixture-held", target_is_directory=True)
            with self.assertRaisesRegex(ValueError, "unsafe file type"):
                publish_staged_outputs(*staged, *destinations)
            self.assertFalse(destinations[0].exists())

    def test_publish_rejects_non_regular_staged_manifest(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staged = list(self._staged(root))
            destinations = self._destinations(root)
            staged[1].unlink()
            staged[1].mkdir()
            with self.assertRaisesRegex(ValueError, "unsafe file type"):
                publish_staged_outputs(*staged, *destinations)
            self.assertFalse(destinations[0].exists())

    def test_publish_rejects_nested_symlinked_output_ancestor(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staged = self._staged(root)
            destinations = self._destinations(root)
            repo = destinations[0].parents[3]
            external = root / "external-output"
            external.mkdir()
            tests_link = repo / "tests"
            tests_link.symlink_to(external, target_is_directory=True)

            with self.assertRaisesRegex(ValueError, "Symlinked input path component.*output"):
                publish_staged_outputs(*staged, *destinations)

            self.assertEqual(list(external.iterdir()), [])
            self.assertFalse((external / "fixtures").exists())
            self.assertFalse((external / "integration").exists())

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


    def test_generated_ci_rejects_symlinked_repository_root_ancestor(self):
        self.assertIn('ROOT = Path(os.path.abspath(__file__)).parents[2]', CI_TEST_SOURCE)
        self.assertIn('_assert_no_symlink_path(ROOT, Path(ROOT.anchor))', CI_TEST_SOURCE)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            real_repo = base / "real-repo"
            (real_repo / "tests/integration").mkdir(parents=True)
            repo_link = base / "repo-link"
            repo_link.symlink_to(real_repo, target_is_directory=True)
            namespace = {"__file__": str(repo_link / "tests/integration/generated.py")}
            with self.assertRaisesRegex(ValueError, "Symlinked path component"):
                exec(compile(CI_TEST_SOURCE, "<generated-intake-ci>", "exec"), namespace)



    def test_generated_ci_rejects_symlinked_integration_directory(self):
        self.assertIn('_assert_no_symlink_path(Path(__file__), ROOT)', CI_TEST_SOURCE)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            repo = base / "repo"
            outside = base / "outside-integration"
            (repo / "tests").mkdir(parents=True)
            outside.mkdir()
            (repo / "tests/integration").symlink_to(outside, target_is_directory=True)
            generated_path = repo / "tests/integration/generated.py"
            namespace = {"__file__": str(generated_path)}
            with self.assertRaisesRegex(ValueError, "Symlinked path component"):
                exec(compile(CI_TEST_SOURCE, "<generated-intake-ci>", "exec"), namespace)


    def test_publish_surfaces_a_distinct_error_when_rollback_itself_fails(self):
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staged = self._staged(root)
            destinations = self._destinations(root)
            real_rename = importer._rename_noreplace
            calls = 0

            def fail_rollback(*args):
                nonlocal calls
                calls += 1
                if calls == 1:
                    return real_rename(*args)
                raise OSError("injected rollback failure")

            def fail_after_first_publish(label):
                if label == "fixture_directory":
                    raise RuntimeError("injected publication failure")

            with mock.patch.object(importer, "_rename_noreplace", side_effect=fail_rollback):
                with self.assertRaisesRegex(
                    importer.PublicationRollbackError,
                    "descriptor-relative rollback was incomplete.*injected rollback failure",
                ):
                    publish_staged_outputs(*staged, *destinations, failpoint=fail_after_first_publish)

            self.assertTrue(destinations[0].is_dir())
            self.assertFalse(destinations[1].exists())
            self.assertFalse(destinations[2].exists())

    def test_import_preserves_primary_error_when_staging_cleanup_also_fails(self):
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            archive, manifest_path, _ = self._synthetic_package(root)
            verified, manifest = self._verify_synthetic(archive, manifest_path)

            def fail_cleanup(*args, **kwargs):
                raise OSError("injected staging cleanup failure")
            fail_cleanup.avoids_symlink_attacks = True

            def fail_publication(label):
                if label == "fixture_directory":
                    raise RuntimeError("primary publication failure")

            with mock.patch.object(importer, "verify_package", return_value=(verified, manifest)), \
                 mock.patch.object(importer.shutil, "rmtree", side_effect=fail_cleanup):
                with self.assertRaisesRegex(RuntimeError, "primary publication failure") as caught:
                    import_package(repo, archive, manifest_path, failpoint=fail_publication)

            notes = getattr(caught.exception, "__notes__", [])
            self.assertTrue(any("injected staging cleanup failure" in note for note in notes), notes)
            self.assertFalse((repo / FIXTURE_REL).exists())
            retained = list(repo.glob(".production-intake-stage-*"))
            self.assertEqual(len(retained), 1)
            self.assertTrue((retained[0] / "full-inventory-manifest.json").is_file())

    def test_import_reports_successful_publication_when_staging_cleanup_fails(self):
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            archive, manifest_path, _ = self._synthetic_package(root)
            verified, manifest = self._verify_synthetic(archive, manifest_path)

            def fail_cleanup(*args, **kwargs):
                raise OSError("injected staging cleanup failure")
            fail_cleanup.avoids_symlink_attacks = True

            with mock.patch.object(importer, "verify_package", return_value=(verified, manifest)), \
                 mock.patch.object(importer.shutil, "rmtree", side_effect=fail_cleanup):
                with self.assertRaisesRegex(OSError, "Publication succeeded, but staging cleanup failed"):
                    import_package(repo, archive, manifest_path)

            self.assertTrue((repo / FIXTURE_REL).is_dir())
            self.assertTrue((repo / MANIFEST_REL).is_file())
            self.assertTrue((repo / TEST_REL).is_file())
            self.assertEqual(len(list(repo.glob(".production-intake-stage-*"))), 1)

    def test_import_preserves_staging_recovery_files_when_rollback_is_incomplete(self):
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            archive, manifest_path, _ = self._synthetic_package(root)
            verified, manifest = self._verify_synthetic(archive, manifest_path)
            real_rename = importer._rename_noreplace
            calls = 0

            def fail_rollback(*args):
                nonlocal calls
                calls += 1
                if calls == 1:
                    return real_rename(*args)
                raise OSError("injected rollback failure")

            def fail_after_fixture(label):
                if label == "fixture_directory":
                    raise RuntimeError("injected publication failure")

            with mock.patch.object(importer, "verify_package", return_value=(verified, manifest)), \
                 mock.patch.object(importer, "_rename_noreplace", side_effect=fail_rollback):
                with self.assertRaisesRegex(
                    importer.PublicationRollbackError,
                    "recovery staging retained as",
                ) as caught:
                    import_package(repo, archive, manifest_path, failpoint=fail_after_fixture)

            stage_name = caught.exception.args[0].split("recovery staging retained as ", 1)[1].split(" ", 1)[0]
            retained_stage = repo / stage_name
            self.assertTrue((repo / FIXTURE_REL).is_dir())
            self.assertTrue((retained_stage / "full-inventory-manifest.json").is_file())
            self.assertTrue((retained_stage / "test_full_production_intake_inventory.py").is_file())
            self.assertFalse((retained_stage / "full-inventory").exists())

    def test_cli_reports_incomplete_rollback_without_traceback(self):
        import contextlib
        import io
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        output = io.StringIO()
        with mock.patch.object(
            importer,
            "import_package",
            side_effect=importer.PublicationRollbackError("rollback incomplete"),
        ), mock.patch("sys.argv", [
            "import_production_intake_fixtures.py",
            "--repo", "/repo",
            "--archive", "/archive.zip",
            "--manifest", "/manifest.json",
        ]), contextlib.redirect_stdout(output):
            result = importer.main()

        self.assertEqual(result, 2)
        self.assertIn("ERROR: rollback incomplete", output.getvalue())
        self.assertNotIn("Traceback", output.getvalue())

    def test_generated_ci_direct_source_binding_helpers_reject_identity_tampering(self):
        namespace = {
            "__file__": str(Path.cwd() / "tests/integration/generated-production-intake.py")
        }
        exec(compile(CI_TEST_SOURCE, "<generated-intake-ci>", "exec"), namespace)
        generated_case = namespace["FullProductionIntakeInventoryTests"]()
        manifests = []
        preflights = []
        reports = []
        for index in range(10):
            asset_id = f"ASSET-{index:02d}"
            digest = f"{index + 1:064x}"
            file_name = f"{asset_id}.mp4"
            manifests.append({
                "video_asset_id": asset_id,
                "project_id": "PROJECT-1",
                "video_file_name": file_name,
                "video_sha256": digest,
            })
            if index < 8:
                preflights.append({
                    "asset_id": asset_id,
                    "file_name": file_name,
                    "sha256": digest,
                })
            if index < 9:
                reports.append({
                    "video_asset_id": asset_id,
                    "project_id": "PROJECT-1",
                    "video_file_name": file_name,
                    "video_sha256": digest,
                })
        generated_case.by_schema = {
            "media_frame_evidence": manifests,
            "kling_asset_preflight": preflights,
            "media_technical_qc_report": reports,
        }
        generated_case.test_preflight_identity_is_directly_bound_to_frame_manifest_and_rejects_tampering()
        generated_case.test_qc_identity_is_directly_bound_to_frame_manifest_and_rejects_tampering()



    def test_staged_tree_is_fsynced_bottom_up_before_prepare_and_rejects_symlinks(self):
        from unittest import mock
        from tools import import_production_intake_fixtures as importer

        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary) / "stage"
            nested = stage / "full-inventory" / "schema"
            nested.mkdir(parents=True)
            (nested / "record.json").write_text('{"ok":true}', encoding="utf-8")
            (stage / "manifest.json").write_text('{"manifest":true}', encoding="utf-8")
            root_fd = os.open(stage, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            real_fsync = os.fsync
            synced_modes = []

            def record_fsync(fd):
                synced_modes.append(os.fstat(fd).st_mode)
                return real_fsync(fd)

            try:
                with mock.patch.object(importer.os, "fsync", side_effect=record_fsync):
                    importer._fsync_staged_tree(root_fd)
                regular_syncs = sum(stat.S_ISREG(mode) for mode in synced_modes)
                directory_syncs = sum(stat.S_ISDIR(mode) for mode in synced_modes)
                self.assertEqual(regular_syncs, 2)
                self.assertGreaterEqual(directory_syncs, 3)

                (stage / "linked-directory").symlink_to(nested, target_is_directory=True)
                with self.assertRaisesRegex(OSError, "Unsafe staged directory entry"):
                    importer._fsync_staged_tree(root_fd)
            finally:
                os.close(root_fd)

if __name__ == "__main__":
    unittest.main()
