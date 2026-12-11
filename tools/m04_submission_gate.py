"""Fail-closed pre-submission readiness audit; never submits or spends credits."""
from __future__ import annotations

from typing import Any, Mapping

from tools.validate_artifact import validate


def assess_submission_readiness(manifest: Mapping[str, Any], manifest_type: str) -> dict[str, Any]:
    if manifest_type not in {"kling_task_manifest", "kling_omni_manifest"}:
        raise ValueError("manifest_type must be kling_task_manifest or kling_omni_manifest")
    errors = validate(manifest_type, dict(manifest))
    blockers: list[str] = []
    if errors:
        blockers.extend(f"manifest_schema: {item}" for item in errors)
    if manifest.get("submission_status") != "NOT_SUBMITTED":
        blockers.append("submission_status must remain NOT_SUBMITTED before an explicit live submission")
    if manifest.get("authentication_status") != "CONFIGURED":
        blockers.append("provider authentication is not configured and verified")
    if manifest.get("media_acceptance_status") != "ACCEPTED":
        blockers.append("provider media acceptance has not been verified")
    if manifest_type == "kling_omni_manifest":
        delivery = manifest.get("asset_delivery_status")
        if delivery not in {"VERIFIED_CONTENT_MATCH", "NOT_APPLICABLE"}:
            blockers.append("one or more image/video inputs lack matching remote-byte delivery evidence")
        if manifest.get("asset_upload_status") not in {"NOT_REQUIRED", "VERIFIED"}:
            blockers.append("provider asset upload/availability status is not verified")
    return {
        "gate_version": "1.0.0",
        "manifest_type": manifest_type,
        "gate_status": "BLOCKED" if blockers else "READY_FOR_EXPLICIT_USER_AUTHORIZATION",
        "submission_performed": False,
        "credits_spent": False,
        "blockers": blockers,
        "review_boundary": "Readiness audit only. No authentication, network submission, provider acceptance, or generation was performed.",
    }
