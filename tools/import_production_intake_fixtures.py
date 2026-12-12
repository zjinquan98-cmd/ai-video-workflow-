#!/usr/bin/env python3
"""Verify and transactionally publish the audited 37-record intake package.

A durable PREPARED/COMMITTED journal supports recovery after process termination.
This is not a power-loss durability guarantee; destinations are never overwritten.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import ctypes
import errno
import fcntl
import json
import os
import shutil
import secrets
import stat
import tempfile
import zipfile
from contextlib import contextmanager
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Callable

EXPECTED_COUNTS = {
    "media_frame_evidence": 10,
    "frame_sample_plan": 10,
    "kling_asset_preflight": 8,
    "media_technical_qc_report": 9,
}
EXPECTED_MANIFEST_SHA256 = "0279ff8a0d817d3a8c94c6069e7676c907204b53c6ee93aa2ae253347291b111"
EXPECTED_IMPORTED_MANIFEST_SHA256 = "__EXPECTED_IMPORTED_MANIFEST_SHA256__"


class PublicationRollbackError(RuntimeError):
    """Publication failed and one or more outputs could not be rolled back."""

FIXTURE_REL = Path("tests/fixtures/production-intake/full-inventory")
MANIFEST_REL = Path("tests/fixtures/production-intake/full-inventory-manifest.json")
TEST_REL = Path("tests/integration/test_full_production_intake_inventory.py")

CI_TEST_SOURCE = r'''"""Full production-intake inventory, cross-record, and official CLI checks."""
from __future__ import annotations
from collections import Counter
from fractions import Fraction
import hashlib
import json
import math
import os
import subprocess
import stat
import sys
import unittest
from pathlib import Path
from pathlib import PurePosixPath
from tools.evidence_snapshot import open_directory_nofollow, read_file_at, read_file_snapshot

ROOT = Path(os.path.abspath(__file__)).parents[2]
FIXTURE_ROOT = ROOT / "tests/fixtures/production-intake/full-inventory"
MANIFEST = ROOT / "tests/fixtures/production-intake/full-inventory-manifest.json"
EXPECTED_IMPORTED_MANIFEST_SHA256 = "__EXPECTED_IMPORTED_MANIFEST_SHA256__"
EXPECTED = {
    "media_frame_evidence": 10,
    "frame_sample_plan": 10,
    "kling_asset_preflight": 8,
    "media_technical_qc_report": 9,
}

def _assert_no_symlink_path(path, root):
    path = Path(path)
    root = Path(root)
    try:
        relative = path.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"Path escapes repository root: {path}") from exc
    cursor = root
    if cursor.is_symlink():
        raise ValueError(f"Symlinked repository root is not permitted: {cursor}")
    for part in relative.parts:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError(f"Symlinked path component is not permitted: {cursor}")


_assert_no_symlink_path(ROOT, Path(ROOT.anchor))
_assert_no_symlink_path(Path(__file__), ROOT)


class FullProductionIntakeInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _assert_no_symlink_path(MANIFEST, ROOT)
        if not MANIFEST.is_file():
            raise ValueError(f"Manifest is not a regular file: {MANIFEST}")
        _assert_no_symlink_path(FIXTURE_ROOT, ROOT)
        if not FIXTURE_ROOT.is_dir():
            raise ValueError(f"Fixture root is not a directory: {FIXTURE_ROOT}")
        cls.fixture_root_fd = open_directory_nofollow(FIXTURE_ROOT)
        cls.addClassCleanup(os.close, cls.fixture_root_fd)
        manifest_raw = read_file_snapshot(MANIFEST, max_bytes=1024 * 1024)
        actual_manifest_hash = hashlib.sha256(manifest_raw).hexdigest()
        if actual_manifest_hash != EXPECTED_IMPORTED_MANIFEST_SHA256:
            raise ValueError(
                f"Imported manifest SHA-256 mismatch: {actual_manifest_hash} != "
                f"{EXPECTED_IMPORTED_MANIFEST_SHA256}"
            )
        cls.manifest = json.loads(manifest_raw)
        cls.records = cls.manifest["records"]["files"]
        cls.payloads = {}
        cls.by_schema = {name: [] for name in EXPECTED}
        root = FIXTURE_ROOT
        for record in cls.records:
            rel = record.get("archive_path")
            if not isinstance(rel, str) or not rel:
                raise ValueError(f"Manifest archive_path must be a non-empty string: {rel!r}")
            pure = PurePosixPath(rel)
            if (pure.is_absolute()
                    or any(part in {"", ".", ".."} for part in rel.split("/"))
                    or "\\" in rel or ":" in pure.parts[0]):
                raise ValueError(f"Unsafe manifest archive_path: {rel!r}")
            path = root.joinpath(*pure.parts)
            expected_bytes = record.get("bytes")
            if isinstance(expected_bytes, bool) or not isinstance(expected_bytes, int) or expected_bytes < 1:
                raise ValueError(f"Invalid byte count in manifest for {rel}")
            raw = read_file_at(cls.fixture_root_fd, rel, max_bytes=expected_bytes)
            if len(raw) != expected_bytes:
                raise ValueError(f"Fixture byte count mismatch before JSON parse: {rel}")
            expected_digest = record.get("sha256")
            if (not isinstance(expected_digest, str) or len(expected_digest) != 64
                    or any(ch not in "0123456789abcdef" for ch in expected_digest)):
                raise ValueError(f"Invalid SHA-256 in manifest for {rel}")
            actual_digest = hashlib.sha256(raw).hexdigest()
            if actual_digest != expected_digest:
                raise ValueError(f"Fixture SHA-256 mismatch before JSON parse: {rel}")
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError(f"Fixture root is not a JSON object: {rel}")
            cls.payloads[rel] = payload
            cls.by_schema[record["schema"]].append(payload)

    def test_manifest_inventory_and_hashes_are_exact(self):
        self.assertEqual(len(self.records), 37)
        self.assertEqual(self.manifest["records"]["by_schema"], EXPECTED)
        self.assertEqual(dict(Counter(r["schema"] for r in self.records)), EXPECTED)
        self.assertEqual(self.manifest["archive"]["entry_count"], 37)
        declared = set()
        for record in self.records:
            rel = record["archive_path"]
            pure = PurePosixPath(rel)
            self.assertTrue(rel and not pure.is_absolute(), rel)
            self.assertNotIn("", rel.split("/"), rel)
            self.assertNotIn(".", pure.parts, rel)
            self.assertNotIn("..", pure.parts, rel)
            self.assertNotIn("\\", rel, rel)
            self.assertNotIn(":", pure.parts[0], rel)
            self.assertNotIn(rel, declared)
            declared.add(rel)
            raw = read_file_at(self.fixture_root_fd, rel, max_bytes=record["bytes"])
            self.assertEqual(len(raw), record["bytes"], rel)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), record["sha256"], rel)
            self.assertIsInstance(json.loads(raw), dict, rel)
        actual = set()
        def raise_walk_error(error):
            raise error
        for directory, dirnames, filenames, directory_fd in os.fwalk(
            ".", follow_symlinks=False, dir_fd=self.fixture_root_fd, onerror=raise_walk_error
        ):
            for dirname in dirnames:
                info = os.stat(dirname, dir_fd=directory_fd, follow_symlinks=False)
                self.assertTrue(stat.S_ISDIR(info.st_mode), f"Symlink or non-directory entry: {directory}/{dirname}")
            for filename in filenames:
                info = os.stat(filename, dir_fd=directory_fd, follow_symlinks=False)
                self.assertTrue(stat.S_ISREG(info.st_mode), f"Symlink or non-regular file: {directory}/{filename}")
                self.assertTrue(filename.endswith(".json"), f"Unexpected non-JSON file: {directory}/{filename}")
                actual.add(PurePosixPath(directory, filename).as_posix())
        self.assertEqual(actual, declared)

    def test_manifest_asset_ids_match_each_record_payload(self):
        identity_fields = {
            "media_frame_evidence": "video_asset_id",
            "frame_sample_plan": "video_asset_id",
            "kling_asset_preflight": "asset_id",
            "media_technical_qc_report": "video_asset_id",
        }
        for record in self.records:
            payload = self.payloads[record["archive_path"]]
            field = identity_fields[record["schema"]]
            with self.subTest(path=record["archive_path"]):
                self.assertEqual(record["asset_id"], payload[field])

    def test_all_ten_frame_plans_match_their_extracted_evidence(self):
        plans = {p["video_asset_id"]: p for p in self.by_schema["frame_sample_plan"]}
        manifests = {p["video_asset_id"]: p for p in self.by_schema["media_frame_evidence"]}
        self.assertEqual(len(plans), 10)
        self.assertEqual(len(manifests), 10)
        self.assertEqual(set(plans), set(manifests))
        self.assertEqual(sum(len(p["samples"]) for p in plans.values()), 209)
        self.assertEqual(sum(len(p["samples"]) for p in manifests.values()), 209)
        for asset_id, plan in plans.items():
            manifest = manifests[asset_id]
            with self.subTest(asset_id=asset_id):
                self.assertEqual(plan["project_id"], manifest["project_id"])
                self.assertEqual(plan["video_asset_id"], manifest["video_asset_id"])
                self.assertEqual(manifest["sample_count"], len(manifest["samples"]))
                plan_ids = [s["sample_id"] for s in plan["samples"]]
                evidence_ids = [s["sample_id"] for s in manifest["samples"]]
                self.assertEqual(len(plan_ids), len(set(plan_ids)))
                self.assertEqual(len(evidence_ids), len(set(evidence_ids)))
                fields = ("sample_id", "shot_id", "timestamp_seconds", "purpose")
                self.assertEqual(
                    [tuple(s[f] for f in fields) for s in plan["samples"]],
                    [tuple(s[f] for f in fields) for s in manifest["samples"]],
                )

    def test_all_preflight_records_match_their_qc_source_measurements(self):
        preflights = {p["asset_id"]: p for p in self.by_schema["kling_asset_preflight"]}
        reports = {p["video_asset_id"]: p for p in self.by_schema["media_technical_qc_report"]}
        self.assertEqual(len(preflights), 8)
        self.assertEqual(len(reports), 9)
        self.assertTrue(set(preflights).issubset(reports))
        for asset_id, preflight in preflights.items():
            qc = reports[asset_id]
            with self.subTest(asset_id=asset_id):
                self.assertEqual(preflight["file_name"], qc["video_file_name"])
                self.assertEqual(preflight["sha256"], qc["video_sha256"])
                meta, media = preflight["metadata"], qc["media"]
                video = media["video"]
                self.assertEqual(meta["width"], video["width"])
                self.assertEqual(meta["height"], video["height"])
                self.assertEqual(meta["codec"], video["codec"])
                self.assertEqual(meta["container_format"], media["container_format"])
                self.assertIsNotNone(media["duration_seconds"])
                self.assertTrue(math.isclose(meta["duration_seconds"], media["duration_seconds"], rel_tol=0.0, abs_tol=0.000001))
                self.assertEqual(Fraction(str(meta["frame_rate"])), Fraction(video["frame_rate"]))

    def _assert_preflight_matches_frame_manifest(self, preflight, manifest):
        self.assertEqual(preflight["asset_id"], manifest["video_asset_id"])
        self.assertEqual(preflight["file_name"], manifest["video_file_name"])
        self.assertEqual(preflight["sha256"], manifest["video_sha256"])

    def test_preflight_identity_is_directly_bound_to_frame_manifest_and_rejects_tampering(self):
        preflights = {p["asset_id"]: p for p in self.by_schema["kling_asset_preflight"]}
        manifests = {p["video_asset_id"]: p for p in self.by_schema["media_frame_evidence"]}
        self.assertEqual(len(preflights), 8)
        self.assertEqual(len(manifests), 10)
        self.assertTrue(set(preflights).issubset(manifests))
        for asset_id, preflight in preflights.items():
            manifest = manifests[asset_id]
            with self.subTest(asset_id=asset_id):
                self._assert_preflight_matches_frame_manifest(preflight, manifest)

        asset_id = sorted(preflights)[0]
        original = preflights[asset_id]
        manifest = manifests[asset_id]
        for field, tampered_value in (
            ("asset_id", "TAMPERED_ASSET_ID"),
            ("file_name", "tampered-source.mp4"),
            ("sha256", "0" * 64),
        ):
            with self.subTest(tampered_field=field):
                tampered = dict(original)
                tampered[field] = tampered_value
                with self.assertRaises(AssertionError):
                    self._assert_preflight_matches_frame_manifest(tampered, manifest)

    def _assert_qc_matches_frame_manifest(self, qc, manifest):
        self.assertEqual(qc["project_id"], manifest["project_id"])
        self.assertEqual(qc["video_file_name"], manifest["video_file_name"])
        self.assertEqual(qc["video_sha256"], manifest["video_sha256"])

    def test_qc_identity_is_directly_bound_to_frame_manifest_and_rejects_tampering(self):
        reports = {p["video_asset_id"]: p for p in self.by_schema["media_technical_qc_report"]}
        manifests = {p["video_asset_id"]: p for p in self.by_schema["media_frame_evidence"]}
        self.assertEqual(len(reports), 9)
        self.assertEqual(len(manifests), 10)
        self.assertTrue(set(reports).issubset(manifests))
        for asset_id, qc in reports.items():
            manifest = manifests[asset_id]
            with self.subTest(asset_id=asset_id):
                self._assert_qc_matches_frame_manifest(qc, manifest)

        asset_id = sorted(reports)[0]
        original = reports[asset_id]
        manifest = manifests[asset_id]
        for field, tampered_value in (
            ("project_id", "TAMPERED_PROJECT_ID"),
            ("video_file_name", "tampered-source.mp4"),
            ("video_sha256", "0" * 64),
        ):
            with self.subTest(tampered_field=field):
                tampered = dict(original)
                tampered[field] = tampered_value
                with self.assertRaises(AssertionError):
                    self._assert_qc_matches_frame_manifest(tampered, manifest)

    def test_all_37_real_intake_records_pass_official_validate_artifact_cli(self):
        for record in self.records:
            schema = record["schema"]
            path = FIXTURE_ROOT / record["archive_path"]
            with self.subTest(schema=schema, path=record["archive_path"]):
                result = subprocess.run(
                    [sys.executable, "-m", "tools.validate_artifact", "--schema", schema, "--input", str(path)],
                    cwd=ROOT, capture_output=True, text=True, check=False, timeout=30,
                )
                combined = result.stdout + result.stderr
                self.assertEqual(result.returncode, 0, msg=f"{record['archive_path']}\n{combined}")
                self.assertIn("PASS:", result.stdout, msg=f"{record['archive_path']}\n{combined}")

if __name__ == "__main__":
    unittest.main()
'''


def _render_ci_test_source(manifest_bytes: bytes) -> str:
    """Bind the generated CI verifier to the exact staged Manifest bytes."""
    digest = hashlib.sha256(manifest_bytes).hexdigest()
    if CI_TEST_SOURCE.count(EXPECTED_IMPORTED_MANIFEST_SHA256) != 1:
        raise ValueError("Generated CI verifier must contain exactly one Manifest digest placeholder")
    return CI_TEST_SOURCE.replace(EXPECTED_IMPORTED_MANIFEST_SHA256, digest)


def _safe_relative_path(name: str) -> PurePosixPath:
    if not isinstance(name, str) or not name:
        raise ValueError("Manifest archive_path must be a non-empty string")
    rel = PurePosixPath(name)
    if rel.is_absolute() or any(p in {"", ".", ".."} for p in name.split("/")) or "\\" in name or ":" in rel.parts[0]:
        raise ValueError(f"Unsafe archive path: {name!r}")
    return rel


def _reject_symlink_components(path: Path, *, label: str) -> Path:
    """Return an absolute lexical path after rejecting symlinks in every component.

    Do not call Path.resolve() first: it follows links and erases the evidence
    this guard is intended to detect.
    """
    candidate = Path(os.fspath(path))
    if any(part == ".." for part in candidate.parts):
        raise ValueError(f"Parent traversal is not permitted in input path ({label}): {candidate}")
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    cursor = Path(candidate.anchor)
    for part in candidate.parts[1:]:
        cursor = cursor / part
        if cursor.is_symlink():
            raise ValueError(f"Symlinked input path component is not permitted ({label}): {cursor}")
    return candidate


@contextmanager
def _open_regular_file_nofollow(path: Path, *, label: str, after_parent_open=None):
    """Open one regular file through held no-follow directory descriptors.

    Each path component is opened relative to the already-held parent dirfd.
    The final file descriptor is the sole source for fstat, hashing and reading.
    POSIX dir_fd + O_NOFOLLOW support is required; unsupported platforms fail closed.
    """
    if os.open not in os.supports_dir_fd or not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
        raise OSError("Race-resistant importer requires POSIX dir_fd, O_NOFOLLOW and O_DIRECTORY support")
    candidate = Path(os.fspath(path))
    if any(part == ".." for part in candidate.parts):
        raise ValueError(f"Parent traversal is not permitted in {label} path: {candidate}")
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    if not candidate.name or candidate.name in {".", ".."}:
        raise ValueError(f"{label} path must identify a regular file: {candidate}")
    directory_fd = os.open(candidate.anchor, os.O_RDONLY | os.O_DIRECTORY)
    file_fd = None
    try:
        for part in candidate.parts[1:-1]:
            try:
                next_fd = os.open(
                    part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                    dir_fd=directory_fd,
                )
            except OSError as exc:
                raise ValueError(
                    f"Symlinked input path component or non-directory is not permitted ({label}): {part}"
                ) from exc
            previous_fd = directory_fd
            directory_fd = next_fd
            os.close(previous_fd)
        if after_parent_open is not None:
            after_parent_open()
        try:
            file_fd = os.open(
                candidate.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                dir_fd=directory_fd,
            )
        except OSError as exc:
            raise ValueError(
                f"Symlinked input path component or non-regular object is not permitted ({label}): {candidate.name}"
            ) from exc
        if not stat.S_ISREG(os.fstat(file_fd).st_mode):
            raise ValueError(f"{label.capitalize()} input must be a regular file: {candidate}")
        yield file_fd
    finally:
        try:
            if file_fd is not None:
                os.close(file_fd)
        finally:
            os.close(directory_fd)


def _read_fd_once(fd: int, *, label: str, max_bytes: int | None = None) -> bytes:
    """Read bounded bytes from an already-open descriptor without reopening its path."""
    if max_bytes is not None and max_bytes < 0:
        raise ValueError(f"{label} byte limit must be non-negative")
    chunks = []
    total = 0
    while True:
        read_size = 1024 * 1024 if max_bytes is None else min(1024 * 1024, max_bytes - total + 1)
        chunk = os.read(fd, max(1, read_size))
        if not chunk:
            break
        total += len(chunk)
        if max_bytes is not None and total > max_bytes:
            raise ValueError(f"{label} exceeds {max_bytes} byte limit")
        chunks.append(chunk)
    return b"".join(chunks)


def verify_package(archive: Path, manifest_path: Path, *, expected_manifest_sha256: str = EXPECTED_MANIFEST_SHA256):
    """Verify the pinned manifest, archive hash, exact inventory, ZIP safety and record bytes."""
    # Read each untrusted input exactly once from a no-follow descriptor.
    # Hashing and parsing operate on the same immutable byte buffers, so a path
    # replacement cannot switch the object between validation and consumption.
    # Open both untrusted inputs before parsing either one, so an invalid
    # manifest cannot mask an unsafe archive path or file type.
    with _open_regular_file_nofollow(manifest_path, label="manifest") as manifest_fd:
        with _open_regular_file_nofollow(archive, label="archive") as archive_fd:
            archive_stat = os.fstat(archive_fd)
            manifest_raw = _read_fd_once(manifest_fd, label="manifest", max_bytes=1024 * 1024)
            actual_manifest_hash = hashlib.sha256(manifest_raw).hexdigest()
            if actual_manifest_hash != expected_manifest_sha256:
                raise ValueError(
                    f"Manifest SHA-256 mismatch: {actual_manifest_hash} != {expected_manifest_sha256}"
                )
            manifest = json.loads(manifest_raw)
            if not isinstance(manifest, dict):
                raise ValueError("Manifest root must be a JSON object")
            archive_metadata = manifest.get("archive")
            if not isinstance(archive_metadata, dict):
                raise ValueError("Manifest must contain an archive object")
            archive_bytes = archive_metadata.get("bytes")
            if isinstance(archive_bytes, bool) or not isinstance(archive_bytes, int) or archive_bytes < 1:
                raise ValueError("Manifest archive.bytes must be a positive integer")
            actual_bytes = archive_stat.st_size
            if actual_bytes != archive_bytes:
                raise ValueError(f"Archive byte count mismatch: {actual_bytes} != {archive_bytes}")
            archive_raw = _read_fd_once(archive_fd, label="archive", max_bytes=archive_bytes)
    records_metadata = manifest.get("records")
    if not isinstance(records_metadata, dict):
        raise ValueError("Manifest must contain a records object")
    records = records_metadata.get("files")
    if not isinstance(records, list) or any(not isinstance(record, dict) for record in records):
        raise ValueError("Manifest records.files must be an array of JSON objects")
    if len(archive_raw) != actual_bytes:
        raise ValueError("Archive changed while being read from its open descriptor")
    actual_hash = hashlib.sha256(archive_raw).hexdigest()
    expected_hash = archive_metadata.get("sha256")
    if not isinstance(expected_hash, str) or len(expected_hash) != 64 or any(ch not in "0123456789abcdef" for ch in expected_hash):
        raise ValueError("Manifest archive.sha256 must be a lowercase SHA-256 digest")
    if actual_hash != expected_hash:
        raise ValueError(f"Archive SHA-256 mismatch: {actual_hash} != {expected_hash}")
    if len(records) != 37 or records_metadata.get("total") != 37:
        raise ValueError("Manifest must declare exactly 37 records")
    if archive_metadata.get("entry_count") != 37:
        raise ValueError("Manifest archive.entry_count must be exactly 37")
    if records_metadata.get("by_schema") != EXPECTED_COUNTS:
        raise ValueError("Manifest schema distribution must be exactly 10/10/8/9")
    if any(not isinstance(record.get("schema"), str) for record in records):
        raise ValueError("Every record schema label must be a string")
    if dict(Counter(r.get("schema") for r in records)) != EXPECTED_COUNTS:
        raise ValueError("Record schema labels do not match the 10/10/8/9 distribution")
    identity_fields = {
        "media_frame_evidence": "video_asset_id",
        "frame_sample_plan": "video_asset_id",
        "kling_asset_preflight": "asset_id",
        "media_technical_qc_report": "video_asset_id",
    }
    for record in records:
        asset_id = record.get("asset_id")
        if not isinstance(asset_id, str) or not asset_id.strip():
            raise ValueError("Every record must declare a non-empty asset_id")

    verified, declared = [], set()
    with zipfile.ZipFile(io.BytesIO(archive_raw)) as zf:
        infos = zf.infolist()
        names = [item.filename for item in infos]
        if len(names) != len(set(names)):
            raise ValueError("ZIP contains duplicate member names")
        info_by_name = {item.filename: item for item in infos}
        preflight = []
        for record in records:
            rel = _safe_relative_path(record.get("archive_path"))
            name = rel.as_posix()
            byte_count = record.get("bytes")
            digest = record.get("sha256")
            if isinstance(byte_count, bool) or not isinstance(byte_count, int) or byte_count < 1:
                raise ValueError(f"Invalid byte count in manifest for {name}")
            if not isinstance(digest, str) or len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
                raise ValueError(f"Invalid SHA-256 in manifest for {name}")
            if name in declared:
                raise ValueError(f"Manifest contains duplicate archive_path: {name}")
            declared.add(name)
            if record.get("schema") not in EXPECTED_COUNTS:
                raise ValueError(f"Unsupported schema label for {name}")
            info = info_by_name.get(name)
            if info is None:
                raise ValueError(f"ZIP member missing: {name}")
            if info.flag_bits & 0x1:
                raise ValueError(f"Encrypted ZIP members are not permitted: {name}")
            member_mode = info.external_attr >> 16
            member_type = stat.S_IFMT(member_mode)
            if stat.S_ISLNK(member_mode):
                raise ValueError(f"ZIP symlink entries are not permitted: {name}")
            if member_type not in (0, stat.S_IFREG):
                raise ValueError(f"ZIP non-regular file entries are not permitted: {name}")
            if info.file_size != byte_count:
                raise ValueError(
                    f"ZIP member declared size mismatch: {name} "
                    f"({info.file_size} != {byte_count})"
                )
            if info.compress_size < 0 or info.compress_size > actual_bytes:
                raise ValueError(f"ZIP member compressed size is invalid: {name}")
            preflight.append((rel, name, byte_count, digest, record, info))
        if set(names) != declared:
            raise ValueError(f"ZIP inventory mismatch; missing={sorted(declared-set(names))}, extra={sorted(set(names)-declared)}")

        # All paths, types, member counts and declared uncompressed sizes are
        # checked before the first decompression. Stream each member with a
        # one-byte overflow sentinel; reaching EOF also verifies its ZIP CRC.
        for rel, name, byte_count, digest, record, info in preflight:
            chunks = []
            total = 0
            with zf.open(info, "r") as member:
                while True:
                    read_size = min(1024 * 1024, byte_count - total + 1)
                    chunk = member.read(max(1, read_size))
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > byte_count:
                        raise ValueError(f"ZIP member exceeds manifest byte limit: {name}")
                    chunks.append(chunk)
            if total != byte_count:
                raise ValueError(f"Byte count mismatch: {name}")
            raw = b"".join(chunks)
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError(f"SHA-256 mismatch: {name}")
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError(f"Fixture root is not an object: {name}")
            identity_field = identity_fields[record["schema"]]
            if payload.get(identity_field) != record["asset_id"]:
                raise ValueError(f"Asset identity mismatch between manifest and payload: {name}")
            verified.append((rel, raw))
    return verified, manifest


def _open_directory_path(path: Path, *, create: bool = False) -> tuple[int, str]:
    """Open a directory's parent chain without following links; return parent fd and leaf."""
    candidate = Path(os.fspath(path))
    if any(part == ".." for part in candidate.parts):
        raise ValueError(f"Parent traversal is not permitted in output path: {candidate}")
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    if not candidate.name or candidate.name in {".", ".."}:
        raise ValueError(f"Output path must have a leaf name: {candidate}")
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY") or os.open not in os.supports_dir_fd:
        raise OSError("Race-resistant publication requires POSIX dir_fd, O_NOFOLLOW and O_DIRECTORY support")
    fd = os.open(candidate.anchor, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in candidate.parts[1:-1]:
            try:
                next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(part, mode=0o755, dir_fd=fd)
                except FileExistsError:
                    pass
                try:
                    next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                except OSError as exc:
                    raise ValueError(
                        f"Symlinked input path component or non-directory is not permitted (output): {part}"
                    ) from exc
            except OSError as exc:
                raise ValueError(
                    f"Symlinked input path component or non-directory is not permitted (output): {part}"
                ) from exc
            previous_fd = fd
            fd = next_fd
            os.close(previous_fd)
        return fd, candidate.name
    except BaseException:
        os.close(fd)
        raise


def _open_directory_at(root_fd: int, relative_path: str | PurePosixPath, *, create: bool = False) -> tuple[int, str]:
    """Open a relative output path beneath a pinned directory descriptor."""
    rel = PurePosixPath(relative_path)
    if rel.is_absolute() or not rel.parts or any(part in {"", ".", ".."} for part in rel.parts):
        raise ValueError(f"Unsafe descriptor-relative output path: {relative_path!r}")
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY") or os.open not in os.supports_dir_fd:
        raise OSError("Descriptor-relative publication requires POSIX dir_fd and no-follow support")
    fd = os.dup(root_fd)
    try:
        for part in rel.parts[:-1]:
            created = False
            try:
                next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(part, mode=0o755, dir_fd=fd)
                except FileExistsError:
                    pass
                else:
                    # Persist the new directory entry in its parent before
                    # publication can place outputs beneath the new directory.
                    _sync_directory(fd)
                    created = True
                next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                if created:
                    try:
                        _sync_directory(next_fd)
                    except BaseException:
                        os.close(next_fd)
                        raise
            previous_fd = fd
            fd = next_fd
            os.close(previous_fd)
        return fd, rel.parts[-1]
    except BaseException:
        os.close(fd)
        raise


def _open_directory_fd_at(root_fd: int, relative_path: str | PurePosixPath) -> int:
    """Open the directory named by a relative path beneath a pinned descriptor."""
    rel = PurePosixPath(relative_path)
    if rel.is_absolute() or not rel.parts or any(part in {"", ".", ".."} for part in rel.parts):
        raise ValueError(f"Unsafe descriptor-relative directory path: {relative_path!r}")
    parent_fd, leaf = _open_directory_at(root_fd, rel)
    try:
        return os.open(leaf, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
    finally:
        os.close(parent_fd)


def _open_directory_root_nofollow(path: Path) -> int:
    """Open a directory root by walking every component without following symlinks."""
    candidate = Path(os.fspath(path))
    if any(part == ".." for part in candidate.parts):
        raise ValueError(f"Parent traversal is not permitted in repository path: {candidate}")
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    if not candidate.name:
        raise ValueError(f"Repository path must identify a directory: {candidate}")
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY") or os.open not in os.supports_dir_fd:
        raise OSError("Race-resistant importer requires POSIX dir_fd, O_NOFOLLOW and O_DIRECTORY support")
    fd = os.open(candidate.anchor, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in candidate.parts[1:]:
            next_fd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            previous_fd = fd
            fd = next_fd
            os.close(previous_fd)
        return fd
    except BaseException:
        os.close(fd)
        raise


def _rename_noreplace(src_fd: int, src_name: str, dst_fd: int, dst_name: str) -> None:
    """Use Linux renameat2(RENAME_NOREPLACE); fail closed where unavailable."""
    libc = ctypes.CDLL(None, use_errno=True)
    renameat2 = getattr(libc, "renameat2", None)
    if renameat2 is None:
        raise OSError("Atomic no-replace publication requires renameat2(RENAME_NOREPLACE)")
    renameat2.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    renameat2.restype = ctypes.c_int
    result = renameat2(src_fd, os.fsencode(src_name), dst_fd, os.fsencode(dst_name), 1)
    if result != 0:
        error = ctypes.get_errno()
        if error == errno.EEXIST:
            raise FileExistsError(error, os.strerror(error), dst_name)
        raise OSError(error, os.strerror(error), dst_name)


class PublicationCommitUncertainError(RuntimeError):
    """The commit marker was replaced but its directory sync failed; recovery must inspect it."""


_PUBLICATION_OUTPUTS = (
    ("fixture_directory", "full-inventory", FIXTURE_REL.as_posix(), "directory"),
    ("manifest", "full-inventory-manifest.json", MANIFEST_REL.as_posix(), "file"),
    ("ci_test", "test_full_production_intake_inventory.py", TEST_REL.as_posix(), "file"),
)
_PUBLICATION_JOURNAL = ".publication-journal.json"
_PUBLICATION_JOURNAL_TEMP = ".publication-journal.tmp"
_PUBLICATION_JOURNAL_LIMIT = 64 * 1024


def _sync_directory(fd: int) -> None:
    os.fsync(fd)


def _fsync_staged_tree(staging_root_fd: int) -> None:
    """Fsync every staged regular file and directory, bottom-up, without following links."""
    def raise_walk_error(error):
        raise error

    for _, dirnames, filenames, directory_fd in os.fwalk(
        ".", topdown=False, follow_symlinks=False,
        dir_fd=staging_root_fd, onerror=raise_walk_error,
    ):
        for dirname in dirnames:
            info = os.stat(dirname, dir_fd=directory_fd, follow_symlinks=False)
            if not stat.S_ISDIR(info.st_mode):
                raise OSError(f"Unsafe staged directory entry during fsync: {dirname}")
        for filename in filenames:
            file_fd = os.open(
                filename,
                os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0),
                dir_fd=directory_fd,
            )
            try:
                info = os.fstat(file_fd)
                if not stat.S_ISREG(info.st_mode):
                    raise OSError(f"Unsafe staged file entry during fsync: {filename}")
                os.fsync(file_fd)
            finally:
                os.close(file_fd)
        _sync_directory(directory_fd)
    # fwalk's top entry is the pinned staging root; sync it explicitly as well.
    _sync_directory(staging_root_fd)


def _publication_journal_bytes(stage_fd: int, state: str) -> bytes:
    if state not in {"PREPARED", "COMMITTED"}:
        raise ValueError(f"Invalid publication journal state: {state}")
    if state == "COMMITTED":
        payload = _read_publication_journal(stage_fd)
        if payload["state"] != "PREPARED":
            raise OSError("Only a prepared publication journal can be committed")
        payload["state"] = "COMMITTED"
    else:
        outputs = []
        for label, staged, destination, kind in _PUBLICATION_OUTPUTS:
            info = os.stat(staged, dir_fd=stage_fd, follow_symlinks=False)
            expected = stat.S_ISDIR if kind == "directory" else stat.S_ISREG
            if not expected(info.st_mode):
                raise ValueError(f"Unsafe staged output while journaling: {staged}")
            outputs.append({
                "label": label,
                "staged": staged,
                "destination": destination,
                "kind": kind,
                "device": info.st_dev,
                "inode": info.st_ino,
            })
        payload = {
            "schema": "production-intake-publication-journal/v1",
            "state": state,
            "outputs": outputs,
        }
    return (json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")

def _write_publication_journal(stage_fd: int, state: str) -> None:
    raw = _publication_journal_bytes(stage_fd, state)
    temp_fd = os.open(
        _PUBLICATION_JOURNAL_TEMP,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
        0o600,
        dir_fd=stage_fd,
    )
    try:
        view = memoryview(raw)
        while view:
            written = os.write(temp_fd, view)
            if written <= 0:
                raise OSError("Short write while creating publication journal")
            view = view[written:]
        os.fsync(temp_fd)
    finally:
        os.close(temp_fd)
    os.rename(
        _PUBLICATION_JOURNAL_TEMP,
        _PUBLICATION_JOURNAL,
        src_dir_fd=stage_fd,
        dst_dir_fd=stage_fd,
    )
    try:
        _sync_directory(stage_fd)
    except OSError as exc:
        if state == "COMMITTED":
            raise PublicationCommitUncertainError(
                "Publication commit marker replacement succeeded but staging-directory sync failed; "
                "leave the journal and outputs for recovery"
            ) from exc
        raise
    if state == "PREPARED":
        # Persist the staging-directory entry before any destination rename.
        # The caller separately syncs the repository directory after this.
        return


def _read_publication_journal(stage_fd: int) -> dict:
    fd = os.open(
        _PUBLICATION_JOURNAL,
        os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0),
        dir_fd=stage_fd,
    )
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_uid != os.geteuid():
            raise OSError("Publication journal must be a regular file owned by the importer user")
        if stat.S_IMODE(before.st_mode) & 0o077:
            raise OSError("Publication journal permissions are too broad")
        chunks = []
        total = 0
        while True:
            chunk = os.read(fd, min(8192, _PUBLICATION_JOURNAL_LIMIT - total + 1))
            if not chunk:
                break
            total += len(chunk)
            if total > _PUBLICATION_JOURNAL_LIMIT:
                raise OSError("Publication journal exceeds its size limit")
            chunks.append(chunk)
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns
        ):
            raise OSError("Publication journal changed while being read")
    finally:
        os.close(fd)
    try:
        payload = json.loads(b"".join(chunks))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise OSError("Publication journal is not valid JSON") from exc
    if not isinstance(payload, dict) or payload.get("schema") != "production-intake-publication-journal/v1":
        raise OSError("Unsupported publication journal schema")
    if payload.get("state") not in {"PREPARED", "COMMITTED"}:
        raise OSError("Invalid publication journal state")
    records = payload.get("outputs")
    if not isinstance(records, list) or len(records) != len(_PUBLICATION_OUTPUTS):
        raise OSError("Publication journal output inventory is incomplete")
    for record, expected in zip(records, _PUBLICATION_OUTPUTS):
        label, staged, destination, kind = expected
        if not isinstance(record, dict) or any(record.get(key) != value for key, value in (
            ("label", label), ("staged", staged), ("destination", destination), ("kind", kind)
        )):
            raise OSError("Publication journal output paths do not match the fixed inventory")
        for key in ("device", "inode"):
            value = record.get(key)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise OSError(f"Invalid publication journal identity field: {key}")
    return payload


def _entry_identity(parent_fd: int, name: str, record: dict) -> bool:
    try:
        info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return False
    expected_type = stat.S_ISDIR if record["kind"] == "directory" else stat.S_ISREG
    if not expected_type(info.st_mode):
        raise OSError(f"Unexpected file type during publication recovery: {name}")
    if (info.st_dev, info.st_ino) != (record["device"], record["inode"]):
        raise OSError(f"File identity mismatch during publication recovery: {name}")
    return True


def _recover_publication_stage(repository_fd: int, stage_name: str, stage_fd: int, payload: dict) -> None:
    records = payload["outputs"]
    if payload["state"] == "PREPARED":
        for record in reversed(records):
            staged_parent_fd = os.dup(stage_fd)
            try:
                staged_present = _entry_identity(staged_parent_fd, record["staged"], record)
                try:
                    destination_parent_fd = _open_directory_fd_at(
                        repository_fd, PurePosixPath(record["destination"]).parent
                    )
                    destination_name = PurePosixPath(record["destination"]).name
                except FileNotFoundError:
                    destination_parent_fd = None
                    destination_name = PurePosixPath(record["destination"]).name
                if destination_parent_fd is None:
                    destination_present = False
                else:
                    try:
                        destination_present = _entry_identity(destination_parent_fd, destination_name, record)
                    except BaseException:
                        os.close(destination_parent_fd)
                        raise
                if staged_present and not destination_present:
                    if destination_parent_fd is not None:
                        os.close(destination_parent_fd)
                    continue
                if not staged_present and destination_present:
                    try:
                        _rename_noreplace(
                            destination_parent_fd, destination_name,
                            staged_parent_fd, record["staged"],
                        )
                        _sync_directory(destination_parent_fd)
                        _sync_directory(staged_parent_fd)
                    finally:
                        os.close(destination_parent_fd)
                    continue
                if destination_parent_fd is not None:
                    os.close(destination_parent_fd)
                raise OSError(
                    f"Ambiguous publication recovery state for {record['label']}; "
                    "neither or both expected locations contain the recorded inode"
                )
            finally:
                os.close(staged_parent_fd)
    else:
        for record in records:
            try:
                destination_parent_fd = _open_directory_fd_at(
                    repository_fd, PurePosixPath(record["destination"]).parent
                )
                destination_name = PurePosixPath(record["destination"]).name
            except FileNotFoundError as exc:
                raise OSError(f"Committed publication output is missing: {record['destination']}") from exc
            try:
                if not _entry_identity(destination_parent_fd, destination_name, record):
                    raise OSError(f"Committed publication output is missing: {record['destination']}")
                staged_parent_fd = os.dup(stage_fd)
                try:
                    if _entry_identity(staged_parent_fd, record["staged"], record):
                        raise OSError(f"Committed output unexpectedly remains staged: {record['staged']}")
                finally:
                    os.close(staged_parent_fd)
            finally:
                os.close(destination_parent_fd)


def _acquire_import_lock(repository_fd: int) -> int:
    """Serialize imports by flocking the pinned repository directory itself."""
    fcntl.flock(repository_fd, fcntl.LOCK_EX)
    return repository_fd

def _cleanup_staging_directory(repository_fd: int, stage_name: str, expected_identity: tuple[int, int]) -> None:
    """Quarantine a stage by dirfd, verify its inode, then clean only that entry.

    A pathname replacement before quarantine is detected and restored rather
    than recursively deleting the replacement directory.
    """
    quarantine_name = f".production-intake-cleanup-{secrets.token_hex(16)}"
    _rename_noreplace(repository_fd, stage_name, repository_fd, quarantine_name)
    quarantine_fd = None
    try:
        quarantine_fd = os.open(
            quarantine_name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
            dir_fd=repository_fd,
        )
        actual = os.fstat(quarantine_fd)
        if (actual.st_dev, actual.st_ino) != expected_identity:
            os.close(quarantine_fd)
            quarantine_fd = None
            _rename_noreplace(repository_fd, quarantine_name, repository_fd, stage_name)
            raise OSError(f"Staging directory identity changed before cleanup: {stage_name}")
    except BaseException:
        if quarantine_fd is not None:
            os.close(quarantine_fd)
        raise
    finally:
        if quarantine_fd is not None:
            os.close(quarantine_fd)
    if not shutil.rmtree.avoids_symlink_attacks:
        raise OSError("Safe staging cleanup requires symlink-attack-resistant rmtree support")
    try:
        shutil.rmtree(Path(f"/proc/self/fd/{repository_fd}") / quarantine_name, ignore_errors=False)
        _sync_directory(repository_fd)
    except BaseException:
        # Keep failed cleanup recoverable under the original stage prefix.
        try:
            _rename_noreplace(repository_fd, quarantine_name, repository_fd, stage_name)
        except OSError:
            pass
        raise


def recover_incomplete_publications(repository_fd: int) -> list[str]:
    """Recover or finalize importer stages left by process termination.

    PREPARED transactions are rolled back by recorded inode identity.
    COMMITTED transactions are verified and their leftover staging is cleaned.
    This is process-crash recovery, not a power-loss durability guarantee.
    """
    recovered = []
    pinned_repo_path = Path(f"/proc/self/fd/{repository_fd}")
    for stage_name in sorted(os.listdir(repository_fd)):
        if not stage_name.startswith(".production-intake-stage-"):
            continue
        stage_fd = os.open(
            stage_name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
            dir_fd=repository_fd,
        )
        try:
            stage_info = os.fstat(stage_fd)
            stage_identity = (stage_info.st_dev, stage_info.st_ino)
            if stage_info.st_uid != os.geteuid() or stat.S_IMODE(stage_info.st_mode) & 0o077:
                raise OSError(f"Unsafe ownership or permissions on recovery staging: {stage_name}")
            try:
                payload = _read_publication_journal(stage_fd)
            except FileNotFoundError:
                payload = None
            if payload is not None:
                _recover_publication_stage(repository_fd, stage_name, stage_fd, payload)
                os.unlink(_PUBLICATION_JOURNAL, dir_fd=stage_fd)
                _sync_directory(stage_fd)
            recovered.append(stage_name)
        finally:
            os.close(stage_fd)
        _cleanup_staging_directory(repository_fd, stage_name, stage_identity)
    return recovered


def publish_staged_outputs(staged_fixture: Path, staged_manifest: Path, staged_test: Path,
                           target_fixture: Path, target_manifest: Path, target_test: Path,
                           failpoint: Callable[[str], None] | None = None, *,
                           staging_root_fd: int | None = None,
                           repository_root_fd: int | None = None,
                           repository_path: Path | None = None) -> None:
    """Publish through held directory descriptors; rollback by renaming to held staging dirs."""
    if (staging_root_fd is None) != (repository_root_fd is None):
        raise ValueError("Both pinned staging and repository descriptors must be supplied together")
    if repository_root_fd is not None and repository_path is None:
        raise ValueError("Pinned publication requires the repository path for identity verification")
    if repository_root_fd is None and repository_path is not None:
        raise ValueError("Repository path identity verification requires pinned directory descriptors")
    if staging_root_fd is None:
        pairs = (
            ("fixture_directory", staged_fixture, target_fixture),
            ("manifest", staged_manifest, target_manifest),
            ("ci_test", staged_test, target_test),
        )
    else:
        pairs = (
            ("fixture_directory", PurePosixPath("full-inventory"), PurePosixPath(FIXTURE_REL)),
            ("manifest", PurePosixPath("full-inventory-manifest.json"), PurePosixPath(MANIFEST_REL)),
            ("ci_test", PurePosixPath("test_full_production_intake_inventory.py"), PurePosixPath(TEST_REL)),
        )
    opened = []
    published = []
    try:
        for label, staged, destination in pairs:
            if staging_root_fd is None:
                src_fd, src_name = _open_directory_path(staged)
                dst_fd, dst_name = _open_directory_path(destination, create=True)
            else:
                src_fd, src_name = _open_directory_at(staging_root_fd, staged)
                dst_fd, dst_name = _open_directory_at(repository_root_fd, destination, create=True)
            opened.extend((src_fd, dst_fd))
            try:
                staged_stat = os.stat(src_name, dir_fd=src_fd, follow_symlinks=False)
            except FileNotFoundError as exc:
                raise FileNotFoundError(f"Staged output is missing: {staged}") from exc
            expected_type = stat.S_ISDIR if label == "fixture_directory" else stat.S_ISREG
            if not expected_type(staged_stat.st_mode):
                raise ValueError(f"Staged output has an unsafe file type: {staged}")
            try:
                os.stat(dst_name, dir_fd=dst_fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise FileExistsError(f"Refusing to overwrite existing output: {destination}")
            published.append((label, src_fd, src_name, dst_fd, dst_name))
        completed = []
        try:
            for label, src_fd, src_name, dst_fd, dst_name in published:
                _rename_noreplace(src_fd, src_name, dst_fd, dst_name)
                completed.append((src_fd, src_name, dst_fd, dst_name))
                if staging_root_fd is not None:
                    _sync_directory(src_fd)
                    _sync_directory(dst_fd)
                if failpoint is not None:
                    failpoint(label)
            if repository_root_fd is not None:
                current_root_fd = _open_directory_root_nofollow(repository_path)
                try:
                    pinned = os.fstat(repository_root_fd)
                    current = os.fstat(current_root_fd)
                    if (pinned.st_dev, pinned.st_ino) != (current.st_dev, current.st_ino):
                        raise OSError(
                            "Repository path changed during publication; "
                            "all published outputs were rolled back"
                        )
                finally:
                    os.close(current_root_fd)
            if staging_root_fd is not None:
                _write_publication_journal(staging_root_fd, "COMMITTED")
        except PublicationCommitUncertainError:
            raise
        except BaseException as publish_error:
            rollback_errors = []
            for src_fd, src_name, dst_fd, dst_name in reversed(completed):
                try:
                    _rename_noreplace(dst_fd, dst_name, src_fd, src_name)
                    if staging_root_fd is not None:
                        _sync_directory(dst_fd)
                        _sync_directory(src_fd)
                except BaseException as rollback_error:
                    rollback_errors.append(f"{dst_name}: {rollback_error}")
            if rollback_errors:
                raise PublicationRollbackError(
                    "Publication failed and descriptor-relative rollback was incomplete: "
                    + "; ".join(rollback_errors)
                ) from publish_error
            raise
    finally:
        for fd in reversed(opened):
            try:
                os.close(fd)
            except OSError:
                pass


def _read_regular_entry_at(parent_fd: int, name: str, *, max_bytes: int, expected_identity=None) -> bytes:
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=parent_fd)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise OSError(f"Existing publication entry is not a regular file: {name}")
        if expected_identity is not None and (before.st_dev, before.st_ino) != expected_identity:
            raise OSError(f"Existing publication entry was replaced before reading: {name}")
        chunks = []
        total = 0
        while True:
            chunk = os.read(fd, min(1024 * 1024, max_bytes - total + 1))
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise OSError(f"Existing publication entry exceeds expected size: {name}")
            chunks.append(chunk)
        after = os.fstat(fd)
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns
        ):
            raise OSError(f"Existing publication entry changed while being read: {name}")
        return b"".join(chunks)
    finally:
        os.close(fd)


def _existing_publication_matches(repository_fd: int, verified, manifest_bytes: bytes, test_bytes: bytes) -> bool:
    """Return True only when the complete existing publication is byte-identical and path-stable."""
    output_paths = (FIXTURE_REL, MANIFEST_REL, TEST_REL)
    identities = {}
    present = []
    for relative in output_paths:
        try:
            parent_fd, leaf = _open_directory_at(repository_fd, relative)
        except FileNotFoundError:
            present.append(False)
            continue
        try:
            try:
                info = os.stat(leaf, dir_fd=parent_fd, follow_symlinks=False)
            except FileNotFoundError:
                present.append(False)
            else:
                expected_type = stat.S_ISDIR if relative == FIXTURE_REL else stat.S_ISREG
                if not expected_type(info.st_mode):
                    raise OSError(f"Existing publication output has an unsafe type: {relative}")
                identities[relative] = (info.st_dev, info.st_ino)
                present.append(True)
        finally:
            os.close(parent_fd)
    if not any(present):
        return False
    if not all(present):
        raise FileExistsError("Existing production-intake publication is incomplete; refusing to overwrite any output")

    expected_files = {rel.as_posix(): raw for rel, raw in verified}
    fixture_fd = _open_directory_fd_at(repository_fd, FIXTURE_REL)
    try:
        fixture_info = os.fstat(fixture_fd)
        if (fixture_info.st_dev, fixture_info.st_ino) != identities[FIXTURE_REL]:
            raise OSError("Existing fixture directory was replaced before inspection")
        actual_files = set()
        directory_identities = {".": (fixture_info.st_dev, fixture_info.st_ino)}
        file_identities = {}
        def raise_walk_error(error):
            raise error
        for directory, dirnames, filenames, directory_fd in os.fwalk(
            ".", topdown=True, follow_symlinks=False, dir_fd=fixture_fd, onerror=raise_walk_error
        ):
            for dirname in dirnames:
                info = os.stat(dirname, dir_fd=directory_fd, follow_symlinks=False)
                if not stat.S_ISDIR(info.st_mode):
                    raise OSError(f"Unsafe existing publication directory: {directory}/{dirname}")
                relative_directory = PurePosixPath(directory, dirname).as_posix()
                directory_identities[relative_directory] = (info.st_dev, info.st_ino)
            for filename in filenames:
                info = os.stat(filename, dir_fd=directory_fd, follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode):
                    raise OSError(f"Unsafe existing publication file: {directory}/{filename}")
                relative_file = PurePosixPath(directory, filename).as_posix()
                actual_files.add(relative_file)
                file_identities[relative_file] = (info.st_dev, info.st_ino)
        if actual_files != set(expected_files):
            raise FileExistsError("Existing production-intake fixture inventory differs from the requested package")
        if set(file_identities) != set(expected_files):
            raise FileExistsError("Existing production-intake fixture inventory changed during inspection")

        # Read each payload through its pinned parent descriptor and require the
        # opened inode to match the identity recorded by the inventory walk.
        for relative, expected in expected_files.items():
            parent_fd, leaf = _open_directory_at(fixture_fd, PurePosixPath(relative))
            try:
                actual = _read_regular_entry_at(
                    parent_fd, leaf, max_bytes=len(expected),
                    expected_identity=file_identities[relative],
                )
            finally:
                os.close(parent_fd)
            if actual != expected:
                raise FileExistsError(f"Existing production-intake fixture differs from the requested package: {relative}")

        # Re-resolve every nested directory and file from the pinned fixture
        # root. This detects same-byte replacement and directory swaps during
        # the comparison, not merely content mutation through an old FD.
        for relative, expected_identity in directory_identities.items():
            if relative == ".":
                current_fd = os.dup(fixture_fd)
            else:
                current_fd = _open_directory_fd_at(fixture_fd, PurePosixPath(relative))
            try:
                current = os.fstat(current_fd)
                if (current.st_dev, current.st_ino) != expected_identity:
                    raise OSError(f"Existing fixture directory path changed during comparison: {relative}")
            finally:
                os.close(current_fd)
        for relative, expected_identity in file_identities.items():
            parent_fd, leaf = _open_directory_at(fixture_fd, PurePosixPath(relative))
            try:
                try:
                    current = os.stat(leaf, dir_fd=parent_fd, follow_symlinks=False)
                except FileNotFoundError as exc:
                    raise OSError(f"Existing fixture file disappeared during comparison: {relative}") from exc
                if (current.st_dev, current.st_ino) != expected_identity:
                    raise OSError(f"Existing fixture file path changed during comparison: {relative}")
            finally:
                os.close(parent_fd)

        # Re-scan the complete tree after payload reads. This closes the gap
        # where a new or removed entry could appear after the first inventory
        # walk while all previously recorded file identities remain intact.
        final_directories = {".": directory_identities["."]}
        final_files = {}
        for directory, dirnames, filenames, directory_fd in os.fwalk(
            ".", topdown=True, follow_symlinks=False, dir_fd=fixture_fd, onerror=raise_walk_error
        ):
            for dirname in dirnames:
                info = os.stat(dirname, dir_fd=directory_fd, follow_symlinks=False)
                if not stat.S_ISDIR(info.st_mode):
                    raise OSError(f"Unsafe existing publication directory: {directory}/{dirname}")
                final_directories[PurePosixPath(directory, dirname).as_posix()] = (info.st_dev, info.st_ino)
            for filename in filenames:
                info = os.stat(filename, dir_fd=directory_fd, follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode):
                    raise OSError(f"Unsafe existing publication file: {directory}/{filename}")
                final_files[PurePosixPath(directory, filename).as_posix()] = (info.st_dev, info.st_ino)
        if final_directories != directory_identities or final_files != file_identities:
            raise OSError("Existing fixture inventory or path identities changed during comparison")
    finally:
        os.close(fixture_fd)

    for relative, expected in ((MANIFEST_REL, manifest_bytes), (TEST_REL, test_bytes)):
        parent_fd, leaf = _open_directory_at(repository_fd, relative)
        try:
            actual = _read_regular_entry_at(
                parent_fd, leaf, max_bytes=len(expected), expected_identity=identities[relative]
            )
        finally:
            os.close(parent_fd)
        if actual != expected:
            raise FileExistsError(f"Existing production-intake output differs from the requested package: {relative}")

    # Re-resolve all three published names from the pinned repository root.
    # This prevents an inode that was read successfully but unlinked/replaced
    # during comparison from being mistaken for the current publication.
    for relative, expected_identity in identities.items():
        parent_fd, leaf = _open_directory_at(repository_fd, relative)
        try:
            try:
                current = os.stat(leaf, dir_fd=parent_fd, follow_symlinks=False)
            except FileNotFoundError as exc:
                raise OSError(f"Existing publication output disappeared during comparison: {relative}") from exc
            if (current.st_dev, current.st_ino) != expected_identity:
                raise OSError(f"Existing publication output path changed during comparison: {relative}")
        finally:
            os.close(parent_fd)
    return True

def import_package(repo: Path, archive: Path, manifest_path: Path, failpoint=None):
    repo = _reject_symlink_components(repo, label="repository")
    archive = _reject_symlink_components(archive, label="archive")
    manifest_path = _reject_symlink_components(manifest_path, label="manifest")
    repository_fd = _open_directory_root_nofollow(repo)
    lock_fd = None
    try:
        lock_fd = _acquire_import_lock(repository_fd)
        recover_incomplete_publications(repository_fd)
        verified, manifest = verify_package(archive, manifest_path)
        target_fixture, target_manifest, target_test = repo / FIXTURE_REL, repo / MANIFEST_REL, repo / TEST_REL
        manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        generated_test_bytes = _render_ci_test_source(manifest_bytes).encode("utf-8")
        if _existing_publication_matches(repository_fd, verified, manifest_bytes, generated_test_bytes):
            return target_fixture, target_manifest, target_test

        # /proc/self/fd keeps TemporaryDirectory creation anchored to the
        # already-open repository inode even if its pathname is concurrently
        # renamed or replaced. This importer already requires Linux renameat2.
        pinned_repo_path = Path(f"/proc/self/fd/{repository_fd}")
        if not pinned_repo_path.is_dir():
            raise OSError("Pinned repository staging requires /proc/self/fd support")
        temporary = tempfile.mkdtemp(prefix=".production-intake-stage-", dir=pinned_repo_path)
        stage_name = Path(temporary).name
        stage_fd = None
        stage_identity = None
        preserve_staging = False

        def finalize_staging(primary_error=None):
            nonlocal stage_fd
            cleanup_errors = []
            if stage_fd is not None:
                try:
                    os.close(stage_fd)
                except OSError as exc:
                    cleanup_errors.append(f"could not close staging descriptor: {exc}")
                stage_fd = None
            if not preserve_staging and stage_identity is not None:
                try:
                    _cleanup_staging_directory(repository_fd, stage_name, stage_identity)
                except OSError as exc:
                    cleanup_errors.append(f"staging directory {stage_name} was not removed: {exc}")
            if cleanup_errors:
                detail = "; ".join(cleanup_errors)
                if primary_error is not None:
                    primary_error.add_note(f"Additional staging cleanup failure: {detail}")
                else:
                    raise OSError(f"Publication succeeded, but staging cleanup failed: {detail}")

        try:
            stage_fd = os.open(
                stage_name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=repository_fd,
            )
            stage_info = os.fstat(stage_fd)
            stage_identity = (stage_info.st_dev, stage_info.st_ino)
            stage = Path(f"/proc/self/fd/{stage_fd}")
            staged_fixture = stage / "full-inventory"
            staged_fixture.mkdir()
            for rel, raw in verified:
                output = staged_fixture.joinpath(*rel.parts)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(raw)
            for rel, raw in verified:
                staged_raw = staged_fixture.joinpath(*rel.parts).read_bytes()
                if len(staged_raw) != len(raw) or hashlib.sha256(staged_raw).digest() != hashlib.sha256(raw).digest():
                    raise ValueError(f"Staging verification failed: {rel}")
            staged_manifest = stage / "full-inventory-manifest.json"
            staged_manifest_bytes = manifest_bytes
            staged_manifest.write_bytes(staged_manifest_bytes)
            staged_test = stage / "test_full_production_intake_inventory.py"
            staged_test.write_bytes(generated_test_bytes)
            # Ensure staged payload bytes and nested directory entries reach the
            # filesystem before PREPARED makes them eligible for publication.
            _fsync_staged_tree(stage_fd)
            _write_publication_journal(stage_fd, "PREPARED")
            _sync_directory(repository_fd)
            try:
                publish_staged_outputs(
                    staged_fixture, staged_manifest, staged_test,
                    target_fixture, target_manifest, target_test, failpoint,
                    staging_root_fd=stage_fd, repository_root_fd=repository_fd,
                    repository_path=repo,
                )
            except PublicationRollbackError as exc:
                preserve_staging = True
                raise PublicationRollbackError(
                    f"{exc}; recovery staging retained as {stage_name} "
                    "inside the pinned repository directory"
                ) from exc
            except PublicationCommitUncertainError:
                preserve_staging = True
                raise
        except BaseException as primary_error:
            finalize_staging(primary_error)
            raise
        else:
            finalize_staging()
        return target_fixture, target_manifest, target_test
    finally:
        try:
            if lock_fd is not None:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
        finally:
            os.close(repository_fd)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    args = parser.parse_args()
    try:
        outputs = import_package(args.repo, args.archive, args.manifest)
    except (OSError, ValueError, zipfile.BadZipFile, json.JSONDecodeError, PublicationRollbackError, PublicationCommitUncertainError) as exc:
        print(f"ERROR: {exc}")
        return 2
    for output in outputs:
        print(f"CREATED: {output}")
    print("Imported and staged 37/37 records. Run the generated unittest module in CI.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
