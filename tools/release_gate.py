#!/usr/bin/env python3
"""Aggregate structured continuity and real-media evidence into a release gate."""
from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.continuity_engine import ContinuityEngine
from tools.media_hash import sha256_file
from tools.visual_review_validator import validate_visual_review
from tools.frame_sample_plan_builder import build_frame_sample_plan, FramePlanBuildError
from tools.media_frame_sampler import probe_frame, FrameSamplerError
from tools.validate_artifact import validate as validate_artifact
from tools.timeline_asset_provenance import verify_timeline_assets, TimelineAssetProvenanceError
from tools.render_provenance import verify_render_receipt, RenderProvenanceError
from tools.source_render_frame_compare import verify_source_render_comparison, SourceRenderComparisonError
from tools.temporal_review import verify_temporal_evidence, validate_temporal_review, TemporalReviewError
from tools.audio_review_validator import validate_audio_review, AudioReviewError


class ReleaseGateError(RuntimeError):
    pass


SAFE_SHOT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
SAFE_SHA256 = re.compile(r"^[a-f0-9]{64}$")


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ReleaseGateError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise ReleaseGateError(f"{label} root must be an object")
    return value


def aggregate_status(checks: list[dict[str, Any]]) -> str:
    """Fail closed when evidence is empty or contains an unknown status."""
    if not checks:
        return "BLOCKED"
    allowed = {"PASS", "FAIL", "BLOCKED", "NOT RUN", "REVIEW_REQUIRED"}
    statuses = [item.get("status") for item in checks]
    if any(status not in allowed for status in statuses):
        return "BLOCKED"
    if "FAIL" in statuses:
        return "FAIL"
    if "BLOCKED" in statuses:
        return "BLOCKED"
    if "NOT RUN" in statuses:
        return "NOT RUN"
    if "REVIEW_REQUIRED" in statuses:
        return "REVIEW_REQUIRED"
    return "PASS"


def _check(check_id: str, status: str, details: str) -> dict[str, str]:
    return {"check_id": check_id, "status": status, "details": details}


def _path_has_symlink_component(path: Path) -> bool:
    absolute = Path(os.path.abspath(path))
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if current.is_symlink():
            return True
    return False


def _shot_acceptance_check(continuity: dict[str, Any], acceptance_dir: Path | None) -> dict[str, str]:
    if acceptance_dir is None:
        return _check("shot_media_acceptance", "NOT RUN", "No per-shot acceptance directory supplied.")
    if _path_has_symlink_component(acceptance_dir) or not acceptance_dir.is_dir():
        return _check("shot_media_acceptance", "BLOCKED", "Per-shot acceptance directory is missing or traverses a symlink.")
    shot_order = continuity.get("shot_order")
    if not isinstance(shot_order, list) or not shot_order:
        return _check("shot_media_acceptance", "BLOCKED", "Continuity sequence has no ordered shot IDs.")
    if any(not isinstance(shot_id, str) or not SAFE_SHOT_ID.fullmatch(shot_id) for shot_id in shot_order):
        return _check("shot_media_acceptance", "BLOCKED", "Continuity sequence contains an unsafe shot ID.")
    if len(shot_order) != len(set(shot_order)):
        return _check("shot_media_acceptance", "BLOCKED", "Continuity sequence contains duplicate shot IDs.")
    reports = []
    archive_root = acceptance_dir.resolve()
    for shot_id in shot_order:
        shot_dir = acceptance_dir / shot_id
        report_path = shot_dir / "shot-acceptance.json"
        if shot_dir.is_symlink() or report_path.is_symlink() or not report_path.is_file():
            return _check("shot_media_acceptance", "BLOCKED", f"Missing or unsafe acceptance report for shot {shot_id}.")
        try:
            report = _read_json(report_path, f"shot acceptance report for {shot_id}")
        except ReleaseGateError as exc:
            return _check("shot_media_acceptance", "BLOCKED", str(exc))
        errors = validate_artifact("shot_media_acceptance", report)
        if errors:
            return _check("shot_media_acceptance", "BLOCKED", f"Invalid acceptance report for shot {shot_id}: " + "; ".join(errors))
        if report.get("project_id") != continuity.get("project_id") or report.get("shot_id") != shot_id:
            return _check("shot_media_acceptance", "FAIL", f"Project/shot identity mismatch in acceptance report for {shot_id}.")
        media_value = report.get("archive_video_path")
        digest = report.get("archive_sha256")
        if not isinstance(media_value, str) or not media_value.strip() or not isinstance(digest, str) or not SAFE_SHA256.fullmatch(digest):
            return _check("shot_media_acceptance", "BLOCKED", f"Missing or invalid media path/hash for shot {shot_id}.")
        media_path = Path(media_value)
        candidate_media = Path(os.path.abspath(media_path))
        try:
            relative_media = candidate_media.relative_to(archive_root)
        except ValueError:
            return _check("shot_media_acceptance", "BLOCKED", f"Archived media for shot {shot_id} is missing or outside the project archive.")
        current_media = archive_root
        for component in relative_media.parts:
            current_media = current_media / component
            if current_media.is_symlink():
                return _check("shot_media_acceptance", "BLOCKED", f"Archived media for shot {shot_id} traverses a symlink.")
        resolved_media = candidate_media.resolve()
        if archive_root not in resolved_media.parents or not resolved_media.is_file():
            return _check("shot_media_acceptance", "BLOCKED", f"Archived media for shot {shot_id} is missing or outside the project archive.")
        if sha256_file(resolved_media) != digest:
            return _check("shot_media_acceptance", "FAIL", f"Archived media SHA-256 mismatch for shot {shot_id}.")
        reports.append(report)
    review_ids = [report["shot_id"] for report in reports if report["status"] == "REVIEW_REQUIRED"]
    status = "REVIEW_REQUIRED" if review_ids else "PASS"
    detail = f"{len(reports)} of {len(shot_order)} ordered shots have identity-matched metadata acceptance reports."
    if review_ids:
        detail += " Review required for: " + ", ".join(review_ids) + "."
    return _check("shot_media_acceptance", status, detail)


def _frame_evidence_integrity_check(manifest_path: Path, frame_manifest: dict[str, Any]) -> dict[str, str]:
    samples = frame_manifest.get("samples")
    if not isinstance(samples, list) or not samples:
        return _check("frame_evidence_integrity", "BLOCKED", "Frame manifest has no sample list.")
    if frame_manifest.get("sample_count") != len(samples):
        return _check("frame_evidence_integrity", "BLOCKED", "Frame manifest sample_count does not match its samples array.")
    sample_ids = [sample.get("sample_id") for sample in samples if isinstance(sample, dict)]
    if len(sample_ids) != len(samples) or any(not isinstance(value, str) or not value for value in sample_ids):
        return _check("frame_evidence_integrity", "BLOCKED", "Frame manifest contains a malformed sample entry or sample ID.")
    if len(sample_ids) != len(set(sample_ids)):
        return _check("frame_evidence_integrity", "BLOCKED", "Frame manifest contains duplicate sample IDs.")
    image_names = [sample.get("image_file") for sample in samples]
    if len(image_names) != len(set(image_names)):
        return _check("frame_evidence_integrity", "BLOCKED", "Multiple samples reuse the same image file.")
    media_duration = frame_manifest.get("media", {}).get("duration_seconds")
    evidence_root = manifest_path.parent.resolve()
    for sample in samples:
        image_name = sample.get("image_file")
        if not isinstance(image_name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\.jpg", image_name):
            return _check("frame_evidence_integrity", "BLOCKED", "Frame manifest contains an unsafe image filename.")
        image_path = manifest_path.parent / image_name
        if image_path.is_symlink():
            return _check("frame_evidence_integrity", "BLOCKED", f"Frame evidence is a symlink: {image_name}.")
        resolved = image_path.resolve()
        if resolved.parent != evidence_root or not resolved.is_file():
            return _check("frame_evidence_integrity", "BLOCKED", f"Frame evidence is missing or escapes its manifest directory: {image_name}.")
        if image_path.stat().st_size != sample.get("file_size_bytes"):
            return _check("frame_evidence_integrity", "FAIL", f"Frame evidence size mismatch: {image_name}.")
        digest = sample.get("sha256")
        if not isinstance(digest, str) or not SAFE_SHA256.fullmatch(digest) or sha256_file(resolved) != digest:
            return _check("frame_evidence_integrity", "FAIL", f"Frame evidence SHA-256 mismatch: {image_name}.")
        try:
            actual_dimensions = probe_frame(resolved)
        except (FrameSamplerError, OSError, ValueError, KeyError, TypeError) as exc:
            return _check("frame_evidence_integrity", "BLOCKED", f"Frame evidence is not a valid, fully decodable JPEG: {image_name}: {exc}")
        if sample.get("width") != actual_dimensions["width"] or sample.get("height") != actual_dimensions["height"]:
            return _check("frame_evidence_integrity", "FAIL", f"Frame evidence dimensions do not match decoded image bytes: {image_name}.")
        timestamp = sample.get("timestamp_seconds")
        if not isinstance(timestamp, (int, float)) or timestamp < 0 or (
            isinstance(media_duration, (int, float)) and timestamp >= media_duration
        ):
            return _check("frame_evidence_integrity", "BLOCKED", f"Frame timestamp is outside source media duration: {sample.get('sample_id')}.")
    return _check("frame_evidence_integrity", "PASS", f"Verified {len(samples)} unique, fully decoded JPEG frame files against manifest hashes, sizes, and actual dimensions.")





def _frame_plan_provenance_check(
    timeline_path: Path | None,
    plan_path: Path | None,
    frame_manifest: dict[str, Any],
) -> dict[str, str]:
    if timeline_path is None or plan_path is None:
        return _check("frame_plan_provenance", "NOT RUN", "Approved M06 edit timeline or generated frame sample plan was not supplied.")
    if _path_has_symlink_component(timeline_path) or _path_has_symlink_component(plan_path) or not timeline_path.is_file() or not plan_path.is_file():
        return _check("frame_plan_provenance", "BLOCKED", "Edit timeline or frame sample plan is missing or is a symlink.")
    try:
        timeline = _read_json(timeline_path, "approved M06 edit timeline")
        supplied_plan = _read_json(plan_path, "frame sample plan")
        expected_plan = build_frame_sample_plan(timeline, frame_manifest.get("video_asset_id"))
    except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError, ReleaseGateError, FramePlanBuildError) as exc:
        return _check("frame_plan_provenance", "BLOCKED", f"Timeline or frame plan could not be validated: {exc}")
    if supplied_plan != expected_plan:
        return _check("frame_plan_provenance", "FAIL", "Submitted frame sample plan does not match a fresh plan built from the supplied M06 edit timeline.")
    expected_samples = [
        {key: sample[key] for key in ("sample_id", "shot_id", "timestamp_seconds", "purpose")}
        for sample in expected_plan["samples"]
    ]
    manifest_samples = [
        {key: sample.get(key) for key in ("sample_id", "shot_id", "timestamp_seconds", "purpose")}
        for sample in frame_manifest.get("samples", [])
    ]
    if manifest_samples != expected_samples:
        return _check("frame_plan_provenance", "FAIL", "Extracted frame manifest sample identities, shot IDs, purposes, or timestamps do not match the approved M06-derived plan.")
    if frame_manifest.get("project_id") != expected_plan["project_id"]:
        return _check("frame_plan_provenance", "FAIL", "Frame manifest project identity does not match the approved M06 edit timeline.")
    return _check("frame_plan_provenance", "PASS", f"All {len(expected_samples)} extracted frame records match a freshly rebuilt plan from the approved M06 edit timeline.")




def _timeline_asset_provenance_check(
    timeline_path: Path | None, asset_archive_dir: Path | None
) -> dict[str, str]:
    if asset_archive_dir is None:
        return _check("timeline_asset_provenance", "NOT RUN", "No source asset archive directory supplied.")
    if timeline_path is None:
        return _check("timeline_asset_provenance", "NOT RUN", "No approved M06 edit timeline supplied for source asset verification.")
    if _path_has_symlink_component(timeline_path) or _path_has_symlink_component(asset_archive_dir) or not timeline_path.is_file():
        return _check("timeline_asset_provenance", "BLOCKED", "M06 edit timeline or source archive path is missing or traverses a symlink.")
    try:
        timeline = _read_json(timeline_path, "M06 edit timeline")
        report = verify_timeline_assets(timeline, asset_archive_dir)
    except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError, TimelineAssetProvenanceError) as exc:
        return _check("timeline_asset_provenance", "BLOCKED", f"Timeline source asset verification failed: {exc}")
    return _check(
        "timeline_asset_provenance", "PASS",
        f"Verified {report['verified_clip_count']} video clip source references against archive identity, version, SHA-256, and measured source intervals."
    )




def _render_provenance_check(
    receipt_path: Path | None,
    video_path: Path,
    timeline_path: Path | None,
    asset_archive_dir: Path | None,
) -> dict[str, str]:
    if receipt_path is None:
        return _check("render_provenance", "NOT RUN", "No post-render provenance receipt supplied.")
    if timeline_path is None or asset_archive_dir is None:
        return _check("render_provenance", "BLOCKED", "Render receipt requires the approved timeline and source asset archive.")
    if any(_path_has_symlink_component(path) for path in (receipt_path, timeline_path, asset_archive_dir)) or not receipt_path.is_file():
        return _check("render_provenance", "BLOCKED", "Render receipt, timeline, or source archive path is missing or traverses a symlink.")
    try:
        receipt = _read_json(receipt_path, "render provenance receipt")
        verified = verify_render_receipt(receipt, video_path, timeline_path, asset_archive_dir)
    except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError, RenderProvenanceError) as exc:
        return _check("render_provenance", "BLOCKED", f"Render receipt revalidation failed: {exc}")
    return _check(
        "render_provenance", "PASS",
        f"Receipt SHA-256={sha256_file(receipt_path)}; final-video SHA-256={verified['video_sha256']}; timeline SHA-256={verified['timeline_sha256']}; revalidated {verified['verified_source_clip_count']} current source asset hashes. Renderer identity is operator-declared; pixel-level render causality is not independently proven."
    )



def _source_render_comparison_check(
    manifest_path: Path | None,
    video_path: Path,
    timeline_path: Path | None,
    asset_archive_dir: Path | None,
) -> dict[str, str]:
    if manifest_path is None:
        return _check("source_render_frame_comparison", "NOT RUN", "No paired source/render frame comparison manifest supplied.")
    if timeline_path is None or asset_archive_dir is None:
        return _check("source_render_frame_comparison", "BLOCKED", "Paired frame comparison requires the approved timeline and source archive.")
    if _path_has_symlink_component(manifest_path) or _path_has_symlink_component(timeline_path) or _path_has_symlink_component(asset_archive_dir):
        return _check("source_render_frame_comparison", "BLOCKED", "Paired frame evidence paths must not traverse symlinked parents.")
    try:
        verified = verify_source_render_comparison(
            manifest_path, video_path, timeline_path, asset_archive_dir
        )
    except (OSError, ValueError, KeyError, TypeError, SourceRenderComparisonError, TimelineAssetProvenanceError) as exc:
        return _check("source_render_frame_comparison", "BLOCKED", f"Paired frame evidence revalidation failed: {exc}")
    return _check(
        "source_render_frame_comparison", "PASS",
        f"Rebuilt and byte-matched {verified['pair_count']} paired frames across {verified['source_clip_count']} clips against current video SHA-256 {verified['video_sha256']} and timeline SHA-256 {verified['timeline_sha256']}. This verifies evidence reproducibility, not creative correctness."
    )



def _temporal_review_check(
    manifest_path: Path | None,
    review_input_path: Path | None,
    review_report_path: Path | None,
    video_path: Path,
    timeline_path: Path | None,
    asset_archive_dir: Path | None,
) -> dict[str, str]:
    if manifest_path is None or review_input_path is None or review_report_path is None:
        return _check("temporal_video_quality_review", "NOT RUN", "Temporal evidence, human review input, and validated report are all required.")
    if timeline_path is None or asset_archive_dir is None:
        return _check("temporal_video_quality_review", "BLOCKED", "Temporal review requires the approved timeline and source asset archive.")
    if any(_path_has_symlink_component(path) for path in (manifest_path, review_input_path, review_report_path, timeline_path, asset_archive_dir)):
        return _check("temporal_video_quality_review", "BLOCKED", "Temporal review paths must not traverse symlinked parents.")
    try:
        verified = verify_temporal_evidence(manifest_path, video_path, timeline_path, asset_archive_dir)
        expected = validate_temporal_review(manifest_path, review_input_path)
        submitted = _read_json(review_report_path, "temporal video quality review report")
        errors = validate_artifact("temporal_review_report", submitted)
        if errors:
            raise TemporalReviewError("temporal report contract invalid: " + "; ".join(errors))
        comparable = {key: value for key, value in expected.items() if key != "generated_at_utc"}
        received = {key: value for key, value in submitted.items() if key != "generated_at_utc"}
        if comparable != received:
            return _check("temporal_video_quality_review", "FAIL", "Submitted temporal review report does not reproduce from the current manifest and reviewer input.")
    except (OSError, ValueError, KeyError, TypeError, FrameSamplerError, TimelineAssetProvenanceError, TemporalReviewError) as exc:
        return _check("temporal_video_quality_review", "BLOCKED", f"Temporal review revalidation failed: {exc}")
    return _check(
        "temporal_video_quality_review", expected["status"],
        f"Rebuilt {verified['frame_count']} temporal evidence frames across {verified['clip_count']} clips and revalidated six human quality categories per clip. Reviewer status: {expected['status']}."
    )


def _visual_review_provenance_check(
    frame_manifest_path: Path, review_report: dict[str, Any], review_input_path: Path | None
) -> dict[str, str]:
    if review_input_path is None:
        return _check("visual_review_provenance", "NOT RUN", "No reviewer-authored input file supplied for release-time revalidation.")
    if _path_has_symlink_component(review_input_path) or not review_input_path.is_file():
        return _check("visual_review_provenance", "BLOCKED", "Reviewer input file is missing or is a symlink.")
    try:
        expected = validate_visual_review(frame_manifest_path, review_input_path)
    except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
        return _check("visual_review_provenance", "BLOCKED", f"Reviewer input could not be revalidated: {exc}")
    submitted = {key: value for key, value in review_report.items() if key != "generated_at_utc"}
    regenerated = {key: value for key, value in expected.items() if key != "generated_at_utc"}
    if submitted != regenerated:
        return _check("visual_review_provenance", "FAIL", "Submitted visual-review report does not match a fresh validation of the supplied reviewer input and current frame evidence.")
    return _check("visual_review_provenance", "PASS", "Reviewer input, assessment coverage, frame hashes, and submitted report match a fresh release-time validation.")




def _audio_listening_review_check(
    video_path: Path,
    project_id: str,
    video_asset_id: str,
    review_report_path: Path | None,
    review_input_path: Path | None,
) -> dict[str, str]:
    if review_report_path is None or review_input_path is None:
        return _check(
            "audio_listening_review", "NOT RUN",
            "A reviewer-authored full-duration listening input and validated report are both required.",
        )
    for label, path in (("audio review report", review_report_path), ("audio review input", review_input_path)):
        if _path_has_symlink_component(path) or not path.is_file():
            return _check("audio_listening_review", "BLOCKED", f"{label} is missing or is a symlink.")
    try:
        expected = validate_audio_review(video_path, review_input_path)
        submitted = _read_json(review_report_path, "audio listening review report")
        errors = validate_artifact("audio_review_report", submitted)
        if errors:
            return _check("audio_listening_review", "BLOCKED", "Audio review report contract invalid: " + "; ".join(errors))
    except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError, AudioReviewError) as exc:
        return _check("audio_listening_review", "BLOCKED", f"Audio listening review could not be revalidated: {exc}")
    if expected.get("project_id") != project_id or expected.get("video_asset_id") != video_asset_id:
        return _check("audio_listening_review", "FAIL", "Audio review project/video asset identity does not match the release evidence.")
    submitted_compare = {key: value for key, value in submitted.items() if key != "generated_at_utc"}
    expected_compare = {key: value for key, value in expected.items() if key != "generated_at_utc"}
    if submitted_compare != expected_compare:
        return _check("audio_listening_review", "FAIL", "Submitted audio review report differs from fresh validation of the reviewer input and current final video.")
    return _check(
        "audio_listening_review", expected["status"],
        f"Full-duration listening checklist by {expected['reviewer_ref']} covers {expected['assessment_count']} audio quality categories and is bound to the current final video SHA-256.",
    )


def _frame_shot_coverage_check(continuity: dict[str, Any], frame_manifest: dict[str, Any]) -> dict[str, str]:
    shot_order = continuity.get("shot_order")
    samples = frame_manifest.get("samples")
    if not isinstance(shot_order, list) or not shot_order or not isinstance(samples, list) or not samples:
        return _check("frame_shot_coverage", "BLOCKED", "Ordered shot IDs or frame samples are missing.")
    if any(not isinstance(shot_id, str) or not SAFE_SHOT_ID.fullmatch(shot_id) for shot_id in shot_order):
        return _check("frame_shot_coverage", "BLOCKED", "Continuity sequence contains an unsafe shot ID.")
    if len(shot_order) != len(set(shot_order)):
        return _check("frame_shot_coverage", "BLOCKED", "Continuity sequence contains duplicate shot IDs.")
    sample_ids = [sample.get("sample_id") for sample in samples if isinstance(sample, dict)]
    if len(sample_ids) != len(samples) or len(sample_ids) != len(set(sample_ids)):
        return _check("frame_shot_coverage", "BLOCKED", "Frame manifest contains malformed or duplicate sample IDs.")
    expected = set(shot_order)
    observed = set()
    purposes_by_shot: dict[str, set[str]] = {}
    for sample in samples:
        shot_id = sample.get("shot_id")
        if not isinstance(shot_id, str) or not SAFE_SHOT_ID.fullmatch(shot_id):
            return _check("frame_shot_coverage", "BLOCKED", "Frame manifest contains an unsafe or missing shot ID.")
        observed.add(shot_id)
        purposes_by_shot.setdefault(shot_id, set()).add(sample.get("purpose"))
    extra = sorted(observed - expected)
    missing = sorted(expected - observed)
    if extra:
        return _check("frame_shot_coverage", "FAIL", "Frame evidence references shots outside the approved sequence: " + ", ".join(extra) + ".")
    if missing:
        return _check("frame_shot_coverage", "BLOCKED", "No extracted frame evidence for ordered shots: " + ", ".join(missing) + ".")
    required = {"shot_start", "shot_midpoint", "shot_end"}
    incomplete = {
        shot_id: sorted(required - purposes_by_shot.get(shot_id, set()))
        for shot_id in shot_order
        if required - purposes_by_shot.get(shot_id, set())
    }
    if incomplete:
        details = "; ".join(f"{shot_id} missing {', '.join(purposes)}" for shot_id, purposes in incomplete.items())
        return _check("frame_shot_coverage", "BLOCKED", "Each shot requires start, midpoint, and end review frames: " + details + ".")
    return _check("frame_shot_coverage", "PASS", f"All {len(shot_order)} ordered shots have start, midpoint, and end frame evidence.")


def build_release_report(
    video_path: Path,
    continuity_path: Path,
    frame_manifest_path: Path,
    visual_review_path: Path,
    sync_report_path: Path,
    technical_qc_path: Path,
    shot_acceptance_dir: Path | None = None,
    visual_review_input_path: Path | None = None,
    edit_timeline_path: Path | None = None,
    frame_sample_plan_path: Path | None = None,
    asset_archive_dir: Path | None = None,
    render_receipt_path: Path | None = None,
    source_render_comparison_path: Path | None = None,
    temporal_review_manifest_path: Path | None = None,
    temporal_review_input_path: Path | None = None,
    temporal_review_report_path: Path | None = None,
    audio_review_input_path: Path | None = None,
    audio_review_report_path: Path | None = None,
) -> dict[str, Any]:
    paths = {
        "video": video_path,
        "continuity": continuity_path,
        "frame_manifest": frame_manifest_path,
        "visual_review": visual_review_path,
        "sync_report": sync_report_path,
        "technical_qc": technical_qc_path,
    }
    for label, path in paths.items():
        if _path_has_symlink_component(path):
            raise ReleaseGateError(f"{label} input must not be a symlink or traverse symlinked parents: {path}")
        if not path.is_file():
            raise ReleaseGateError(f"{label} input does not exist: {path}")

    continuity = _read_json(continuity_path, "continuity sequence")
    frame_manifest = _read_json(frame_manifest_path, "frame evidence manifest")
    visual_review = _read_json(visual_review_path, "visual review report")
    sync_report = _read_json(sync_report_path, "media sync report")
    technical_qc = _read_json(technical_qc_path, "technical QC report")

    for label, artifact_type, payload in (
        ("frame manifest", "media_frame_evidence", frame_manifest),
        ("visual review", "visual_review_report", visual_review),
        ("media sync", "media_sync_report", sync_report),
        ("technical QC", "media_technical_qc_report", technical_qc),
    ):
        errors = validate_artifact(artifact_type, payload)
        if errors:
            raise ReleaseGateError(f"{label} contract invalid: " + "; ".join(errors))

    project_id = continuity.get("project_id")
    video_asset_id = frame_manifest.get("video_asset_id")
    actual_video_hash = sha256_file(video_path)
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
        and visual_review.get("frame_manifest_sha256") == sha256_file(frame_manifest_path)
        and frame_manifest.get("video_file_name") == video_path.name
        and sync_report.get("video_file_name") == video_path.name
        and technical_qc.get("video_file_name") == video_path.name
    )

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
        _frame_plan_provenance_check(edit_timeline_path, frame_sample_plan_path, frame_manifest),
        _timeline_asset_provenance_check(edit_timeline_path, asset_archive_dir),
        _render_provenance_check(render_receipt_path, video_path, edit_timeline_path, asset_archive_dir),
        _source_render_comparison_check(source_render_comparison_path, video_path, edit_timeline_path, asset_archive_dir),
        _temporal_review_check(temporal_review_manifest_path, temporal_review_input_path, temporal_review_report_path, video_path, edit_timeline_path, asset_archive_dir),
        _frame_evidence_integrity_check(frame_manifest_path, frame_manifest),
        _frame_shot_coverage_check(continuity, frame_manifest),
        _visual_review_provenance_check(frame_manifest_path, visual_review, visual_review_input_path),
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
        _shot_acceptance_check(continuity, shot_acceptance_dir),
        _audio_listening_review_check(video_path, project_id, video_asset_id, audio_review_report_path, audio_review_input_path),
    ]
    statuses = [item["status"] for item in checks]
    return {
        "report_version": "1.0.0",
        "project_id": project_id,
        "video_asset_id": video_asset_id,
        "video_file_name": video_path.name,
        "video_sha256": actual_video_hash,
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
    parser.add_argument("--edit-timeline", type=Path, help="approved M06 edit timeline used to derive frame sampling")
    parser.add_argument("--frame-sample-plan", type=Path, help="frame sample plan generated from the approved M06 timeline")
    parser.add_argument("--visual-review-report", required=True, type=Path)
    parser.add_argument("--visual-review-input", type=Path, help="original reviewer-authored assessment JSON; revalidated at release time")
    parser.add_argument("--media-sync-report", required=True, type=Path)
    parser.add_argument("--technical-qc-report", required=True, type=Path)
    parser.add_argument("--shot-acceptance-dir", type=Path, help="project archive directory containing one <shot_id>/shot-acceptance.json per ordered shot")
    parser.add_argument("--asset-archive-dir", type=Path, help="project archive root containing hash-addressed source assets referenced by the M06 timeline")
    parser.add_argument("--render-receipt", type=Path, help="post-render receipt binding final MP4 bytes, approved timeline bytes, and current source asset hashes")
    parser.add_argument("--source-render-comparison", type=Path, help="source-render-frame-comparison.json; release gate deterministically rebuilds every paired frame")
    parser.add_argument("--temporal-review-manifest", type=Path, help="hash-bound per-clip summary plus dense motion/cut-boundary temporal evidence manifest")
    parser.add_argument("--temporal-review-input", type=Path, help="human-authored temporal quality assessments")
    parser.add_argument("--temporal-review-report", type=Path, help="validated temporal quality review report")
    parser.add_argument("--audio-review-input", type=Path, help="original reviewer-authored full-duration audio listening checklist")
    parser.add_argument("--audio-review-report", type=Path, help="validated hash-bound audio listening review report")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        inputs = [
            args.video.resolve(), args.continuity_sequence.resolve(),
            args.frame_manifest.resolve(), args.visual_review_report.resolve(),
            args.media_sync_report.resolve(), args.technical_qc_report.resolve(),
            *([args.visual_review_input.resolve()] if args.visual_review_input is not None else []),
            *([args.edit_timeline.resolve()] if args.edit_timeline is not None else []),
            *([args.frame_sample_plan.resolve()] if args.frame_sample_plan is not None else []),
            *([args.render_receipt.resolve()] if args.render_receipt is not None else []),
            *([args.source_render_comparison.resolve()] if args.source_render_comparison is not None else []),
            *([args.temporal_review_manifest.resolve()] if args.temporal_review_manifest is not None else []),
            *([args.temporal_review_input.resolve()] if args.temporal_review_input is not None else []),
            *([args.temporal_review_report.resolve()] if args.temporal_review_report is not None else []),
            *([args.audio_review_input.resolve()] if args.audio_review_input is not None else []),
            *([args.audio_review_report.resolve()] if args.audio_review_report is not None else []),
        ]
        if _path_has_symlink_component(args.output):
            raise ValueError("release report output path must not traverse symlinks")
        output = Path(os.path.abspath(args.output))
        if output.resolve() in inputs:
            raise ValueError("release report output must differ from all input files")
        if output.exists() and not args.overwrite:
            raise ValueError(f"output already exists (use --overwrite): {output}")
        report = build_release_report(
            args.video, args.continuity_sequence, args.frame_manifest,
            args.visual_review_report, args.media_sync_report, args.technical_qc_report,
            args.shot_acceptance_dir, args.visual_review_input,
            args.edit_timeline, args.frame_sample_plan, args.asset_archive_dir,
            args.render_receipt, args.source_render_comparison,
            args.temporal_review_manifest, args.temporal_review_input, args.temporal_review_report,
            args.audio_review_input, args.audio_review_report,
        )
        errors = validate_artifact("release_gate_report", report)
        if errors:
            raise ValueError("release report validation failed: " + "; ".join(errors))
        output.parent.mkdir(parents=True, exist_ok=True)
        if _path_has_symlink_component(output):
            raise ValueError("release report output path must not traverse symlinks")
        temporary = output.with_name(output.name + ".tmp")
        if _path_has_symlink_component(temporary) or temporary.exists():
            raise ValueError("release report temporary output path is unsafe or already exists")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if _path_has_symlink_component(output):
            raise ValueError("release report output path became unsafe during write")
        temporary.replace(output)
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
        "checks": report["checks"],
        "output": str(args.output),
    }, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
