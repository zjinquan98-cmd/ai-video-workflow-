"""Submit a validated Kling 4.0 task only after explicit local authorization."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from tools.validate_artifact import validate


API_HOST = "api-singapore.klingai.com"
ALLOWED_PATHS = {
    "kling_task_manifest": {
        "/text-to-video/kling-4.0",
        "/image-to-video/kling-4.0",
    },
    "kling_omni_manifest": {"/omni-video/kling-4.0"},
}
MAX_RESPONSE_BYTES = 1024 * 1024


class KlingSubmissionError(RuntimeError):
    pass


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _canonical_sha256(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(dict(payload), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _read_response(response) -> bytes:
    body = response.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise KlingSubmissionError("Kling response exceeded 1 MiB safety limit")
    return body


def submit_kling_task(
    manifest: Mapping[str, Any],
    manifest_type: str,
    readiness_report: Mapping[str, Any],
    api_key: str,
    *,
    confirm_submit: bool = False,
    acknowledge_billing: bool = False,
    timeout_seconds: int = 60,
    attempt_marker: Path | None = None,
) -> tuple[dict[str, Any], bytes | None]:
    """Perform exactly one POST; never retry ambiguous outcomes."""
    if not confirm_submit or not acknowledge_billing:
        raise KlingSubmissionError("submission requires both confirm_submit and acknowledge_billing")
    if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, int) or not 1 <= timeout_seconds <= 300:
        raise KlingSubmissionError("timeout_seconds must be an integer from 1 through 300")
    if not isinstance(api_key, str) or not api_key.strip():
        raise KlingSubmissionError("KLING_API_KEY is not configured")
    if manifest_type not in ALLOWED_PATHS:
        raise KlingSubmissionError("unsupported manifest type")
    manifest_errors = validate(manifest_type, dict(manifest))
    if manifest_errors:
        raise KlingSubmissionError("manifest schema invalid: " + "; ".join(manifest_errors))
    gate_errors = validate("kling_submission_gate", dict(readiness_report))
    if gate_errors:
        raise KlingSubmissionError("readiness report schema invalid: " + "; ".join(gate_errors))
    if readiness_report.get("gate_status") != "READY_FOR_EXPLICIT_USER_AUTHORIZATION":
        raise KlingSubmissionError("readiness gate is BLOCKED")
    if readiness_report.get("manifest_sha256") != _canonical_sha256(manifest):
        raise KlingSubmissionError("readiness report is not bound to the exact manifest content")
    if readiness_report.get("manifest_type") != manifest_type:
        raise KlingSubmissionError("readiness report manifest type does not match")
    if readiness_report.get("submission_performed") is not False or readiness_report.get("credits_spent") is not False:
        raise KlingSubmissionError("readiness report contains an unsafe submission state")

    endpoint = manifest.get("endpoint_url", "")
    # Avoid accepting arbitrary hosts or paths even if a future manifest schema is loosened.
    from urllib.parse import urlsplit
    parsed_url = urlsplit(endpoint)
    if (
        parsed_url.scheme != "https"
        or parsed_url.hostname != API_HOST
        or parsed_url.port not in (None, 443)
        or parsed_url.path not in ALLOWED_PATHS[manifest_type]
        or parsed_url.query
        or parsed_url.fragment
    ):
        raise KlingSubmissionError("endpoint is not an allowlisted Kling 4.0 API route")

    request_body = manifest.get("request_body")
    if not isinstance(request_body, Mapping):
        raise KlingSubmissionError("manifest request_body must be an object")
    body_bytes = json.dumps(dict(request_body), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if attempt_marker is not None:
        marker = attempt_marker.expanduser().resolve()
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker_payload = {
            "manifest_sha256": _canonical_sha256(manifest),
            "endpoint_url": endpoint,
            "prepared_at_utc": datetime.now(timezone.utc).isoformat(),
            "warning": "One-shot submission attempt marker. Do not delete or retry until the prior attempt is reconciled with Kling."
        }
        try:
            with marker.open("x", encoding="utf-8") as handle:
                json.dump(marker_payload, handle, ensure_ascii=False, indent=2)
                handle.write("\\n")
        except FileExistsError as exc:
            raise KlingSubmissionError("a submission attempt marker already exists for this exact manifest; reconcile the prior attempt before any retry") from exc

    request = urllib.request.Request(
        endpoint,
        data=body_bytes,
        headers={
            "Authorization": "Bearer " + api_key.strip(),
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    http_status = None
    raw_body = None
    response_json = None
    error_message = ""
    try:
        opener = urllib.request.build_opener(NoRedirectHandler())
        with opener.open(request, timeout=timeout_seconds) as response:
            http_status = int(response.status)
            raw_body = _read_response(response)
    except urllib.error.HTTPError as exc:
        http_status = int(exc.code)
        try:
            raw_body = _read_response(exc)
        except KlingSubmissionError as size_error:
            error_message = str(size_error)
    except (urllib.error.URLError, TimeoutError, OSError, ssl.SSLError) as exc:
        error_message = f"transport outcome is ambiguous; do not retry automatically: {exc}"

    if raw_body is not None:
        try:
            parsed_response = json.loads(raw_body.decode("utf-8"))
            if isinstance(parsed_response, dict):
                response_json = parsed_response
            else:
                error_message = "Kling response JSON root is not an object"
        except (UnicodeDecodeError, json.JSONDecodeError):
            error_message = "Kling response body is not valid JSON"

    api_code = response_json.get("code") if response_json else None
    request_id = response_json.get("request_id") if response_json else None
    data = response_json.get("data") if response_json else None
    task_id = data.get("id") if isinstance(data, dict) else None
    task_status = data.get("status") if isinstance(data, dict) else None
    if isinstance(task_status, str) and task_status not in {"submitted", "processing", "succeeded", "failed"}:
        task_status = None

    if http_status is not None and 200 <= http_status < 300 and api_code == 0 and isinstance(task_id, str) and task_id.strip():
        submission_status = "ACCEPTED"
        error_message = ""
    elif api_code is not None and api_code != 0:
        submission_status = "REJECTED"
        error_message = str(response_json.get("message", "Kling returned a nonzero API code"))
    elif http_status is not None and 400 <= http_status < 500:
        submission_status = "REJECTED"
        error_message = error_message or f"Kling rejected the request with HTTP {http_status}"
    else:
        submission_status = "UNKNOWN"
        error_message = error_message or "Kling task creation outcome could not be confirmed; do not resubmit until queried or reconciled."

    response_hash = hashlib.sha256(raw_body).hexdigest() if raw_body is not None else None
    report = {
        "submission_version": "1.0.0",
        "provider": "Kling",
        "endpoint_url": endpoint,
        "manifest_type": manifest_type,
        "manifest_sha256": _canonical_sha256(manifest),
        "request_body_sha256": hashlib.sha256(body_bytes).hexdigest(),
        "submitted_at_utc": datetime.now(timezone.utc).isoformat(),
        "http_status": http_status,
        "api_code": api_code if isinstance(api_code, int) and not isinstance(api_code, bool) else None,
        "request_id": request_id if isinstance(request_id, str) else None,
        "task_id": task_id if isinstance(task_id, str) and task_id.strip() else None,
        "task_status": task_status,
        "submission_status": submission_status,
        "credits_spent_status": "NOT_CONFIRMED" if submission_status == "REJECTED" else "UNKNOWN",
        "response_body_sha256": response_hash,
        "submission_attempted": True,
        "error_message": error_message,
        "acceptance_boundary": "This report records one explicit task-creation attempt. ACCEPTED means Kling returned code=0 and a task ID; it does not mean generation succeeded, media was accepted without later failure, or credits were finally deducted. UNKNOWN outcomes must be reconciled before any retry. No API key is stored in this report.",
    }
    errors = validate("kling_task_submission", report)
    if errors:
        raise KlingSubmissionError("submission report schema invalid: " + "; ".join(errors))
    return report, raw_body


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--manifest-type", required=True, choices=("kling_task_manifest", "kling_omni_manifest"))
    parser.add_argument("--readiness-report", required=True, type=Path)
    parser.add_argument("--output-report", required=True, type=Path)
    parser.add_argument("--raw-response", required=True, type=Path)
    parser.add_argument("--confirm-submit", action="store_true", help="Explicitly authorize one potentially billable task-creation POST")
    parser.add_argument("--acknowledge-billing", action="store_true", help="Acknowledge that task creation may incur charges")
    args = parser.parse_args()
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        readiness = json.loads(args.readiness_report.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or not isinstance(readiness, dict):
            raise ValueError("manifest and readiness report roots must be JSON objects")
        if args.output_report.resolve() in {args.manifest.resolve(), args.readiness_report.resolve()}:
            raise KlingSubmissionError("output report must differ from manifest and readiness evidence")
        if args.raw_response.resolve() in {args.manifest.resolve(), args.readiness_report.resolve(), args.output_report.resolve()}:
            raise KlingSubmissionError("raw response path must differ from all input and report paths")
        if args.output_report.exists() or args.raw_response.exists():
            raise KlingSubmissionError("output report or raw response already exists; choose new paths and reconcile prior submission evidence")
        args.output_report.parent.mkdir(parents=True, exist_ok=True)
        args.raw_response.parent.mkdir(parents=True, exist_ok=True)
        if not args.confirm_submit or not args.acknowledge_billing:
            raise KlingSubmissionError("pass both --confirm-submit and --acknowledge-billing to authorize one POST")
        api_key = os.environ.get("KLING_API_KEY", "")
        manifest_digest = _canonical_sha256(manifest)
        attempt_marker = args.manifest.parent / f".kling-submit-{manifest_digest[:24]}.attempted.json"
        report, raw_body = submit_kling_task(
            manifest, args.manifest_type, readiness, api_key,
            confirm_submit=args.confirm_submit,
            acknowledge_billing=args.acknowledge_billing,
            attempt_marker=attempt_marker,
        )
        args.output_report.parent.mkdir(parents=True, exist_ok=True)
        report_tmp = args.output_report.with_name(args.output_report.name + ".tmp")
        report_tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report_tmp.replace(args.output_report)
        if raw_body is not None:
            args.raw_response.parent.mkdir(parents=True, exist_ok=True)
            response_tmp = args.raw_response.with_name(args.raw_response.name + ".tmp")
            response_tmp.write_bytes(raw_body)
            response_tmp.replace(args.raw_response)
    except (OSError, json.JSONDecodeError, ValueError, KlingSubmissionError) as exc:
        print(json.dumps({"status": "BLOCKED", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "submission_status": report["submission_status"],
        "task_id": report["task_id"],
        "http_status": report["http_status"],
        "credits_spent_status": report["credits_spent_status"],
        "report": str(args.output_report),
    }, ensure_ascii=False, indent=2))
    return {"ACCEPTED": 0, "REJECTED": 1, "UNKNOWN": 2}[report["submission_status"]]


if __name__ == "__main__":
    raise SystemExit(main())
