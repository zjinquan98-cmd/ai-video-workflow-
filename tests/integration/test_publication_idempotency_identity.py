"""Regression tests for publication idempotency path-identity races."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tools import import_production_intake_fixtures as importer


class PublicationIdempotencyIdentityTests(unittest.TestCase):
    def _package(self, root: Path):
        archive = root / "records.zip"
        records = []
        with zipfile.ZipFile(archive, "w") as zf:
            for schema, count in importer.EXPECTED_COUNTS.items():
                for index in range(count):
                    asset_id = f"{schema}-{index:02d}"
                    name = f"{schema}/{asset_id}.json"
                    field = "asset_id" if schema == "kling_asset_preflight" else "video_asset_id"
                    raw = json.dumps({field: asset_id}).encode()
                    zf.writestr(name, raw)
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
                "by_schema": importer.EXPECTED_COUNTS,
                "files": records,
            },
        }
        manifest_path = root / "manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        return archive, manifest_path, manifest

    def test_manifest_replacement_after_read_is_not_accepted_as_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            archive, manifest_path, _ = self._package(root)
            verified, manifest = importer.verify_package(
                archive, manifest_path,
                expected_manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            )
            with mock.patch.object(importer, "verify_package", return_value=(verified, manifest)):
                importer.import_package(repo, archive, manifest_path)
            manifest_output = repo / importer.MANIFEST_REL
            original = manifest_output.read_bytes()
            real_read = importer._read_regular_entry_at
            replaced = False

            def read_then_replace(parent_fd, name, *, max_bytes, expected_identity=None):
                nonlocal replaced
                raw = real_read(
                    parent_fd, name, max_bytes=max_bytes,
                    expected_identity=expected_identity,
                )
                if name == importer.MANIFEST_REL.name and not replaced:
                    replaced = True
                    held = repo / "manifest-held.json"
                    os.rename(manifest_output, held)
                    manifest_output.write_bytes(original)
                return raw

            repository_fd = importer._open_directory_root_nofollow(repo)
            try:
                with mock.patch.object(importer, "_read_regular_entry_at", side_effect=read_then_replace):
                    with self.assertRaisesRegex(OSError, "path changed during comparison"):
                        importer._existing_publication_matches(
                            repository_fd,
                            verified,
                            (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode(),
                            importer._render_ci_test_source(
                                (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode()
                            ).encode(),
                        )
            finally:
                os.close(repository_fd)
            self.assertTrue(replaced)
            self.assertEqual(manifest_output.read_bytes(), original)
            self.assertTrue((repo / "manifest-held.json").is_file())


    def test_fixture_file_replacement_after_read_is_not_accepted_as_idempotent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            archive, manifest_path, manifest = self._package(root)
            verified, checked_manifest = importer.verify_package(
                archive, manifest_path,
                expected_manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            )
            with mock.patch.object(importer, "verify_package", return_value=(verified, checked_manifest)):
                importer.import_package(repo, archive, manifest_path)

            relative = verified[0][0]
            target = repo / importer.FIXTURE_REL / Path(*relative.parts)
            original = target.read_bytes()
            real_read = importer._read_regular_entry_at
            replaced = False

            def read_then_replace(parent_fd, name, *, max_bytes, expected_identity=None):
                nonlocal replaced
                raw = real_read(parent_fd, name, max_bytes=max_bytes, expected_identity=expected_identity)
                if name == target.name and not replaced:
                    replaced = True
                    held = target.with_name(target.name + ".held")
                    os.rename(target, held)
                    target.write_bytes(original)
                return raw

            repository_fd = importer._open_directory_root_nofollow(repo)
            try:
                with mock.patch.object(importer, "_read_regular_entry_at", side_effect=read_then_replace):
                    with self.assertRaisesRegex(OSError, "fixture file path changed during comparison"):
                        importer._existing_publication_matches(
                            repository_fd,
                            verified,
                            (json.dumps(checked_manifest, ensure_ascii=False, indent=2) + "\n").encode(),
                            importer._render_ci_test_source(
                                (json.dumps(checked_manifest, ensure_ascii=False, indent=2) + "\n").encode()
                            ).encode(),
                        )
            finally:
                os.close(repository_fd)
            self.assertTrue(replaced)
            self.assertEqual(target.read_bytes(), original)
            self.assertTrue(target.with_name(target.name + ".held").is_file())

    def test_fixture_directory_replacement_after_inventory_walk_is_not_accepted(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            repo = root / "repo"
            repo.mkdir()
            archive, manifest_path, manifest = self._package(root)
            verified, checked_manifest = importer.verify_package(
                archive, manifest_path,
                expected_manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            )
            with mock.patch.object(importer, "verify_package", return_value=(verified, checked_manifest)):
                importer.import_package(repo, archive, manifest_path)

            relative = verified[0][0]
            nested_dir = repo / importer.FIXTURE_REL / Path(*relative.parts[:-1])
            target = nested_dir / relative.name
            original_entries = {p.name: p.read_bytes() for p in nested_dir.iterdir() if p.is_file()}
            real_read = importer._read_regular_entry_at
            replaced = False

            def read_then_replace(parent_fd, name, *, max_bytes, expected_identity=None):
                nonlocal replaced
                raw = real_read(parent_fd, name, max_bytes=max_bytes, expected_identity=expected_identity)
                if name == target.name and not replaced:
                    replaced = True
                    held = nested_dir.with_name(nested_dir.name + ".held")
                    os.rename(nested_dir, held)
                    nested_dir.mkdir()
                    for filename in original_entries:
                        # Preserve file inode identities so this test isolates
                        # the parent-directory replacement check.
                        os.link(held / filename, nested_dir / filename)
                return raw

            repository_fd = importer._open_directory_root_nofollow(repo)
            try:
                with mock.patch.object(importer, "_read_regular_entry_at", side_effect=read_then_replace):
                    with self.assertRaisesRegex(OSError, "fixture directory path changed during comparison"):
                        importer._existing_publication_matches(
                            repository_fd,
                            verified,
                            (json.dumps(checked_manifest, ensure_ascii=False, indent=2) + "\n").encode(),
                            importer._render_ci_test_source(
                                (json.dumps(checked_manifest, ensure_ascii=False, indent=2) + "\n").encode()
                            ).encode(),
                        )
            finally:
                os.close(repository_fd)
            self.assertTrue(replaced)
            self.assertTrue(nested_dir.with_name(nested_dir.name + ".held").is_dir())



if __name__ == "__main__":
    unittest.main()
