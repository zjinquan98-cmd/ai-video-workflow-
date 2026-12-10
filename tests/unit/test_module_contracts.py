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
            "character_continuity_sheet": ("character-continuity.schema.json", {"project_id", "character_id", "costume", "props"}),
            "audio_cue_sheet": ("audio-cue.schema.json", {"project_id", "cue_id", "timebase", "start_time", "end_time"}),
            "edit_timeline": ("edit-timeline.schema.json", {"project_id", "timeline_id", "timebase", "tracks"}),
            "character_continuity_sequence": ("continuity-sequence.schema.json", {"project_id", "shot_order", "states", "events"}),
            "shot_spatial_sequence": ("shot-spatial-sequence.schema.json", {"project_id", "shot_order", "shot_specs", "shot_contexts"}),
            "cross_shot_continuity_sequence": ("continuity-sequence.schema.json", {"project_id", "shot_order", "states", "events"}),
            "media_sync_report": ("media-sync-report.schema.json", {"project_id", "video_asset_id", "measurement_method", "results"}),
            "media_frame_evidence": ("media-frame-evidence.schema.json", {"project_id", "video_asset_id", "samples", "sample_count"}),
            "media_technical_qc_report": ("media-technical-qc-report.schema.json", {"video_file_name", "findings", "finding_count", "status"}),
            "visual_review_report": ("visual-review-report.schema.json", {"project_id", "video_asset_id", "category_summary", "status"}),
            "release_gate_report": ("release-gate-report.schema.json", {"project_id", "video_asset_id", "video_sha256", "checks", "status"}),
            "audio_review_report": ("audio-review-report.schema.json", {"project_id", "video_asset_id", "video_sha256", "review_input_sha256", "assessment_count", "status"}),
            "audio_review_input": ("audio-review-input.schema.json", {"project_id", "video_asset_id", "video_file_name", "video_sha256", "reviewer_ref", "assessments"}),
            "edited_video": ("edited-video.schema.json", {"project_id", "video_asset_id", "file_name", "file_path", "size_bytes", "sha256"}),
            "export_manifest": ("export-manifest.schema.json", {"project_id", "video_asset_id", "edited_video_artifact_id", "file_name", "sha256", "delivery"}),
            "release_gate_execution_manifest": ("release-gate-execution-manifest.schema.json", {"project_id", "video_asset_id", "video_sha256", "frame_manifest_path", "visual_review_input_path", "shot_acceptance_dir"}),
        }
        for artifact_type, (filename, required_fields) in expected.items():
            with self.subTest(artifact_type=artifact_type):
                schema_path = ROOT / "contracts" / filename
                payload_schema = json.loads(schema_path.read_text(encoding="utf-8"))
                self.assertEqual(payload_schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
                self.assertFalse(payload_schema["additionalProperties"])
                self.assertTrue(required_fields.issubset(set(payload_schema["required"])))
                self.assertEqual(self.catalog["artifact_schemas"][artifact_type], f"contracts/{filename}")

    def test_workflow_run_plan_and_report_schemas_are_valid(self):
        from jsonschema import Draft202012Validator
        for filename in ("workflow-run-plan.schema.json", "workflow-run-report.schema.json"):
            schema = json.loads((ROOT / "contracts" / filename).read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema)
        from tools.validate_artifact import validate
        example = {
            "plan_version":"1.0.0","workflow_id":"wf001","project_id":"p1",
            "tasks":[{"task_id":"t1","module_id":"M01","module_version":"1.0.0","user_instruction":"Create story."}]
        }
        self.assertEqual(validate("workflow_run_plan", example), [])

    def test_m07_skill_passes_both_audio_review_evidence_files_to_release_gate(self):
        for relative in ("skills/validation/SKILL.md", ".agents/skills/validation/SKILL.md"):
            content = (ROOT / relative).read_text(encoding="utf-8")
            with self.subTest(skill=relative):
                self.assertIn("--audio-review-input path/to/audio-review-input.json", content)
                self.assertIn("--audio-review-report path/to/audio-review-report.json", content)
                self.assertIn("audio_review_validator", content)

    def test_external_origin_is_allowed_only_for_input_artifact_references(self):
        from jsonschema import Draft202012Validator
        for filename in ("workflow-run-plan.schema.json", "module-execution-request.schema.json"):
            schema = json.loads((ROOT / "contracts" / filename).read_text(encoding="utf-8"))
            allowed = schema["$defs"]["artifactRef"]["properties"]["source_module_id"]["enum"]
            with self.subTest(schema=filename):
                self.assertIn("EXTERNAL", allowed)

        envelope = json.loads((ROOT / "contracts" / "module-envelope.schema.json").read_text(encoding="utf-8"))
        input_origins = envelope["$defs"]["artifactRef"]["properties"]["source_module_id"]["enum"]
        output_origins = envelope["$defs"]["artifact"]["properties"]["source_module_id"]["enum"]
        self.assertIn("EXTERNAL", input_origins)
        self.assertNotIn("EXTERNAL", output_origins)
        Draft202012Validator.check_schema(envelope)

    def test_module_execution_request_schema_is_valid_and_registered(self):
        from jsonschema import Draft202012Validator
        schema = json.loads((ROOT / "contracts" / "module-execution-request.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        self.assertEqual(self.catalog["contract_version"], schema["properties"]["request_version"]["const"])
        from tools.validate_artifact import validate
        example = json.loads((ROOT / "examples" / "module-execution-request.example.json").read_text(encoding="utf-8"))
        self.assertEqual(validate("module_execution_request", example), [])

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
        for key in ("source_of_truth", "traceability", "status", "unknown_fields", "timebase", "synchronization"):
            with self.subTest(rule=key):
                self.assertTrue(self.catalog["rules"].get(key))


if __name__ == "__main__":
    unittest.main()
