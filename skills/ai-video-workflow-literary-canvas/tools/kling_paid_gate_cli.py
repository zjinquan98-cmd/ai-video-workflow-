"""Explicit CLI for preparing and submitting audited Kling 4.0 tasks.

Importing this module never contacts Kling. Only the submit/reconcile
subcommands construct the API transport; submit requires both independent
confirmation phrases and the exact approval digest from the prepare step.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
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
            if (entry.get("status") != "succeeded" or entry.get("provider") != "kling"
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
            _write(result)
            return 0 if result["status"] == "PASS" else 3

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
