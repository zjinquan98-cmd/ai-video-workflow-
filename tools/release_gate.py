#!/usr/bin/env python3
"""Aggregate structured continuity and real-media evidence into a release gate."""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.continuity_engine import ContinuityEngine
from tools.media_hash import sha256_file
from tools.visual_review_validator import validate_visual_review
from tools.validate_artifact import validate as validate_artifact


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


def _shot_acceptance_check(continuity: dict[str, Any], acceptance_dir: Path | None) -> dict[str, str]:
    if acceptance_dir is None:
        return _check("shot_media_acceptance", "NOT RUN", "No per-shot acceptance directory supplied.")
    if acceptance_dir.is_symlink() or not acceptance_dir.is_dir():
        return _check("shot_media_acceptance", "BLOCKED", "Per-shot acceptance directory is missing or is a symlink.")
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
        if media_path.is_symlink():
            return _check("shot_media_acceptance", "BLOCKED", f"Archived media for shot {shot_id} is a symlink.")
        resolved_media = media_path.resolve()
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
        timestamp = sample.get("timestamp_seconds")
        if not isinstance(timestamp, (int, float)) or timestamp < 0 or (
            isinstance(media_duration, (int, float)) and timestamp >= media_duration
        ):
            return _check("frame_evidence_integrity", "BLOCKED", f"Frame timestamp is outside source media duration: {sample.get('sample_id')}.")
    return _check("frame_evidence_integrity", "PASS", f"Verified {len(samples)} unique, on-disk frame files against manifest hashes and sizes.")




def _visual_review_provenance_check(
    frame_manifest_path: Path, review_report: dict[str, Any], review_input_path: Path | None
) -> dict[str, str]:
    if review_input_path is None:
        return _check("visual_review_provenance", "NOT RUN", "No reviewer-authored input file supplied for release-time revalidation.")
    if review_input_path.is_symlink() or not review_input_path.is_file():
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
        if path.is_symlink():
            raise ReleaseGateError(f"{label} input must not be a symlink: {path}")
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
    parser.add_argument("--visual-review-report", required=True, type=Path)
    parser.add_argument("--visual-review-input", type=Path, help="original reviewer-authored assessment JSON; revalidated at release time")
    parser.add_argument("--media-sync-report", required=True, type=Path)
    parser.add_argument("--technical-qc-report", required=True, type=Path)
    parser.add_argument("--shot-acceptance-dir", type=Path, help="project archive directory containing one <shot_id>/shot-acceptance.json per ordered shot")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    try:
        inputs = [
            args.video.resolve(), args.continuity_sequence.resolve(),
            args.frame_manifest.resolve(), args.visual_review_report.resolve(),
            args.media_sync_report.resolve(), args.technical_qc_report.resolve(),
            *([args.visual_review_input.resolve()] if args.visual_review_input is not None else []),
        ]
        output = args.output.resolve()
        if output in inputs:
            raise ValueError("release report output must differ from all input files")
        if output.exists() and not args.overwrite:
            raise ValueError(f"output already exists (use --overwrite): {output}")
        report = build_release_report(
            args.video, args.continuity_sequence, args.frame_manifest,
            args.visual_review_report, args.media_sync_report, args.technical_qc_report,
            args.shot_acceptance_dir, args.visual_review_input,
        )
        errors = validate_artifact("release_gate_report", report)
        if errors:
            raise ValueError("release report validation failed: " + "; ".join(errors))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)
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
