"""Descriptor-safe evidence snapshot tests."""
import hashlib
import os
import sys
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

    def test_relative_readers_pin_nested_directory_across_path_replacement(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from unittest import mock
        from tools import evidence_snapshot

        for reader_name in ("read_file_at", "hash_file_at"):
            with self.subTest(reader=reader_name), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                nested = root / "nested"
                nested.mkdir()
                (nested / "payload.bin").write_bytes(b"original directory")
                outside = root / "outside"
                outside.mkdir()
                (outside / "payload.bin").write_bytes(b"attacker directory")
                moved = root / "nested-held"
                root_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                original_open = evidence_snapshot.os.open
                replaced = False

                def open_then_replace(path, flags, *args, **kwargs):
                    nonlocal replaced
                    fd = original_open(path, flags, *args, **kwargs)
                    if path == "nested" and not replaced:
                        nested.rename(moved)
                        nested.symlink_to(outside, target_is_directory=True)
                        replaced = True
                    return fd

                try:
                    with mock.patch("tools.evidence_snapshot.os.open", side_effect=open_then_replace):
                        if reader_name == "read_file_at":
                            result = evidence_snapshot.read_file_at(root_fd, "nested/payload.bin")
                            self.assertEqual(result, b"original directory")
                        else:
                            digest, size, retained = evidence_snapshot.hash_file_at(
                                root_fd, "nested/payload.bin"
                            )
                            self.assertEqual(digest, hashlib.sha256(b"original directory").hexdigest())
                            self.assertEqual(size, len(b"original directory"))
                            self.assertIsNone(retained)
                    self.assertTrue(replaced)
                    self.assertEqual((outside / "payload.bin").read_bytes(), b"attacker directory")
                finally:
                    os.close(root_fd)

    def test_relative_readers_close_new_directory_fd_if_previous_close_raises(self):
        import errno
        import tempfile
        from pathlib import Path
        from unittest import mock
        from tools import evidence_snapshot

        for reader_name in ("read_file_at", "hash_file_at"):
            with self.subTest(reader=reader_name), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                nested = root / "nested"
                nested.mkdir()
                (nested / "payload.bin").write_bytes(b"payload")
                root_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                real_open = evidence_snapshot.os.open
                real_close = evidence_snapshot.os.close
                opened = []
                failed_once = False

                def tracking_open(*args, **kwargs):
                    fd = real_open(*args, **kwargs)
                    opened.append(fd)
                    return fd

                def close_then_raise(fd):
                    nonlocal failed_once
                    real_close(fd)
                    if opened and fd != root_fd and not failed_once:
                        failed_once = True
                        raise OSError(errno.EIO, "injected close failure")

                try:
                    with mock.patch("tools.evidence_snapshot.os.open", side_effect=tracking_open), \
                         mock.patch("tools.evidence_snapshot.os.close", side_effect=close_then_raise):
                        with self.assertRaisesRegex(OSError, "injected close failure"):
                            if reader_name == "read_file_at":
                                evidence_snapshot.read_file_at(root_fd, "nested/payload.bin")
                            else:
                                evidence_snapshot.hash_file_at(root_fd, "nested/payload.bin")

                    self.assertTrue(failed_once)
                    for fd in opened:
                        with self.subTest(reader=reader_name, fd=fd):
                            with self.assertRaises(OSError):
                                os.fstat(fd)
                finally:
                    os.close(root_fd)

    def test_all_evidence_readers_reject_fifo_without_blocking(self):
        import tempfile
        from pathlib import Path
        from tools.evidence_snapshot import hash_file_at, read_file_at, read_file_snapshot

        if not hasattr(os, "mkfifo"):
            self.skipTest("FIFO creation is unavailable on this platform")

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            fifo = root / "evidence.fifo"
            os.mkfifo(fifo)
            root_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                with self.assertRaisesRegex(OSError, "not a regular file"):
                    read_file_snapshot(fifo)
                with self.assertRaisesRegex(OSError, "not a regular file"):
                    read_file_at(root_fd, "evidence.fifo")
                with self.assertRaisesRegex(OSError, "not a regular file"):
                    hash_file_at(root_fd, "evidence.fifo")
            finally:
                os.close(root_fd)

    def test_relative_read_helpers_close_all_owned_descriptors_on_open_failure(self):
        import errno
        import tempfile
        from pathlib import Path
        from unittest import mock
        from tools import evidence_snapshot

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            nested = root / "nested"
            nested.mkdir()
            target = root / "outside.bin"
            target.write_bytes(b"outside")
            link = nested / "linked.bin"
            link.symlink_to(target)
            root_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            opened = []
            duplicated = []
            real_open = evidence_snapshot.os.open
            real_dup = evidence_snapshot.os.dup

            def tracking_open(*args, **kwargs):
                fd = real_open(*args, **kwargs)
                opened.append(fd)
                return fd

            def tracking_dup(fd):
                duplicate = real_dup(fd)
                duplicated.append(duplicate)
                return duplicate

            try:
                with mock.patch("tools.evidence_snapshot.os.open", side_effect=tracking_open), \
                     mock.patch("tools.evidence_snapshot.os.dup", side_effect=tracking_dup):
                    with self.assertRaises(OSError):
                        evidence_snapshot.read_file_at(root_fd, "nested/linked.bin")
                    with self.assertRaises(OSError):
                        evidence_snapshot.hash_file_at(root_fd, "nested/linked.bin")

                for fd in opened + duplicated:
                    with self.subTest(fd=fd):
                        with self.assertRaises(OSError) as raised:
                            os.fstat(fd)
                        self.assertEqual(raised.exception.errno, errno.EBADF)
            finally:
                os.close(root_fd)

    def test_all_evidence_readers_bound_read_size_to_limit_plus_one(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from tools import evidence_snapshot

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            payload = b"x" * 4096
            target = root / "large.bin"
            target.write_bytes(payload)
            root_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            real_read = evidence_snapshot.os.read

            for reader in (
                lambda: evidence_snapshot.read_file_snapshot(target, max_bytes=1024),
                lambda: evidence_snapshot.read_file_at(root_fd, "large.bin", max_bytes=1024),
                lambda: evidence_snapshot.hash_file_at(root_fd, "large.bin", max_bytes=1024),
            ):
                requested_sizes = []

                def bounded_read(fd, size):
                    requested_sizes.append(size)
                    return real_read(fd, size)

                try:
                    with mock.patch("tools.evidence_snapshot.os.read", side_effect=bounded_read):
                        with self.assertRaisesRegex(OSError, "1024 byte limit"):
                            reader()
                    self.assertEqual(requested_sizes, [1025])
                finally:
                    requested_sizes.clear()
            os.close(root_fd)

    def test_hash_file_at_enforces_limit_when_streaming_without_retaining_bytes(self):
        from tools.evidence_snapshot import hash_file_at

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "large.bin").write_bytes(b"x" * 2048)
            root_fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                with self.assertRaisesRegex(OSError, "exceeds 1024 byte limit"):
                    hash_file_at(root_fd, "large.bin", max_bytes=1024)
            finally:
                os.close(root_fd)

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

    def test_rejects_path_replacement_during_hash_when_ctime_changes(self):
        if not sys.platform.startswith("linux"):
            self.skipTest("Linux rename ctime semantics are the target of this regression")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "evidence.bin"
            replacement = root / "replacement.bin"
            path.write_bytes(b"original-bytes")
            replacement.write_bytes(b"replacement-bytes")

            original_stat = path.stat()
            from tools import evidence_snapshot
            original_read = evidence_snapshot.os.read
            replaced = False
            opened_identity = None
            renamed_stat = None

            def read_then_replace(fd, size):
                nonlocal replaced, opened_identity, renamed_stat
                result = original_read(fd, size)
                if result and not replaced:
                    opened = os.fstat(fd)
                    opened_identity = (opened.st_dev, opened.st_ino)
                    os.replace(replacement, path)
                    renamed_stat = os.fstat(fd)
                    replaced = True
                return result

            with mock.patch("tools.evidence_snapshot.os.read", side_effect=read_then_replace):
                with self.assertRaisesRegex(OSError, "changed while being hashed"):
                    hash_file_snapshot(path)

            self.assertTrue(replaced, "the path replacement must occur during the hash read")
            self.assertIsNotNone(opened_identity)
            self.assertIsNotNone(renamed_stat)
            self.assertEqual(opened_identity, (original_stat.st_dev, original_stat.st_ino))
            self.assertEqual(
                (renamed_stat.st_dev, renamed_stat.st_ino),
                (original_stat.st_dev, original_stat.st_ino),
                "the already-open descriptor must remain bound to the original inode",
            )
            self.assertNotEqual(
                renamed_stat.st_ctime_ns,
                original_stat.st_ctime_ns,
                "Linux rename must update the original inode ctime for this regression",
            )
            self.assertEqual(path.read_bytes(), b"replacement-bytes")
            self.assertNotEqual(path.stat().st_ino, original_stat.st_ino)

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
