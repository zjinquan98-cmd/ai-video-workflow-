"""M07 evidence, defect and release-decision contract tests."""
from __future__ import annotations

import unittest

from tools.validate_artifact import validate


class M07ArtifactValidationTests(unittest.TestCase):
    def test_test_report_requires_status_counts_and_pass_evidence(self):
        report = {
            "project_id": "p", "report_id": "tr-1", "version": "1.0.0",
            "tested_commit": "a" * 40, "scope": "M07 contract validation",
            "environment": {"platform": "CI", "python_version": "3.12", "tool_versions": {}},
            "tests": [{
                "test_id": "T-1", "category": "unit", "objective": "Check evidence gate",
                "method": "automated_test", "expected_result": "Pass",
                "actual_result": "Pass", "status": "PASS", "evidence_refs": ["ci://run/1"],
                "defect_refs": []
            }],
            "summary": {"total": 1, "PASS": 1, "FAIL": 0, "BLOCKED": 0, "NOT RUN": 0}
        }
        self.assertEqual(validate("test_report", report), [])
        report["summary"]["PASS"] = 0
        self.assertTrue(any("summary.PASS" in e for e in validate("test_report", report)))
        report["summary"]["PASS"] = 1
        report["tests"][0]["evidence_refs"] = []
        self.assertTrue(any("PASS requires evidence_refs" in e for e in validate("test_report", report)))

    def test_defect_verified_requires_pass_retest_evidence(self):
        defect = {
            "project_id": "p", "defect_id": "D-1", "version": "1.0.0",
            "status": "VERIFIED", "severity": "HIGH", "category": "continuity",
            "title": "Identity mismatch", "description": "Character identity changes between shots.",
            "affected_refs": [{"artifact_id": "shot-2", "artifact_type": "shot", "version": "1.0.0"}],
            "reproduction_steps": ["Compare shot 1 and shot 2."],
            "evidence_refs": ["evidence/frame-2"], "resolution": "Corrected identity reference.",
            "retest": {"test_id": "RT-1", "status": "PASS", "evidence_refs": ["evidence/retest-1"]}
        }
        self.assertEqual(validate("defect_record", defect), [])
        defect["retest"]["status"] = "FAIL"
        self.assertTrue(validate("defect_record", defect))

    def test_evidence_bundle_requires_unique_ids_and_exact_commit_lineage(self):
        bundle = {
            "project_id": "p", "bundle_id": "eb-1", "version": "1.0.0",
            "tested_commit": "a" * 40, "created_at": "2026-12-11T00:00:00Z",
            "items": [{
                "evidence_id": "ev-1", "evidence_type": "test_log",
                "content_ref": "evidence/test.log", "media_type": "text/plain",
                "sha256": "b" * 64, "description": "Unit test log",
                "source_commit": "a" * 40
            }]
        }
        self.assertEqual(validate("evidence_bundle", bundle), [])
        bundle["items"][0]["source_commit"] = "c" * 40
        self.assertTrue(any("source_commit must match" in e for e in validate("evidence_bundle", bundle)))

    def test_release_approval_fails_closed_on_required_check_or_open_high_defect(self):
        release = {
            "project_id": "p", "release_id": "rel-1", "version": "1.0.0",
            "candidate_asset_refs": [{
                "asset_id": "video-1", "asset_type": "edited_video",
                "version": "1.0.0", "sha256": "d" * 64
            }],
            "evidence_bundle_ref": "eb-1", "test_report_refs": ["tr-1"],
            "gate_checks": [{
                "check_id": "visual_review", "required": True, "status": "PASS",
                "summary": "All reviewed frames passed.", "evidence_refs": ["visual-review-1"]
            }],
            "defect_dispositions": [], "decision": "APPROVE",
            "decision_rationale": "All required gates passed.",
            "decided_by": "release-owner", "decided_at": "2026-12-11T00:00:00Z"
        }
        self.assertEqual(validate("release_decision", release), [])
        release["gate_checks"][0]["status"] = "BLOCKED"
        self.assertTrue(any("every required gate check to PASS" in e for e in validate("release_decision", release)))
        release["gate_checks"][0]["status"] = "PASS"
        release["defect_dispositions"] = [{"defect_id": "D-1", "severity": "CRITICAL", "disposition": "OPEN"}]
        self.assertTrue(any("unresolved Critical/High" in e for e in validate("release_decision", release)))

