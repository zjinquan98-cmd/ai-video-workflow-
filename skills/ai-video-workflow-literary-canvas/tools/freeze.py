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
    ".agents/skills/ai-video-workflow-literary-canvas/",
    "runs/literary-canvas/",
)
ALLOWED_EXACT = (".github/workflows/literary-canvas-ci.yml",)


def _load_secure_writer():
    cli_path = Path(__file__).with_name("cli.py")
    spec = importlib.util.spec_from_file_location("literary_canvas_freeze_cli", cli_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load secure writer from {cli_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.write_text_secure


write_text_secure = _load_secure_writer()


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
    process = subprocess.run(
        ["git", *args],
        cwd=repo,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if process.returncode:
        raise RuntimeError(process.stderr.decode("utf-8", "replace"))
    return process.stdout if binary else process.stdout.decode()


def inventory(repo):
    data = run(repo, "archive", "--format=tar", ORIGINAL_COMMIT, binary=True)
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for member in archive.getmembers():
            if member.isfile():
                content = archive.extractfile(member).read()
                files[member.name] = {
                    "sha256": hashlib.sha256(content).hexdigest(),
                    "size": len(content),
                }
    return files


def verify(repo, manifest):
    expected = manifest["files"]
    if not isinstance(expected, dict):
        raise ValueError("manifest files must be an object")
    # The manifest is an input, not a trust root. Rebuild the expected inventory
    # from the immutable Git archive so deleting or rewriting manifest entries
    # cannot silently shrink the set of protected original files.
    authoritative = inventory(repo)
    if expected != authoritative:
        raise ValueError("freeze manifest inventory does not match the frozen original commit")
    checked = modified = deleted = unexpected = 0

    for name, record in expected.items():
        if not isinstance(name, str) or not isinstance(record, dict):
            raise ValueError("manifest entries must map relative paths to objects")
        try:
            content = secure_read_bytes(repo, name)
        except FileNotFoundError:
            deleted += 1
            continue
        except (OSError, ValueError):
            modified += 1
            continue
        checked += 1
        size = record.get("size")
        checksum = record.get("sha256")
        if (
            not isinstance(size, int)
            or isinstance(size, bool)
            or not isinstance(checksum, str)
            or len(checksum) != 64
            or len(content) != size
            or hashlib.sha256(content).hexdigest() != checksum
        ):
            modified += 1

    tracked = set(filter(None, run(repo, "ls-files", "-z").split("\0")))
    untracked = set(filter(None, run(repo, "ls-files", "--others", "--exclude-standard", "-z").split("\0")))
    for name in (tracked | untracked) - set(expected):
        if not (name in ALLOWED_EXACT or any(name.startswith(prefix) for prefix in ALLOWED)):
            unexpected += 1

    status = run(repo, "status", "--porcelain", "--untracked-files=all").splitlines()
    dirty = [
        item for item in status
        if item[3:] and not any(item[3:].startswith(prefix) for prefix in ALLOWED)
    ]
    return {
        "original_commit": ORIGINAL_COMMIT,
        "checked": checked,
        "modified": modified,
        "deleted": deleted,
        "unexpected_added": unexpected,
        "original_paths_git_clean": not dirty,
        "original_dirty_status": dirty,
        "git_status": status,
        "passed": (
            checked == len(expected)
            and modified == deleted == unexpected == 0
            and not dirty
        ),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=".")
    parser.add_argument("--output", default="runs/literary-canvas/freeze-manifest.json")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()

    repo = Path(args.repo).resolve()
    output = Path(os.path.abspath(os.fspath(repo / args.output)))
    try:
        manifest_bytes = secure_read_bytes(repo, output)
    except FileNotFoundError:
        manifest = {
            "schema_version": "literary-canvas-freeze/1.0",
            "original_commit": ORIGINAL_COMMIT,
            "files": inventory(repo),
        }
        manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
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
    result["manifest_path"] = str(output.relative_to(repo))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.verify and not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
