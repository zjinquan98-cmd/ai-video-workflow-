"""Domain validation tests for M07 test, defect, evidence and release artifacts."""
from __future__ import annotations

import unittest

from tools.validate_artifact import validate


class M07ArtifactValidationTests(unittest.TestCase):
    def test_report(self):
        return {
            "project_id": "p", "report_id": "tests-1", "version": "1.0.0",
            "tested_commit": "a" * 40, "scope": "M04-M06 contract and media integration",
            "environment": {"platform": "linux", "python_version": "3.12", "tool_versions": {"ffmpeg": "7.0"}},
            "tests": [
                {"test_id": "schema-1", "category": "schema_validation", "objective": "Validate output schemas.",
                 "method": "automated_test", "expected_result": "All schemas valid.", "actual_result": "All schemas valid.",
                 "status": "PASS", "executed_at": "2026-12-11T02:00:00Z",
                 "evidence_refs": ["logs/schema-tests.txt"], "defect_refs": []},
                {"test_id": "media-1", "category": "media_visual", "objective": "Inspect generated video.",
                 "method": "media_inspection", "expected_result": "Inspect all required frames.", "actual_result": "Source media unavailable.",
                 "status": "BLOCKED", "blocker": "No rendered video asset was supplied.", "evidence_refs": [], "defect_refs": []}
            ],
            "summary": {"total": 2, "PASS": 1, "FAIL": 0, "BLOCKED": 1, "NOT RUN": 0}
        }

    def defect(self, status="OPEN"):
        data = {
            "project_id": "p", "defect_id": "defect-1", "version": "1.0.0",
            "status": status, "severity": "HIGH", "category": "continuity",
            "title": "Prop state mismatch", "description": "The mug changes hands without a transfer event.",
            "expected_behavior": "The mug remains with the original holder until the transfer shot.",
            "actual_behavior": "The next shot shows the mug with another character.",
            "affected_refs": [{"artifact_id": "shot-2", "artifact_type": "edited_video", "version": "1.0.0"}],
            "reproduction_steps": ["Inspect shot 1 end frame.", "Inspect shot 2 opening frame."],
            "evidence_refs": ["frames/shot-1-end.png", "frames/shot-2-start.png"]
        }
        if status == "VERIFIED":
            data["resolution"] = "Added explicit handoff action and regenerated the affected shot."
            data["retest"] = {"test_id": "continuity-retest-1", "status": "PASS", "evidence_refs": ["retest/frames.png"]}
        if status == "ACCEPTED_RISK":
            data["risk_acceptance"] = {"approval_id": "approval-1", "approver": "producer", "rationale": "Approved minor continuity deviation.", "approved_at": "2026-12-11T02:00:00Z"}
        return data

    def evidence(self):
        return {
            "project_id": "p", "bundle_id": "bundle-1", "version": "1.0.0",
            "tested_commit": "a" * 40, "created_at": "2026-12-11T02:00:00Z",
            "items": [
                {"evidence_id": "ci-1", "evidence_type": "workflow_run", "content_ref": "logs/ci.txt",
                 "media_type": "text/plain", "sha256": "b" * 64, "description": "CI run log.",
                 "source_commit": "a" * 40, "related_test_ids": ["schema-1"]},
                {"evidence_id": "frame-1", "evidence_type": "media_frame", "content_ref": "frames/frame-1.png",
                 "media_type": "image/png", "sha256": "c" * 64, "description": "Frame from an earlier approved source render.",
                 "source_commit": "d" * 40, "source_asset_id": "video-1"}
            ]
        }

    def release(self):
        return {
            "project_id": "p", "release_id": "release-1", "version": "1.0.0",
            "candidate_asset_refs": [{"asset_id": "video-1", "asset_type": "edited_video", "version": "1.0.0", "sha256": "e" * 64}],
            "evidence_bundle_ref": "bundle-1", "test_report_refs": ["tests-1"],
            "gate_checks": [
                {"check_id": "source_media_identity", "required": True, "status": "PASS", "summary": "Source media identity verified.", "evidence_refs": ["evidence/source-media.json"]},
                {"check_id": "structured_continuity", "required": True, "status": "PASS", "summary": "Structured continuity passed.", "evidence_refs": ["evidence/continuity.json"]},
                {"check_id": "visual_review", "required": True, "status": "PASS", "summary": "Visual review passed.", "evidence_refs": ["evidence/visual-review.json"]},
                {"check_id": "audio_video_sync", "required": True, "status": "PASS", "summary": "Audio/video synchronization passed.", "evidence_refs": ["evidence/sync.json"]},
                {"check_id": "technical_media_qc", "required": True, "status": "PASS", "summary": "Technical media QC passed.", "evidence_refs": ["evidence/technical-qc.json"]}
            ],
            "defect_dispositions": [{"defect_id": "defect-1", "severity": "HIGH", "disposition": "ACCEPTED_RISK", "approval_ref": "approval-1"}],
            "decision": "APPROVE", "decision_rationale": "All mandatory gates passed and the documented high-severity exception is approved.",
            "decided_by": "release-owner", "decided_at": "2026-12-11T02:00:00Z"
        }

    def test_valid_test_report_summary_and_blocker_pass(self):
        self.assertEqual(validate("test_report", self.test_report()), [])

    def test_test_report_rejects_incorrect_summary_and_pass_without_evidence(self):
        data = self.test_report()
        data["summary"]["PASS"] = 2
        data["tests"][0]["evidence_refs"] = []
        errors = validate("test_report", data)
        self.assertTrue(any("summary.PASS" in error for error in errors))
        self.assertTrue(any("requires evidence_refs" in error for error in errors))

    def test_verified_defect_requires_passing_retest_evidence(self):
        data = self.defect("VERIFIED")
        data["retest"]["status"] = "FAIL"
        errors = validate("defect_record", data)
        self.assertTrue(errors)

    def test_accepted_risk_requires_formal_approval(self):
        data = self.defect("ACCEPTED_RISK")
        data.pop("risk_acceptance")
        self.assertTrue(any("risk_acceptance" in error for error in validate("defect_record", data)))

    def test_valid_evidence_bundle_allows_source_media_from_prior_commit(self):
        self.assertEqual(validate("evidence_bundle", self.evidence()), [])

    def test_evidence_bundle_rejects_duplicate_content_refs(self):
        data = self.evidence()
        data["items"][1]["content_ref"] = data["items"][0]["content_ref"]
        self.assertTrue(any(
            "evidence content_ref values must be unique" in error
            for error in validate("evidence_bundle", data)
        ))

    def test_evidence_bundle_requires_execution_evidence_to_match_tested_commit(self):
        data = self.evidence()
        data["items"][0]["source_commit"] = "f" * 40
        self.assertTrue(any("code-execution evidence" in error for error in validate("evidence_bundle", data)))

    def test_release_approval_requires_all_gates_and_no_unresolved_high_defect(self):
        self.assertEqual(validate("release_decision", self.release()), [])
        data = self.release()
        data["defect_dispositions"][0]["disposition"] = "OPEN"
        data["defect_dispositions"][0].pop("approval_ref")
        self.assertTrue(any("unresolved CRITICAL/HIGH defects" in error for error in validate("release_decision", data)))

    def test_release_approval_rejects_required_nonpass_gate(self):
        data = self.release()
        data["gate_checks"][1]["status"] = "BLOCKED"
        self.assertTrue(any("every required gate check to PASS" in error for error in validate("release_decision", data)))

    def test_approval_requires_at_least_one_mandatory_gate(self):
        data = self.release()
        for check in data["gate_checks"]:
            check["required"] = False
        self.assertTrue(any("at least one mandatory gate" in error for error in validate("release_decision", data)))

    def test_release_decision_requires_every_core_gate_and_marks_it_required(self):
        missing = self.release()
        missing["gate_checks"] = [
            check for check in missing["gate_checks"]
            if check["check_id"] != "visual_review"
        ]
        missing_errors = validate("release_decision", missing)
        self.assertTrue(
            any("missing required core gate checks: visual_review" in error for error in missing_errors),
            missing_errors,
        )

        optional_core = self.release()
        next(check for check in optional_core["gate_checks"]
             if check["check_id"] == "audio_video_sync")["required"] = False
        optional_errors = validate("release_decision", optional_core)
        self.assertTrue(
            any("core gate check 'audio_video_sync' must be marked required" in error
                for error in optional_errors),
            optional_errors,
        )

    def test_release_reject_requires_an_executed_failed_gate(self):
        data = self.release()
        data["decision"] = "REJECT"
        data["gate_checks"][0]["status"] = "PASS"
        data["gate_checks"][1]["status"] = "PASS"
        self.assertTrue(any("REJECT requires at least one executed failed gate" in error for error in validate("release_decision", data)))

    def test_release_reject_requires_evidence_for_failed_gate(self):
        data = self.release()
        data["decision"] = "REJECT"
        data["gate_checks"][0]["status"] = "FAIL"
        data["gate_checks"][0]["evidence_refs"] = []
        errors = validate("release_decision", data)
        self.assertTrue(
            any("gate_checks[0] FAIL requires evidence_refs" in error for error in errors),
            errors,
        )

    def test_all_release_dispositions_require_audit_metadata(self):
        blocked = self.release()
        blocked["decision"] = "BLOCKED"
        blocked["gate_checks"][0]["status"] = "BLOCKED"
        blocked.pop("decided_by")
        blocked_errors = validate("release_decision", blocked)
        self.assertTrue(
            any("decided_by" in error for error in blocked_errors),
            blocked_errors,
        )

        not_run = self.release()
        not_run["decision"] = "NOT RUN"
        for check in not_run["gate_checks"]:
            check["status"] = "NOT RUN"
        not_run.pop("decision_rationale")
        not_run_errors = validate("release_decision", not_run)
        self.assertTrue(
            any("decision_rationale" in error for error in not_run_errors),
            not_run_errors,
        )

    def test_release_decision_rejects_duplicate_candidate_and_test_refs(self):
        duplicate_asset = self.release()
        duplicate_asset["candidate_asset_refs"].append({
            "asset_id": "video-1",
            "asset_type": "edited_video",
            "version": "1.0.1",
            "sha256": "f" * 64,
        })
        asset_errors = validate("release_decision", duplicate_asset)
        self.assertTrue(
            any("candidate asset IDs must be unique" in error for error in asset_errors),
            asset_errors,
        )

        duplicate_report = self.release()
        duplicate_report["test_report_refs"].append("tests-1")
        report_errors = validate("release_decision", duplicate_report)
        self.assertTrue(
            any("test_report_refs must be unique" in error for error in report_errors),
            report_errors,
        )


if __name__ == "__main__":
    unittest.main()
