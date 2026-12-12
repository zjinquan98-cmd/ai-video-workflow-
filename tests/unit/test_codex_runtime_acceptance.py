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
         "artifact_refs": [f"artifact:{skill}"], "consumed_artifact_refs": [], "timestamp": "2026-12-11T10:00:00Z"}
        for skill in SKILLS
    ]
    edge_artifacts = {"story|character":["character_motivation_map","scene_breakdown","narrative_constraints"],"story|cinematography":["narrative_outline","scene_breakdown","narrative_constraints"],"character|video-prompt":["character_bible","character_continuity_sheet","prop_state_ledger","character_continuity_sequence"],"cinematography|video-prompt":["shot_list","camera_plan","lighting_plan","spatial_continuity_map","shot_spatial_sequence"],"story|audio-engineering":["dialogue_script","narrative_constraints"],"character|audio-engineering":["voice_identity_spec"],"video-prompt|audio-engineering":["timed_shot_instruction","generation_constraints","model_compatibility_report"],"audio-engineering|video-prompt":["dialogue_track_plan","audio_cue_sheet"],"video-prompt|editing":["video_prompt_package","timed_shot_instruction","generation_constraints","cross_shot_continuity_sequence"],"audio-engineering|editing":["dialogue_track_plan","audio_cue_sheet","audio_asset","sync_reference_set","audio_mix_spec"],"editing|validation":["edit_decision_list","edit_timeline","edited_video","sync_report","export_manifest"],"story|validation":["narrative_outline","scene_breakdown","causal_chain"],"character|validation":["character_bible","character_continuity_sheet","prop_state_ledger","character_continuity_sequence"],"cinematography|validation":["shot_list","camera_plan","spatial_continuity_map","shot_spatial_sequence"],"video-prompt|validation":["video_prompt_package","timed_shot_instruction","generation_constraints","model_compatibility_report","cross_shot_continuity_sequence"],"audio-engineering|validation":["dialogue_track_plan","audio_cue_sheet","sync_reference_set","audio_mix_spec"]}
    incoming = {skill: [] for skill in SKILLS}
    for edge, artifact_types in edge_artifacts.items():
        producer, consumer = edge.split("|")
        incoming[consumer].extend(f"artifact:{producer}:{kind}" for kind in artifact_types)
    for invocation in invocations:
        skill = invocation["skill"]
        invocation["artifact_refs"] = sorted({
            f"artifact:{skill}",
            *[f"artifact:{skill}:{kind}" for edge, kinds in edge_artifacts.items()
              if edge.split("|")[0] == skill for kind in kinds]
        })
        invocation["consumed_artifact_refs"] = incoming[skill]
    artifact_records = [
        {"evidence_id": ref, "evidence_type": "artifact",
         "uri": f"artifacts/{ref.replace(':', '_')}.json", "sha256": "d" * 64,
         "captured_at": "2026-12-11T10:00:00Z",
         "producer_skill": invocation["skill"],
         "producer_invocation_ref": invocation["invocation_ref"],
         "artifact_type": ref.split(":", 2)[2] if ref.count(":") >= 2 else "skill_output"}
        for invocation in invocations for ref in invocation["artifact_refs"]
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
            {"evidence_id": "trace:discovery", "evidence_type": "discovery_log", "uri": "evidence/discovery.log", "sha256": "b" * 64, "captured_at": "2026-12-11T10:00:00Z", "scanned_paths": [".agents/skills"], "discovered_skills": SKILLS[:], "event": "skill_discovery", "raw_output": "Codex discovered seven project skills."},
            {"evidence_id": "trace:audio-decision", "evidence_type": "runtime_trace", "uri": "evidence/audio-decision.trace", "sha256": "f" * 64, "captured_at": "2026-12-11T10:00:00Z", "event": "condition_decision", "condition_id": "native_audio_generation", "raw_output": "Native audio generation not selected."}
        ] + [
            {"evidence_id": f"trace:{skill}", "evidence_type": "runtime_trace", "uri": f"evidence/{skill}.trace", "sha256": "c" * 64, "captured_at": "2026-12-11T10:00:00Z", "skill": skill, "invocation_ref": f"trace:{skill}", "event": "skill_invocation", "status": "PASS", "raw_output": f"Codex invoked {skill} and returned the bounded output."} for skill in SKILLS
        ] + artifact_records + [
            {"evidence_id": f"read:{producer}:{consumer}:{kind}",
             "evidence_type": "handoff_trace",
             "uri": f"evidence/handoffs/{producer}-{consumer}-{kind}.trace",
             "sha256": "a" * 64,
             "captured_at": "2026-12-11T10:00:00Z",
             "consumer_invocation_ref": f"trace:{consumer}",
             "producer_invocation_ref": f"trace:{producer}",
             "artifact_ref": f"artifact:{producer}:{kind}",
             "event": "artifact_read", "content_sha256": "d" * 64}
            for edge, kinds in edge_artifacts.items()
            if edge != "audio-engineering|video-prompt"
            for producer, consumer in [edge.split("|")]
            for kind in kinds
        ]),
        "condition_decisions": [{"condition_id": "native_audio_generation", "selected": False,
                                 "capability_verified": False, "decision_ref": "trace:audio-decision",
                                 "notes": "Post-produced audio selected; native audio generation not requested."}],
        "handoffs": [
            {"producer_skill": producer, "consumer_skill": consumer,
             "artifact_ref": f"artifact:{producer}",
             "consumer_invocation_ref": f"trace:{consumer}", "status": "PASS",
             "artifacts": [{"artifact_type": kind, "artifact_ref": f"artifact:{producer}:{kind}",
                            "consumption_evidence_ref": f"read:{producer}:{consumer}:{kind}"}
                           for kind in edge_artifacts[f"{producer}|{consumer}"]]}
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

    def test_evidence_type_requires_its_complete_schema_envelope(self):
        cases = [
            ("trace:discovery", "scanned_paths"),
            ("trace:story", "raw_output"),
            ("artifact:story", "producer_invocation_ref"),
            ("read:story:character:character_motivation_map", "content_sha256"),
        ]
        for evidence_id, field in cases:
            with self.subTest(evidence_id=evidence_id, field=field):
                report = valid_report()
                record = next(item for item in report["evidence_records"]
                              if item["evidence_id"] == evidence_id)
                record.pop(field)
                errors = validate("codex_runtime_acceptance", report)
                self.assertTrue(any(field in error and "required property" in error
                                    for error in errors), errors)

    def test_duplicate_evidence_ids_are_rejected(self):
        report = valid_report()
        report["evidence_records"].append(dict(report["evidence_records"][0]))
        self.assertTrue(any("duplicate evidence_id" in e for e in validate("codex_runtime_acceptance", report)))

    def test_evidence_digest_must_be_sha256_format(self):
        report = valid_report()
        report["evidence_records"][0]["sha256"] = "not-a-digest"
        self.assertTrue(any("sha256" in e for e in validate("codex_runtime_acceptance", report)))

    def test_structured_evidence_rejects_replacement_during_single_snapshot_read(self):
        import hashlib
        import json
        import os
        import tempfile
        from pathlib import Path
        from unittest import mock
        from tools import evidence_snapshot
        from tools.validate_artifact import verify_evidence_files

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence = root / "runtime.json"
            replacement = root / "replacement.json"
            payload = {
                "event": "skill_invocation", "skill": "story",
                "invocation_ref": "trace:story", "status": "PASS",
                "raw_output": "Captured runtime output",
            }
            raw = json.dumps(payload, sort_keys=True).encode("utf-8")
            evidence.write_bytes(raw)
            replacement.write_bytes(b'{"event":"tampered"}')
            record = {
                "evidence_type": "runtime_trace", "uri": "runtime.json",
                "sha256": hashlib.sha256(raw).hexdigest(), **payload,
            }
            original_read = evidence_snapshot.os.read
            replaced = False

            def read_then_replace(fd, size):
                nonlocal replaced
                result = original_read(fd, size)
                if result and not replaced:
                    os.replace(replacement, evidence)
                    replaced = True
                return result

            with mock.patch("tools.evidence_snapshot.os.read", side_effect=read_then_replace):
                errors = verify_evidence_files({"evidence_records": [record]}, root)

            self.assertTrue(replaced, "the replacement must occur during the descriptor read")
            self.assertTrue(
                any("changed while being read" in error for error in errors),
                errors,
            )
            self.assertNotEqual(errors, [], "a replaced evidence snapshot must never be accepted")

    def test_cli_rejects_input_replacement_during_snapshot_read(self):
        import contextlib
        import io
        import os
        import sys
        import tempfile
        from pathlib import Path
        from unittest import mock
        from tools import evidence_snapshot
        from tools.validate_artifact import main

        if not sys.platform.startswith("linux"):
            self.skipTest("Linux rename ctime semantics are required for this race regression")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "report.json"
            replacement = root / "replacement.json"
            source.write_bytes(b"{}")
            replacement.write_bytes(b'{"tampered": true}')
            original_read = evidence_snapshot.os.read
            replaced = False

            def read_then_replace(fd, size):
                nonlocal replaced
                result = original_read(fd, size)
                if result and not replaced:
                    os.replace(replacement, source)
                    replaced = True
                return result

            stderr = io.StringIO()
            argv = ["validate_artifact.py", "--schema", "narrative_outline", "--input", str(source)]
            with mock.patch("sys.argv", argv), \
                 mock.patch("tools.evidence_snapshot.os.read", side_effect=read_then_replace), \
                 contextlib.redirect_stderr(stderr):
                exit_code = main()

            self.assertTrue(replaced, "the input path must be replaced during the snapshot read")
            self.assertEqual(exit_code, 2)
            self.assertIn("changed while being read", stderr.getvalue())

    def test_cli_skips_evidence_reads_when_evidence_records_container_is_invalid(self):
        import contextlib
        import io
        import json
        import sys
        import tempfile
        from pathlib import Path
        from unittest import mock
        from tools.validate_artifact import main

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            report = root / "report.json"
            report.write_text(json.dumps({
                "schema_version": "1.0.0",
                "runtime": {"product": "Codex", "version": "test"},
                "project": {"repository": "owner/repo", "root": "/tmp/repo", "commit": "a" * 40},
                "discovery": {"scanned_paths": [], "discovered_skills": [], "evidence_refs": []},
                "skill_invocations": [],
                "evidence_records": None,
                "condition_decisions": [],
                "handoffs": [],
                "overall_status": "NOT RUN",
                "created_at": "2026-12-11T10:00:00Z"
            }), encoding="utf-8")
            argv = [
                "validate_artifact.py", "--schema", "codex_runtime_acceptance",
                "--input", str(report), "--evidence-root", str(root),
            ]
            stderr = io.StringIO()
            with mock.patch("sys.argv", argv), \
                 mock.patch("tools.validate_artifact.verify_evidence_files",
                            side_effect=AssertionError("must not inspect schema-invalid evidence")), \
                 contextlib.redirect_stderr(stderr):
                exit_code = main()

        self.assertEqual(exit_code, 1)
        self.assertNotIn("Traceback", stderr.getvalue())

    def test_evidence_verifier_reports_malformed_records_without_crashing(self):
        import tempfile
        from pathlib import Path
        from tools.validate_artifact import verify_evidence_files

        with tempfile.TemporaryDirectory() as directory:
            malformed_records = [
                None,
                {"uri": None, "sha256": "0" * 64},
                {"uri": 7, "sha256": "0" * 64},
                {"uri": "", "sha256": "0" * 64},
            ]
            errors = verify_evidence_files(
                {"evidence_records": malformed_records}, Path(directory)
            )

        self.assertEqual(len(errors), len(malformed_records))
        self.assertTrue(all("must be" in error for error in errors), errors)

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

    def test_runtime_trace_must_bind_to_exact_skill_and_invocation(self):
        report = valid_report()
        trace = next(item for item in report["evidence_records"] if item["evidence_id"] == "trace:story")
        trace["skill"] = "editing"
        self.assertTrue(any("runtime_trace must bind to its exact skill" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_invocation_trace_status_must_match_report(self):
        report = valid_report()
        trace = next(item for item in report["evidence_records"] if item["evidence_id"] == "trace:story")
        trace["status"] = "FAIL"
        self.assertTrue(any("runtime_trace status must match skill_invocations status" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_artifact_evidence_must_bind_to_producer_invocation(self):
        report = valid_report()
        artifact = next(item for item in report["evidence_records"] if item["evidence_id"] == "artifact:story:character_motivation_map")
        artifact["producer_invocation_ref"] = "trace:editing"
        self.assertTrue(any("producer_invocation_ref must match its invocation" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_handoff_consumption_must_bind_exact_artifact_digest(self):
        report = valid_report()
        read = next(item for item in report["evidence_records"] if item["evidence_type"] == "handoff_trace")
        read["content_sha256"] = "0" * 64
        self.assertTrue(any("consumed content SHA-256" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_discovery_evidence_must_match_discovered_skills(self):
        report = valid_report()
        report["evidence_records"][0]["discovered_skills"] = ["story"]
        self.assertTrue(any("discovery evidence discovered_skills must match" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_runtime_trace_file_payload_is_bound_to_invocation(self):
        import hashlib
        import json
        import tempfile
        from pathlib import Path
        from tools.validate_artifact import verify_evidence_files

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            payload = {"event": "skill_invocation", "skill": "story",
                       "invocation_ref": "trace:story", "status": "PASS", "raw_output": "Captured Codex output"}
            raw = json.dumps(payload, sort_keys=True).encode("utf-8")
            (root / "runtime.json").write_bytes(raw)
            record = {"evidence_type": "runtime_trace", "uri": "runtime.json",
                      "sha256": hashlib.sha256(raw).hexdigest(), **payload}
            self.assertEqual(verify_evidence_files({"evidence_records": [record]}, root), [])
            record["skill"] = "editing"
            self.assertTrue(any("payload skill does not match" in e
                                for e in verify_evidence_files({"evidence_records": [record]}, root)))
            record["skill"] = "story"
            record["status"] = "FAIL"
            self.assertTrue(any("payload status does not match" in e
                                for e in verify_evidence_files({"evidence_records": [record]}, root)))

    def test_discovery_log_file_payload_is_bound_to_scan_results(self):
        import hashlib
        import json
        import tempfile
        from pathlib import Path
        from tools.validate_artifact import verify_evidence_files

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            payload = {"event": "skill_discovery", "scanned_paths": [".agents/skills"],
                       "discovered_skills": ["story"], "raw_output": "Scanned project skills."}
            raw = json.dumps(payload, sort_keys=True).encode("utf-8")
            (root / "discovery.json").write_bytes(raw)
            record = {"evidence_type": "discovery_log", "uri": "discovery.json",
                      "sha256": hashlib.sha256(raw).hexdigest(), **payload}
            self.assertEqual(verify_evidence_files({"evidence_records": [record]}, root), [])
            record["discovered_skills"] = ["editing"]
            self.assertTrue(any("payload discovered_skills does not match" in e
                                for e in verify_evidence_files({"evidence_records": [record]}, root)))

    def test_handoff_trace_file_payload_must_be_object(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from tools.validate_artifact import verify_evidence_files

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = b"[]"
            (root / "handoff.json").write_bytes(raw)
            record = {"evidence_type": "handoff_trace", "uri": "handoff.json",
                      "sha256": hashlib.sha256(raw).hexdigest()}
            self.assertTrue(any("payload must be a JSON object" in e
                                for e in verify_evidence_files({"evidence_records": [record]}, root)))

    def test_handoff_trace_file_payload_is_checked_against_declared_event(self):
        import hashlib
        import json
        import tempfile
        from pathlib import Path
        from tools.validate_artifact import verify_evidence_files

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            payload = {
                "event": "artifact_read", "artifact_ref": "artifact:story:scene_breakdown",
                "producer_invocation_ref": "trace:story",
                "consumer_invocation_ref": "trace:character",
                "content_sha256": "d" * 64
            }
            raw = json.dumps(payload, sort_keys=True).encode("utf-8")
            (root / "handoff.json").write_bytes(raw)
            record = {
                "evidence_type": "handoff_trace", "uri": "handoff.json",
                "sha256": hashlib.sha256(raw).hexdigest(), **payload
            }
            self.assertEqual(verify_evidence_files({"evidence_records": [record]}, root), [])
            record["artifact_ref"] = "artifact:invented"
            self.assertTrue(any("payload artifact_ref does not match" in e
                                for e in verify_evidence_files({"evidence_records": [record]}, root)))

    def test_evidence_symlink_loop_returns_validation_error(self):
        import tempfile
        from pathlib import Path
        from tools.validate_artifact import verify_evidence_files

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "evidence"
            root.mkdir()
            first = root / "first"
            second = root / "second"
            try:
                first.symlink_to(second)
                second.symlink_to(first)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"symlinks unavailable in this environment: {exc}")

            report = {"evidence_records": [{
                "uri": "first",
                "sha256": "0" * 64,
            }]}
            errors = verify_evidence_files(report, root)
            self.assertTrue(any("cannot read" in error for error in errors), errors)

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
            "captured_at": "2026-12-11T10:00:00Z",
            "event": "skill_invocation", "skill": "story",
            "invocation_ref": "trace:orphan", "status": "PASS", "raw_output": "Orphan trace fixture."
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
        conditional = dict(report["handoffs"][0])
        conditional.update({
            "producer_skill": "audio-engineering", "consumer_skill": "video-prompt",
            "artifact_ref": "artifact:audio-engineering",
            "consumer_invocation_ref": "trace:video-prompt",
            "artifacts": [{
                "artifact_type": "dialogue_track_plan",
                "artifact_ref": "artifact:audio-engineering:dialogue_track_plan",
                "consumption_evidence_ref": "read:audio-engineering:video-prompt:dialogue_track_plan"
            }]
        })
        report["evidence_records"].append(
            {
                "evidence_id": "read:audio-engineering:video-prompt:dialogue_track_plan",
                "evidence_type": "handoff_trace",
                "uri": "evidence/handoffs/audio-engineering-video-prompt-dialogue-track-plan.trace",
                "sha256": "a" * 64,
                "captured_at": "2026-12-11T10:00:00Z",
                "consumer_invocation_ref": "trace:video-prompt",
                "producer_invocation_ref": "trace:audio-engineering",
                "artifact_ref": "artifact:audio-engineering:dialogue_track_plan",
                "event": "artifact_read",
                "content_sha256": "d" * 64
            }
        )
        report["handoffs"].append(conditional)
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

    def test_handoff_must_cover_each_required_artifact_type(self):
        report = valid_report()
        report["handoffs"][0]["artifacts"].pop()
        self.assertTrue(any("must exactly cover required types" in e for e in validate("codex_runtime_acceptance", report)))

    def test_consumer_must_record_each_artifact_read(self):
        report = valid_report()
        report["handoffs"][0]["artifacts"][0]["artifact_ref"] = "artifact:story"
        report["skill_invocations"][1]["consumed_artifact_refs"] = []
        self.assertTrue(any("did not record reading artifact" in e for e in validate("codex_runtime_acceptance", report)))

    def test_consumption_evidence_must_bind_to_consumer_invocation(self):
        report = valid_report()
        read = next(item for item in report["evidence_records"]
                    if item["evidence_type"] == "handoff_trace")
        read["consumer_invocation_ref"] = "trace:story"
        self.assertTrue(any("must bind to the consumer invocation" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_consumption_evidence_must_identify_exact_artifact(self):
        report = valid_report()
        read = next(item for item in report["evidence_records"]
                    if item["evidence_type"] == "handoff_trace")
        read["artifact_ref"] = "artifact:invented"
        self.assertTrue(any("must identify the exact artifact" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_consumption_evidence_must_bind_to_producer_invocation(self):
        report = valid_report()
        read = next(item for item in report["evidence_records"]
                    if item["evidence_type"] == "handoff_trace")
        read["producer_invocation_ref"] = "trace:validation"
        self.assertTrue(any("must bind to the producer invocation" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_consumption_evidence_must_be_handoff_trace(self):
        report = valid_report()
        report["handoffs"][0]["artifacts"][0]["consumption_evidence_ref"] = "trace:story"
        self.assertTrue(any("requires evidence_type 'handoff_trace'" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_producer_must_declare_each_handoff_artifact(self):
        report = valid_report()
        report["handoffs"][0]["artifacts"][0]["artifact_ref"] = "artifact:character"
        self.assertTrue(any("not declared by producer" in e for e in validate("codex_runtime_acceptance", report)))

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
        unknown = dict(report["handoffs"][0])
        unknown.update({
            "producer_skill": "editing", "consumer_skill": "story",
            "artifact_ref": "artifact:editing",
            "consumer_invocation_ref": "trace:story"
        })
        report["handoffs"].append(unknown)
        self.assertTrue(any("is not a catalog edge" in e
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

    def test_runtime_reference_lists_reject_duplicate_ids(self):
        mutations = [
            lambda report: report["discovery"]["evidence_refs"].append("trace:discovery"),
            lambda report: report["skill_invocations"][0]["artifact_refs"].append(
                report["skill_invocations"][0]["artifact_refs"][0]
            ),
            lambda report: report["skill_invocations"][1]["consumed_artifact_refs"].append(
                report["skill_invocations"][1]["consumed_artifact_refs"][0]
            ),
        ]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                report = valid_report()
                mutate(report)
                errors = validate("codex_runtime_acceptance", report)
                self.assertTrue(any(error.startswith("schema/") for error in errors), errors)

    def test_duplicate_skill_invocation_is_rejected(self):
        report = valid_report()
        report["skill_invocations"].append(dict(report["skill_invocations"][0]))
        self.assertTrue(any("duplicate entry for 'story'" in e
                            for e in validate("codex_runtime_acceptance", report)))

    def test_invocation_trace_cannot_be_reused_by_two_skills(self):
        report = valid_report()
        report["skill_invocations"][1]["invocation_ref"] = "trace:story"
        errors = validate("codex_runtime_acceptance", report)
        self.assertTrue(any("reuses invocation_ref 'trace:story'" in e for e in errors))

    def test_artifact_cannot_be_claimed_by_two_producer_skills(self):
        report = valid_report()
        report["skill_invocations"][1]["artifact_refs"].append("artifact:story")
        errors = validate("codex_runtime_acceptance", report)
        self.assertTrue(any("claimed by multiple producer skills" in e for e in errors))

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


    def test_evidence_files_cannot_escape_root_through_symlink(self):
        import hashlib
        import tempfile
        from pathlib import Path
        from tools.validate_artifact import verify_evidence_files

        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            root = base / "evidence"
            root.mkdir()
            outside = base / "outside.log"
            outside.write_bytes(b"outside evidence")
            link = root / "linked.log"
            try:
                link.symlink_to(outside)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"symlinks unavailable in this environment: {exc}")

            report = {"evidence_records": [{
                "uri": "linked.log",
                "sha256": hashlib.sha256(outside.read_bytes()).hexdigest(),
            }]}
            errors = verify_evidence_files(report, root)
            self.assertTrue(any("cannot read" in error for error in errors), errors)


if __name__ == "__main__":
    unittest.main()
