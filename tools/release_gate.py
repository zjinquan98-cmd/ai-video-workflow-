#!/usr/bin/env python3
"""Aggregate structured continuity and real-media evidence into a release gate."""
from __future__ import annotations

import argparse
import json
import math
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.continuity_engine import ContinuityEngine
from tools.evidence_snapshot import hash_file_snapshot, open_directory_nofollow, read_file_snapshot, sha256_bytes
from tools.visual_review_validator import validate_visual_review
from tools.validate_artifact import validate as validate_artifact


class ReleaseGateError(RuntimeError):
    pass



def _open_or_create_output_parent(path: Path) -> int:
    """Create missing parent components without following any symlink."""
    absolute = Path(os.path.abspath(os.fspath(path)))
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY") or os.open not in os.supports_dir_fd:
        raise OSError("race-resistant release output requires POSIX dir_fd, O_NOFOLLOW and O_DIRECTORY support")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    current_fd = os.open("/", flags)
    try:
        for component in absolute.parts[1:]:
            try:
                next_fd = os.open(component, flags, dir_fd=current_fd)
            except FileNotFoundError:
                os.mkdir(component, 0o777, dir_fd=current_fd)
                next_fd = os.open(component, flags, dir_fd=current_fd)
            previous_fd = current_fd
            current_fd = next_fd
            os.close(previous_fd)
        return current_fd
    except BaseException:
        os.close(current_fd)
        raise


def _write_json_output(path: Path, report: dict[str, Any], *, overwrite: bool) -> None:
    """Atomically publish a JSON report from a private directory pinned by dirfd."""
    output = Path(path)
    if not output.name or output.name in {".", ".."}:
        raise ValueError(f"output path must identify a file: {output}")
    parent_fd = _open_or_create_output_parent(output.parent)
    staging_name = f".{output.name}.{secrets.token_hex(12)}.stage"
    staging_fd: int | None = None
    staging_identity: tuple[int, int] | None = None
    temporary_fd: int | None = None
    staging_created = False
    temporary_created = False
    temporary_name = "report.json"
    try:
        # A private staging directory prevents another directory writer from
        # replacing the temporary file between close and atomic publication.
        os.mkdir(staging_name, 0o700, dir_fd=parent_fd)
        staging_created = True
        staging_fd = os.open(
            staging_name,
            os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
            dir_fd=parent_fd,
        )
        staging_info = os.fstat(staging_fd)
        staging_identity = (staging_info.st_dev, staging_info.st_ino)
        temporary_fd = os.open(
            temporary_name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o666,
            dir_fd=staging_fd,
        )
        temporary_created = True
        payload = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        remaining = memoryview(payload)
        while remaining:
            written = os.write(temporary_fd, remaining)
            if written <= 0:
                raise OSError("short write while creating release report")
            remaining = remaining[written:]
        os.fsync(temporary_fd)
        fd_to_close = temporary_fd
        temporary_fd = None
        os.close(fd_to_close)

        if overwrite:
            os.replace(
                temporary_name, output.name,
                src_dir_fd=staging_fd, dst_dir_fd=parent_fd,
            )
        else:
            # link() is an atomic no-replace publication on the same filesystem.
            os.link(
                temporary_name, output.name,
                src_dir_fd=staging_fd, dst_dir_fd=parent_fd,
                follow_symlinks=False,
            )
            os.unlink(temporary_name, dir_fd=staging_fd)
        temporary_created = False
        os.fsync(parent_fd)
    finally:
        try:
            if temporary_fd is not None:
                os.close(temporary_fd)
        finally:
            try:
                if temporary_created and staging_fd is not None:
                    try:
                        os.unlink(temporary_name, dir_fd=staging_fd)
                    except FileNotFoundError:
                        pass
            finally:
                try:
                    if staging_fd is not None:
                        os.close(staging_fd)
                finally:
                    try:
                        if staging_created:
                            try:
                                current = os.stat(staging_name, dir_fd=parent_fd, follow_symlinks=False)
                                # Remove only the exact private directory opened above.
                                if staging_identity == (current.st_dev, current.st_ino):
                                    os.rmdir(staging_name, dir_fd=parent_fd)
                            except (FileNotFoundError, NotADirectoryError):
                                pass
                    finally:
                        os.close(parent_fd)


def _cache_key(path: Path) -> str:
    return str(path.absolute())


def _read_json(
    path: Path, label: str, snapshot_cache: dict[str, bytes] | None = None
) -> dict[str, Any]:
    try:
        key = _cache_key(path)
        data = snapshot_cache.get(key) if snapshot_cache is not None else None
        if data is None:
            data = read_file_snapshot(path)
            if snapshot_cache is not None:
                snapshot_cache[key] = data
        value = json.loads(data)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReleaseGateError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise ReleaseGateError(f"{label} root must be an object")
    return value


def _evidence_digest(path: Path, snapshot_cache: dict[str, bytes]) -> str:
    try:
        return sha256_bytes(snapshot_cache[_cache_key(path)])
    except KeyError as exc:
        raise ReleaseGateError(f"evidence was not snapshotted before hashing: {path}") from exc


def _media_digest(
    path: Path, media_cache: dict[str, tuple[str, int]]
) -> tuple[str, int]:
    key = _cache_key(path)
    if key not in media_cache:
        media_cache[key] = hash_file_snapshot(path)
    return media_cache[key]


def aggregate_status(checks: list[dict[str, Any]]) -> str:
    statuses = [item["status"] for item in checks]
    if "FAIL" in statuses:
        return "FAIL"
    if "BLOCKED" in statuses:
        return "BLOCKED"
    if "NOT RUN" in statuses:
        return "NOT RUN"
    if "REVIEW_REQUIRED" in statuses:
        return "REVIEW_REQUIRED"
    return "PASS"


VISUAL_REVIEW_CATEGORIES = (
    "character_identity", "wardrobe", "prop_continuity", "screen_direction",
    "eyeline", "spatial_continuity", "lighting_continuity", "camera_continuity",
)


def validate_visual_review_semantics(
    report: dict[str, Any], manifest: dict[str, Any]
) -> list[str]:
    """Reconcile reviewer summary counts with the exact extracted frame manifest."""
    errors: list[str] = []
    sample_count = report.get("sample_count")
    manifest_count = manifest.get("sample_count")
    if sample_count != manifest_count or sample_count != len(manifest.get("samples", [])):
        errors.append("visual review sample_count must match the frame manifest sample_count and samples")
    if not isinstance(sample_count, int) or sample_count < 1:
        return errors + ["visual review sample_count must be a positive integer"]

    if report.get("assessment_count") != sample_count:
        errors.append("visual review assessment_count must equal the number of reviewed frames")

    summary = report.get("category_summary", {})
    observed_statuses: list[str] = []
    expected_failed: set[tuple[str, str]] = set()
    valid_sample_ids = {item.get("sample_id") for item in manifest.get("samples", [])}
    for category in VISUAL_REVIEW_CATEGORIES:
        counts = summary.get(category, {})
        category_total = 0
        for status in ("PASS", "FAIL", "BLOCKED", "NOT RUN", "NOT APPLICABLE"):
            count = counts.get(status)
            if not isinstance(count, int) or count < 0:
                errors.append(f"visual review category {category} has invalid {status} count")
                continue
            category_total += count
            if count:
                observed_statuses.extend([status] * count)
        if category_total != sample_count:
            errors.append(f"visual review category {category} counts must sum to sample_count")
        fail_count = counts.get("FAIL", 0)
        if isinstance(fail_count, int) and fail_count > 0:
            # The exact failed sample/category pairs are checked below against the report list.
            pass

    if "FAIL" in observed_statuses:
        expected_status = "FAIL"
    elif "BLOCKED" in observed_statuses:
        expected_status = "BLOCKED"
    elif "NOT RUN" in observed_statuses:
        expected_status = "NOT RUN"
    elif "PASS" in observed_statuses:
        expected_status = "PASS"
    else:
        expected_status = "BLOCKED"
    if report.get("status") != expected_status:
        errors.append(
            f"visual review status {report.get('status')!r} contradicts category counts ({expected_status})"
        )

    failed = report.get("failed_assessments", [])
    failed_pairs: list[tuple[str, str]] = []
    for item in failed:
        pair = (item.get("sample_id"), item.get("category"))
        failed_pairs.append(pair)
        if pair[0] not in valid_sample_ids or pair[1] not in VISUAL_REVIEW_CATEGORIES:
            errors.append("visual review failed_assessments contains an unknown sample/category")
    expected_fail_total = sum(
        summary.get(category, {}).get("FAIL", 0)
        for category in VISUAL_REVIEW_CATEGORIES
        if isinstance(summary.get(category, {}).get("FAIL", 0), int)
    )
    failed_counts: dict[str, int] = {}
    for _, category in failed_pairs:
        failed_counts[category] = failed_counts.get(category, 0) + 1
    if len(failed_pairs) != expected_fail_total or len(set(failed_pairs)) != len(failed_pairs):
        errors.append("visual review failed_assessments must uniquely enumerate every FAIL category assessment")
    for category in VISUAL_REVIEW_CATEGORIES:
        if failed_counts.get(category, 0) != summary.get(category, {}).get("FAIL", 0):
            errors.append(f"visual review failed_assessments do not reconcile with {category} FAIL count")
    return errors


def _check(check_id: str, status: str, details: str) -> dict[str, str]:
    return {"check_id": check_id, "status": status, "details": details}


def evaluate_kling_acceptance_bundle(
    bundle_path: Path,
    video_path: Path,
    project_id: str,
    video_asset_id: str,
    frame_manifest_path: Path,
    technical_qc_path: Path,
    task_result_path: Path,
    download_report_path: Path,
    snapshot_cache: dict[str, bytes] | None = None,
    media_cache: dict[str, tuple[str, int]] | None = None,
) -> tuple[str, str]:
    """Verify the bundle, its original provider evidence, and the exact release media."""
    snapshot_cache = snapshot_cache if snapshot_cache is not None else {}
    media_cache = media_cache if media_cache is not None else {}
    bundle = _read_json(bundle_path, "Kling acceptance bundle", snapshot_cache)
    errors = validate_artifact("kling_video_acceptance_bundle", bundle)
    if errors:
        raise ReleaseGateError("Kling acceptance bundle contract invalid: " + "; ".join(errors))
    task_result = _read_json(task_result_path, "Kling task result", snapshot_cache)
    download_report = _read_json(download_report_path, "Kling download report", snapshot_cache)
    for label, schema_name, payload in (
        ("Kling task result", "kling_task_result", task_result),
        ("Kling download report", "kling_video_download", download_report),
    ):
        errors = validate_artifact(schema_name, payload)
        if errors:
            raise ReleaseGateError(label + " contract invalid: " + "; ".join(errors))
    evidence = bundle.get("evidence", {})
    if evidence.get("task_result_sha256") != _evidence_digest(task_result_path, snapshot_cache):
        return "FAIL", "Kling task-result evidence hash does not match the original task-result file."
    if evidence.get("download_report_sha256") != _evidence_digest(download_report_path, snapshot_cache):
        return "FAIL", "Kling download-report evidence hash does not match the original download-report file."
    outputs = [
        item for item in task_result.get("video_outputs", [])
        if item.get("provider_video_id") == bundle.get("provider_video_id")
        and item.get("url") == download_report.get("source_url")
    ]
    raw_provider_identity_ok = (
        task_result.get("provider") == "Kling"
        and task_result.get("task_status") == "succeeded"
        and task_result.get("generation_status") == "GENERATED"
        and task_result.get("task_id") == bundle.get("task_id")
        and download_report.get("provider") == "Kling"
        and download_report.get("task_id") == bundle.get("task_id")
        and download_report.get("provider_video_id") == bundle.get("provider_video_id")
        and download_report.get("download_status") == "DOWNLOADED_AND_PROBED"
        and len(outputs) == 1
    )
    if not raw_provider_identity_ok:
        return "FAIL", "Original Kling task result and download report do not identify the same succeeded task/output."
    actual_hash, actual_size = _media_digest(video_path, media_cache)
    frame_manifest = _read_json(frame_manifest_path, "frame evidence manifest", snapshot_cache)
    technical_qc = _read_json(technical_qc_path, "technical QC report", snapshot_cache)
    identity_ok = (
        bundle.get("provider") == "Kling"
        and bundle.get("project_id") == project_id
        and bundle.get("video_asset_id") == video_asset_id
        and bundle.get("video_file_name") == video_path.name
        and bundle.get("video_sha256") == actual_hash
        and bundle.get("video_size_bytes") == actual_size
        and bundle.get("frame_sample_count") == frame_manifest.get("sample_count")
        and bundle.get("technical_qc_status") == technical_qc.get("status")
        and download_report.get("sha256") == actual_hash
        and download_report.get("local_file_name") == video_path.name
        and download_report.get("container_format") == technical_qc.get("media", {}).get("container_format")
        and download_report.get("size_bytes") == actual_size
    )
    evidence = bundle.get("evidence", {})
    evidence_ok = (
        evidence.get("technical_qc_report_sha256") == _evidence_digest(technical_qc_path, snapshot_cache)
        and evidence.get("frame_manifest_sha256") == _evidence_digest(frame_manifest_path, snapshot_cache)
    )
    duration_states = (
        bundle.get("provider_duration_match_status"),
        bundle.get("download_report_duration_status"),
        bundle.get("duration_match_status"),
    )
    try:
        provider_output_duration = float(outputs[0]["duration_seconds"])
    except (KeyError, TypeError, ValueError, IndexError):
        provider_output_duration = None
    durations = (
        provider_output_duration,
        download_report.get("duration_seconds"),
        bundle.get("provider_duration_seconds"),
        bundle.get("downloaded_duration_seconds"),
        bundle.get("ffprobe_duration_seconds"),
        technical_qc.get("media", {}).get("duration_seconds"),
    )
    numeric_durations = all(
        isinstance(value, (int, float)) and not isinstance(value, bool)
        and math.isfinite(value) and value >= 0
        for value in durations
    )
    duration_values_match = numeric_durations and max(durations) - min(durations) <= 0.25
    duration_ok = all(value == "MATCH" for value in duration_states) and duration_values_match
    if not identity_ok:
        return "FAIL", "Kling acceptance bundle/download receipt does not identify the exact release video bytes, container, project, asset, frame count, or technical-QC status."
    if not evidence_ok:
        return "FAIL", "Kling acceptance bundle technical-QC or frame-manifest hashes do not match the release inputs."
    if not duration_ok:
        return "FAIL", "Kling provider, download receipt, bundle FFprobe, and release QC duration values do not all match within 0.25 seconds."
    if bundle.get("technical_qc_status") != "PASS" or bundle.get("status") != "AWAITING_VISUAL_REVIEW":
        return "REVIEW_REQUIRED", "Kling provider evidence is bound to this video, but its technical acceptance remains unresolved."
    return "PASS", "Kling task/output identity, video bytes, QC/frame evidence hashes, and all duration measurements match."


def build_release_report(
    video_path: Path,
    continuity_path: Path,
    frame_manifest_path: Path,
    visual_review_path: Path,
    visual_review_input_path: Path,
    sync_report_path: Path,
    technical_qc_path: Path,
    kling_acceptance_bundle_path: Path | None = None,
    kling_task_result_path: Path | None = None,
    kling_download_report_path: Path | None = None,
) -> dict[str, Any]:
    paths = {
        "video": video_path,
        "continuity": continuity_path,
        "frame_manifest": frame_manifest_path,
        "visual_review": visual_review_path,
        "visual_review_input": visual_review_input_path,
        "sync_report": sync_report_path,
        "technical_qc": technical_qc_path,
    }
    snapshot_cache: dict[str, bytes] = {}
    media_cache: dict[str, tuple[str, int]] = {}
    try:
        _media_digest(video_path, media_cache)
    except OSError as exc:
        raise ReleaseGateError(f"cannot safely read video input: {exc}") from exc

    continuity = _read_json(continuity_path, "continuity sequence", snapshot_cache)
    frame_manifest = _read_json(frame_manifest_path, "frame evidence manifest", snapshot_cache)
    visual_review = _read_json(visual_review_path, "visual review report", snapshot_cache)
    sync_report = _read_json(sync_report_path, "media sync report", snapshot_cache)
    technical_qc = _read_json(technical_qc_path, "technical QC report", snapshot_cache)

    for label, artifact_type, payload in (
        ("frame manifest", "media_frame_evidence", frame_manifest),
        ("visual review", "visual_review_report", visual_review),
        ("media sync", "media_sync_report", sync_report),
        ("technical QC", "media_technical_qc_report", technical_qc),
    ):
        errors = validate_artifact(artifact_type, payload)
        if errors:
            raise ReleaseGateError(f"{label} contract invalid: " + "; ".join(errors))

    # Snapshot the review input once; the validator parses and hashes these exact bytes.
    _read_json(visual_review_input_path, "visual review input", snapshot_cache)
    independently_validated_review = validate_visual_review(
        frame_manifest_path,
        visual_review_input_path,
        manifest_bytes=snapshot_cache[_cache_key(frame_manifest_path)],
        review_bytes=snapshot_cache[_cache_key(visual_review_input_path)],
    )
    review_fields = (
        "report_version", "project_id", "video_asset_id", "reviewer_ref",
        "reviewed_at_utc", "frame_manifest_sha256", "review_input_sha256",
        "sample_count", "assessment_count", "category_summary",
        "failed_assessments", "status", "acceptance_boundary",
    )
    mismatched_review_fields = [
        field for field in review_fields
        if visual_review.get(field) != independently_validated_review.get(field)
    ]
    if mismatched_review_fields:
        raise ReleaseGateError(
            "visual review report does not match independently validated review input: "
            + ", ".join(mismatched_review_fields)
        )

    project_id = continuity.get("project_id")
    video_asset_id = frame_manifest.get("video_asset_id")
    actual_video_hash, _actual_video_size = _media_digest(video_path, media_cache)
    identity_values = {
        "frame_manifest": frame_manifest.get("video_sha256"),
        "visual_review_project": visual_review.get("project_id"),
        "visual_review_asset": visual_review.get("video_asset_id"),
        "sync_project": sync_report.get("project_id"),
        "sync_asset": sync_report.get("video_asset_id"),
        "sync_hash": sync_report.get("video_sha256"),
        "qc_project": technical_qc.get("project_id"),
        "qc_asset": technical_qc.get("video_asset_id"),
        "qc_hash": technical_qc.get("video_sha256"),
    }
    identity_ok = (
        frame_manifest.get("project_id") == project_id
        and visual_review.get("project_id") == project_id
        and sync_report.get("project_id") == project_id
        and technical_qc.get("project_id") == project_id
        and visual_review.get("video_asset_id") == video_asset_id
        and sync_report.get("video_asset_id") == video_asset_id
        and technical_qc.get("video_asset_id") == video_asset_id
        and all(value == actual_video_hash for key, value in identity_values.items() if key.endswith("hash") or key == "frame_manifest")
        and visual_review.get("frame_manifest_sha256") == _evidence_digest(frame_manifest_path, snapshot_cache)
        and frame_manifest.get("video_file_name") == video_path.name
        and sync_report.get("video_file_name") == video_path.name
        and technical_qc.get("video_file_name") == video_path.name
    )

    visual_semantic_errors = validate_visual_review_semantics(visual_review, frame_manifest)
    if visual_semantic_errors:
        raise ReleaseGateError("visual review semantics invalid: " + "; ".join(visual_semantic_errors))

    engine = ContinuityEngine()
    continuity_errors = engine.validate_sequence(continuity)
    coverage = engine.coverage_report(continuity) if not continuity_errors else {}
    complete = (
        not continuity_errors
        and coverage.get("shot_spec_schema_validation") == "PASS"
        and coverage.get("spatial_axis_screen_direction_eyeline") == "PASS"
    )
    checks = [
        _check(
            "source_media_identity",
            "PASS" if identity_ok else "FAIL",
            "Video SHA-256, project/video asset IDs, source filename, and visual-review manifest hash "
            + ("all match." if identity_ok else "do not match across the submitted evidence."),
        ),
        _check(
            "structured_continuity",
            "PASS" if complete else "FAIL",
            "COMPLETE_STRUCTURED continuity coverage." if complete else (
                "; ".join(continuity_errors) if continuity_errors else "Required structured coverage is incomplete."
            ),
        ),
        _check(
            "visual_review",
            visual_review["status"],
            f"Reviewer report covers {visual_review['sample_count']} extracted frames; findings are bound to the frame manifest.",
        ),
        _check(
            "audio_video_sync",
            sync_report["status"],
            f"{sync_report['pass_count']} of {sync_report['event_count']} marked audio events passed measured onset tolerance.",
        ),
        _check(
            "technical_media_qc",
            technical_qc["status"],
            f"{technical_qc['finding_count']} black/freeze/silence intervals detected; review required for intentional intervals.",
        ),
    ]
    evidence_hashes = {
        "continuity_sequence": _evidence_digest(continuity_path, snapshot_cache),
        "frame_manifest": _evidence_digest(frame_manifest_path, snapshot_cache),
        "visual_review_input": _evidence_digest(visual_review_input_path, snapshot_cache),
        "visual_review_report": _evidence_digest(visual_review_path, snapshot_cache),
        "media_sync_report": _evidence_digest(sync_report_path, snapshot_cache),
        "technical_qc_report": _evidence_digest(technical_qc_path, snapshot_cache),
    }
    if kling_acceptance_bundle_path is not None:
        if kling_task_result_path is None or kling_download_report_path is None:
            raise ReleaseGateError(
                "Kling acceptance requires the original --kling-task-result and --kling-download-report files."
            )
        kling_status, kling_details = evaluate_kling_acceptance_bundle(
            kling_acceptance_bundle_path, video_path, project_id, video_asset_id,
            frame_manifest_path, technical_qc_path,
            kling_task_result_path, kling_download_report_path,
            snapshot_cache=snapshot_cache,
            media_cache=media_cache,
        )
        checks.append(_check("provider_output_acceptance", kling_status, kling_details))
        # Kling's own verifier binds each parsed payload to its digest; keep report
        # digests sourced from the same cached bytes here as well.
        for evidence_path in (
            kling_acceptance_bundle_path, kling_task_result_path, kling_download_report_path,
        ):
            _read_json(evidence_path, "Kling evidence JSON", snapshot_cache)
        evidence_hashes["kling_acceptance_bundle"] = _evidence_digest(kling_acceptance_bundle_path, snapshot_cache)
        evidence_hashes["kling_task_result"] = _evidence_digest(kling_task_result_path, snapshot_cache)
        evidence_hashes["kling_download_report"] = _evidence_digest(kling_download_report_path, snapshot_cache)
    statuses = [item["status"] for item in checks]
    return {
        "report_version": "1.0.0",
        "project_id": project_id,
        "video_asset_id": video_asset_id,
        "video_file_name": video_path.name,
        "video_sha256": actual_video_hash,
        "evidence_hashes": evidence_hashes,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": aggregate_status(checks),
        "check_count": len(checks),
        "pass_count": statuses.count("PASS"),
        "fail_count": statuses.count("FAIL"),
        "blocked_count": statuses.count("BLOCKED"),
        "review_required_count": statuses.count("REVIEW_REQUIRED"),
        "not_run_count": statuses.count("NOT RUN"),
        "checks": checks,
        "scope_boundary": "This gate aggregates structured continuity, reviewer-authored visual review, measured audio onset, and objective FFmpeg technical QC. It does not prove the correctness of human visual judgments or replace full creative/media acceptance.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--continuity-sequence", required=True, type=Path)
    parser.add_argument("--frame-manifest", required=True, type=Path)
    parser.add_argument("--visual-review-report", required=True, type=Path)
    parser.add_argument("--visual-review-input", required=True, type=Path)
    parser.add_argument("--media-sync-report", required=True, type=Path)
    parser.add_argument("--technical-qc-report", required=True, type=Path)
    parser.add_argument("--kling-acceptance-bundle", type=Path, help="Optional hash-bound Kling provider/task acceptance evidence")
    parser.add_argument("--kling-task-result", type=Path, help="Original provider task-result JSON; required with --kling-acceptance-bundle")
    parser.add_argument("--kling-download-report", type=Path, help="Original provider download-report JSON; required with --kling-acceptance-bundle")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        inputs = [
            args.video.resolve(), args.continuity_sequence.resolve(),
            args.frame_manifest.resolve(), args.visual_review_report.resolve(),
            args.visual_review_input.resolve(), args.media_sync_report.resolve(),
            args.technical_qc_report.resolve(),
        ]
        if args.kling_acceptance_bundle is not None:
            if args.kling_task_result is None or args.kling_download_report is None:
                raise ValueError("--kling-acceptance-bundle requires both --kling-task-result and --kling-download-report")
            inputs.extend([
                args.kling_acceptance_bundle.resolve(),
                args.kling_task_result.resolve(),
                args.kling_download_report.resolve(),
            ])
        elif args.kling_task_result is not None or args.kling_download_report is not None:
            raise ValueError("--kling-task-result and --kling-download-report require --kling-acceptance-bundle")
        output = args.output.resolve()
        if output in inputs:
            raise ValueError("release report output must differ from all input files")
        if output.exists() and not args.overwrite:
            raise ValueError(f"output already exists (use --overwrite): {output}")
        report = build_release_report(
            args.video, args.continuity_sequence, args.frame_manifest,
            args.visual_review_report, args.visual_review_input,
            args.media_sync_report, args.technical_qc_report,
            args.kling_acceptance_bundle, args.kling_task_result, args.kling_download_report,
        )
        errors = validate_artifact("release_gate_report", report)
        if errors:
            raise ValueError("release report validation failed: " + "; ".join(errors))
        _write_json_output(args.output, report, overwrite=args.overwrite)
    except (OSError, json.JSONDecodeError, ValueError, ReleaseGateError, KeyError, TypeError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": report["status"],
        "pass_count": report["pass_count"],
        "fail_count": report["fail_count"],
        "blocked_count": report["blocked_count"],
        "review_required_count": report["review_required_count"],
        "not_run_count": report["not_run_count"],
        "output": str(args.output),
    }, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
