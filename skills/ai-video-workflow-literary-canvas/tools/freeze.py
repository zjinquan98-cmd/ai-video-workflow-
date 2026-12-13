"""Freeze verification for the original workflow.

The manifest is never trusted on its own: verification always recomputes the
inventory from the frozen commit object and cross-checks the supplied
manifest against it, so a tampered manifest cannot certify itself.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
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
)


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
    expected = inventory(repo)  # ground truth from the frozen commit object
    supplied = (manifest or {}).get("files") or {}
    manifest_matches_frozen = supplied == expected
    manifest_commit = (manifest or {}).get("original_commit")
    manifest_commit_ok = manifest_commit in (None, ORIGINAL_COMMIT)

    checked = modified = deleted = 0
    modified_paths, deleted_paths = [], []
    for name, record in expected.items():
        path = repo / name
        if path.is_symlink():
            # A symlink is not the frozen regular file, even if it resolves
            # to identical bytes.
            modified += 1
            modified_paths.append(name)
            continue
        if not path.exists():
            deleted += 1
            deleted_paths.append(name)
            continue
        if not path.is_file():
            modified += 1
            modified_paths.append(name)
            continue
        checked += 1
        blob = path.read_bytes()
        if len(blob) != record["size"] or hashlib.sha256(blob).hexdigest() != record["sha256"]:
            modified += 1
            modified_paths.append(name)

    tracked = set(filter(None, run(repo, "ls-files", "-z").split("\0")))
    untracked = set(
        filter(None, run(repo, "ls-files", "--others", "--exclude-standard", "-z").split("\0"))
    )
    unexpected_paths = sorted(
        name for name in (tracked | untracked) - set(expected) if not _allowed(name)
    )
    # -z porcelain: NUL-separated, unquoted paths (spaces/Unicode safe).
    raw_status = run(repo, "status", "--porcelain", "-z",
                     "--untracked-files=all")
    entries = [e for e in raw_status.split("\0") if e]
    status = entries
    dirty_paths = []
    index = 0
    while index < len(entries):
        entry = entries[index]
        code, name = entry[:2], entry[3:]
        dirty_paths.append(name)
        if code[0] in "RC" or code[1] in "RC":
            index += 1
            if index < len(entries):
                dirty_paths.append(entries[index])
        index += 1
    dirty = [name for name in dirty_paths if not _allowed(name)]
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
    out = (repo / args.output).resolve()
    if repo not in out.parents:
        raise SystemExit("freeze manifest output must stay inside the repository")
    if out.is_symlink():
        raise SystemExit("refusing to write freeze manifest through a symlink")
    if args.regenerate or not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        manifest = {
            "schema_version": "literary-canvas-freeze/1.0",
            "original_commit": ORIGINAL_COMMIT,
            "files": inventory(repo),
        }
        tmp = out.with_name(out.name + ".tmp")
        tmp.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.replace(tmp, out)
    manifest = json.loads(out.read_text(encoding="utf-8"))
    result = verify(repo, manifest)
    result["manifest_sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()
    result["manifest_path"] = os.path.relpath(out, repo)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.verify and not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
