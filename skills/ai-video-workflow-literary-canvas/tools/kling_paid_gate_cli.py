"""Explicit CLI for preparing and submitting audited Kling 4.0 tasks.

Importing this module never contacts Kling. Only the submit/reconcile
subcommands construct the API transport; submit requires both independent
confirmation phrases and the exact approval digest from the prepare step.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
ROOT = SKILL_DIR.parents[1]


def _load_gate():
    path = SKILL_DIR / "tools" / "kling_paid_gate.py"
    spec = importlib.util.spec_from_file_location("literary_canvas_kling_paid_gate_cli", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load Kling paid gate from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GATE = _load_gate()


def _load_asset_recovery():
    path = SKILL_DIR / "tools" / "kling_asset_recovery.py"
    spec = importlib.util.spec_from_file_location("literary_canvas_kling_asset_recovery", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load Kling asset recovery from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ASSET = _load_asset_recovery()


def _load_asset_quality():
    path = SKILL_DIR / "tools" / "kling_asset_quality.py"
    spec = importlib.util.spec_from_file_location("literary_canvas_kling_asset_quality", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load Kling asset quality gate from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ASSET_QUALITY = _load_asset_quality()


def _load_review_signature():
    path = SKILL_DIR / "tools" / "kling_review_signature.py"
    spec = importlib.util.spec_from_file_location("literary_canvas_kling_review_signature", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load review signature verifier from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


REVIEW_SIGNATURE = _load_review_signature()


def _read_json(path: str):
    return GATE.VALIDATE.strict_loads(GATE.CLI.read_text_secure(Path(path)))


def _write(value):
    print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))


def _validate_quality_request(path: str, entry: dict) -> dict:
    """Bind media expectations to the exact prepared request approved in the ledger."""
    record = _read_json(path)
    request = record.get("request") if isinstance(record, dict) and "request" in record else record
    expected_fields = {
        "provider", "model_id", "prompt", "settings", "first_frame_sha256",
        "tariff_version", "first_frame_path", "request_digest", "estimated_units",
    }
    if not isinstance(request, dict) or set(request) != expected_fields:
        raise GATE.KlingGateError("quality requires the complete prepared Kling request record")
    if request.get("provider") != GATE.PROVIDER or request.get("model_id") != GATE.MODEL_ID:
        raise GATE.KlingGateError("quality request provider/model does not match Kling 4.0")
    if request.get("tariff_version") != GATE.TARIFF_VERSION:
        raise GATE.KlingGateError("quality request tariff version does not match the paid ledger")
    settings = request.get("settings")
    if not isinstance(settings, dict):
        raise GATE.KlingGateError("quality request settings must be an object")
    options = {key: settings[key] for key in ("aspect_ratio", "duration", "resolution", "dynamic_range")
               if key in settings}
    try:
        canonical_settings = GATE.ADAPTER._build_settings(options)
    except Exception as exc:
        raise GATE.KlingGateError("quality request settings are invalid") from exc
    if canonical_settings != settings:
        raise GATE.KlingGateError("quality request settings are not canonical")
    material = {key: request[key] for key in (
        "provider", "model_id", "prompt", "settings", "first_frame_sha256", "tariff_version"
    )}
    digest = GATE._canonical_hash(material)
    if request.get("request_digest") != digest or digest != entry.get("request_digest"):
        raise GATE.KlingGateError("quality request digest does not match the succeeded paid ledger entry")
    estimated = GATE.estimate_units({
        "duration": settings.get("duration"),
        "resolution": settings.get("resolution"),
        "dynamic_range": settings.get("dynamic_range", "sdr"),
    })
    if request.get("estimated_units") != str(estimated) or str(entry.get("estimated_units")) != str(estimated):
        raise GATE.KlingGateError("quality request tariff estimate does not match the paid ledger")
    return settings


def _validate_human_review(record: dict, report: dict, entry: dict,
                           confirmation: str, report_sha256: str) -> dict:
    required_fields = {
        "schema_version", "reviewer", "reviewed_at_utc", "media_sha256", "quality_report_sha256",
        "job_id", "external_task_id", "plan_hash", "shot_id", "approval_hash",
        "checks", "not_applicable_reasons", "notes", "signature",
    }
    if not isinstance(record, dict) or set(record) != required_fields:
        raise GATE.KlingGateError("human review record does not match the exact release schema")
    if type(record.get("schema_version")) is not int or record["schema_version"] != 1:
        raise GATE.KlingGateError("unsupported human review record schema")
    reviewer = record.get("reviewer")
    if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer) > 200:
        raise GATE.KlingGateError("human reviewer identity is required")
    try:
        reviewed_at = datetime.fromisoformat(str(record.get("reviewed_at_utc")).replace("Z", "+00:00"))
    except ValueError as exc:
        raise GATE.KlingGateError("human review timestamp must be ISO-8601") from exc
    if reviewed_at.tzinfo is None or reviewed_at > datetime.now(timezone.utc):
        raise GATE.KlingGateError("human review timestamp must include a timezone and cannot be in the future")
    expected_identity = {
        "media_sha256": report.get("sha256"),
        "quality_report_sha256": report_sha256,
        "job_id": entry.get("job_id"),
        "external_task_id": entry.get("external_task_id"),
        "plan_hash": entry.get("plan_hash"),
        "shot_id": entry.get("shot_id"),
        "approval_hash": entry.get("approval_hash"),
    }
    mismatches = [key for key, value in expected_identity.items() if record.get(key) != value]
    if mismatches:
        raise GATE.KlingGateError("human review is not bound to this succeeded Kling asset: " + ", ".join(mismatches))
    categories = {
        "subject_identity", "composition_framing", "motion_continuity",
        "story_meaning", "visual_artifacts", "audio_quality", "lip_sync",
    }
    checks = record.get("checks")
    reasons = record.get("not_applicable_reasons")
    if not isinstance(checks, dict) or set(checks) != categories:
        raise GATE.KlingGateError("human review must assess every required visual/audio category")
    if not isinstance(reasons, dict) or set(reasons) != {
        key for key, value in checks.items() if value == "NOT_APPLICABLE"
    }:
        raise GATE.KlingGateError("every NOT_APPLICABLE review item requires exactly one reason")
    if any(not isinstance(value, str) or value not in {"PASS", "NOT_APPLICABLE"}
           for value in checks.values()):
        raise GATE.KlingGateError("human review contains a failed, pending, or unknown category")
    if any(not isinstance(value, str) or not value.strip() or len(value) > 1000
           for value in reasons.values()):
        raise GATE.KlingGateError("NOT_APPLICABLE reasons must be non-empty and at most 1000 characters")
    notes = record.get("notes")
    if not isinstance(notes, str) or not notes.strip() or len(notes) > 5000:
        raise GATE.KlingGateError("human review notes are required and limited to 5000 characters")
    if confirmation != "确认人工审片通过并允许交付":
        raise PermissionError("exact human-review release confirmation is required")
    return {"reviewer": reviewer.strip(), "reviewed_at_utc": reviewed_at.astimezone(timezone.utc).isoformat(),
            "checks": checks, "notes": notes}


def _open_verified_asset_for_release(report: dict, entry: dict) -> tuple[int, int]:
    media_value = report.get("media_path")
    manifest_value = report.get("manifest_path")
    if not isinstance(media_value, str) or not media_value or not isinstance(manifest_value, str) or not manifest_value:
        raise GATE.KlingGateError("quality report media and sidecar paths must be non-empty strings")
    media_path = Path(os.path.abspath(media_value))
    manifest_path = Path(os.path.abspath(manifest_value))
    if not media_path.name or manifest_path.parent != media_path.parent:
        raise GATE.KlingGateError("quality report media and sidecar paths are invalid or not co-located")
    directory_fd, media_name = ASSET_QUALITY._open_parent_directory(media_path)
    fd = None
    try:
        fd = os.open(media_name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0),
                     dir_fd=directory_fd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size <= 0:
            raise GATE.KlingGateError("quality-approved media is no longer a regular non-empty file")
        digest, size = ASSET_QUALITY._hash_fd(fd)
        if digest != report.get("sha256") or size != report.get("size_bytes"):
            raise GATE.KlingGateError("media bytes changed after technical quality approval")
        manifest = ASSET_QUALITY._load_manifest(directory_fd, manifest_path.name)
        recorded_media = manifest.get("media")
        reported_media = report.get("media")
        if not isinstance(recorded_media, dict) or not isinstance(reported_media, dict):
            raise GATE.KlingGateError("quality report or sidecar has invalid media metadata")
        if (manifest.get("sha256") != digest or manifest.get("file_name") != media_name
                or manifest.get("provenance") != report.get("provenance")
                or any(recorded_media.get(key) != reported_media.get(key)
                       for key in ("format_name", "width", "height", "duration_seconds"))):
            raise GATE.KlingGateError("asset sidecar changed after technical quality approval")
        provenance = manifest.get("provenance", {})
        expected = {
            "job_id": entry.get("job_id"), "external_task_id": entry.get("external_task_id"),
            "plan_hash": entry.get("plan_hash"), "shot_id": entry.get("shot_id"),
            "request_digest": entry.get("request_digest"), "approval_hash": entry.get("approval_hash"),
            "actual_duration": entry.get("actual_duration"), "usage": entry.get("usage", {}),
            "billing": entry.get("billing", []),
        }
        if any(provenance.get(key) != value for key, value in expected.items()):
            raise GATE.KlingGateError("asset sidecar no longer matches the protected succeeded-task ledger")
        return directory_fd, fd
    except Exception:
        if fd is not None:
            os.close(fd)
        os.close(directory_fd)
        raise


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    prepare = sub.add_parser("prepare", help="calculate tariff and approval digest; never submits")
    prepare.add_argument("--audit", required=True)
    prepare.add_argument("--shot-id", required=True)
    prepare.add_argument("--options-json", required=True, help="must include explicit duration and resolution")
    prepare.add_argument("--first-frame")
    prepare.add_argument("--plan-budget-cap-units", required=True, type=str)
    prepare.add_argument("--account-budget-cap-units", required=True, type=str)
    prepare.add_argument("--account-units-attested", required=True, type=str,
                         help="available units manually checked in the eligible Kling 4.0 video resource package; not cash balance")
    prepare.add_argument("--account-attestation-timestamp", required=True,
                         help="ISO-8601 timestamp of the manual console check")
    prepare.add_argument("--budget-period", default=datetime.now(timezone.utc).strftime("%Y-%m"))

    submit = sub.add_parser("submit", help="submit only after explicit paid approval")
    submit.add_argument("--audit", required=True)
    submit.add_argument("--request", required=True, help="request object emitted by prepare")
    submit.add_argument("--shot-id", required=True)
    submit.add_argument("--plan-hash", required=True)
    submit.add_argument("--phase-b-confirmation", required=True)
    submit.add_argument("--provider-confirmation", required=True)
    submit.add_argument("--approval-hash", required=True)
    submit.add_argument("--plan-budget-cap-units", required=True, type=str)
    submit.add_argument("--account-budget-cap-units", required=True, type=str)
    submit.add_argument("--account-units-attested", required=True, type=str, help="eligible Kling 4.0 video resource package units manually checked; not cash balance")
    submit.add_argument("--account-attestation-timestamp", required=True)
    submit.add_argument("--budget-period", required=True)

    status = sub.add_parser("status", help="poll an existing task and record provider status/billing")
    status.add_argument("--idempotency-key", required=True)

    reconcile = sub.add_parser("reconcile", help="recover an uncertain submission by external_task_id")
    reconcile.add_argument("--idempotency-key", required=True)

    download = sub.add_parser("download", help="download and verify an already-succeeded task; never submits")
    download.add_argument("--idempotency-key", required=True)
    download.add_argument("--output", required=True, help="new .mp4 path; existing files are never overwritten")
    download.add_argument("--ffprobe", default="ffprobe", help="ffprobe executable used for media validation")

    quality = sub.add_parser("quality", help="run offline media integrity and visual/audio quality checks")
    quality.add_argument("--idempotency-key", required=True,
                         help="protected ledger identity for the succeeded Kling task")
    quality.add_argument("--input", required=True, help="local recovered MP4 file")
    quality.add_argument("--report", required=True,
                         help="new JSON report path; create-only and hashed into the protected ledger")
    quality.add_argument("--request", required=True,
                         help="complete prepared request JSON emitted before the paid approval")
    quality.add_argument("--manifest", help="provenance sidecar; defaults to INPUT.asset.json")
    quality.add_argument("--expected-duration", type=float)
    quality.add_argument("--expected-width", type=int)
    quality.add_argument("--expected-height", type=int)
    quality.add_argument("--expected-fps", type=float)
    quality.add_argument("--audio-policy", choices=("any", "required", "forbidden"), default="any")
    quality.add_argument("--max-black-seconds", type=float, default=1.0)
    quality.add_argument("--max-freeze-seconds", type=float, default=1.5)
    quality.add_argument("--max-silence-seconds", type=float, default=2.0)
    quality.add_argument("--ffprobe", default="ffprobe")
    quality.add_argument("--ffmpeg", default="ffmpeg")

    release = sub.add_parser("release", help="require technical PASS plus explicit human visual review")
    release.add_argument("--idempotency-key", required=True)
    release.add_argument("--quality-report", required=True)
    release.add_argument("--review-record", required=True)
    release.add_argument("--confirmation", required=True,
                         help="exact phrase: 确认人工审片通过并允许交付")
    release.add_argument("--trust-store", required=True,
                         help="externally provisioned reviewer trust-store JSON; never commit private keys")
    release.add_argument("--trust-store-sha256", required=True,
                         help="out-of-band SHA-256 pin for the exact trust-store bytes")

    args = parser.parse_args(argv)
    try:
        if args.command == "prepare":
            report = _read_json(args.audit)
            node = next((item for item in report.get("plan", {}).get("nodes", [])
                         if item.get("shot_id") == args.shot_id), None)
            if node is None or not isinstance(node.get("active_candidate", {}).get("visual_prompt"), str):
                raise GATE.KlingGateError("audit has no active visual_prompt for the requested shot")
            options = _read_json(args.options_json) if args.options_json else {}
            if not isinstance(options, dict):
                raise GATE.KlingGateError("options JSON must be an object")
            frame = Path(args.first_frame) if args.first_frame else None
            if frame is not None and not frame.is_absolute():
                frame = ROOT / frame
            request = GATE.build_request(node["active_candidate"]["visual_prompt"], options, frame)
            timestamp = args.account_attestation_timestamp
            digest = GATE.approval_digest(
                report["plan_hash"], args.shot_id, request,
                args.plan_budget_cap_units, args.account_budget_cap_units,
                args.budget_period, args.account_units_attested, timestamp)
            _write({
                "status": "PREPARED_NOT_SUBMITTED",
                "plan_hash": report["plan_hash"],
                "shot_id": args.shot_id,
                "request": request,
                "approval": {
                    "provider_confirmation_phrase": GATE.CONFIRMATION_PHRASE,
                    "approval_hash": digest,
                    "plan_budget_cap_units": args.plan_budget_cap_units,
                    "account_budget_cap_units": args.account_budget_cap_units,
                    "budget_period": args.budget_period,
                    "account_units_attested": args.account_units_attested,
                    "account_attestation_timestamp": timestamp,
                    "tariff_version": GATE.TARIFF_VERSION,
                    "tariff_source": GATE.TARIFF_SOURCE,
                },
                "warning": "Preparation only. No account API query and no generation submission occurred.",
            })
            return 0

        if args.command == "submit":
            report = _read_json(args.audit)
            request_record = _read_json(args.request)
            request = request_record.get("request") if isinstance(request_record, dict) and "request" in request_record else request_record
            transport = GATE.KlingAPITransport()
            result = GATE.submit(
                report, phase_b_phrase=args.phase_b_confirmation,
                plan_hash=args.plan_hash, shot_id=args.shot_id,
                request=request, provider_confirmation=args.provider_confirmation,
                approval_hash=args.approval_hash,
                plan_budget_cap_units=args.plan_budget_cap_units,
                account_budget_cap_units=args.account_budget_cap_units,
                budget_period=args.budget_period,
                account_units_attested=args.account_units_attested,
                account_attestation_timestamp=args.account_attestation_timestamp,
                transport=transport)
            _write({"status": "SUBMITTED", "result": result,
                    "warning": "A task ID confirms task creation only, not video completion."})
            return 0

        if args.command == "download":
            entry = GATE.Ledger().get(args.idempotency_key)
            if not entry:
                raise GATE.KlingGateError("unknown Kling idempotency key")
            GATE.validate_ledger_entry(args.idempotency_key, entry)
            if entry.get("status") != "succeeded" or not entry.get("job_id") or not entry.get("video_url"):
                raise GATE.KlingGateError("download requires a succeeded task with a recorded provider video URL")
            provenance = {
                "job_id": entry.get("job_id"),
                "external_task_id": entry.get("external_task_id"),
                "plan_hash": entry.get("plan_hash"),
                "shot_id": entry.get("shot_id"),
                "request_digest": entry.get("request_digest"),
                "approval_hash": entry.get("approval_hash"),
                "actual_duration": entry.get("actual_duration"),
                "usage": entry.get("usage", {}),
                "billing": entry.get("billing", []),
            }
            result = ASSET.download_verified_video(
                entry["video_url"], Path(args.output), provenance=provenance,
                ffprobe=args.ffprobe)
            _write({"status": "DOWNLOADED_VERIFIED", "result": result,
                    "warning": "The media was downloaded locally, SHA-256 hashed, ffprobe-validated, and accompanied by a provenance sidecar."})
            return 0

        if args.command == "quality":
            entry = GATE.Ledger().get(args.idempotency_key)
            if not entry:
                raise GATE.KlingGateError("unknown Kling idempotency key")
            GATE.validate_ledger_entry(args.idempotency_key, entry)
            if (entry.get("status") != "succeeded" or entry.get("provider") != GATE.PROVIDER
                    or entry.get("model_id") != "kling-4.0" or not entry.get("job_id")):
                raise GATE.KlingGateError("quality acceptance requires a succeeded Kling 4.0 ledger task")
            approved_settings = _validate_quality_request(args.request, entry)
            approved_duration = approved_settings["duration"]
            if args.expected_duration is not None and args.expected_duration != approved_duration:
                raise GATE.KlingGateError("explicit expected duration conflicts with the approved Kling request")
            expected_provenance = {
                "job_id": entry.get("job_id"),
                "external_task_id": entry.get("external_task_id"),
                "plan_hash": entry.get("plan_hash"),
                "shot_id": entry.get("shot_id"),
                "request_digest": entry.get("request_digest"),
                "approval_hash": entry.get("approval_hash"),
                "actual_duration": entry.get("actual_duration"),
                "usage": entry.get("usage", {}),
                "billing": entry.get("billing", []),
            }
            result = ASSET_QUALITY.evaluate_asset(
                Path(args.input), manifest_path=Path(args.manifest) if args.manifest else None,
                expected_duration=approved_duration,
                expected_width=args.expected_width, expected_height=args.expected_height,
                expected_fps=args.expected_fps,
                expected_resolution=approved_settings["resolution"],
                expected_aspect_ratio=(approved_settings.get("aspect_ratio")
                                       if approved_settings.get("aspect_ratio") != "adaptive" else None),
                audio_policy=args.audio_policy,
                expected_provenance=expected_provenance,
                max_black_seconds=args.max_black_seconds,
                max_freeze_seconds=args.max_freeze_seconds,
                max_silence_seconds=args.max_silence_seconds,
                ffprobe=args.ffprobe, ffmpeg=args.ffmpeg)
            result["approved_settings"] = approved_settings
            result["quality_policy"] = {
                "expected_width": args.expected_width, "expected_height": args.expected_height,
                "expected_fps": args.expected_fps, "audio_policy": args.audio_policy,
                "max_black_seconds": args.max_black_seconds,
                "max_freeze_seconds": args.max_freeze_seconds,
                "max_silence_seconds": args.max_silence_seconds,
            }
            report_text = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
            GATE.CLI.write_text_secure(args.report, report_text, replace=False)
            report_hash = hashlib.sha256(report_text.encode("utf-8")).hexdigest()
            expected_quality_state = {
                field: entry.get(field) for field in (
                    "status", "provider", "model_id", "job_id", "external_task_id",
                    "plan_hash", "shot_id", "request_digest", "approval_hash",
                    "actual_duration", "usage", "billing",
                    "quality_status", "quality_report_path", "quality_report_sha256",
                    "quality_media_sha256", "quality_failed_checks", "quality_checked_at_utc",
                    "human_review_status", "human_review_sha256",
                    "human_review_key_id", "human_review_signature_algorithm",
                    "human_review_trust_store_sha256",
                    "human_reviewer", "human_reviewed_at_utc", "delivery_status",
                    "delivery_accepted_at_utc",
                )
            }
            GATE.Ledger().update_if_matches(
                args.idempotency_key, expected_quality_state,
                quality_status=result["status"],
                quality_report_path=os.path.abspath(args.report),
                quality_report_sha256=report_hash,
                quality_media_sha256=result["sha256"],
                quality_checked_at_utc=datetime.now(timezone.utc).isoformat(),
                quality_failed_checks=result["failed_checks"],
                human_review_status="PENDING",
                human_review_sha256=None,
                human_review_key_id=None,
                human_review_signature_algorithm=None,
                human_review_trust_store_sha256=None,
                human_reviewer=None,
                human_reviewed_at_utc=None,
                delivery_status="NOT_ACCEPTED",
                delivery_accepted_at_utc=None,
            )
            result["quality_report_path"] = os.path.abspath(args.report)
            result["quality_report_sha256"] = report_hash
            _write(result)
            return 0 if result["status"] == "PASS" else 3

        if args.command == "release":
            entry = GATE.Ledger().get(args.idempotency_key)
            if not entry:
                raise GATE.KlingGateError("unknown Kling idempotency key")
            GATE.validate_ledger_entry(args.idempotency_key, entry)
            if (entry.get("status") != "succeeded" or entry.get("quality_status") != "PASS"
                    or entry.get("delivery_status") == "ACCEPTED_FOR_DELIVERY"):
                raise GATE.KlingGateError("release requires a succeeded task with a current technical quality PASS and no prior release")
            report_text = GATE.CLI.read_text_secure(Path(args.quality_report))
            report_hash = hashlib.sha256(report_text.encode("utf-8")).hexdigest()
            if report_hash != entry.get("quality_report_sha256"):
                raise GATE.KlingGateError("quality report bytes do not match the protected ledger evidence")
            report = GATE.VALIDATE.strict_loads(report_text)
            if (not isinstance(report, dict) or report.get("status") != "PASS"
                    or report.get("failed_checks") != [] or not isinstance(report.get("findings"), list)
                    or not report["findings"] or any(not isinstance(item, dict) or item.get("status") != "PASS"
                                                     for item in report["findings"])):
                raise GATE.KlingGateError("quality report is not a complete technical PASS")
            if report.get("sha256") != entry.get("quality_media_sha256"):
                raise GATE.KlingGateError("quality report media hash does not match the protected ledger")
            directory_fd, media_fd = _open_verified_asset_for_release(report, entry)
            try:
                review_text = GATE.CLI.read_text_secure(Path(args.review_record))
                review = GATE.VALIDATE.strict_loads(review_text)
                validated_review = _validate_human_review(review, report, entry, args.confirmation, report_hash)
                trust_store_text = GATE.CLI.read_text_secure(Path(args.trust_store))
                signature_result = REVIEW_SIGNATURE.verify_review_signature(
                    review, trust_store_text.encode("utf-8"), args.trust_store_sha256)
                validated_review["signature"] = signature_result
                review_hash = hashlib.sha256(review_text.encode("utf-8")).hexdigest()
                released_at = datetime.now(timezone.utc).isoformat()
                expected_ledger_state = {
                    field: entry.get(field) for field in (
                        "status", "provider", "model_id", "job_id", "external_task_id",
                        "plan_hash", "shot_id", "request_digest", "approval_hash",
                        "actual_duration", "usage", "billing",
                        "quality_status", "quality_report_path", "quality_report_sha256",
                        "quality_media_sha256", "quality_failed_checks", "quality_checked_at_utc",
                        "human_review_status", "human_review_sha256", "human_review_key_id",
                        "human_review_signature_algorithm", "human_review_trust_store_sha256",
                        "human_reviewer", "human_reviewed_at_utc", "delivery_status", "delivery_accepted_at_utc",
                    )
                }
                if (expected_ledger_state["status"] != "succeeded"
                        or expected_ledger_state["quality_status"] != "PASS"
                        or expected_ledger_state["quality_report_sha256"] != report_hash
                        or expected_ledger_state["quality_media_sha256"] != report["sha256"]):
                    raise GATE.KlingGateError("ledger evidence changed before final human-review acceptance")
                # Keep the verified inode and parent directory pinned through
                # the ledger compare-and-update. Re-hash after human-review
                # parsing so a concurrent in-place edit cannot slip past the
                # initial verification unnoticed.
                current_digest, current_size = ASSET_QUALITY._hash_fd(media_fd)
                if current_digest != report.get("sha256") or current_size != report.get("size_bytes"):
                    raise GATE.KlingGateError("media changed during final human-review acceptance")
                current_manifest = ASSET_QUALITY._load_manifest(
                    directory_fd, Path(report["manifest_path"]).name)
                if (current_manifest.get("sha256") != current_digest
                        or current_manifest.get("file_name") != Path(report["media_path"]).name
                        or current_manifest.get("provenance") != report.get("provenance")):
                    raise GATE.KlingGateError("asset sidecar changed during final human-review acceptance")
                updated = GATE.Ledger().update_if_matches(
                    args.idempotency_key, expected_ledger_state,
                    human_review_status="PASS",
                    human_review_sha256=review_hash,
                    human_review_key_id=signature_result["key_id"],
                    human_review_signature_algorithm=signature_result["algorithm"],
                    human_review_trust_store_sha256=signature_result["trust_store_sha256"],
                    human_reviewer=validated_review["reviewer"],
                    human_reviewed_at_utc=validated_review["reviewed_at_utc"],
                    delivery_status="ACCEPTED_FOR_DELIVERY",
                    delivery_accepted_at_utc=released_at,
                )
            finally:
                try:
                    os.close(media_fd)
                finally:
                    os.close(directory_fd)
            _write({"status": "ACCEPTED_FOR_DELIVERY", "idempotency_key": args.idempotency_key,
                    "job_id": updated.get("job_id"), "shot_id": updated.get("shot_id"),
                    "media_sha256": report["sha256"], "quality_report_sha256": report_hash,
                    "human_review_sha256": review_hash, "reviewer": validated_review["reviewer"],
                    "reviewed_at_utc": validated_review["reviewed_at_utc"],
                    "signature_verification": signature_result,
                    "accepted_at_utc": released_at,
                    "warning": "This is a local technical and human-review acceptance record; it does not upload or publish the video."})
            return 0

        transport = GATE.KlingAPITransport()
        if args.command == "status":
            result = GATE.poll_task(
                args.idempotency_key, transport=transport, ledger=GATE.Ledger())
            _write({"status": "POLLED", "result": result,
                    "warning": "Polling is read-only; it never resubmits a task."})
            return 0
        result = GATE.reconcile_unknown(
            args.idempotency_key, transport=transport, ledger=GATE.Ledger())
        _write({"status": "RECONCILED", "result": result})
        return 0
    except (OSError, ValueError, PermissionError, GATE.KlingGateError, ASSET.AssetRecoveryError, ASSET_QUALITY.AssetQualityError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
