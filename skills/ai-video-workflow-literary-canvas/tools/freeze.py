"""Secure freeze verification for the immutable original workflow."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import os
import stat
import subprocess
import tarfile
from pathlib import Path

ORIGINAL_COMMIT = "21953b70a26c57596e32c225f4042f9758269b19"
ALLOWED = (
    "skills/ai-video-workflow-literary-canvas/",
    "runs/literary-canvas/",
)
ALLOWED_EXACT = (
    ".github/workflows/literary-canvas-ci.yml",
    ".agents/skills/ai-video-workflow-literary-canvas/SKILL.md",
    ".github/workflows/literary-canvas-media.yml",
)


def _load_secure_io():
    cli_path = Path(__file__).with_name("cli.py")
    spec = importlib.util.spec_from_file_location("literary_canvas_freeze_cli", cli_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load secure I/O from {cli_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.read_text_secure, module.write_text_secure


read_text_secure, write_text_secure = _load_secure_io()


def _reject_json_constant(value):
    raise ValueError(f"invalid JSON constant: {value}")


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key: {key}")
        result[key] = value
    return result


def secure_read_bytes(root, value):
    """Read a repository file without following symlinks or escaping root."""
    root = Path(root).resolve()
    raw = Path(value)
    candidate = Path(os.path.abspath(os.fspath(raw if raw.is_absolute() else root / raw)))
    try:
        relative = candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("manifest path escapes repository root") from exc
    parts = relative.parts
    if not parts or any(part in {"", ".", ".."} for part in parts):
        raise ValueError("manifest path contains an invalid component")
    if not (
        hasattr(os, "O_NOFOLLOW")
        and hasattr(os, "O_DIRECTORY")
        and os.open in os.supports_dir_fd
    ):
        raise OSError("secure manifest reads require POSIX dir_fd and no-follow support")

    directory_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for component in parts[:-1]:
            next_fd = os.open(
                component,
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=directory_fd,
            )
            os.close(directory_fd)
            directory_fd = next_fd
        file_fd = os.open(
            parts[-1],
            os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0),
            dir_fd=directory_fd,
        )
        try:
            metadata = os.fstat(file_fd)
            if not stat.S_ISREG(metadata.st_mode):
                raise ValueError("manifest target is not a regular file")
            chunks = []
            while True:
                chunk = os.read(file_fd, 1024 * 1024)
                if not chunk:
                    break
                chunks.append(chunk)
            return b"".join(chunks)
        finally:
            os.close(file_fd)
    finally:
        os.close(directory_fd)


def run(repo, *args, binary=False):
    proc = subprocess.run(
        ["git", *args], cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace"))
    return proc.stdout if binary else proc.stdout.decode()


def _allowed(name: str) -> bool:
    return name in ALLOWED_EXACT or any(name.startswith(x) for x in ALLOWED)


def inventory(repo):
    """SHA-256 inventory of every regular file in the frozen commit."""
    data = run(repo, "archive", "--format=tar", ORIGINAL_COMMIT, binary=True)
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tf:
        for member in tf.getmembers():
            if member.isfile():
                blob = tf.extractfile(member).read()
                files[member.name] = {
                    "sha256": hashlib.sha256(blob).hexdigest(),
                    "size": len(blob),
                }
    return files


def _status_paths(status_lines):
    """Expand porcelain status lines, splitting rename old -> new pairs."""
    paths = []
    for line in status_lines:
        rest = line[3:]
        if " -> " in rest:
            old, new = rest.split(" -> ", 1)
            paths.extend([old.strip('"'), new.strip('"')])
        elif rest:
            paths.append(rest.strip('"'))
    return paths


def verify(repo, manifest):
    repo = Path(repo)
    expected = inventory(repo)
    supplied = (manifest or {}).get("files") or {}
    manifest_matches_frozen = supplied == expected
    manifest_commit = (manifest or {}).get("original_commit")
    manifest_commit_ok = manifest_commit in (None, ORIGINAL_COMMIT)

    checked = modified = deleted = 0
    modified_paths, deleted_paths = [], []
    for name, record in expected.items():
        try:
            blob = secure_read_bytes(repo, name)
        except FileNotFoundError:
            deleted += 1
            deleted_paths.append(name)
            continue
        except (OSError, ValueError):
            modified += 1
            modified_paths.append(name)
            continue
        checked += 1
        if (
            len(blob) != record["size"]
            or hashlib.sha256(blob).hexdigest() != record["sha256"]
        ):
            modified += 1
            modified_paths.append(name)

    tracked = set(filter(None, run(repo, "ls-files", "-z").split("\0")))
    untracked = set(
        filter(None, run(repo, "ls-files", "--others", "--exclude-standard", "-z").split("\0"))
    )
    unexpected_paths = sorted(
        name for name in (tracked | untracked) - set(expected) if not _allowed(name)
    )
    status = run(repo, "status", "--porcelain", "--untracked-files=all").splitlines()
    dirty = [name for name in _status_paths(status) if not _allowed(name)]
    passed = (
        manifest_matches_frozen
        and manifest_commit_ok
        and checked == len(expected)
        and modified == deleted == len(unexpected_paths) == 0
        and not dirty
    )
    return {
        "original_commit": ORIGINAL_COMMIT,
        "checked": checked,
        "modified": modified,
        "deleted": deleted,
        "unexpected_added": len(unexpected_paths),
        "modified_paths": sorted(modified_paths),
        "deleted_paths": sorted(deleted_paths),
        "unexpected_added_paths": unexpected_paths,
        "manifest_matches_frozen_commit": manifest_matches_frozen,
        "manifest_original_commit_ok": manifest_commit_ok,
        "original_paths_git_clean": not dirty,
        "original_dirty_status": dirty,
        "git_status": status,
        "passed": passed,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=".")
    parser.add_argument(
        "--output", default="runs/literary-canvas/freeze-manifest.json"
    )
    parser.add_argument("--verify", action="store_true")
    parser.add_argument(
        "--regenerate",
        action="store_true",
        help="rewrite the manifest from the frozen commit before verifying",
    )
    args = parser.parse_args()
    repo = Path(args.repo).resolve()
    output = Path(os.path.abspath(os.fspath(repo / args.output)))
    try:
        relative_output = output.relative_to(repo)
    except ValueError as exc:
        raise ValueError("freeze manifest output must remain inside the repository") from exc
    relative_name = relative_output.as_posix()
    if not relative_name.startswith("runs/literary-canvas/"):
        raise ValueError("freeze manifest output must remain under runs/literary-canvas/")

    manifest_bytes = None
    if not args.regenerate:
        try:
            manifest_bytes = secure_read_bytes(repo, output)
        except FileNotFoundError:
            pass
    if manifest_bytes is None:
        manifest = {
            "schema_version": "literary-canvas-freeze/1.0",
            "original_commit": ORIGINAL_COMMIT,
            "files": inventory(repo),
        }
        manifest_bytes = (
            json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        ).encode("utf-8")
        write_text_secure(output, manifest_bytes.decode("utf-8"))

    manifest = json.loads(
        manifest_bytes.decode("utf-8"),
        parse_constant=_reject_json_constant,
        object_pairs_hook=_unique_json_object,
    )
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != "literary-canvas-freeze/1.0"
        or manifest.get("original_commit") != ORIGINAL_COMMIT
    ):
        raise ValueError("freeze manifest schema or original commit does not match")
    result = verify(repo, manifest)
    result["manifest_sha256"] = hashlib.sha256(manifest_bytes).hexdigest()
    result["manifest_path"] = relative_name
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.verify and not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
