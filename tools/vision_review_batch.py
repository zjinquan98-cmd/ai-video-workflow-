#!/usr/bin/env python3
"""Batch large visual-review packets with durable checkpoints and explicit retry consent."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

from tools.visual_review_candidate_aggregate import aggregate_candidates
from tools.visual_review_human_confirm import build_decision_template
from tools.visual_review_html import build_review_html, write_review_html, MAX_FRAMES as MAX_HTML_FRAMES
from tools.validate_artifact import validate as validate_artifact

from adapters.openai_compatible_vision_review import (
    MAX_FRAMES, MAX_IMAGE_BYTES, MAX_TOTAL_IMAGE_BYTES,
    VisionReviewAdapterError, call_vision_review, prepare_vision_request,
)

SAFE_JPEG_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}\.jpg$")
MAX_PACKET_FRAMES = 5000


class VisionBatchError(RuntimeError):
    pass


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_json(path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise VisionBatchError(f"must be a regular non-symlink JSON file: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VisionBatchError(f"cannot read JSON file {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise VisionBatchError(f"JSON root must be an object: {path}")
    return value


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        Path(temporary).replace(path)
    finally:
        if Path(temporary).exists():
            Path(temporary).unlink()

def _validate_manifest_binding(packet_path: Path, frame_manifest_path: Path) -> str:
    packet = _read_json(packet_path)
    frame_manifest = _read_json(frame_manifest_path)
    errors = validate_artifact("media_frame_evidence", frame_manifest)
    if errors:
        raise VisionBatchError("frame manifest contract invalid: " + "; ".join(errors))
    if packet.get("frame_manifest_sha256") != _sha256_file(frame_manifest_path):
        raise VisionBatchError("source packet frame_manifest_sha256 does not match supplied manifest")
    if packet.get("project_id") != frame_manifest.get("project_id") or packet.get("video_asset_id") != frame_manifest.get("video_asset_id"):
        raise VisionBatchError("source packet and frame manifest identity mismatch")
    return _sha256_file(frame_manifest_path)


def _partition_frames(frames: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    if not frames:
        raise VisionBatchError("packet must contain at least one frame")
    if len(frames) > MAX_PACKET_FRAMES:
        raise VisionBatchError(f"packet exceeds the {MAX_PACKET_FRAMES}-frame project safety limit")
    batches: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    current_bytes = 0
    seen: set[str] = set()
    for frame in frames:
        if not isinstance(frame, dict):
            raise VisionBatchError("every frame entry must be an object")
        sample_id = frame.get("sample_id")
        filename = frame.get("image_file")
        size = frame.get("file_size_bytes")
        if not isinstance(sample_id, str) or not sample_id or sample_id in seen:
            raise VisionBatchError("packet contains a missing or duplicate sample_id")
        seen.add(sample_id)
        if not isinstance(filename, str) or not SAFE_JPEG_NAME.fullmatch(filename):
            raise VisionBatchError(f"unsafe JPEG filename for sample {sample_id}")
        if not isinstance(size, int) or isinstance(size, bool) or size < 1 or size > MAX_IMAGE_BYTES:
            raise VisionBatchError(f"invalid or oversized image byte count for sample {sample_id}")
        if current and (len(current) >= MAX_FRAMES or current_bytes + size > MAX_TOTAL_IMAGE_BYTES):
            batches.append(current)
            current = []
            current_bytes = 0
        current.append(frame)
        current_bytes += size
    if current:
        batches.append(current)
    return batches


def _prepare_workspace(packet_path: Path, workspace: Path) -> dict[str, Any]:
    packet = _read_json(packet_path)
    frames = packet.get("frames")
    if not isinstance(frames, list):
        raise VisionBatchError("packet frames must be an array")
    partitions = _partition_frames(frames)
    source_root = packet_path.parent.resolve()
    workspace.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=workspace.name + ".staging.", dir=workspace.parent))
    try:
        batch_entries = []
        for index, frame_group in enumerate(partitions, start=1):
            batch_id = f"batch-{index:04d}"
            batch_dir = staging / batch_id
            batch_dir.mkdir()
            batch_packet = dict(packet)
            batch_packet["frames"] = []
            for frame in frame_group:
                source = source_root / frame["image_file"]
                if source.is_symlink() or not source.is_file() or source.resolve().parent != source_root:
                    raise VisionBatchError(f"frame is missing, symlinked, or outside packet directory: {frame['sample_id']}")
                if source.stat().st_size != frame["file_size_bytes"]:
                    raise VisionBatchError(f"frame file size mismatch before staging: {frame['sample_id']}")
                if _sha256_file(source) != frame.get("sha256"):
                    raise VisionBatchError(f"frame SHA-256 mismatch before staging: {frame['sample_id']}")
                destination = batch_dir / frame["image_file"]
                shutil.copyfile(source, destination)
                if _sha256_file(destination) != frame["sha256"]:
                    raise VisionBatchError(f"staged frame hash mismatch: {frame['sample_id']}")
                batch_packet["frames"].append(dict(frame))
            packet_file = batch_dir / "packet.json"
            _write_json_atomic(packet_file, batch_packet)
            # Re-run the same real JPEG decode and integrity checks used immediately before upload.
            prepare_vision_request(packet_file)
            batch_entries.append({
                "batch_id": batch_id,
                "status": "PREPARED",
                "packet_file": f"{batch_id}/packet.json",
                "packet_sha256": _sha256_file(packet_file),
                "sample_ids": [frame["sample_id"] for frame in frame_group],
                "frame_count": len(frame_group),
                "image_bytes": sum(frame["file_size_bytes"] for frame in frame_group),
                "candidate_file": f"{batch_id}/candidate-response.json",
                "candidate_sha256": None,
                "provider_response_id": None,
                "provider_model": None,
                "usage": {},
                "error": None,
            })
        manifest = {
            "manifest_version": "1.0.0",
            "source_packet_sha256": _sha256_file(packet_path),
            "project_id": packet.get("project_id"),
            "video_asset_id": packet.get("video_asset_id"),
            "frame_count": len(frames),
            "batch_count": len(batch_entries),
            "status": "PREPARED",
            "batches": batch_entries,
            "combined_candidate_file": "combined-candidate-findings.json",
            "deduplicated_candidate_file": "deduplicated-candidate-findings.json",
            "candidate_review_index_file": "candidate-review-index.json",
            "human_decision_template_file": "human-decision-template.json",
            "provider_submission_performed": False,
            "credits_or_cost_may_have_been_incurred": False,
        }
        _write_json_atomic(staging / "run-manifest.json", manifest)
        if workspace.exists() or workspace.is_symlink():
            raise VisionBatchError(f"workspace already exists: {workspace}")
        staging.replace(workspace)
        return manifest
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def _load_workspace(packet_path: Path, workspace: Path, frame_manifest_path: Path | None = None) -> dict[str, Any]:
    manifest_path = workspace / "run-manifest.json"
    manifest = _read_json(manifest_path)
    if manifest.get("source_packet_sha256") != _sha256_file(packet_path):
        raise VisionBatchError("source packet changed since this batch workspace was created")
    batches = manifest.get("batches")
    if not isinstance(batches, list) or len(batches) != manifest.get("batch_count"):
        raise VisionBatchError("batch manifest is malformed")
    for entry in batches:
        batch_packet = workspace / entry["packet_file"]
        if batch_packet.is_symlink() or not batch_packet.is_file():
            raise VisionBatchError(f"batch packet missing or unsafe: {entry['batch_id']}")
        if _sha256_file(batch_packet) != entry["packet_sha256"]:
            raise VisionBatchError(f"batch packet hash mismatch: {entry['batch_id']}")
        prepare_vision_request(batch_packet)
        if entry["status"] == "SUCCEEDED":
            candidate = workspace / entry["candidate_file"]
            if candidate.is_symlink() or not candidate.is_file():
                raise VisionBatchError(f"successful batch candidate file missing: {entry['batch_id']}")
            if _sha256_file(candidate) != entry.get("candidate_sha256"):
                raise VisionBatchError(f"successful batch candidate hash mismatch: {entry['batch_id']}")
    if manifest.get("human_review_workspace_sha256"):
        review_html = workspace / manifest.get("human_review_workspace_file", "human-review-workspace.html")
        if review_html.is_symlink() or not review_html.is_file() or _sha256_file(review_html) != manifest["human_review_workspace_sha256"]:
            raise VisionBatchError("human review HTML workspace changed since it was recorded")
    if frame_manifest_path is not None:
        if frame_manifest_path.is_symlink() or not frame_manifest_path.is_file():
            raise VisionBatchError("frame manifest must be a regular non-symlink file")
        if manifest.get("frame_manifest_sha256") and manifest["frame_manifest_sha256"] != _sha256_file(frame_manifest_path):
            raise VisionBatchError("frame manifest changed since human-review workspace compilation")
    return manifest


def _update_run_status(manifest: dict[str, Any]) -> None:
    states = [item["status"] for item in manifest["batches"]]
    if all(state == "SUCCEEDED" for state in states):
        manifest["status"] = "SUCCEEDED"
    elif any(state in {"SUBMITTING", "UNKNOWN"} for state in states):
        manifest["status"] = "RECONCILIATION_REQUIRED"
    elif any(state == "FAILED" for state in states):
        manifest["status"] = "PARTIAL"
    elif any(state == "PREPARED" for state in states):
        manifest["status"] = "READY_OR_IN_PROGRESS"
    else:
        manifest["status"] = "PARTIAL"


def _write_combined_candidates(
    workspace: Path, manifest: dict[str, Any], source_packet_path: Path,
    frame_manifest_path: Path | None = None,
) -> None:
    findings: list[dict[str, Any]] = []
    unobservable: list[dict[str, Any]] = []
    for entry in manifest["batches"]:
        if entry["status"] != "SUCCEEDED":
            raise VisionBatchError("cannot combine candidates until every batch succeeded")
        result = _read_json(workspace / entry["candidate_file"])
        findings.extend(result["findings"])
        unobservable.extend(result["unobservable_categories"])
    payload = {"findings": findings, "unobservable_categories": unobservable}
    combined_path = workspace / manifest["combined_candidate_file"]
    if manifest.get("combined_candidate_sha256"):
        if not combined_path.is_file() or combined_path.is_symlink() or _sha256_file(combined_path) != manifest["combined_candidate_sha256"]:
            raise VisionBatchError("combined candidate file changed since it was recorded")
    else:
        _write_json_atomic(combined_path, payload)
        manifest["combined_candidate_sha256"] = _sha256_file(combined_path)

    deduplicated, review_index = aggregate_candidates(source_packet_path, combined_path)
    deduplicated_path = workspace / "deduplicated-candidate-findings.json"
    index_path = workspace / "candidate-review-index.json"
    if manifest.get("deduplicated_candidate_sha256"):
        if not deduplicated_path.is_file() or deduplicated_path.is_symlink() or _sha256_file(deduplicated_path) != manifest["deduplicated_candidate_sha256"]:
            raise VisionBatchError("deduplicated candidate file changed since it was recorded")
        if not index_path.is_file() or index_path.is_symlink() or _sha256_file(index_path) != manifest.get("candidate_review_index_sha256"):
            raise VisionBatchError("candidate review index changed since it was recorded")
    else:
        _write_json_atomic(deduplicated_path, deduplicated)
        _write_json_atomic(index_path, review_index)
        manifest["deduplicated_candidate_sha256"] = _sha256_file(deduplicated_path)
        manifest["candidate_review_index_sha256"] = _sha256_file(index_path)
        manifest["deduplicated_candidate_file"] = deduplicated_path.name
        manifest["candidate_review_index_file"] = index_path.name

    template_path = workspace / "human-decision-template.json"
    if manifest.get("human_decision_template_sha256"):
        if not template_path.is_file() or template_path.is_symlink() or _sha256_file(template_path) != manifest["human_decision_template_sha256"]:
            raise VisionBatchError("human decision template changed since it was recorded")
    else:
        template = build_decision_template(source_packet_path, deduplicated_path)
        _write_json_atomic(template_path, template)
        manifest["human_decision_template_sha256"] = _sha256_file(template_path)
        manifest["human_decision_template_file"] = template_path.name


    packet = _read_json(source_packet_path)
    if frame_manifest_path is None:
        if not manifest.get("human_review_workspace_sha256"):
            manifest["human_review_workspace_status"] = "NOT_GENERATED_MANIFEST_REQUIRED"
            manifest["human_review_workspace_note"] = "Supply --manifest with the exact frame manifest to generate the offline browser worksheet."
    else:
        frame_manifest = _read_json(frame_manifest_path)
        frame_manifest_sha256 = _sha256_file(frame_manifest_path)
        if packet.get("frame_manifest_sha256") != frame_manifest_sha256:
            raise VisionBatchError("source packet frame_manifest_sha256 does not match supplied manifest")
        if packet.get("project_id") != frame_manifest.get("project_id") or packet.get("video_asset_id") != frame_manifest.get("video_asset_id"):
            raise VisionBatchError("source packet and frame manifest identity mismatch")
        manifest["frame_manifest_sha256"] = frame_manifest_sha256
        if len(packet.get("frames", [])) > MAX_HTML_FRAMES:
            manifest["human_review_workspace_status"] = "NOT_GENERATED_FRAME_LIMIT"
            manifest["human_review_workspace_note"] = "Offline browser worksheet supports at most 200 frames; split the project into smaller review packets."
        else:
            html_path = workspace / "human-review-workspace.html"
            if manifest.get("human_review_workspace_sha256"):
                if html_path.is_symlink() or not html_path.is_file() or _sha256_file(html_path) != manifest["human_review_workspace_sha256"]:
                    raise VisionBatchError("human review HTML workspace changed since it was recorded")
            else:
                if html_path.exists() or html_path.is_symlink():
                    raise VisionBatchError("unrecorded human review HTML already exists; refusing overwrite")
                page = build_review_html(source_packet_path, deduplicated_path, frame_manifest_path)
                write_review_html(page, html_path)
                manifest["human_review_workspace_file"] = html_path.name
                manifest["human_review_workspace_sha256"] = _sha256_file(html_path)
                manifest["human_review_workspace_status"] = "READY"
def _run_batch_review_locked(
    packet_path: Path,
    workspace: Path,
    *,
    submit: bool = False,
    resume: bool = False,
    retry_batch: str | None = None,
    confirm_possible_duplicate_charge: bool = False,
    environ: dict[str, str] | None = None,
    frame_manifest_path: Path | None = None,
) -> dict[str, Any]:
    if workspace.is_symlink():
        raise VisionBatchError("workspace must not be a symlink")
    frame_manifest_sha256 = (
        _validate_manifest_binding(packet_path, frame_manifest_path)
        if frame_manifest_path is not None else None
    )
    if resume:
        if not workspace.is_dir():
            raise VisionBatchError("--resume requires an existing batch workspace")
        manifest = _load_workspace(packet_path, workspace, frame_manifest_path)
    else:
        if workspace.exists():
            raise VisionBatchError("workspace exists; use --resume instead of overwriting it")
        manifest = _prepare_workspace(packet_path, workspace)

    manifest_path = workspace / "run-manifest.json"
    if frame_manifest_sha256 is not None:
        if manifest.get("frame_manifest_sha256") not in {None, frame_manifest_sha256}:
            raise VisionBatchError("frame manifest changed since batch workspace preparation")
        manifest["frame_manifest_sha256"] = frame_manifest_sha256
        if not manifest.get("human_review_workspace_sha256") and manifest.get("human_review_workspace_status") not in {"NOT_GENERATED_FRAME_LIMIT"}:
            manifest["human_review_workspace_status"] = "PENDING_BATCH_COMPLETION"
        _write_json_atomic(manifest_path, manifest)
    if retry_batch:
        if not submit:
            raise VisionBatchError("--retry-batch requires --submit")
        if not confirm_possible_duplicate_charge:
            raise VisionBatchError(
                "retry may duplicate a provider request or charge; add --confirm-possible-duplicate-charge"
            )
        matches = [item for item in manifest["batches"] if item["batch_id"] == retry_batch]
        if len(matches) != 1:
            raise VisionBatchError(f"unknown batch id: {retry_batch}")
        if matches[0]["status"] not in {"FAILED", "UNKNOWN"}:
            raise VisionBatchError("only FAILED or UNKNOWN batches may be explicitly retried")
        matches[0]["status"] = "PREPARED"
        matches[0]["error"] = None
        _write_json_atomic(manifest_path, manifest)

    if not submit:
        _update_run_status(manifest)
        _write_json_atomic(manifest_path, manifest)
        return manifest

    for entry in manifest["batches"]:
        if entry["status"] != "PREPARED":
            continue
        batch_packet = workspace / entry["packet_file"]
        # Persist SUBMITTING before network I/O. A crash from this point is ambiguous.
        entry["status"] = "SUBMITTING"
        entry["attempt_count"] = int(entry.get("attempt_count", 0)) + 1
        entry["last_attempt_started_at_utc"] = __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).isoformat()
        manifest["provider_submission_performed"] = True
        manifest["credits_or_cost_may_have_been_incurred"] = True
        _update_run_status(manifest)
        _write_json_atomic(manifest_path, manifest)
        try:
            result, metadata = call_vision_review(batch_packet, environ)
            candidate_path = workspace / entry["candidate_file"]
            _write_json_atomic(candidate_path, result)
            entry["candidate_sha256"] = _sha256_file(candidate_path)
            entry["provider_response_id"] = metadata.get("provider_response_id")
            entry["provider_model"] = metadata.get("model")
            entry["usage"] = metadata.get("usage", {})
            entry["images_transmitted"] = True
            entry["status"] = "SUCCEEDED"
            entry["error"] = None
        except Exception as exc:
            # Even transport/provider errors may occur after the provider accepted the request.
            entry["status"] = "UNKNOWN"
            entry["images_transmitted"] = True
            entry["error"] = f"{type(exc).__name__}: {exc}"
            _update_run_status(manifest)
            _write_json_atomic(manifest_path, manifest)
            break
        _update_run_status(manifest)
        _write_json_atomic(manifest_path, manifest)

    if all(entry["status"] == "SUCCEEDED" for entry in manifest["batches"]):
        _write_combined_candidates(workspace, manifest, packet_path, frame_manifest_path)
    _update_run_status(manifest)
    _write_json_atomic(manifest_path, manifest)
    return manifest


def run_batch_review(
    packet_path: Path,
    workspace: Path,
    *,
    submit: bool = False,
    resume: bool = False,
    retry_batch: str | None = None,
    confirm_possible_duplicate_charge: bool = False,
    environ: dict[str, str] | None = None,
    frame_manifest_path: Path | None = None,
) -> dict[str, Any]:
    # One process may own a workspace at a time. A crash leaves the sibling lock behind;
    # this is intentionally fail-closed and requires manual reconciliation.
    parent = workspace.parent
    parent.mkdir(parents=True, exist_ok=True)
    lock_path = parent / f".{workspace.name}.vision-review.lock"
    if lock_path.is_symlink():
        raise VisionBatchError("batch workspace lock is a symlink; inspect it manually")
    try:
        descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise VisionBatchError(
            f"another run owns this workspace or a previous run left a lock: {lock_path}; "
            "inspect the prior process/provider state before manual lock removal"
        ) from exc
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"pid": os.getpid(), "workspace": str(workspace)}))
            handle.flush()
            os.fsync(handle.fileno())
        return _run_batch_review_locked(
            packet_path, workspace,
            submit=submit,
            resume=resume,
            retry_batch=retry_batch,
            confirm_possible_duplicate_charge=confirm_possible_duplicate_charge,
            environ=environ,
            frame_manifest_path=frame_manifest_path,
        )
    finally:
        try:
            lock_path.unlink()
        except FileNotFoundError:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", required=True, type=Path)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--manifest", type=Path, help="Exact frame-evidence manifest; enables automatic offline HTML worksheet generation")
    parser.add_argument("--submit", action="store_true", help="Explicitly transmit all PREPARED batches")
    parser.add_argument("--resume", action="store_true", help="Resume an existing workspace; completed batches are not resent")
    parser.add_argument("--retry-batch", help="Explicitly retry one FAILED or UNKNOWN batch")
    parser.add_argument("--confirm-possible-duplicate-charge", action="store_true")
    args = parser.parse_args()
    try:
        manifest = run_batch_review(
            args.packet, args.workspace,
            submit=args.submit,
            resume=args.resume,
            retry_batch=args.retry_batch,
            confirm_possible_duplicate_charge=args.confirm_possible_duplicate_charge,
            frame_manifest_path=args.manifest,
        )
    except (OSError, ValueError, KeyError, TypeError, VisionReviewAdapterError, VisionBatchError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": manifest["status"],
        "workspace": str(args.workspace),
        "batch_count": manifest["batch_count"],
        "frame_count": manifest["frame_count"],
        "human_review_workspace_status": manifest.get("human_review_workspace_status", "NOT_GENERATED"),
        "human_review_workspace_file": manifest.get("human_review_workspace_file"),
        "provider_submission_performed": manifest["provider_submission_performed"],
        "combined_candidate_file": (
            str(args.workspace / manifest["combined_candidate_file"])
            if manifest["status"] == "SUCCEEDED" else None
        ),
        "release_decision_made": False,
    }, ensure_ascii=False, indent=2))
    return 0 if manifest["status"] == "SUCCEEDED" or not args.submit else 2


if __name__ == "__main__":
    raise SystemExit(main())
