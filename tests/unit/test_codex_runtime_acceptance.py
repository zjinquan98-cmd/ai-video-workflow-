"""Cross-field validation for Codex runtime acceptance evidence."""
import unittest

from tools.validate_artifact import validate


SKILLS = [
    "story", "character", "cinematography", "video-prompt",
    "audio-engineering", "editing", "validation",
]


def valid_report():
    invocations = [
        {"skill": skill, "status": "PASS", "invocation_ref": f"trace:{skill}",
         "artifact_refs": [f"artifact:{skill}"], "timestamp": "2026-12-11T10:00:00Z"}
        for skill in SKILLS
    ]
    return {
        "schema_version": "1.0.0",
        "runtime": {"product": "Codex", "version": "test-build"},
        "project": {"repository": "zjinquan98-cmd/ai-video-workflow-",
                    "root": "/workspace/ai-video-workflow-",
                    "commit": "a" * 40},
        "discovery": {"scanned_paths": [".agents/skills"],
                      "discovered_skills": SKILLS[:],
                      "evidence_refs": ["trace:discovery"]},
        "skill_invocations": invocations,
        "evidence_records": ([
            {"evidence_id": "trace:discovery", "evidence_type": "discovery_log", "uri": "evidence/discovery.log", "sha256": "b" * 64, "captured_at": "2026-12-11T10:00:00Z"},
            {"evidence_id": "trace:audio-decision", "evidence_type": "runtime_trace", "uri": "evidence/audio-decision.trace", "sha256": "f" * 64, "captured_at": "2026-12-11T10:00:00Z"}
        ] + [
            {"evidence_id": f"trace:{skill}", "evidence_type": "runtime_trace", "uri": f"evidence/{skill}.trace", "sha256": "c" * 64, "captured_at": "2026-12-11T10:00:00Z"} for skill in SKILLS
        ] + [
            {"evidence_id": f"artifact:{skill}", "evidence_type": "artifact", "uri": f"artifacts/{skill}.json", "sha256": "d" * 64, "captured_at": "2026-12-11T10:00:00Z"} for skill in SKILLS
        ]),
        "condition_decisions": [{"condition_id": "native_audio_generation", "selected": False,
                                 "capability_verified": False, "decision_ref": "trace:audio-decision",
                                 "notes": "Post-produced audio selected; native audio generation not requested."}],
        "handoffs": [
            {"producer_skill": producer, "consumer_skill": consumer,
             "artifact_ref": f"artifact:{producer}",
             "consumer_invocation_ref": f"trace:{consumer}", "status": "PASS"}
            for producer, consumer in [["story","character"],["story","cinematography"],["character","video-prompt"],["cinematography","video-prompt"],["story","audio-engineering"],["character","audio-engineering"],["video-prompt","audio-engineering"],["video-prompt","editing"],["audio-engineering","editing"],["editing","validation"],["story","validation"],["character","validation"],["cinematography","validation"],["video-prompt","validation"],["audio-engineering","validation"]]
        ],
        "overall_status": "PASS",
        "created_at": "2026-12-11T10:00:00Z"
    }


class CodexRuntimeAcceptanceTests(unittest.TestCase):
    def test_complete_runtime_acceptance_passes(self):
        self.assertEqual(validate("codex_runtime_acceptance", valid_report()), [])

    def test_evidence_references_must_resolve(self):
        report = valid_report()
        report["skill_invocations"][0]["invocation_ref"] = "trace:missing"
        self.assertTrue(any("references missing evidence_id" in e for e in validate("codex_runtime_acceptance", report)))

    def test_evidence_type_must_match_reference_role(self):
        report = valid_report()
        report["discovery"]["evidence_refs"] = ["artifact:story"]
        self.assertTrue(any("requires evidence_type 'discovery_log'" in e for e in validate("codex_runtime_acceptance", report)))

    def test_duplicate_evidence_ids_are_rejected(self):
        report = valid_report()
        report["evidence_records"].append(dict(report["evidence_records"][0]))
        self.assertTrue(any("duplicate evidence_id" in e for e in validate("codex_runtime_acceptance", report)))

    def test_evidence_digest_must_be_sha256_format(self):
        report = valid_report()
        report["evidence_records"][0]["sha256"] = "not-a-digest"
        self.assertTrue(any("sha256" in e for e in validate("codex_runtime_acceptance", report)))

    def test_evidence_files_are_hash_verified(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from tools.validate_artifact import verify_evidence_files

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            payload = b"actual runtime trace"
            (root / "trace.log").write_bytes(payload)
            report = {"evidence_records": [{"uri": "trace.log", "sha256": hashlib.sha256(payload).hexdigest()}]}
            self.assertEqual(verify_evidence_files(report, root), [])
            report["evidence_records"][0]["sha256"] = "0" * 64
            self.assertTrue(any("SHA-256 mismatch" in e for e in verify_evidence_files(report, root)))

    def test_evidence_files_cannot_escape_root(self):
        import tempfile
        from pathlib import Path
        from tools.validate_artifact import verify_evidence_files

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "evidence"
            root.mkdir()
            report = {"evidence_records": [{"uri": "../outside.log", "sha256": "0" * 64}]}
            self.assertTrue(any("escapes evidence root" in e for e in verify_evidence_files(report, root)))

    def test_missing_evidence_file_fails_verification(self):
        import tempfile
        from pathlib import Path
        from tools.validate_artifact import verify_evidence_files

        with tempfile.TemporaryDirectory() as directory:
            report = {"evidence_records": [{"uri": "missing.log", "sha256": "0" * 64}]}
            self.assertTrue(any("evidence file not found" in e for e in verify_evidence_files(report, Path(directory))))

    def test_unreferenced_evidence_record_is_rejected(self):
        report = valid_report()
        report["evidence_records"].append({
            "evidence_id": "trace:orphan",
            "evidence_type": "runtime_trace",
            "uri": "evidence/orphan.trace",
            "sha256": "e" * 64,
            "captured_at": "2026-12-11T10:00:00Z"
        })
        self.assertTrue(any("unreferenced evidence_id 'trace:orphan'" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_native_audio_selected_requires_verified_capability(self):
        report = valid_report()
        report["condition_decisions"][0]["selected"] = True
        errors = validate("codex_runtime_acceptance", report)
        self.assertTrue(any("requires verified model/interface capability" in e for e in errors))

    def test_native_audio_handoff_requires_explicit_selection(self):
        report = valid_report()
        report["handoffs"].append({
            "producer_skill": "audio-engineering", "consumer_skill": "video-prompt",
            "artifact_ref": "artifact:audio-engineering",
            "consumer_invocation_ref": "trace:video-prompt", "status": "PASS"
        })
        self.assertTrue(any("requires selected=true and capability_verified=true" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_native_audio_selected_verified_requires_conditional_handoff(self):
        report = valid_report()
        report["condition_decisions"][0]["selected"] = True
        report["condition_decisions"][0]["capability_verified"] = True
        self.assertTrue(any("overall PASS requires catalog handoff 'audio-engineering' -> 'video-prompt'" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_overall_pass_requires_explicit_condition_decision(self):
        report = valid_report()
        report.pop("condition_decisions")
        self.assertTrue(any("requires an explicit native_audio_generation decision" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_overall_pass_requires_every_unconditional_catalog_handoff(self):
        report = valid_report()
        report["handoffs"] = report["handoffs"][:-1]
        errors = validate("codex_runtime_acceptance", report)
        self.assertTrue(any("overall PASS requires catalog handoff" in e for e in errors))

    def test_duplicate_handoff_edge_is_rejected(self):
        report = valid_report()
        report["handoffs"].append(dict(report["handoffs"][0]))
        self.assertTrue(any("duplicate producer_skill/consumer_skill edge" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_unknown_handoff_edge_is_rejected(self):
        report = valid_report()
        report["handoffs"].append({
            "producer_skill": "editing", "consumer_skill": "story",
            "artifact_ref": "artifact:editing",
            "consumer_invocation_ref": "trace:story", "status": "PASS"
        })
        self.assertTrue(any("is not an unconditional catalog edge" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_overall_pass_requires_all_seven_discoveries(self):
        report = valid_report()
        report["discovery"]["discovered_skills"].remove("editing")
        self.assertTrue(any("requires runtime discovery of 'editing'" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_overall_pass_requires_all_seven_invocations(self):
        report = valid_report()
        report["skill_invocations"] = [x for x in report["skill_invocations"]
                                       if x["skill"] != "validation"]
        self.assertTrue(any("requires an invocation record for 'validation'" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_overall_pass_rejects_failed_skill(self):
        report = valid_report()
        report["skill_invocations"][0]["status"] = "FAIL"
        self.assertTrue(any("'story' invocation status PASS" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_duplicate_skill_invocation_is_rejected(self):
        report = valid_report()
        report["skill_invocations"].append(dict(report["skill_invocations"][0]))
        self.assertTrue(any("duplicate entry for 'story'" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_pass_handoff_must_reference_producer_artifact(self):
        report = valid_report()
        report["handoffs"][0]["artifact_ref"] = "artifact:invented"
        self.assertTrue(any("artifact_ref must be listed by its producer" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_pass_handoff_must_reference_actual_consumer_invocation(self):
        report = valid_report()
        report["handoffs"][0]["consumer_invocation_ref"] = "trace:invented"
        self.assertTrue(any("must identify an invocation of consumer_skill" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_pass_invocation_requires_output_artifact(self):
        report = valid_report()
        report["skill_invocations"][0]["artifact_refs"] = []
        self.assertTrue(any("PASS requires artifact_refs" in e
                            for e in validate("codex_runtime_acceptance", report)))


if __name__ == "__main__":
    unittest.main()
