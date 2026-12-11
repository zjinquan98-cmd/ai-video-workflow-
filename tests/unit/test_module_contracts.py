"""Static consistency checks for the versioned module interface catalog."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_PATH = ROOT / "contracts" / "module-envelope.schema.json"
CATALOG_PATH = ROOT / "contracts" / "module-catalog.json"
EXPECTED = {
    "M01": "story",
    "M02": "character",
    "M03": "cinematography",
    "M04": "video-prompt",
    "M05": "audio-engineering",
    "M06": "editing",
    "M07": "validation",
}


class ModuleContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        cls.catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

    def test_schema_declares_versioned_closed_envelope(self):
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(self.schema["properties"]["schema_version"]["const"], "1.0.0")
        self.assertFalse(self.schema["additionalProperties"])
        required = set(self.schema["required"])
        self.assertTrue({
            "project_id", "task_id", "module_id", "status", "contract_version",
            "module_version", "input_artifacts", "artifacts", "decisions",
            "warnings", "errors", "validation_results",
        }.issubset(required))



    def test_domain_payload_schemas_exist_and_parse(self):
        expected = {
            "shot_list": ("shot-spec.schema.json", {"project_id", "scene_id", "shot_id", "camera", "lighting"}),
            "character_continuity_sheet": ("character-continuity-sheet.schema.json", {"project_id", "sheet_id", "version", "characters"}),
            "audio_cue_sheet": ("audio-cue-sheet.schema.json", {"project_id", "cue_sheet_id", "version", "cues"}),
            "sync_reference_set": ("sync-reference-set.schema.json", {"project_id", "reference_set_id", "version", "references"}),
            "edit_timeline": ("edit-timeline.schema.json", {"project_id", "timeline_id", "timebase", "tracks"}),
            "character_continuity_sequence": ("continuity-sequence.schema.json", {"project_id", "shot_order", "states", "events"}),
            "shot_spatial_sequence": ("shot-spatial-sequence.schema.json", {"project_id", "shot_order", "shot_specs", "shot_contexts"}),
            "cross_shot_continuity_sequence": ("continuity-sequence.schema.json", {"project_id", "shot_order", "states", "events"}),
            "media_sync_report": ("media-sync-report.schema.json", {"project_id", "video_asset_id", "measurement_method", "results"}),
            "media_frame_evidence": ("media-frame-evidence.schema.json", {"project_id", "video_asset_id", "samples", "sample_count"}),
            "media_technical_qc_report": ("media-technical-qc-report.schema.json", {"video_file_name", "findings", "finding_count", "status"}),
            "visual_review_report": ("visual-review-report.schema.json", {"project_id", "video_asset_id", "category_summary", "status"}),
            "release_gate_report": ("release-gate-report.schema.json", {"project_id", "video_asset_id", "video_sha256", "checks", "status"}),
            "character_bible": ("character-bible.schema.json", {"project_id", "bible_id", "version", "characters"}),
            "voice_identity_spec": ("voice-identity-spec.schema.json", {"project_id", "spec_id", "version", "voices"}),
            "prop_state_ledger": ("prop-state-ledger.schema.json", {"project_id", "ledger_id", "version", "props"}),
            "story_concept": ("story-concept.schema.json", {"project_id", "concept_id", "working_title", "concept_statement", "logline"}),
            "causal_chain": ("causal-chain.schema.json", {"project_id", "chain_id", "events"}),
            "narrative_outline": ("narrative-outline.schema.json", {"project_id", "outline_id", "dramatic_question", "structure_type", "beats"}),
            "scene_breakdown": ("scene-breakdown.schema.json", {"project_id", "breakdown_id", "scenes"}),
            "character_motivation_map": ("character-motivation-map.schema.json", {"project_id", "map_id", "characters"}),
            "dialogue_script": ("dialogue-script.schema.json", {"project_id", "script_id", "language", "scenes"}),
            "narrative_constraints": ("narrative-constraints.schema.json", {"project_id", "register_id", "global_constraints", "constraints"}),
            "camera_plan": ("camera-plan.schema.json", {"project_id", "plan_id", "version", "shots"}),
            "lighting_plan": ("lighting-plan.schema.json", {"project_id", "plan_id", "version", "setups"}),
            "spatial_continuity_map": ("spatial-continuity-map.schema.json", {"project_id", "map_id", "version", "spaces"}),
            "video_prompt_package": ("video-prompt-package.schema.json", {"project_id", "package_id", "version", "language", "generation_mode", "universal_intent", "target", "shots", "source_artifact_refs", "compatibility_report_ref"}),
            "timed_shot_instruction": ("timed-shot-instruction.schema.json", {"project_id", "sequence_id", "timebase", "total_duration", "shots"}),
            "generation_constraints": ("generation-constraints.schema.json", {"project_id", "constraint_set_id", "version", "target_route", "shot_ids", "constraints"}),
            "model_compatibility_report": ("model-compatibility-report.schema.json", {"project_id", "report_id", "target_route", "checked_at", "verification_scope", "requirements", "overall_status"}),
            "dialogue_track_plan": ("dialogue-track-plan.schema.json", {"project_id", "plan_id", "version", "language", "timebase", "source_dialogue_refs", "tracks"}),
            "audio_mix_spec": ("audio-mix-spec.schema.json", {"project_id", "mix_spec_id", "version", "timebase", "stems", "master_bus", "delivery"}),
            "edit_decision_list": ("edit-decision-list.schema.json", {"project_id", "edl_id", "version", "timebase", "total_duration", "source_asset_refs", "continuity_sequence_ref", "decisions"}),
            "sync_report": ("edit-sync-report.schema.json", {"project_id", "report_id", "video_asset_id", "audio_asset_id", "video_sha256", "audio_sha256", "timebase", "measurement_method", "results", "overall_status"}),
            "export_manifest": ("export-manifest.schema.json", {"project_id", "manifest_id", "version", "export_status", "source_asset_refs", "requested_profile", "validation_evidence_refs"}),
            "test_report": ("test-report.schema.json", {"project_id", "report_id", "version", "tested_commit", "scope", "environment", "tests", "summary"}),
            "defect_record": ("defect-record.schema.json", {"project_id", "defect_id", "version", "status", "severity", "category", "title", "description", "expected_behavior", "actual_behavior", "affected_refs", "reproduction_steps", "evidence_refs"}),
            "evidence_bundle": ("evidence-bundle.schema.json", {"project_id", "bundle_id", "version", "tested_commit", "created_at", "items"}),
            "release_decision": ("release-decision.schema.json", {"project_id", "release_id", "version", "candidate_asset_refs", "evidence_bundle_ref", "test_report_refs", "gate_checks", "defect_dispositions", "decision"}),
        }
        for artifact_type, (filename, required_fields) in expected.items():
            with self.subTest(artifact_type=artifact_type):
                schema_path = ROOT / "contracts" / filename
                payload_schema = json.loads(schema_path.read_text(encoding="utf-8"))
                self.assertEqual(payload_schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
                self.assertFalse(payload_schema["additionalProperties"])
                self.assertTrue(required_fields.issubset(set(payload_schema["required"])))
                self.assertEqual(self.catalog["artifact_schemas"][artifact_type], f"contracts/{filename}")

    def test_release_gate_report_schema_is_valid_and_registered(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / "contracts" / "release-gate-report.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        self.assertEqual(self.catalog["artifact_schemas"]["release_gate_report"], "contracts/release-gate-report.schema.json")

    def test_visual_review_input_and_report_schemas_are_valid_and_registered(self):
        from jsonschema import Draft202012Validator
        for filename in ("visual-review-input.schema.json", "visual-review-report.schema.json"):
            schema = json.loads((ROOT / "contracts" / filename).read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema)
        self.assertEqual(self.catalog["artifact_schemas"]["visual_review_report"], "contracts/visual-review-report.schema.json")

    def test_media_technical_qc_report_schema_is_valid_and_registered(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / "contracts" / "media-technical-qc-report.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        self.assertEqual(self.catalog["artifact_schemas"]["media_technical_qc_report"], "contracts/media-technical-qc-report.schema.json")

    def test_frame_sample_plan_and_media_evidence_schemas_are_valid(self):
        from jsonschema import Draft202012Validator
        plan = json.loads((ROOT / "contracts" / "frame-sample-plan.schema.json").read_text(encoding="utf-8"))
        manifest = json.loads((ROOT / "contracts" / "media-frame-evidence.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(plan)
        Draft202012Validator.check_schema(manifest)
        self.assertEqual(self.catalog["artifact_schemas"]["media_frame_evidence"], "contracts/media-frame-evidence.schema.json")

    def test_sync_marker_example_validates_against_contract(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / "contracts" / "sync-marker-set.schema.json").read_text(encoding="utf-8"))
        example = json.loads((ROOT / "examples" / "sync-marker-set.example.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        self.assertEqual(list(Draft202012Validator(schema).iter_errors(example)), [])

    def test_media_sync_report_schema_is_closed_and_registered(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / "contracts" / "media-sync-report.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(self.catalog["artifact_schemas"]["media_sync_report"], "contracts/media-sync-report.schema.json")
        self.assertIn("media_sync_report", self.catalog["modules"][-1]["produces"])

    def test_character_sequence_example_validates_against_contract(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / "contracts" / "continuity-sequence.schema.json").read_text(encoding="utf-8"))
        example = json.loads((ROOT / "examples" / "character-continuity-sequence.example.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        self.assertEqual(list(Draft202012Validator(schema).iter_errors(example)), [])

    def test_spatial_sequence_schema_and_example_validate(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / "contracts" / "shot-spatial-sequence.schema.json").read_text(encoding="utf-8"))
        example = json.loads((ROOT / "examples" / "shot-spatial-sequence.example.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        self.assertEqual(list(Draft202012Validator(schema).iter_errors(example)), [])
        self.assertEqual(self.catalog["artifact_schemas"]["shot_spatial_sequence"], "contracts/shot-spatial-sequence.schema.json")

    def test_continuity_sequence_schema_declares_spatial_contract(self):
        schema = json.loads((ROOT / "contracts" / "continuity-sequence.schema.json").read_text(encoding="utf-8"))
        self.assertFalse(schema["additionalProperties"])
        self.assertTrue({"project_id", "shot_order", "states", "events"}.issubset(set(schema["required"])))
        self.assertIn("shot_contexts", schema["properties"])
        self.assertIn("shot_specs", schema["properties"])
        self.assertIn("vector3", schema["$defs"])

    def test_frame_based_audio_and_timeline_require_frame_rate(self):
        audio = json.loads((ROOT / "contracts" / "audio-cue.schema.json").read_text(encoding="utf-8"))
        timeline = json.loads((ROOT / "contracts" / "edit-timeline.schema.json").read_text(encoding="utf-8"))
        for schema in (audio, timeline):
            with self.subTest(schema=schema["title"]):
                self.assertTrue(any("frame_rate_fps" in str(rule) for rule in schema["allOf"]))

    def test_schema_module_identifiers_match_catalog(self):
        self.assertNotIn("example.invalid", self.schema["$id"])
        schema_ids = self.schema["properties"]["module_id"]["enum"]
        self.assertEqual(set(schema_ids), set(EXPECTED))

    def test_catalog_contains_exactly_seven_unique_modules(self):
        modules = self.catalog["modules"]
        self.assertEqual(len(modules), 7)
        self.assertEqual({m["module_id"]: m["slug"] for m in modules}, EXPECTED)
        self.assertEqual(len({m["module_id"] for m in modules}), 7)
        for module in modules:
            self.assertTrue(module["produces"])
            self.assertEqual(len(module["produces"]), len(set(module["produces"])))

    def test_m06_standard_outputs_include_optional_clip_prefix_review(self):
        source = (ROOT / "skills" / "editing" / "SKILL.md").read_text(encoding="utf-8")
        copy = (ROOT / ".agents" / "skills" / "editing" / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(source, copy)
        self.assertIn("Optional clip-prefix similarity report", source)
        self.assertIn("clip_prefix_similarity_report", source)
        self.assertIn("four dedicated machine-readable outputs", source)
        self.assertIn("do not auto-delete or auto-trim", source)

    def test_m06_clip_prefix_similarity_tool_is_documented_in_skill_and_module_map(self):
        skill = (ROOT / "skills" / "editing" / "SKILL.md").read_text(encoding="utf-8")
        copy = (ROOT / ".agents" / "skills" / "editing" / "SKILL.md").read_text(encoding="utf-8")
        module_map = (ROOT / "docs" / "module-map.md").read_text(encoding="utf-8")
        guide = ROOT / "docs" / "clip-prefix-similarity.md"
        self.assertEqual(skill, copy)
        self.assertIn("tools.clip_prefix_similarity", skill)
        self.assertTrue(guide.is_file())
        self.assertIn("clip-prefix-similarity.md", module_map)

    def test_clip_prefix_similarity_report_semantics_are_reconciled(self):
        from tools.validate_artifact import validate
        report = {
            "report_version": "1.0.0",
            "generated_at_utc": "2026-12-11T00:00:00+00:00",
            "clip_a": {
                "file_name": "short.mp4", "sha256": "a" * 64,
                "duration_seconds": 5.0, "width": 1280, "height": 720, "frame_rate": "24/1",
            },
            "clip_b": {
                "file_name": "long.mp4", "sha256": "b" * 64,
                "duration_seconds": 10.0, "width": 1280, "height": 720, "frame_rate": "24/1",
            },
            "comparison_window_seconds": 5.0,
            "sample_fps": 6.0,
            "normalized_width": 320, "normalized_height": 180,
            "frame_count": 30,
            "mean_ssim": 0.997, "min_ssim": 0.996, "max_ssim": 0.998,
            "threshold": 0.99, "status": "REVIEW_REQUIRED",
            "recommendation": "Review before concatenating.",
            "scope_boundary": "Aligned opening frames only.",
        }
        self.assertEqual(validate("clip_prefix_similarity_report", report), [])
        report["status"] = "PASS"
        errors = validate("clip_prefix_similarity_report", report)
        self.assertTrue(any("status must be REVIEW_REQUIRED" in error for error in errors))
        report["status"] = "REVIEW_REQUIRED"
        report["comparison_window_seconds"] = 6.0
        errors = validate("clip_prefix_similarity_report", report)
        self.assertTrue(any("cannot exceed clip_a duration" in error for error in errors))
        report["comparison_window_seconds"] = 5.0
        report["min_ssim"] = 0.999
        errors = validate("clip_prefix_similarity_report", report)
        self.assertTrue(any("min_ssim <= mean_ssim <= max_ssim" in error for error in errors))

    def test_m06_clip_prefix_similarity_report_is_a_declared_optional_output(self):
        import json
        catalog = json.loads(
            (ROOT / "contracts" / "module-catalog.json").read_text(encoding="utf-8")
        )
        m06 = next(item for item in catalog["modules"] if item["module_id"] == "M06")
        self.assertIn("clip_prefix_similarity_report", m06["produces"])
        self.assertEqual(
            catalog["artifact_schemas"]["clip_prefix_similarity_report"],
            "contracts/clip-prefix-similarity-report.schema.json",
        )

    def test_m07_release_required_inputs_have_unique_real_producers(self):
        modules = {item["module_id"]: set(item["produces"]) for item in self.catalog["modules"]}
        groups = self.catalog["release_required_inputs"]
        self.assertEqual(
            {group["source_module_id"] for group in groups},
            {"M01", "M02", "M03", "M04", "M05", "M06"},
        )
        seen = set()
        for group in groups:
            source = group["source_module_id"]
            artifact_types = group["artifact_types"]
            self.assertTrue(artifact_types)
            self.assertEqual(len(artifact_types), len(set(artifact_types)))
            for artifact_type in artifact_types:
                with self.subTest(source=source, artifact_type=artifact_type):
                    self.assertNotIn(artifact_type, seen)
                    self.assertIn(artifact_type, modules[source])
                    seen.add(artifact_type)
        self.assertEqual(len(seen), 33)
        self.assertIn("audio_asset", next(g["artifact_types"] for g in groups if g["source_module_id"] == "M05"))
        self.assertIn("audio_mix", next(g["artifact_types"] for g in groups if g["source_module_id"] == "M06"))

    def test_handoffs_reference_known_modules_and_declared_outputs(self):
        producers = {m["module_id"]: set(m["produces"]) for m in self.catalog["modules"]}
        seen = set()
        for handoff in self.catalog["handoffs"]:
            pair = (handoff["from"], handoff["to"])
            with self.subTest(handoff=pair):
                self.assertIn(pair[0], producers)
                self.assertIn(pair[1], producers)
                self.assertNotEqual(pair[0], pair[1])
                self.assertNotIn(pair, seen)
                seen.add(pair)
                self.assertTrue(handoff["required_artifact_types"])
                self.assertTrue(set(handoff["required_artifact_types"]).issubset(producers[pair[0]]))

    def test_all_modules_have_a_path_to_validation_or_are_validation(self):
        edges = {}
        for h in self.catalog["handoffs"]:
            edges.setdefault(h["from"], set()).add(h["to"])
        for start in EXPECTED:
            if start == "M07":
                continue
            visited = set()
            pending = [start]
            while pending:
                current = pending.pop()
                if current in visited:
                    continue
                visited.add(current)
                pending.extend(edges.get(current, set()) - visited)
            with self.subTest(module=start):
                self.assertIn("M07", visited)

    def test_catalog_and_documentation_use_same_contract_version(self):
        self.assertEqual(self.catalog["contract_version"], "1.0.0")
        doc = (ROOT / "docs" / "module-interface-contracts.md").read_text(encoding="utf-8")
        self.assertIn("Contract version:** 1.0.0", doc)
        self.assertIn("contracts/module-envelope.schema.json", doc)
        self.assertIn("contracts/module-catalog.json", doc)



    def test_every_production_module_has_a_typed_validation_handoff(self):
        handoffs = {(h["from"], h["to"]): h for h in self.catalog["handoffs"]}
        for module_id in ("M01", "M02", "M03", "M04", "M05", "M06"):
            with self.subTest(module=module_id):
                handoff = handoffs[(module_id, "M07")]
                self.assertTrue(handoff["required_artifact_types"])

    def test_each_skill_declares_its_module_id_and_synced_copy(self):
        for module_id, slug in EXPECTED.items():
            source_path = ROOT / "skills" / slug / "SKILL.md"
            copy_path = ROOT / ".agents" / "skills" / slug / "SKILL.md"
            source = source_path.read_text(encoding="utf-8")
            project_copy = copy_path.read_text(encoding="utf-8")
            with self.subTest(module=module_id):
                self.assertIn(f"This skill uses module ID `{module_id}`", source)
                self.assertEqual(source, project_copy)

    def test_catalog_declares_schema_and_contract_rules(self):
        self.assertEqual(self.catalog["schema_path"], "contracts/module-envelope.schema.json")
        self.assertTrue(self.catalog["rules"].get("continuity"))
        self.assertIn("character_continuity_sequence", self.catalog["modules"][1]["produces"])
        self.assertIn("shot_spatial_sequence", self.catalog["modules"][2]["produces"])
        self.assertIn("cross_shot_continuity_sequence", self.catalog["modules"][3]["produces"])

    def test_m07_evidence_defect_and_release_schemas_are_registered(self):
        module = next(item for item in self.catalog["modules"] if item["module_id"] == "M07")
        expected = {
            "test_report": "contracts/test-report.schema.json",
            "defect_record": "contracts/defect-record.schema.json",
            "evidence_bundle": "contracts/evidence-bundle.schema.json",
            "release_decision": "contracts/release-decision.schema.json",
        }
        for artifact_type, path in expected.items():
            self.assertEqual(self.catalog["artifact_schemas"][artifact_type], path)
            self.assertIn(artifact_type, module["produces"])
            self.assertTrue((ROOT / path).is_file())

    def test_m07_governance_schemas_are_registered_and_produced(self):
        module = next(item for item in self.catalog["modules"] if item["module_id"] == "M07")
        for artifact_type, filename in (
            ("test_report", "test-report.schema.json"),
            ("defect_record", "defect-record.schema.json"),
            ("evidence_bundle", "evidence-bundle.schema.json"),
            ("release_decision", "release-decision.schema.json"),
        ):
            self.assertIn(artifact_type, module["produces"])
            self.assertEqual(self.catalog["artifact_schemas"][artifact_type], f"contracts/{filename}")

    def test_m06_editing_schemas_are_registered_and_edl_is_handed_to_validation(self):
        module = next(item for item in self.catalog["modules"] if item["module_id"] == "M06")
        self.assertIn("edit_decision_list", module["produces"])
        self.assertIn("sync_report", module["produces"])
        self.assertIn("export_manifest", module["produces"])
        for artifact_type, filename in (
            ("edit_decision_list", "edit-decision-list.schema.json"),
            ("sync_report", "edit-sync-report.schema.json"),
            ("export_manifest", "export-manifest.schema.json"),
        ):
            self.assertEqual(self.catalog["artifact_schemas"][artifact_type], f"contracts/{filename}")
        handoffs = {(item["from"], item["to"]): item for item in self.catalog["handoffs"]}
        self.assertIn("edit_decision_list", handoffs[("M06", "M07")]["required_artifact_types"])

    def test_m05_dialogue_and_mix_schemas_are_registered_and_produced(self):
        module = next(item for item in self.catalog["modules"] if item["module_id"] == "M05")
        self.assertIn("dialogue_track_plan", module["produces"])
        self.assertIn("audio_mix_spec", module["produces"])
        self.assertEqual(self.catalog["artifact_schemas"]["dialogue_track_plan"], "contracts/dialogue-track-plan.schema.json")
        self.assertEqual(self.catalog["artifact_schemas"]["audio_mix_spec"], "contracts/audio-mix-spec.schema.json")
        self.assertEqual(self.catalog["artifact_schemas"]["audio_cue_sheet"], "contracts/audio-cue-sheet.schema.json")
        self.assertEqual(self.catalog["artifact_schemas"]["sync_reference_set"], "contracts/sync-reference-set.schema.json")
        self.assertTrue((ROOT / "contracts/audio-cue-sheet.schema.json").is_file())
        self.assertTrue((ROOT / "contracts/sync-reference-set.schema.json").is_file())
        handoffs = {(item["from"], item["to"]): item for item in self.catalog["handoffs"]}
        self.assertIn("audio_mix_spec", handoffs[("M05", "M06")]["required_artifact_types"])
        self.assertEqual(
            set(handoffs[("M05", "M04")]["required_artifact_types"]),
            {"dialogue_track_plan", "audio_cue_sheet"},
        )
        self.assertIn("dialogue_track_plan", handoffs[("M05", "M07")]["required_artifact_types"])

        for key in ("source_of_truth", "traceability", "status", "unknown_fields", "timebase", "synchronization"):
            with self.subTest(rule=key):
                self.assertTrue(self.catalog["rules"].get(key))

    def test_m04_typed_handoffs_include_capability_evidence_and_constraints(self):
        handoffs = {(item["from"], item["to"]): item for item in self.catalog["handoffs"]}
        self.assertEqual(
            set(handoffs[("M04", "M05")]["required_artifact_types"]),
            {"timed_shot_instruction", "generation_constraints", "model_compatibility_report"},
        )
        self.assertEqual(
            set(handoffs[("M04", "M06")]["required_artifact_types"]),
            {"video_prompt_package", "timed_shot_instruction", "generation_constraints", "cross_shot_continuity_sequence"},
        )
        self.assertEqual(
            set(handoffs[("M04", "M07")]["required_artifact_types"]),
            {"video_prompt_package", "timed_shot_instruction", "generation_constraints", "model_compatibility_report", "cross_shot_continuity_sequence"},
        )
        for artifact_type in ("video_prompt_package", "timed_shot_instruction", "generation_constraints", "model_compatibility_report"):
            self.assertIn(artifact_type, self.catalog["artifact_schemas"])
            self.assertIn(artifact_type, self.catalog["modules"][3]["produces"])

    def test_conditional_native_audio_revision_handoff_is_declared(self):
        handoffs = {(item["from"], item["to"]): item for item in self.catalog["handoffs"]}
        edge = handoffs[("M05", "M04")]
        self.assertEqual(edge["required_artifact_types"], ["dialogue_track_plan", "audio_cue_sheet"])
        self.assertEqual(edge["condition_id"], "native_audio_generation")
        self.assertIn("native audio", edge["condition"])
        audio_outputs = set(self.catalog["modules"][4]["produces"])
        self.assertTrue(set(edge["required_artifact_types"]).issubset(audio_outputs))


if __name__ == "__main__":
    unittest.main()
