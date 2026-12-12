"""Cross-artifact M07 release evidence graph tests."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from tools.m07_bundle_validator import validate_m07_bundle


class M07BundleValidatorTests(unittest.TestCase):
    def setUp(self):
        self.test_report = {
            "project_id": "p", "report_id": "tests-1", "version": "1.0.0",
            "tested_commit": "a" * 40, "scope": "Release candidate acceptance",
            "environment": {"platform": "linux", "python_version": "3.12", "tool_versions": {"ffmpeg": "7.0"}},
            "tests": [{
                "test_id": "schema-1", "category": "schema_validation", "objective": "Validate contracts.",
                "method": "automated_test", "expected_result": "All schemas valid.", "actual_result": "All schemas valid.",
                "status": "PASS", "executed_at": "2026-12-11T02:00:00Z",
                "evidence_refs": ["logs/ci.txt"], "defect_refs": ["defect-1"]
            }],
            "summary": {"total": 1, "PASS": 1, "FAIL": 0, "BLOCKED": 0, "NOT RUN": 0}
        }
        self.defect = {
            "project_id": "p", "defect_id": "defect-1", "version": "1.0.0",
            "status": "ACCEPTED_RISK", "severity": "HIGH", "category": "continuity",
            "title": "Minor prop continuity deviation", "description": "A handoff is implied but not fully visible.",
            "expected_behavior": "The transfer should be visible or formally accepted.",
            "actual_behavior": "The transfer is partially occluded.",
            "affected_refs": [{"artifact_id": "shot-2", "artifact_type": "edited_video", "version": "1.0.0"}],
            "reproduction_steps": ["Review shot 2 around the handoff."],
            "evidence_refs": ["frames/shot-1-end.png", "frames/shot-2-start.png"],
            "risk_acceptance": {"approval_id": "approval-1", "approver": "producer", "rationale": "Accepted minor visual deviation.", "approved_at": "2026-12-11T02:00:00Z"}
        }
        self.evidence_bundle = {
            "project_id": "p", "bundle_id": "bundle-1", "version": "1.0.0",
            "tested_commit": "a" * 40, "created_at": "2026-12-11T02:00:00Z",
            "items": [
                {"evidence_id": "ci-1", "evidence_type": "workflow_run", "content_ref": "logs/ci.txt",
                 "media_type": "text/plain", "sha256": "b" * 64, "description": "CI log.",
                 "source_commit": "a" * 40, "related_test_ids": ["schema-1"]},
                {"evidence_id": "frame-a", "evidence_type": "media_frame", "content_ref": "frames/shot-1-end.png",
                 "media_type": "image/png", "sha256": "c" * 64, "description": "Shot 1 end frame.",
                 "source_commit": "d" * 40, "source_asset_id": "video-1", "related_defect_ids": ["defect-1"]},
                {"evidence_id": "frame-b", "evidence_type": "media_frame", "content_ref": "frames/shot-2-start.png",
                 "media_type": "image/png", "sha256": "d" * 64, "description": "Shot 2 start frame.",
                 "source_commit": "d" * 40, "source_asset_id": "video-1", "related_defect_ids": ["defect-1"]},
                {"evidence_id": "gate-ci", "evidence_type": "test_log", "content_ref": "ci/contracts.txt",
                 "media_type": "text/plain", "sha256": "f" * 64, "description": "Contract test log.",
                 "source_commit": "a" * 40},
                {"evidence_id": "review", "evidence_type": "inspection_note", "content_ref": "review/media-review.json",
                 "media_type": "application/json", "sha256": "1" * 64, "description": "Media review notes.",
                 "source_commit": "d" * 40, "source_asset_id": "video-1"},
                {"evidence_id": "sync-report", "evidence_type": "measurement_report", "content_ref": "reports/sync.json",
                 "media_type": "application/json", "sha256": "2" * 64, "description": "Measured A/V sync report.",
                 "source_commit": "d" * 40, "source_asset_id": "video-1"},
                {"evidence_id": "qc-report", "evidence_type": "measurement_report", "content_ref": "reports/technical-qc.json",
                 "media_type": "application/json", "sha256": "3" * 64, "description": "Measured technical QC report.",
                 "source_commit": "d" * 40, "source_asset_id": "video-1"},
                {"evidence_id": "video", "evidence_type": "video", "content_ref": "exports/video-1.mp4",
                 "media_type": "video/mp4", "sha256": "e" * 64, "description": "Candidate video bytes.",
                 "source_commit": "d" * 40, "source_asset_id": "video-1"},
                {"evidence_id": "approval-1", "evidence_type": "risk_acceptance", "content_ref": "approvals/approval-1.json",
                 "media_type": "application/json", "sha256": "9" * 64, "description": "Formal accepted-risk approval.",
                 "source_commit": "d" * 40}
            ]
        }
        self.release = {
            "project_id": "p", "release_id": "release-1", "version": "1.0.0",
            "candidate_asset_refs": [{"asset_id": "video-1", "asset_type": "edited_video", "version": "1.0.0", "sha256": "e" * 64}],
            "evidence_bundle_ref": "bundle-1", "test_report_refs": ["tests-1"],
            "gate_checks": [
                {"check_id": "source_media_identity", "required": True, "status": "PASS", "summary": "Source media identity verified.", "evidence_refs": ["exports/video-1.mp4"]},
                {"check_id": "structured_continuity", "required": True, "status": "PASS", "summary": "Structured continuity verified.", "evidence_refs": ["frames/shot-1-end.png", "frames/shot-2-start.png"]},
                {"check_id": "visual_review", "required": True, "status": "PASS", "summary": "Visual review completed.", "evidence_refs": ["review/media-review.json"]},
                {"check_id": "audio_video_sync", "required": True, "status": "PASS", "summary": "Audio/video sync verified.", "evidence_refs": ["reports/sync.json"]},
                {"check_id": "technical_media_qc", "required": True, "status": "PASS", "summary": "Technical media QC verified.", "evidence_refs": ["reports/technical-qc.json"]},
                {"check_id": "contracts", "required": False, "status": "PASS", "summary": "Additional contract checks passed.", "evidence_refs": ["ci/contracts.txt"]}
            ],
            "defect_dispositions": [{"defect_id": "defect-1", "severity": "HIGH", "disposition": "ACCEPTED_RISK", "approval_ref": "approval-1"}],
            "decision": "APPROVE", "decision_rationale": "All mandatory gates passed and the documented exception is approved.",
            "decided_by": "release-owner", "decided_at": "2026-12-11T02:00:00Z"
        }

    def run_bundle(self, root=None):
        return validate_m07_bundle(
            self.test_report, self.evidence_bundle, self.release, [self.defect], root
        )

    def populate_evidence_root(self, root):
        video_item = next(
            item for item in self.evidence_bundle["items"]
            if item["evidence_type"] == "video"
        )
        video_path = root / video_item["content_ref"]
        video_path.parent.mkdir(parents=True, exist_ok=True)
        video_path.write_bytes(b"candidate-video-fixture")
        video_item["sha256"] = hashlib.sha256(video_path.read_bytes()).hexdigest()
        self.release["candidate_asset_refs"][0]["sha256"] = video_item["sha256"]

        for index, item in enumerate(self.evidence_bundle["items"]):
            if item is video_item:
                continue
            path = root / item["content_ref"]
            path.parent.mkdir(parents=True, exist_ok=True)
            if item["evidence_type"] == "measurement_report":
                payload = json.dumps({
                    "project_id": self.evidence_bundle["project_id"],
                    "video_asset_id": "video-1",
                    "video_sha256": video_item["sha256"],
                }).encode("utf-8")
            elif item["evidence_type"] == "inspection_note" and item["media_type"] == "application/json":
                payload = json.dumps({
                    "project_id": self.evidence_bundle["project_id"],
                    "video_asset_id": "video-1",
                    "video_sha256": video_item["sha256"],
                }).encode("utf-8")
            elif item["evidence_type"] == "risk_acceptance":
                payload = json.dumps({
                    "project_id": self.evidence_bundle["project_id"],
                    "defect_id": self.defect["defect_id"],
                    **self.defect["risk_acceptance"],
                }).encode("utf-8")
            else:
                payload = f"evidence-{index}".encode("utf-8")
            path.write_bytes(payload)
            item["sha256"] = hashlib.sha256(payload).hexdigest()

    def test_valid_cross_artifact_release_bundle_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            self.assertEqual(self.run_bundle(root), [])

    def test_accepted_risk_expiry_must_match_approval_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            self.defect["risk_acceptance"]["expiry"] = "2027-01-01T00:00:00Z"
            errors = self.run_bundle(root)
            self.assertTrue(any(
                "accepted-risk approval evidence expiry does not match defect risk_acceptance" in error
                for error in errors
            ), errors)

    def test_accepted_risk_approval_requires_evidence_root(self):
        self.release["decision"] = "BLOCKED"
        for check in self.release["gate_checks"]:
            check["evidence_refs"] = []
            check["status"] = "NOT RUN"
        errors = self.run_bundle()
        self.assertTrue(any(
            "accepted-risk approval evidence requires evidence_root" in error
            for error in errors
        ), errors)

    def test_release_evidence_requires_root_for_byte_verification(self):
        errors = self.run_bundle()
        self.assertTrue(any(
            "release decisions with evidence_refs require evidence_root" in error
            for error in errors
        ), errors)

        self.release["decision"] = "REJECT"
        self.release["gate_checks"][0]["status"] = "FAIL"
        reject_errors = self.run_bundle()
        self.assertTrue(any(
            "release decisions with evidence_refs require evidence_root" in error
            for error in reject_errors
        ), reject_errors)

    def test_bundle_rejects_project_mismatch(self):
        self.defect["project_id"] = "other-project"
        self.assertTrue(any("share one project_id" in error for error in self.run_bundle()))

    def test_release_decision_requires_an_edited_video_candidate(self):
        self.release["candidate_asset_refs"][0]["asset_type"] = "audio_mix"
        errors = self.run_bundle()
        self.assertTrue(any(
            "asset_type must be edited_video" in error
            for error in errors
        ), errors)

    def test_test_report_commit_comparison_is_case_insensitive(self):
        self.test_report["tested_commit"] = "A" * 40
        self.assertFalse(any(
            "test report tested_commit must match evidence bundle tested_commit" in error
            for error in self.run_bundle()
        ))

    def test_test_report_commit_mismatch_is_rejected(self):
        self.test_report["tested_commit"] = "f" * 40
        self.assertTrue(any(
            "test report tested_commit must match evidence bundle tested_commit" in error
            for error in self.run_bundle()
        ))

    def test_automated_test_requires_code_execution_evidence_type(self):
        self.test_report["tests"][0]["evidence_refs"] = ["review/media-review.json"]
        self.assertTrue(any(
            "requires at least one test_log, workflow_run, or schema_validation evidence item" in error
            for error in self.run_bundle()
        ))

    def test_automated_test_execution_evidence_must_match_tested_commit(self):
        self.evidence_bundle["items"][0]["source_commit"] = "f" * 40
        self.assertTrue(any(
            "items[0].source_commit must match the bundle tested_commit for code-execution evidence" in error
            for error in self.run_bundle()
        ))

    def test_automated_test_execution_commit_comparison_is_case_insensitive(self):
        self.evidence_bundle["items"][0]["source_commit"] = "A" * 40
        self.assertFalse(any(
            "source_commit must match the bundle tested_commit" in error
            for error in self.run_bundle()
        ))

    def test_required_media_gates_reject_generic_ci_log_as_evidence(self):
        for check_id in ("audio_video_sync", "technical_media_qc"):
            with self.subTest(check_id=check_id):
                check = next(item for item in self.release["gate_checks"] if item["check_id"] == check_id)
                original = list(check["evidence_refs"])
                check["evidence_refs"] = ["logs/ci.txt"]
                errors = self.run_bundle()
                self.assertTrue(any(
                    f"required release gate {check_id} needs evidence_type" in error
                    for error in errors
                ))
                check["evidence_refs"] = original

    def test_structured_continuity_requires_typed_continuity_evidence(self):
        item = {
            "evidence_id": "continuity-sequence",
            "evidence_type": "continuity_sequence",
            "content_ref": "inputs/continuity-sequence.json",
            "media_type": "application/json",
            "sha256": "f" * 64,
            "description": "Structured continuity sequence.",
            "source_commit": "d" * 40,
            "source_asset_id": "video-1",
        }
        self.evidence_bundle["items"].append(item)
        check = next(
            gate for gate in self.release["gate_checks"]
            if gate["check_id"] == "structured_continuity"
        )
        check["evidence_refs"] = ["inputs/continuity-sequence.json"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            self.assertEqual(self.run_bundle(root), [])

            item["evidence_type"] = "other"
            errors = self.run_bundle(root)
        self.assertTrue(any(
            "required release gate structured_continuity needs evidence_type" in error
            for error in errors
        ))

    def test_required_media_gates_must_bind_evidence_to_candidate_video(self):
        gate_evidence = {
            "source_media_identity": "video",
            "structured_continuity": "frame-a",
            "visual_review": "review",
            "audio_video_sync": "sync-report",
            "technical_media_qc": "qc-report",
        }
        for check_id, evidence_id in gate_evidence.items():
            with self.subTest(check_id=check_id):
                check = next(
                    gate for gate in self.release["gate_checks"]
                    if gate["check_id"] == check_id
                )
                refs = set(check["evidence_refs"])
                items = [
                    evidence for evidence in self.evidence_bundle["items"]
                    if evidence["evidence_id"] in refs or evidence["content_ref"] in refs
                ]
                self.assertTrue(items)
                originals = [item.get("source_asset_id") for item in items]
                for item in items:
                    item["source_asset_id"] = "unrelated-video"
                errors = self.run_bundle()
                self.assertTrue(any(
                    f"required release gate {check_id} needs evidence bound to" in error
                    for error in errors
                ), errors)
                for item, original in zip(items, originals):
                    if original is None:
                        item.pop("source_asset_id", None)
                    else:
                        item["source_asset_id"] = original

    def test_provider_output_acceptance_requires_typed_candidate_video_evidence(self):
        item = {
            "evidence_id": "provider-report",
            "evidence_type": "measurement_report",
            "content_ref": "reports/provider-acceptance.json",
            "media_type": "application/json",
            "sha256": "4" * 64,
            "description": "Provider output acceptance report.",
            "source_commit": "d" * 40,
            "source_asset_id": "video-1",
        }
        self.evidence_bundle["items"].append(item)
        self.release["gate_checks"].append({
            "check_id": "provider_output_acceptance",
            "required": True,
            "status": "PASS",
            "summary": "Provider output is bound to the candidate.",
            "evidence_refs": ["reports/provider-acceptance.json"],
        })
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            self.assertEqual(self.run_bundle(root), [])

            item["evidence_type"] = "other"
            errors = self.run_bundle(root)
            self.assertTrue(any(
                "required release gate provider_output_acceptance needs evidence_type" in error
                for error in errors
            ), errors)

            item["evidence_type"] = "measurement_report"
            item["source_asset_id"] = "different-video"
            errors = self.run_bundle(root)
        self.assertTrue(any(
            "required release gate provider_output_acceptance needs evidence bound to a candidate edited_video" in error
            for error in errors
        ), errors)

    def test_measurement_report_with_non_json_media_type_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            sync_item = next(
                item for item in self.evidence_bundle["items"]
                if item["evidence_id"] == "sync-report"
            )
            sync_item["media_type"] = "text/plain"
            errors = self.run_bundle(root)
        self.assertTrue(any(
            "must be application/json" in error
            and "sync-report" in error
            for error in errors
        ), errors)

    def test_oversized_json_evidence_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            review_item = next(
                item for item in self.evidence_bundle["items"]
                if item["evidence_id"] == "review"
            )
            review_path = root / review_item["content_ref"]
            payload = b" " * (1024 * 1024 + 1)
            review_path.write_bytes(payload)
            review_item["sha256"] = hashlib.sha256(payload).hexdigest()
            errors = self.run_bundle(root)
        self.assertTrue(any(
            "exceeds 1048576 byte limit" in error
            and "review/media-review.json" in error
            for error in errors
        ), errors)

    def test_provider_output_acceptance_measurement_must_match_candidate_hash(self):
        item = {
            "evidence_id": "provider-report",
            "evidence_type": "measurement_report",
            "content_ref": "reports/provider-acceptance.json",
            "media_type": "application/json",
            "sha256": "4" * 64,
            "description": "Provider output acceptance report.",
            "source_commit": "d" * 40,
            "source_asset_id": "video-1",
        }
        self.evidence_bundle["items"].append(item)
        self.release["gate_checks"].append({
            "check_id": "provider_output_acceptance",
            "required": True,
            "status": "PASS",
            "summary": "Provider output is bound to the candidate.",
            "evidence_refs": ["reports/provider-acceptance.json"],
        })
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            report_path = root / item["content_ref"]
            payload = json.loads(report_path.read_text(encoding="utf-8"))
            payload["video_sha256"] = "0" * 64
            raw = json.dumps(payload).encode("utf-8")
            report_path.write_bytes(raw)
            item["sha256"] = hashlib.sha256(raw).hexdigest()
            errors = self.run_bundle(root)
        self.assertTrue(any(
            "release gate provider_output_acceptance evidence provider-report video_sha256 does not match the candidate edited_video" in error
            for error in errors
        ), errors)

    def test_source_identity_gate_must_reference_exact_candidate_video_bytes(self):
        original_video = next(
            item for item in self.evidence_bundle["items"]
            if item["evidence_id"] == "video"
        )
        wrong_video = dict(original_video)
        wrong_video.update({
            "evidence_id": "wrong-video",
            "content_ref": "exports/wrong-video.mp4",
            "sha256": "f" * 64,
            "description": "Different video bytes with a reused asset identity.",
        })
        self.evidence_bundle["items"].append(wrong_video)
        check = next(
            gate for gate in self.release["gate_checks"]
            if gate["check_id"] == "source_media_identity"
        )
        check["evidence_refs"] = ["exports/wrong-video.mp4"]
        errors = self.run_bundle()
        self.assertTrue(any(
            "source_media_identity must reference the exact candidate edited_video bytes" in error
            for error in errors
        ), errors)

    def test_visual_json_evidence_must_bind_exact_video_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            item = next(item for item in self.evidence_bundle["items"] if item["evidence_id"] == "review")
            path = root / item["content_ref"]
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload.pop("video_sha256")
            raw = json.dumps(payload).encode("utf-8")
            path.write_bytes(raw)
            item["sha256"] = hashlib.sha256(raw).hexdigest()
            errors = self.run_bundle(root)
            self.assertTrue(any(
                "evidence review must declare video_sha256" in error
                for error in errors
            ), errors)

    def test_media_measurement_payload_must_match_candidate_video_identity(self):
        cases = (
            ("audio_video_sync", "sync-report", "video_asset_id", "unrelated-video"),
            ("audio_video_sync", "sync-report", "video_sha256", "f" * 64),
            ("audio_video_sync", "sync-report", "project_id", "other-project"),
            ("technical_media_qc", "qc-report", "video_asset_id", "unrelated-video"),
            ("technical_media_qc", "qc-report", "video_sha256", "f" * 64),
            ("visual_review", "review", "video_asset_id", "unrelated-video"),
            ("visual_review", "review", "video_sha256", "f" * 64),
        )
        for check_id, evidence_id, field, wrong_value in cases:
            with self.subTest(check_id=check_id, field=field):
                self.setUp()
                with tempfile.TemporaryDirectory() as directory:
                    root = Path(directory)
                    self.populate_evidence_root(root)
                    item = next(
                        evidence for evidence in self.evidence_bundle["items"]
                        if evidence["evidence_id"] == evidence_id
                    )
                    path = root / item["content_ref"]
                    payload = json.loads(path.read_text(encoding="utf-8"))
                    payload[field] = wrong_value
                    path.write_text(json.dumps(payload), encoding="utf-8")
                    item["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                    errors = self.run_bundle(root)
                    expected = (
                        "project_id does not match the evidence bundle"
                        if field == "project_id"
                        else (
                            "video_asset_id does not match its candidate edited_video"
                            if field == "video_asset_id"
                            else "video_sha256 does not match the candidate edited_video"
                        )
                    )
                    self.assertTrue(any(expected in error for error in errors), errors)

    def test_release_decision_rejects_unprovided_test_report_reference(self):
        self.release["test_report_refs"].append("tests-unprovided")
        self.assertTrue(any(
            "test_report_refs must identify exactly the supplied test report" in error
            for error in self.run_bundle()
        ))

    def test_evidence_related_test_must_reciprocate_test_evidence_ref(self):
        self.test_report["tests"][0]["evidence_refs"] = ["ci/contracts.txt"]
        self.assertTrue(any(
            "related_test_ids entry 'schema-1' must be reciprocated" in error
            for error in self.run_bundle()
        ))

    def test_evidence_related_defect_must_reciprocate_defect_evidence_ref(self):
        self.defect["evidence_refs"] = ["frames/shot-2-start.png"]
        self.assertTrue(any(
            "related_defect_ids entry 'defect-1' must be reciprocated" in error
            for error in self.run_bundle()
        ))

    def test_test_evidence_reference_requires_reciprocal_related_test_id(self):
        self.evidence_bundle["items"][0]["related_test_ids"] = []
        errors = self.run_bundle()
        self.assertTrue(any(
            "test schema-1 evidence reference 'logs/ci.txt' must be reciprocated by evidence related_test_ids" in error
            for error in errors
        ), errors)

    def test_defect_evidence_reference_requires_reciprocal_related_defect_id(self):
        frame = next(
            item for item in self.evidence_bundle["items"]
            if item["content_ref"] == "frames/shot-1-end.png"
        )
        frame["related_defect_ids"] = []
        errors = self.run_bundle()
        self.assertTrue(any(
            "defect defect-1 evidence reference 'frames/shot-1-end.png' must be reciprocated by evidence related_defect_ids" in error
            for error in errors
        ), errors)

    def test_defect_retest_must_reference_a_supplied_test(self):
        self.defect["retest"] = {
            "test_id": "unprovided-retest", "status": "PASS",
            "evidence_refs": ["logs/ci.txt"],
        }
        self.assertTrue(any(
            "retest references unknown test ID 'unprovided-retest'" in error
            for error in self.run_bundle()
        ))

    def test_defect_retest_test_must_reference_the_defect(self):
        self.defect["retest"] = {
            "test_id": "schema-1", "status": "PASS",
            "evidence_refs": ["logs/ci.txt"],
        }
        self.test_report["tests"][0]["defect_refs"] = []
        self.assertTrue(any(
            "must reference the defect in test_report.defect_refs" in error
            for error in self.run_bundle()
        ))

    def test_defect_retest_evidence_must_be_attached_to_retest_test(self):
        self.defect["retest"] = {
            "test_id": "schema-1", "status": "PASS",
            "evidence_refs": ["frames/shot-1-end.png"],
        }
        self.assertTrue(any(
            "retest evidence must be attached to test 'schema-1'" in error
            for error in self.run_bundle()
        ))

    def test_defect_retest_status_must_match_test_report(self):
        self.defect["retest"] = {
            "test_id": "schema-1", "status": "PASS",
            "evidence_refs": ["logs/ci.txt"],
        }
        self.test_report["tests"][0]["status"] = "FAIL"
        self.test_report["tests"][0]["actual_result"] = "A contract assertion failed."
        self.test_report["summary"] = {
            "total": 1, "PASS": 0, "FAIL": 1, "BLOCKED": 0, "NOT RUN": 0,
        }
        self.assertTrue(any(
            "retest status PASS does not match test report status FAIL" in error
            for error in self.run_bundle()
        ))

    def test_bundle_rejects_missing_evidence_reference(self):
        self.release["gate_checks"][0]["evidence_refs"] = ["missing/ci.txt"]
        self.assertTrue(any("absent from the supplied evidence bundle" in error for error in self.run_bundle()))

    def test_release_defect_disposition_severity_must_match_defect_record(self):
        self.release["defect_dispositions"][0]["severity"] = "LOW"
        self.assertTrue(any(
            "release disposition severity LOW does not match defect record severity HIGH" in error
            for error in self.run_bundle()
        ))

    def test_accepted_risk_disposition_requires_evidence_backed_approval(self):
        approval_item = next(
            item for item in self.evidence_bundle["items"]
            if item["evidence_id"] == "approval-1"
        )
        self.evidence_bundle["items"].remove(approval_item)
        missing_errors = self.run_bundle()
        self.assertTrue(any(
            "accepted-risk approval_ref must identify an evidence bundle item" in error
            for error in missing_errors
        ), missing_errors)

        self.evidence_bundle["items"].append(approval_item)
        approval_item["evidence_type"] = "inspection_note"
        wrong_type_errors = self.run_bundle()
        self.assertTrue(any(
            "accepted-risk approval evidence must use evidence_type risk_acceptance" in error
            for error in wrong_type_errors
        ), wrong_type_errors)

    def test_accepted_risk_evidence_payload_must_match_defect_record(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            item = next(
                evidence for evidence in self.evidence_bundle["items"]
                if evidence["evidence_id"] == "approval-1"
            )
            path = root / item["content_ref"]
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["approver"] = "unrelated-approver"
            path.write_text(json.dumps(payload), encoding="utf-8")
            item["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            errors = self.run_bundle(root)
            self.assertTrue(any(
                "accepted-risk approval evidence approver does not match defect risk_acceptance" in error
                for error in errors
            ), errors)

    def test_accepted_risk_approval_payload_must_match_exact_defect(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            item = next(
                evidence for evidence in self.evidence_bundle["items"]
                if evidence["evidence_id"] == "approval-1"
            )
            path = root / item["content_ref"]
            payload = json.loads(path.read_text(encoding="utf-8"))
            payload["defect_id"] = "unrelated-defect"
            path.write_text(json.dumps(payload), encoding="utf-8")
            item["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            errors = self.run_bundle(root)
            self.assertTrue(any(
                "accepted-risk approval evidence defect_id does not match" in error
                for error in errors
            ), errors)

    def test_approval_payload_is_parsed_from_the_same_bytes_that_were_hashed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            approval_item = next(
                item for item in self.evidence_bundle["items"]
                if item["evidence_type"] == "risk_acceptance"
            )
            approval_path = root / approval_item["content_ref"]
            original_read_text = Path.read_text

            def tampered_read_text(path, *args, **kwargs):
                if path == approval_path:
                    payload = json.loads(original_read_text(path, *args, **kwargs))
                    payload["approver"] = "concurrent-tamper"
                    return json.dumps(payload)
                return original_read_text(path, *args, **kwargs)

            with mock.patch.object(Path, "read_text", tampered_read_text):
                errors = self.run_bundle(root)
            self.assertEqual(errors, [])

    def test_accepted_risk_approval_must_precede_release_decision(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            self.release["decided_at"] = "2026-12-10T23:59:59Z"
            errors = self.run_bundle(root)
            self.assertTrue(any(
                "accepted-risk approval must not postdate the release decision" in error
                for error in errors
            ), errors)

    def test_accepted_risk_approval_must_not_be_expired_at_release_decision(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.defect["risk_acceptance"]["expiry"] = "2026-12-11T01:59:59Z"
            self.populate_evidence_root(root)
            errors = self.run_bundle(root)
            self.assertTrue(any(
                "accepted-risk approval was expired at the release decision time" in error
                for error in errors
            ), errors)

    def test_accepted_risk_disposition_requires_accepted_risk_defect_status(self):
        self.defect["status"] = "OPEN"
        self.assertTrue(any(
            "cannot have ACCEPTED_RISK release disposition unless its defect record status is ACCEPTED_RISK" in error
            for error in self.run_bundle()
        ))

    def test_bundle_rejects_defect_disposition_that_hides_open_defect(self):
        self.release["defect_dispositions"][0]["disposition"] = "RESOLVED"
        self.assertTrue(any("must retain ACCEPTED_RISK" in error for error in self.run_bundle()))

    def test_approval_rejects_blocked_test_report(self):
        self.test_report["tests"][0]["status"] = "BLOCKED"
        self.test_report["tests"][0]["actual_result"] = "Required media was unavailable."
        self.test_report["tests"][0]["blocker"] = "No rendered media."
        self.test_report["tests"][0].pop("executed_at")
        self.test_report["summary"] = {"total": 1, "PASS": 0, "FAIL": 0, "BLOCKED": 1, "NOT RUN": 0}
        self.assertTrue(any("every test in the supplied test report to PASS" in error for error in self.run_bundle()))

    def test_approval_rejects_required_gate_not_pass(self):
        self.release["gate_checks"][0]["status"] = "REVIEW_REQUIRED"
        self.assertTrue(any(
            "APPROVE requires every required gate check to PASS" in error
            for error in self.run_bundle()
        ))

    def test_approval_allows_non_required_gate_review(self):
        optional_gate = next(
            item for item in self.release["gate_checks"]
            if item["check_id"] == "contracts"
        )
        optional_gate["required"] = False
        optional_gate["status"] = "REVIEW_REQUIRED"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            self.assertEqual(self.run_bundle(root), [])

    def test_test_report_rejects_executed_fail_without_timestamp_or_evidence(self):
        from tools.validate_artifact import validate
        test = self.test_report["tests"][0]
        test["status"] = "FAIL"
        test["actual_result"] = "Observed incorrect behavior."
        test["evidence_refs"] = []
        test.pop("executed_at")
        self.test_report["summary"] = {
            "total": 1, "PASS": 0, "FAIL": 1, "BLOCKED": 0, "NOT RUN": 0
        }
        errors = validate("test_report", self.test_report)
        self.assertTrue(any("executed FAIL requires executed_at" in error for error in errors))
        self.assertTrue(any("executed FAIL requires evidence_refs" in error for error in errors))

    def test_verified_defect_requires_documented_resolution(self):
        from tools.validate_artifact import validate
        self.defect["status"] = "VERIFIED"
        self.defect["retest"] = {"status": "PASS", "evidence_refs": ["logs/ci.txt"]}
        errors = validate("defect_record", self.defect)
        self.assertTrue(any("resolution" in error for error in errors))

    def test_candidate_asset_rejects_unsupported_asset_type(self):
        self.release["candidate_asset_refs"][0]["asset_type"] = "untyped_payload"
        self.assertTrue(any(
            "unsupported asset_type 'untyped_payload'" in error
            for error in self.run_bundle()
        ))

    def test_release_decision_rejects_duplicate_gate_and_defect_ids(self):
        from copy import deepcopy
        from tools.validate_artifact import validate
        self.release["gate_checks"].append(deepcopy(self.release["gate_checks"][0]))
        self.release["defect_dispositions"].append(deepcopy(self.release["defect_dispositions"][0]))
        errors = validate("release_decision", self.release)
        self.assertTrue(any("gate check IDs must be unique" in error for error in errors))
        self.assertTrue(any("defect disposition IDs must be unique" in error for error in errors))

    def test_release_decision_rejects_pass_gate_without_evidence(self):
        from tools.validate_artifact import validate
        self.release["gate_checks"][0]["evidence_refs"] = []
        errors = validate("release_decision", self.release)
        self.assertTrue(any("gate_checks[0] PASS requires evidence_refs" in error for error in errors))

    def test_evidence_root_rejects_internal_symlink_even_when_target_is_inside_root(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for index, item in enumerate(self.evidence_bundle["items"]):
                path = root / item["content_ref"]
                path.parent.mkdir(parents=True, exist_ok=True)
                payload = b"same-bytes" if index in (0, 1) else f"evidence-{index}".encode()
                path.write_bytes(payload)
                item["sha256"] = hashlib.sha256(payload).hexdigest()
            self.release["candidate_asset_refs"][0]["sha256"] = next(
                item["sha256"] for item in self.evidence_bundle["items"] if item["evidence_type"] == "video"
            )
            link = root / "logs" / "ci.txt"
            link.unlink()
            link.symlink_to(root / "frames" / "shot-1-end.png")
            errors = self.run_bundle(root)
            self.assertTrue(any(
                "content_ref traverses a symbolic link" in error for error in errors
            ))

    def test_evidence_root_rejects_root_directory_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            actual_root = base / "actual-evidence"
            actual_root.mkdir()
            for index, item in enumerate(self.evidence_bundle["items"]):
                path = actual_root / item["content_ref"]
                path.parent.mkdir(parents=True, exist_ok=True)
                payload = f"evidence-{index}".encode()
                path.write_bytes(payload)
                item["sha256"] = hashlib.sha256(payload).hexdigest()
            self.release["candidate_asset_refs"][0]["sha256"] = next(
                item["sha256"] for item in self.evidence_bundle["items"] if item["evidence_type"] == "video"
            )
            alias = base / "evidence-alias"
            alias.symlink_to(actual_root, target_is_directory=True)
            errors = self.run_bundle(alias)
            self.assertTrue(any(
                "evidence root must not be a symbolic link" in error for error in errors
            ))

    def test_evidence_root_rejects_symlinked_ancestor(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            actual_parent = base / "actual-parent"
            actual_root = actual_parent / "evidence"
            actual_root.mkdir(parents=True)
            self.populate_evidence_root(actual_root)
            alias_parent = base / "evidence-parent-alias"
            alias_parent.symlink_to(actual_parent, target_is_directory=True)
            errors = self.run_bundle(alias_parent / "evidence")
            self.assertTrue(any(
                "evidence root must not be a symbolic link" in error for error in errors
            ), errors)

    def test_evidence_root_rejects_parent_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            actual_root = base / "actual-evidence"
            actual_root.mkdir()
            self.populate_evidence_root(actual_root)
            supplied_root = base / "unused" / ".." / "actual-evidence"
            errors = self.run_bundle(supplied_root)
            self.assertTrue(any(
                "evidence root must not contain parent traversal" in error for error in errors
            ), errors)

    def test_evidence_path_replacement_during_hashing_fails_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            approval_item = next(
                item for item in self.evidence_bundle["items"]
                if item["evidence_type"] == "risk_acceptance"
            )
            approval_path = root / approval_item["content_ref"]
            replacement = root / "replacement-approval.json"
            replacement.write_text('{"approver":"attacker"}', encoding="utf-8")
            original_read = os.read
            original_fstat = os.fstat
            original_stat = approval_path.stat()
            replaced = False

            def read_after_replacement(fd, size):
                nonlocal replaced
                opened = original_fstat(fd)
                if (
                    not replaced
                    and opened.st_dev == original_stat.st_dev
                    and opened.st_ino == original_stat.st_ino
                ):
                    # Replacing the directory entry changes inode ctime on POSIX.
                    # The validator must reject this metadata change rather than
                    # accept evidence whose stable-read check no longer holds.
                    os.replace(replacement, approval_path)
                    replaced = True
                return original_read(fd, size)

            with mock.patch(
                "tools.evidence_snapshot.os.read",
                side_effect=read_after_replacement,
            ):
                errors = self.run_bundle(root)
            self.assertTrue(replaced, "the path replacement must occur after the FD is opened")
            self.assertTrue(any(
                "evidence file changed while being hashed" in error
                for error in errors
            ), errors)
            self.assertIn('"attacker"', approval_path.read_text(encoding="utf-8"))

    def test_evidence_root_directory_descriptor_survives_root_path_replacement(self):
        from tools import evidence_snapshot

        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / "evidence"
            root.mkdir()
            self.populate_evidence_root(root)
            moved_root = base / "evidence-original"
            external_root = base / "external"
            external_root.mkdir()
            self.populate_evidence_root(external_root)
            original_open = evidence_snapshot.open_directory_nofollow

            def open_then_replace(candidate):
                fd = original_open(candidate)
                if Path(candidate) == root:
                    os.rename(root, moved_root)
                    root.symlink_to(external_root, target_is_directory=True)
                return fd

            with mock.patch(
                "tools.m07_bundle_validator.open_directory_nofollow",
                side_effect=open_then_replace,
            ):
                errors = self.run_bundle(root)
            self.assertEqual(errors, [], errors)

    def test_evidence_root_rehashes_actual_bytes_for_release_decision(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.populate_evidence_root(root)
            self.assertEqual(self.run_bundle(root), [])
            (root / "logs" / "ci.txt").write_bytes(b"tampered")
            self.assertTrue(any("SHA-256 does not match" in error for error in self.run_bundle(root)))


    def test_evidence_ids_cannot_collide_with_other_content_refs(self):
        self.evidence_bundle["items"][0]["evidence_id"] = self.evidence_bundle["items"][1]["content_ref"]
        errors = self.run_bundle()
        self.assertTrue(any(
            "evidence_id values must not collide with evidence content_ref values" in error
            for error in errors
        ), errors)


    def test_required_media_gates_must_cover_every_candidate_video(self):
        from copy import deepcopy

        second_video_sha = "a" * 64
        self.release["candidate_asset_refs"].append({
            "asset_id": "video-2", "asset_type": "edited_video",
            "version": "1.0.0", "sha256": second_video_sha,
        })
        video_evidence = deepcopy(next(
            item for item in self.evidence_bundle["items"]
            if item["evidence_type"] == "video"
        ))
        video_evidence.update({
            "evidence_id": "video-2",
            "content_ref": "exports/video-2.mp4",
            "sha256": second_video_sha,
            "source_asset_id": "video-2",
        })
        self.evidence_bundle["items"].append(video_evidence)

        for gate in self.release["gate_checks"]:
            if gate["check_id"] in {"audio_video_sync", "contracts"}:
                continue
            original_ref = gate["evidence_refs"][0]
            original = next(
                item for item in self.evidence_bundle["items"]
                if item["content_ref"] == original_ref
            )
            clone = deepcopy(original)
            clone["evidence_id"] = f"{original['evidence_id']}-video-2"
            clone["content_ref"] = f"video-2/{original['content_ref'].split('/')[-1]}"
            clone["source_asset_id"] = "video-2"
            if clone["evidence_type"] == "video":
                clone["sha256"] = second_video_sha
            self.evidence_bundle["items"].append(clone)
            gate["evidence_refs"].append(clone["content_ref"])

        errors = self.run_bundle()
        self.assertTrue(any(
            "release gate audio_video_sync needs evidence bound to a candidate edited_video asset via source_asset_id for every candidate"
            in error and "video-2" in error
            for error in errors
        ), errors)


    def test_candidate_asset_hash_comparison_is_case_insensitive(self):
        self.release["candidate_asset_refs"][0]["sha256"] = "E" * 64
        errors = self.run_bundle()
        self.assertFalse(any(
            "lacks matching content-addressed video evidence" in error
            for error in errors
        ), errors)


if __name__ == "__main__":
    unittest.main()
