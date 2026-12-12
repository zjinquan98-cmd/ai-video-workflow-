"""Descriptor-safe evidence snapshot tests."""
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.evidence_snapshot import hash_file_snapshot, read_file_snapshot


class EvidenceSnapshotTests(unittest.TestCase):
    def test_hash_file_at_streams_without_retaining_large_payload(self):
        from tools.evidence_snapshot import hash_file_at

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "large.bin").write_bytes(b"x" * (3 * 1024 * 1024 + 17))
            root_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                digest, size, retained = hash_file_at(root_fd, "large.bin")
            finally:
                os.close(root_fd)
        payload = b"x" * (3 * 1024 * 1024 + 17)
        self.assertEqual(digest, hashlib.sha256(payload).hexdigest())
        self.assertEqual(size, len(payload))
        self.assertIsNone(retained)

    def test_hash_file_at_retains_only_bounded_requested_bytes(self):
        from tools.evidence_snapshot import hash_file_at

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            payload = b'{"approval":"valid"}'
            (root / "approval.json").write_bytes(payload)
            root_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                digest, size, retained = hash_file_at(
                    root_fd, "approval.json", include_bytes=True, max_bytes=1024
                )
            finally:
                os.close(root_fd)
        self.assertEqual(digest, hashlib.sha256(payload).hexdigest())
        self.assertEqual(size, len(payload))
        self.assertEqual(retained, payload)

    def test_read_and_hash_match_exact_file_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.json"
            payload = b'{"status":"PASS"}'
            path.write_bytes(payload)
            self.assertEqual(read_file_snapshot(path), payload)
            self.assertEqual(hash_file_snapshot(path), (hashlib.sha256(payload).hexdigest(), len(payload)))

    def test_rejects_symlinked_file(self):
        if not hasattr(os, "symlink"):
            self.skipTest("symlinks unavailable")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target"
            link = root / "link"
            target.write_bytes(b"trusted")
            try:
                link.symlink_to(target)
            except OSError:
                self.skipTest("symlink creation not permitted")
            with self.assertRaises(OSError):
                read_file_snapshot(link)

    def test_open_descriptor_remains_bound_if_path_is_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "evidence.bin"
            replacement = root / "replacement.bin"
            path.write_bytes(b"original-bytes")
            replacement.write_bytes(b"replacement-bytes")

            from tools import evidence_snapshot
            original_open = evidence_snapshot._open_regular_nofollow

            def open_then_replace(candidate):
                fd = original_open(candidate)
                os.replace(replacement, path)
                return fd

            with mock.patch("tools.evidence_snapshot._open_regular_nofollow", side_effect=open_then_replace):
                self.assertEqual(read_file_snapshot(path), b"original-bytes")
            self.assertEqual(path.read_bytes(), b"replacement-bytes")

    def test_rejects_file_mutated_during_read(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evidence.bin"
            path.write_bytes(b"before")
            from tools import evidence_snapshot
            original_read = evidence_snapshot.os.read
            changed = False

            def read_then_mutate(fd, size):
                nonlocal changed
                result = original_read(fd, size)
                if not changed and result:
                    changed = True
                    path.write_bytes(b"after-and-different-size")
                return result

            with mock.patch("tools.evidence_snapshot.os.read", side_effect=read_then_mutate):
                with self.assertRaisesRegex(OSError, "changed while being read"):
                    read_file_snapshot(path)


if __name__ == "__main__":
    unittest.main()
