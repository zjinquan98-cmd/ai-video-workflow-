"""Race-resistant reads for release evidence files.

Files are opened component-by-component with directory descriptors and O_NOFOLLOW.
The digest is always calculated from bytes read through the same open descriptor.
"""
from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path


def _open_regular_nofollow(path: str | os.PathLike[str]) -> int:
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        raise OSError("race-resistant evidence reads require POSIX dir_fd and O_NOFOLLOW support")

    absolute = os.path.abspath(os.fspath(path))
    parts = Path(absolute).parts
    if not parts or parts[0] != "/" or len(parts) < 2:
        raise OSError(f"invalid absolute evidence path: {path}")

    directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | os.O_NOFOLLOW
    current_fd = os.open("/", directory_flags)
    try:
        for component in parts[1:-1]:
            next_fd = os.open(component, directory_flags, dir_fd=current_fd)
            previous_fd = current_fd
            current_fd = next_fd
            os.close(previous_fd)
        file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=current_fd)
    finally:
        os.close(current_fd)

    try:
        info = os.fstat(file_fd)
        if not stat.S_ISREG(info.st_mode):
            raise OSError(f"evidence input is not a regular file: {path}")
        return file_fd
    except BaseException:
        os.close(file_fd)
        raise


def open_directory_nofollow(path: str | os.PathLike[str]) -> int:
    """Open and pin a directory after rejecting symlinks in every path component."""
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW") or os.open not in os.supports_dir_fd:
        raise OSError("race-resistant evidence reads require POSIX dir_fd and O_NOFOLLOW support")
    absolute = os.path.abspath(os.fspath(path))
    parts = Path(absolute).parts
    if not parts or parts[0] != "/":
        raise OSError(f"invalid absolute evidence directory: {path}")
    directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | os.O_NOFOLLOW
    current_fd = os.open("/", directory_flags)
    try:
        for component in parts[1:]:
            next_fd = os.open(component, directory_flags, dir_fd=current_fd)
            previous_fd = current_fd
            current_fd = next_fd
            os.close(previous_fd)
        return current_fd
    except BaseException:
        os.close(current_fd)
        raise


def _read_open_fd(fd: int, path: object, max_bytes: int | None = None) -> bytes:
    before = os.fstat(fd)
    if not stat.S_ISREG(before.st_mode):
        raise OSError(f"evidence input is not a regular file: {path}")
    chunks: list[bytes] = []
    total = 0
    if max_bytes is not None and max_bytes < 0:
        raise ValueError("max_bytes must be non-negative")
    while True:
        read_size = 1024 * 1024 if max_bytes is None else min(1024 * 1024, max_bytes - total + 1)
        chunk = os.read(fd, max(1, read_size))
        if not chunk:
            break
        total += len(chunk)
        if max_bytes is not None and total > max_bytes:
            raise OSError(f"evidence file exceeds {max_bytes} byte limit: {path}")
        chunks.append(chunk)
    after = os.fstat(fd)
    if _stable_identity(before) != _stable_identity(after):
        raise OSError(f"evidence file changed while being read: {path}")
    if total != before.st_size:
        raise OSError(f"evidence file size changed while being read: {path}")
    return b"".join(chunks)


def read_file_at(
    directory_fd: int,
    relative_path: str | os.PathLike[str],
    *,
    max_bytes: int | None = None,
) -> bytes:
    """Read a regular file beneath an already pinned directory descriptor."""
    relative = Path(relative_path)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise OSError(f"unsafe relative evidence path: {relative_path}")
    directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | os.O_NOFOLLOW
    parent_fd = os.dup(directory_fd)
    try:
        for component in relative.parts[:-1]:
            next_fd = os.open(component, directory_flags, dir_fd=parent_fd)
            previous_fd = parent_fd
            parent_fd = next_fd
            os.close(previous_fd)
        file_fd = os.open(relative.parts[-1], os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=parent_fd)
    finally:
        os.close(parent_fd)
    try:
        return _read_open_fd(file_fd, relative_path, max_bytes)
    finally:
        os.close(file_fd)


def hash_file_at(
    directory_fd: int,
    relative_path: str | os.PathLike[str],
    *,
    include_bytes: bool = False,
    max_bytes: int | None = None,
) -> tuple[str, int, bytes | None]:
    """Stream-hash a file beneath a pinned directory; optionally retain bounded bytes."""
    relative = Path(relative_path)
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise OSError(f"unsafe relative evidence path: {relative_path}")
    directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | os.O_NOFOLLOW
    parent_fd = os.dup(directory_fd)
    try:
        for component in relative.parts[:-1]:
            next_fd = os.open(component, directory_flags, dir_fd=parent_fd)
            previous_fd = parent_fd
            parent_fd = next_fd
            os.close(previous_fd)
        file_fd = os.open(relative.parts[-1], os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=parent_fd)
    finally:
        os.close(parent_fd)
    try:
        before = os.fstat(file_fd)
        if not stat.S_ISREG(before.st_mode):
            raise OSError(f"evidence input is not a regular file: {relative_path}")
        digest = hashlib.sha256()
        chunks: list[bytes] | None = [] if include_bytes else None
        total = 0
        if max_bytes is not None and max_bytes < 0:
            raise ValueError("max_bytes must be non-negative")
        while True:
            read_size = 1024 * 1024 if max_bytes is None else min(1024 * 1024, max_bytes - total + 1)
            chunk = os.read(file_fd, max(1, read_size))
            if not chunk:
                break
            total += len(chunk)
            if max_bytes is not None and total > max_bytes:
                raise OSError(f"structured evidence exceeds {max_bytes} byte limit: {relative_path}")
            digest.update(chunk)
            if chunks is not None:
                chunks.append(chunk)
        after = os.fstat(file_fd)
        if _stable_identity(before) != _stable_identity(after) or total != before.st_size:
            raise OSError(f"evidence file changed while being hashed: {relative_path}")
        return digest.hexdigest(), total, b"".join(chunks) if chunks is not None else None
    finally:
        os.close(file_fd)


def _stable_identity(info: os.stat_result) -> tuple[int, int, int, int, int]:
    return (
        info.st_dev, info.st_ino, info.st_size,
        info.st_mtime_ns, info.st_ctime_ns,
    )


def read_file_snapshot(path: str | os.PathLike[str], *, max_bytes: int | None = None) -> bytes:
    """Read one regular file from a pinned descriptor and reject in-place mutation."""
    fd = _open_regular_nofollow(path)
    try:
        return _read_open_fd(fd, path, max_bytes)
    finally:
        os.close(fd)


def hash_file_snapshot(path: str | os.PathLike[str]) -> tuple[str, int]:
    """Hash one regular file through a pinned descriptor; return digest and read size."""
    fd = _open_regular_nofollow(path)
    try:
        before = os.fstat(fd)
        digest = hashlib.sha256()
        total = 0
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            total += len(chunk)
        after = os.fstat(fd)
        if _stable_identity(before) != _stable_identity(after):
            raise OSError(f"evidence file changed while being hashed: {path}")
        if total != before.st_size:
            raise OSError(f"evidence file size changed while being hashed: {path}")
        return digest.hexdigest(), total
    finally:
        os.close(fd)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
