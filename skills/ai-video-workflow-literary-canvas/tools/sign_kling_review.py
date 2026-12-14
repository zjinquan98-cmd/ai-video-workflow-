"""Create a signed human-review record using a local Ed25519 private key.

The private key is read securely and is never printed, copied, or stored by this tool.
The output is create-only; existing files are never overwritten.
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from pathlib import Path

import kling_paid_gate_cli as PAID_GATE


MAX_PRIVATE_KEY_BYTES = 16 * 1024


def read_private_key_secure(path: str) -> str:
    """Read a repo-external, owner-only regular key file without following any path symlink."""
    candidate = Path(os.path.abspath(os.fspath(path)))
    repository_root = Path(PAID_GATE.GATE.ROOT).absolute()
    try:
        candidate.relative_to(repository_root)
    except ValueError:
        pass
    else:
        raise ValueError("private key must be stored outside the repository")

    required = (
        hasattr(os, "O_DIRECTORY")
        and hasattr(os, "O_NOFOLLOW")
        and os.open in os.supports_dir_fd
    )
    if not required:
        raise OSError("private-key access requires POSIX dir_fd and no-follow support")
    if not candidate.name or candidate.name in {".", ".."}:
        raise ValueError("private-key path must name a file")

    directory_fd = os.open(
        candidate.anchor, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    )
    try:
        for component in candidate.parent.parts[1:]:
            if component in {"", ".", ".."}:
                raise ValueError("private-key path contains an invalid directory component")
            next_fd = os.open(
                component,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=directory_fd,
            )
            os.close(directory_fd)
            directory_fd = next_fd

        key_fd = os.open(
            candidate.name,
            os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0),
            dir_fd=directory_fd,
        )
        try:
            metadata = os.fstat(key_fd)
            if not stat.S_ISREG(metadata.st_mode):
                raise ValueError("private-key target must be a regular file")
            if hasattr(os, "getuid") and metadata.st_uid != os.getuid():
                raise ValueError("private-key file must be owned by the current user")
            if metadata.st_mode & 0o077:
                raise ValueError("private-key file permissions must not grant group or other access")
            if metadata.st_nlink != 1:
                raise ValueError("private-key file must not have additional hard links")
            if metadata.st_size > MAX_PRIVATE_KEY_BYTES:
                raise ValueError("private-key file exceeds the 16 KiB safety limit")
            initial_identity = (
                metadata.st_dev, metadata.st_ino, metadata.st_uid, metadata.st_mode,
                metadata.st_nlink, metadata.st_size, metadata.st_mtime_ns, metadata.st_ctime_ns,
            )
            chunks = []
            total = 0
            while True:
                chunk = os.read(key_fd, min(4096, MAX_PRIVATE_KEY_BYTES + 1 - total))
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_PRIVATE_KEY_BYTES:
                    raise ValueError("private-key file exceeds the 16 KiB safety limit")
                chunks.append(chunk)
            final_metadata = os.fstat(key_fd)
            final_identity = (
                final_metadata.st_dev, final_metadata.st_ino, final_metadata.st_uid,
                final_metadata.st_mode, final_metadata.st_nlink, final_metadata.st_size,
                final_metadata.st_mtime_ns, final_metadata.st_ctime_ns,
            )
            if final_identity != initial_identity or total != metadata.st_size:
                raise ValueError("private-key file changed while it was being read")
            return b"".join(chunks).decode("ascii")
        finally:
            os.close(key_fd)
    finally:
        os.close(directory_fd)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-record", required=True, help="unsigned review JSON with exact review fields")
    parser.add_argument("--private-key", required=True, help="local Ed25519 private key PEM; never commit this file")
    parser.add_argument("--key-id", required=True, help="key ID already registered in the pinned trust store")
    parser.add_argument("--output", required=True, help="new signed JSON output path; create-only")
    args = parser.parse_args(argv)
    try:
        review_text = PAID_GATE.GATE.CLI.read_text_secure(Path(args.review_record))
        review = PAID_GATE.GATE.VALIDATE.strict_loads(review_text)
        private_key_pem = read_private_key_secure(args.private_key)
        signed = PAID_GATE.REVIEW_SIGNATURE.sign_review_record(
            review, private_key_pem, args.key_id)
        output = json.dumps(signed, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        PAID_GATE.GATE.CLI.write_text_secure(Path(args.output), output, replace=False)
        print(json.dumps({
            "status": "SIGNED_NOT_RELEASED",
            "algorithm": "Ed25519",
            "key_id": args.key_id,
            "output": str(Path(args.output).absolute()),
            "warning": "Signing does not establish trust. Release still requires an externally pinned trust store.",
        }, ensure_ascii=False))
        return 0
    except (OSError, ValueError, PAID_GATE.REVIEW_SIGNATURE.ReviewSignatureError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
