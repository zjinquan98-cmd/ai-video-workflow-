"""Fail-closed pre-submission readiness audit; never submits or spends credits."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any, Mapping
from urllib.parse import urlparse

from tools.validate_artifact import validate


def assess_submission_readiness(
    manifest: Mapping[str, Any],
    manifest_type: str,
    runtime_evidence: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    if manifest_type not in {"kling_task_manifest", "kling_omni_manifest"}:
        raise ValueError("manifest_type must be kling_task_manifest or kling_omni_manifest")
    errors = validate(manifest_type, dict(manifest))
    blockers: list[str] = []
    if errors:
        blockers.extend(f"manifest_schema: {item}" for item in errors)
    if manifest.get("submission_status") != "NOT_SUBMITTED":
        blockers.append("manifest must remain a non-submitted draft before explicit authorization")

    evidence = runtime_evidence or {}
    if not isinstance(evidence, Mapping):
        raise ValueError("runtime_evidence must be an object")
    authentication_status = evidence.get("authentication_status", "NOT_CONFIGURED")
    if authentication_status not in {"NOT_CONFIGURED", "VERIFIED"}:
        blockers.append("runtime authentication_status is invalid")
        authentication_status = "NOT_CONFIGURED"
    if authentication_status != "VERIFIED":
        blockers.append("provider authentication has not been verified in the execution environment")

    evidence_refs = evidence.get("evidence_refs", [])
    if not isinstance(evidence_refs, list) or any(
        not isinstance(ref, str) or urlparse(ref).scheme != "https" or not urlparse(ref).netloc
        for ref in evidence_refs
    ):
        blockers.append("runtime evidence_refs must be an array of HTTPS evidence URLs")
        evidence_refs = []
    if authentication_status == "VERIFIED" and not evidence_refs:
        blockers.append("verified authentication requires at least one auditable HTTPS evidence reference")

    if manifest_type == "kling_omni_manifest":
        asset_delivery_status = manifest.get("asset_delivery_status")
        if asset_delivery_status not in {"NOT_APPLICABLE", "NOT_VERIFIED", "VERIFIED_CONTENT_MATCH"}:
            blockers.append("manifest asset_delivery_status is invalid")
            asset_delivery_status = "NOT_VERIFIED"
        if asset_delivery_status not in {"VERIFIED_CONTENT_MATCH", "NOT_APPLICABLE"}:
            blockers.append("one or more image/video inputs lack matching remote-byte delivery evidence")
        asset_upload_status = evidence.get("asset_upload_status", "NOT_RUN")
        if asset_upload_status not in {"NOT_APPLICABLE", "NOT_RUN", "NOT_REQUIRED", "VERIFIED"}:
            blockers.append("runtime asset_upload_status is invalid")
            asset_upload_status = "NOT_RUN"
        if asset_upload_status not in {"NOT_REQUIRED", "VERIFIED"}:
            blockers.append("provider asset upload/availability is neither verified nor explicitly not required")
    else:
        asset_delivery_status = "NOT_APPLICABLE"
        asset_upload_status = "NOT_APPLICABLE"

    canonical_manifest = json.dumps(dict(manifest), ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    manifest_sha256 = hashlib.sha256(canonical_manifest).hexdigest()
    return {
        "gate_version": "1.0.0",
        "manifest_type": manifest_type,
        "manifest_sha256": manifest_sha256,
        "gate_status": "BLOCKED" if blockers else "READY_FOR_EXPLICIT_USER_AUTHORIZATION",
        "submission_performed": False,
        "credits_spent": False,
        "authentication_status": authentication_status,
        "asset_delivery_status": asset_delivery_status,
        "asset_upload_status": asset_upload_status,
        "provider_acceptance_status": "NOT_RUN",
        "evidence_refs": evidence_refs,
        "blockers": blockers,
        "review_boundary": "Readiness audit only. Authentication evidence and asset delivery evidence are user/runtime supplied. No API submission, provider media acceptance, task creation, or generation was performed. Provider acceptance can only be assessed after a real submission response.",
    }



def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--manifest-type", required=True, choices=("kling_task_manifest", "kling_omni_manifest"))
    parser.add_argument("--runtime-evidence", type=Path, help="Optional JSON containing runtime auth and asset-availability evidence")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict):
            raise ValueError("manifest root must be an object")
        runtime_evidence = None
        if args.runtime_evidence is not None:
            runtime_evidence = json.loads(args.runtime_evidence.read_text(encoding="utf-8"))
            if not isinstance(runtime_evidence, dict):
                raise ValueError("runtime evidence root must be an object")
        report = assess_submission_readiness(manifest, args.manifest_type, runtime_evidence)
        errors = validate("kling_submission_gate", report)
        if errors:
            raise ValueError("submission gate report schema invalid: " + "; ".join(errors))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        temporary = args.output.with_name(args.output.name + ".tmp")
        temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output)
    except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "gate_status": report["gate_status"],
        "blocker_count": len(report["blockers"]),
        "submission_performed": report["submission_performed"],
        "credits_spent": report["credits_spent"],
        "output": str(args.output),
    }, ensure_ascii=False, indent=2))
    return 0 if report["gate_status"] == "READY_FOR_EXPLICIT_USER_AUTHORIZATION" else 1


if __name__ == "__main__":
    raise SystemExit(main())
