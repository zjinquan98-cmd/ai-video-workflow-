#!/usr/bin/env python3
"""Cross-artifact M07 governance gate for reports, defects, evidence and release decisions."""
from __future__ import annotations

import argparse
import hashlib
from datetime import datetime
import json
import os
import sys
from pathlib import Path
from typing import Any

from tools.validate_artifact import validate

SCHEMAS = {
    "test_report": "test_report",
    "evidence_bundle": "evidence_bundle",
    "release_decision": "release_decision",
    "defect_record": "defect_record",
}
ASSET_EVIDENCE_TYPES = {
    "edited_video": "video",
    "audio_mix": "audio",
    "audio_asset": "audio",
}


def validate_m07_bundle(
    test_report: dict[str, Any],
    evidence_bundle: dict[str, Any],
    release_decision: dict[str, Any],
    defect_records: list[dict[str, Any]] | None = None,
    evidence_root: Path | None = None,
) -> list[str]:
    """Validate individual schemas and the cross-artifact release evidence graph."""
    defects = defect_records or []
    errors: list[str] = []
    payloads = [
        ("test_report", test_report),
        ("evidence_bundle", evidence_bundle),
        ("release_decision", release_decision),
        *[("defect_record", item) for item in defects],
    ]
    for schema_name, payload in payloads:
        for error in validate(schema_name, payload):
            errors.append(f"{schema_name}: {error}")
    if errors:
        return errors

    project_ids = {payload["project_id"] for _, payload in payloads}
    if len(project_ids) != 1:
        errors.append("all M07 governance artifacts must share one project_id")

    if str(test_report["tested_commit"]).lower() != str(evidence_bundle["tested_commit"]).lower():
        errors.append("test report tested_commit must match evidence bundle tested_commit")
    if release_decision["evidence_bundle_ref"] != evidence_bundle["bundle_id"]:
        errors.append("release decision evidence_bundle_ref must identify the supplied evidence bundle")
    supplied_test_report_refs = set(release_decision["test_report_refs"])
    if supplied_test_report_refs != {test_report["report_id"]}:
        errors.append(
            "release decision test_report_refs must identify exactly the supplied test report"
        )

    defect_by_id: dict[str, dict[str, Any]] = {}
    for index, defect in enumerate(defects):
        defect_id = defect["defect_id"]
        if defect_id in defect_by_id:
            errors.append(f"duplicate supplied defect_id {defect_id!r}")
        defect_by_id[defect_id] = defect

    evidence_by_id: dict[str, dict[str, Any]] = {}
    evidence_lookup: set[str] = set()
    for item in evidence_bundle["items"]:
        evidence_by_id[item["evidence_id"]] = item
        evidence_lookup.add(item["evidence_id"])
        evidence_lookup.add(item["content_ref"])

    def require_evidence(refs: list[str], owner: str) -> None:
        for ref in refs:
            if ref not in evidence_lookup:
                errors.append(f"{owner} references evidence {ref!r} absent from the supplied evidence bundle")

    test_by_id = {item["test_id"]: item for item in test_report["tests"]}
    test_ids = set(test_by_id)
    code_execution_types = {"test_log", "workflow_run", "schema_validation"}
    evidence_by_ref = {
        ref: item
        for item in evidence_bundle["items"]
        for ref in (item["evidence_id"], item["content_ref"])
    }

    for test in test_report["tests"]:
        require_evidence(test["evidence_refs"], f"test {test['test_id']}")
        for ref in test["evidence_refs"]:
            item = evidence_by_ref.get(ref)
            if item is not None and test["test_id"] not in item.get("related_test_ids", []):
                errors.append(
                    f"test {test['test_id']} evidence reference {ref!r} must be reciprocated "
                    "by evidence related_test_ids"
                )
        if test["status"] in {"PASS", "FAIL"} and test["method"] in {
            "automated_test", "cli_tool", "static_analysis"
        }:
            referenced_items = [
                item for item in evidence_bundle["items"]
                if item["evidence_id"] in test["evidence_refs"]
                or item["content_ref"] in test["evidence_refs"]
            ]
            execution_evidence = [
                item for item in referenced_items
                if item["evidence_type"] in code_execution_types
            ]
            if not execution_evidence:
                errors.append(
                    f"test {test['test_id']} method {test['method']} requires at least one "
                    "test_log, workflow_run, or schema_validation evidence item"
                )
        unknown_defects = set(test["defect_refs"]) - set(defect_by_id)
        if unknown_defects:
            errors.append(f"test {test['test_id']} references unknown defects: {', '.join(sorted(unknown_defects))}")

    for defect in defects:
        require_evidence(defect["evidence_refs"], f"defect {defect['defect_id']}")
        for ref in defect["evidence_refs"]:
            item = evidence_by_ref.get(ref)
            if item is not None and defect["defect_id"] not in item.get("related_defect_ids", []):
                errors.append(
                    f"defect {defect['defect_id']} evidence reference {ref!r} must be reciprocated "
                    "by evidence related_defect_ids"
                )
        retest = defect.get("retest")
        if retest:
            require_evidence(retest.get("evidence_refs", []), f"defect retest {defect['defect_id']}")
            if retest["test_id"] not in test_ids:
                errors.append(
                    f"defect {defect['defect_id']} retest references unknown test ID {retest['test_id']!r}"
                )
            else:
                retest_test = test_by_id[retest["test_id"]]
                if retest_test["status"] != retest["status"]:
                    errors.append(
                        f"defect {defect['defect_id']} retest status {retest['status']} "
                        f"does not match test report status {retest_test['status']}"
                    )
                if defect["defect_id"] not in retest_test["defect_refs"]:
                    errors.append(
                        f"defect {defect['defect_id']} retest test {retest['test_id']!r} "
                        "must reference the defect in test_report.defect_refs"
                    )
                unattached_retest_evidence = (
                    set(retest.get("evidence_refs", [])) - set(retest_test["evidence_refs"])
                )
                if unattached_retest_evidence:
                    errors.append(
                        f"defect {defect['defect_id']} retest evidence must be attached to "
                        f"test {retest['test_id']!r}: "
                        + ", ".join(sorted(unattached_retest_evidence))
                    )

    dispositions = {item["defect_id"]: item for item in release_decision["defect_dispositions"]}
    if set(dispositions) != set(defect_by_id):
        missing = sorted(set(defect_by_id) - set(dispositions))
        extra = sorted(set(dispositions) - set(defect_by_id))
        if missing:
            errors.append("release decision omits supplied defects: " + ", ".join(missing))
        if extra:
            errors.append("release decision references defects not supplied to the bundle: " + ", ".join(extra))
    for defect_id, defect in defect_by_id.items():
        disposition = dispositions.get(defect_id)
        if not disposition:
            continue
        status = defect["status"]
        selected = disposition["disposition"]
        if disposition["severity"] != defect["severity"]:
            errors.append(
                f"defect {defect_id} release disposition severity {disposition['severity']} "
                f"does not match defect record severity {defect['severity']}"
            )
        if selected == "ACCEPTED_RISK" and status != "ACCEPTED_RISK":
            errors.append(
                f"defect {defect_id} cannot have ACCEPTED_RISK release disposition "
                "unless its defect record status is ACCEPTED_RISK"
            )
        if status == "VERIFIED" and selected != "RESOLVED":
            errors.append(f"verified defect {defect_id} must have RESOLVED release disposition")
        if status == "ACCEPTED_RISK":
            if selected != "ACCEPTED_RISK":
                errors.append(f"accepted-risk defect {defect_id} must retain ACCEPTED_RISK disposition")
            approval = defect.get("risk_acceptance", {}).get("approval_id")
            if disposition.get("approval_ref") != approval:
                errors.append(f"defect {defect_id} release approval_ref must match its risk_acceptance approval_id")
            approval_evidence = evidence_by_id.get(disposition.get("approval_ref"))
            if approval_evidence is None:
                errors.append(
                    f"defect {defect_id} accepted-risk approval_ref must identify an evidence bundle item"
                )
            elif approval_evidence.get("evidence_type") != "risk_acceptance":
                errors.append(
                    f"defect {defect_id} accepted-risk approval evidence must use evidence_type risk_acceptance"
                )
        if status not in {"VERIFIED", "ACCEPTED_RISK"} and selected == "RESOLVED":
            errors.append(f"defect {defect_id} cannot be marked RESOLVED without verified retest")

    gate_evidence_types = {
        "source_media_identity": {"video", "hash_record"},
        "structured_continuity": {"continuity_sequence", "media_frame", "inspection_note"},
        "visual_review": {"inspection_note", "media_frame"},
        "audio_video_sync": {"measurement_report"},
        "technical_media_qc": {"measurement_report"},
        "provider_output_acceptance": {"measurement_report"},
    }
    for check in release_decision["gate_checks"]:
        require_evidence(check["evidence_refs"], f"release gate {check['check_id']}")
        allowed_types = gate_evidence_types.get(check["check_id"])
        if check["required"] and allowed_types:
            matched_items = [
                evidence_by_ref[ref]
                for ref in check["evidence_refs"]
                if ref in evidence_by_ref
            ]
            if not any(item["evidence_type"] in allowed_types for item in matched_items):
                errors.append(
                    f"required release gate {check['check_id']} needs evidence_type "
                    f"one of {', '.join(sorted(allowed_types))}"
                )

    candidate_video_ids = {
        asset["asset_id"]
        for asset in release_decision["candidate_asset_refs"]
        if asset["asset_type"] == "edited_video"
    }
    media_bound_gate_ids = {
        "source_media_identity",
        "structured_continuity",
        "visual_review",
        "audio_video_sync",
        "technical_media_qc",
        "provider_output_acceptance",
    }
    for check in release_decision["gate_checks"]:
        if not check["required"] or check["check_id"] not in media_bound_gate_ids:
            continue
        referenced_items = [
            evidence_by_ref[ref]
            for ref in check["evidence_refs"]
            if ref in evidence_by_ref
        ]
        bound_candidate_video_ids = {
            item.get("source_asset_id")
            for item in referenced_items
            if item.get("source_asset_id") in candidate_video_ids
        }
        missing_candidate_video_ids = candidate_video_ids - bound_candidate_video_ids
        if missing_candidate_video_ids:
            errors.append(
                f"required release gate {check['check_id']} needs evidence bound to a "
                "candidate edited_video asset via source_asset_id for every candidate; missing: "
                + ", ".join(sorted(missing_candidate_video_ids))
            )
        allowed_types = gate_evidence_types.get(check["check_id"], set())
        missing_typed_candidate_video_ids = {
            asset_id
            for asset_id in candidate_video_ids
            if not any(
                item.get("source_asset_id") == asset_id
                and item.get("evidence_type") in allowed_types
                for item in referenced_items
            )
        }
        if missing_typed_candidate_video_ids:
            errors.append(
                f"required release gate {check['check_id']} needs allowed evidence bound "
                "to every candidate edited_video asset; missing: "
                + ", ".join(sorted(missing_typed_candidate_video_ids))
            )
        if check["check_id"] == "source_media_identity":
            exact_candidate_video_refs = {
                (asset["asset_id"], asset["sha256"].lower())
                for asset in release_decision["candidate_asset_refs"]
                if asset["asset_type"] == "edited_video"
            }
            matched_exact_candidate_ids = {
                item.get("source_asset_id")
                for item in referenced_items
                if item.get("evidence_type") == "video"
                and (item.get("source_asset_id"), item.get("sha256", "").lower())
                in exact_candidate_video_refs
            }
            missing_exact_candidate_ids = candidate_video_ids - matched_exact_candidate_ids
            if missing_exact_candidate_ids:
                errors.append(
                    "required release gate source_media_identity must reference the exact "
                    "candidate edited_video bytes (source_asset_id and SHA-256) for every candidate; "
                    "missing: " + ", ".join(sorted(missing_exact_candidate_ids))
                )

    candidate_evidence = {
        (
            item.get("source_asset_id"),
            item.get("sha256", "").lower(),
            item.get("evidence_type"),
        )
        for item in evidence_bundle["items"]
    }
    for asset in release_decision["candidate_asset_refs"]:
        expected_type = ASSET_EVIDENCE_TYPES.get(asset["asset_type"])
        if expected_type is None:
            errors.append(
                f"candidate asset {asset['asset_id']} has unsupported asset_type {asset['asset_type']!r}; "
                f"supported types: {', '.join(sorted(ASSET_EVIDENCE_TYPES))}"
            )
        elif (asset["asset_id"], asset["sha256"].lower(), expected_type) not in candidate_evidence:
            errors.append(
                f"candidate asset {asset['asset_id']} lacks matching content-addressed {expected_type} evidence"
            )

    for item in evidence_bundle["items"]:
        evidence_refs = {item["evidence_id"], item["content_ref"]}
        related_tests = set(item.get("related_test_ids", [])) - test_ids
        if related_tests:
            errors.append(f"evidence {item['evidence_id']} references unknown test IDs: {', '.join(sorted(related_tests))}")
        for test_id in set(item.get("related_test_ids", [])) & test_ids:
            if not evidence_refs.intersection(test_by_id[test_id]["evidence_refs"]):
                errors.append(
                    f"evidence {item['evidence_id']} related_test_ids entry {test_id!r} "
                    "must be reciprocated by that test's evidence_refs"
                )
        related_defects = set(item.get("related_defect_ids", [])) - set(defect_by_id)
        if related_defects:
            errors.append(f"evidence {item['evidence_id']} references unknown defect IDs: {', '.join(sorted(related_defects))}")
        for defect_id in set(item.get("related_defect_ids", [])) & set(defect_by_id):
            if not evidence_refs.intersection(defect_by_id[defect_id]["evidence_refs"]):
                errors.append(
                    f"evidence {item['evidence_id']} related_defect_ids entry {defect_id!r} "
                    "must be reciprocated by that defect's evidence_refs"
                )

    if release_decision["decision"] == "APPROVE":
        unresolved_high_severity = [
            defect_id
            for defect_id, defect in defect_by_id.items()
            if defect["severity"] in {"CRITICAL", "HIGH"}
            and (
                defect["status"] not in {"VERIFIED", "ACCEPTED_RISK", "REJECTED"}
                or dispositions.get(defect_id, {}).get("disposition")
                not in {"RESOLVED", "ACCEPTED_RISK", "REJECTED"}
            )
        ]
        if unresolved_high_severity:
            errors.append(
                "APPROVE cannot include unresolved CRITICAL/HIGH defects: "
                + ", ".join(sorted(unresolved_high_severity))
            )
        non_pass = [item["test_id"] for item in test_report["tests"] if item["status"] != "PASS"]
        if non_pass:
            errors.append("APPROVE requires every test in the supplied test report to PASS: " + ", ".join(non_pass))
        non_pass_gates = [
            item["check_id"] for item in release_decision["gate_checks"]
            if item["required"] and item["status"] != "PASS"
        ]
        if non_pass_gates:
            errors.append(
                "APPROVE requires every required release gate check to PASS: "
                + ", ".join(non_pass_gates)
            )

    accepted_risk_defects = [
        defect
        for defect in defects
        if defect.get("status") == "ACCEPTED_RISK"
        or dispositions.get(defect["defect_id"], {}).get("disposition") == "ACCEPTED_RISK"
    ]
    if evidence_root is None and accepted_risk_defects:
        errors.append(
            "accepted-risk approval evidence requires evidence_root so the approval JSON "
            "bytes and SHA-256 can be verified"
        )

    if (
        evidence_root is None
        and any(check.get("evidence_refs") for check in release_decision["gate_checks"])
    ):
        errors.append(
            "release decisions with evidence_refs require evidence_root so every "
            "referenced evidence file can be checked for existence and SHA-256 integrity"
        )

    if evidence_root is not None:
        candidate_root = evidence_root if evidence_root.is_absolute() else Path.cwd() / evidence_root
        if ".." in candidate_root.parts:
            errors.append("evidence root must not contain parent traversal")
            root = None
        else:
            candidate_root = Path(os.path.abspath(candidate_root))
            current = Path(candidate_root.anchor)
            root = None
            symlink_ancestor = False
            for component in candidate_root.parts[1:]:
                current = current / component
                if current.is_symlink():
                    errors.append("evidence root must not be a symbolic link")
                    symlink_ancestor = True
                    break
            if not symlink_ancestor:
                try:
                    root = candidate_root.resolve(strict=True)
                    if not root.is_dir():
                        errors.append("evidence root must be an existing directory")
                        root = None
                except OSError as exc:
                    errors.append(f"evidence root cannot be resolved: {exc}")
                    root = None
        verified_evidence_bytes: dict[str, bytes] = {}
        for item in evidence_bundle["items"] if root is not None else []:
            relative = Path(item["content_ref"])
            if relative.is_absolute() or not relative.parts or ".." in relative.parts:
                errors.append(f"evidence {item['evidence_id']} has unsafe content_ref {item['content_ref']!r}")
                continue
            path = root
            symlink_found = False
            for component in relative.parts:
                path = path / component
                if path.is_symlink():
                    errors.append(
                        f"evidence {item['evidence_id']} content_ref traverses a symbolic link"
                    )
                    symlink_found = True
                    break
            if symlink_found:
                continue
            if not path.resolve().is_relative_to(root) or not path.is_file():
                errors.append(f"evidence {item['evidence_id']} content_ref does not resolve inside evidence root")
                continue
            evidence_bytes = path.read_bytes()
            digest = hashlib.sha256(evidence_bytes).hexdigest()
            if digest.lower() != item["sha256"].lower():
                errors.append(f"evidence {item['evidence_id']} SHA-256 does not match actual bytes")
                continue
            if (
                item["media_type"] == "application/json"
                or item["evidence_type"] in {"risk_acceptance", "measurement_report"}
            ):
                verified_evidence_bytes[item["evidence_id"]] = evidence_bytes

        for disposition in release_decision["defect_dispositions"]:
            if disposition["disposition"] != "ACCEPTED_RISK":
                continue
            defect = defect_by_id.get(disposition["defect_id"])
            approval_item = evidence_by_id.get(disposition.get("approval_ref"))
            if defect is None or approval_item is None:
                continue
            approval_bytes = verified_evidence_bytes.get(approval_item["evidence_id"])
            if approval_bytes is None:
                continue
            if approval_item["media_type"] != "application/json":
                errors.append(
                    f"defect {defect['defect_id']} accepted-risk approval evidence must be application/json"
                )
                continue
            try:
                approval_payload = json.loads(approval_bytes.decode("utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                errors.append(
                    f"defect {defect['defect_id']} accepted-risk approval evidence must contain valid JSON: {exc}"
                )
                continue
            if not isinstance(approval_payload, dict):
                errors.append(
                    f"defect {defect['defect_id']} accepted-risk approval evidence must contain a JSON object"
                )
                continue
            if approval_payload.get("project_id") != evidence_bundle["project_id"]:
                errors.append(
                    f"defect {defect['defect_id']} accepted-risk approval evidence project_id does not match"
                )
            if approval_payload.get("defect_id") != defect["defect_id"]:
                errors.append(
                    f"defect {defect['defect_id']} accepted-risk approval evidence defect_id does not match"
                )
            for field in ("approval_id", "approver", "rationale", "approved_at", "expiry"):
                if approval_payload.get(field) != defect["risk_acceptance"].get(field):
                    errors.append(
                        f"defect {defect['defect_id']} accepted-risk approval evidence {field} "
                        "does not match defect risk_acceptance"
                    )
            try:
                approved_at = datetime.fromisoformat(
                    defect["risk_acceptance"]["approved_at"].replace("Z", "+00:00")
                )
                decided_at = datetime.fromisoformat(
                    release_decision["decided_at"].replace("Z", "+00:00")
                )
                if approved_at > decided_at:
                    errors.append(
                        f"defect {defect['defect_id']} accepted-risk approval must not postdate "
                        "the release decision"
                    )
                expiry = defect["risk_acceptance"].get("expiry")
                if expiry is not None:
                    expires_at = datetime.fromisoformat(expiry.replace("Z", "+00:00"))
                    if expires_at <= decided_at:
                        errors.append(
                            f"defect {defect['defect_id']} accepted-risk approval was expired "
                            "at the release decision time"
                        )
            except (KeyError, TypeError, ValueError) as exc:
                errors.append(
                    f"defect {defect['defect_id']} accepted-risk approval timestamps "
                    f"cannot be compared: {exc}"
                )

        candidate_video_by_id = {
            asset["asset_id"]: asset
            for asset in release_decision["candidate_asset_refs"]
            if asset["asset_type"] == "edited_video"
        }
        for check in release_decision["gate_checks"]:
            if check["check_id"] not in {
                "audio_video_sync", "technical_media_qc", "visual_review",
                "provider_output_acceptance",
            }:
                continue
            for ref in check["evidence_refs"]:
                item = evidence_by_ref.get(ref)
                if item is None:
                    continue
                evidence_type = item["evidence_type"]
                must_bind_measurement = (
                    check["check_id"] in {
                        "audio_video_sync", "technical_media_qc",
                        "provider_output_acceptance",
                    }
                    and evidence_type == "measurement_report"
                )
                must_bind_visual_json = (
                    check["check_id"] == "visual_review"
                    and evidence_type in {"media_frame", "inspection_note"}
                    and item["media_type"] == "application/json"
                )
                if not (must_bind_measurement or must_bind_visual_json):
                    continue
                evidence_bytes = verified_evidence_bytes.get(item["evidence_id"])
                if evidence_bytes is None:
                    continue
                if must_bind_measurement and item["media_type"] != "application/json":
                    errors.append(
                        f"release gate {check['check_id']} evidence {item['evidence_id']} "
                        "must be application/json"
                    )
                    continue
                try:
                    payload = json.loads(evidence_bytes.decode("utf-8"))
                except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                    errors.append(
                        f"release gate {check['check_id']} evidence {item['evidence_id']} "
                        f"must contain valid JSON: {exc}"
                    )
                    continue
                if not isinstance(payload, dict):
                    errors.append(
                        f"release gate {check['check_id']} evidence {item['evidence_id']} "
                        "must contain a JSON object"
                    )
                    continue
                if payload.get("project_id") != evidence_bundle["project_id"]:
                    errors.append(
                        f"release gate {check['check_id']} evidence {item['evidence_id']} "
                        "project_id does not match the evidence bundle"
                    )
                candidate = candidate_video_by_id.get(item.get("source_asset_id"))
                if (
                    candidate is None
                    or payload.get("video_asset_id") != item.get("source_asset_id")
                ):
                    errors.append(
                        f"release gate {check['check_id']} evidence {item['evidence_id']} "
                        "video_asset_id does not match its candidate edited_video source_asset_id"
                    )
                    continue
                if (must_bind_measurement or must_bind_visual_json) and not payload.get("video_sha256"):
                    errors.append(
                        f"release gate {check['check_id']} evidence {item['evidence_id']} "
                        "must declare video_sha256"
                    )
                payload_video_sha = payload.get("video_sha256")
                if payload_video_sha is not None and str(payload_video_sha).lower() != candidate["sha256"].lower():
                    errors.append(
                        f"release gate {check['check_id']} evidence {item['evidence_id']} "
                        "video_sha256 does not match the candidate edited_video"
                    )

    return errors


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"JSON input {path} must contain an object")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--test-report", required=True, type=Path)
    parser.add_argument("--evidence-bundle", required=True, type=Path)
    parser.add_argument("--release-decision", required=True, type=Path)
    parser.add_argument("--defect-record", action="append", default=[], type=Path)
    parser.add_argument("--evidence-root", type=Path, help="Evidence directory; required whenever a release decision cites evidence so bytes and SHA-256 digests are verified")
    args = parser.parse_args()
    try:
        errors = validate_m07_bundle(
            _read_json(args.test_report),
            _read_json(args.evidence_bundle),
            _read_json(args.release_decision),
            [_read_json(path) for path in args.defect_record],
            args.evidence_root,
        )
    except ValueError as exc:
        print(json.dumps({"status": "BLOCKED", "errors": [str(exc)]}, indent=2))
        return 2
    if errors:
        print(json.dumps({"status": "FAIL", "errors": errors}, indent=2))
        return 1
    print(json.dumps({
        "status": "PASS",
        "project_id": _read_json(args.test_report)["project_id"],
        "test_report_id": _read_json(args.test_report)["report_id"],
        "evidence_bundle_id": _read_json(args.evidence_bundle)["bundle_id"],
        "release_decision": _read_json(args.release_decision)["decision"],
        "scope": "M07 cross-artifact traceability and evidence-byte hash verification (mandatory when gate evidence is referenced); no tests or media inspections are executed by this validator."
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
