"""Tests for catalog-driven module routing and handoff gates."""
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from tools.workflow_engine import WorkflowEngine, WorkflowError, main
from tools.validate_artifact import SCHEMAS


def producer_envelope(status="PASS", artifact_types=None):
    artifact_types = artifact_types or [
        "character_motivation_map", "scene_breakdown", "narrative_constraints"
    ]
    return {
        "schema_version": "1.0.0",
        "project_id": "test-project",
        "task_id": "story-task-001",
        "module_id": "M01",
        "status": status,
        "contract_version": "1.0.0",
        "module_version": "0.1.0",
        "input_artifacts": [],
        "artifacts": [
            {
                "artifact_id": f"artifact-{index}",
                "artifact_type": artifact_type,
                "title": artifact_type.replace("_", " ").title(),
                "version": "1.0.0",
                "source_module_id": "M01",
                "source_task_id": "story-task-001",
                "content_ref": f"artifacts/{artifact_type}.json",
                "media_type": "application/json",
            }
            for index, artifact_type in enumerate(artifact_types)
        ],
        "decisions": [],
        "warnings": [],
        "errors": [],
        "validation_results": [
            {
                "check_id": "STORY-STRUCTURE-001",
                "status": "PASS",
                "method": "TOOL_EXECUTION",
                "summary": "Fixture envelope passed its declared check.",
                "evidence_refs": ["evidence/story-check.json"],
            }
        ] if status == "PASS" else [],
    }


def character_envelope(artifact_types=None):
    artifact_types = artifact_types or [
        "character_bible", "character_continuity_sheet",
        "prop_state_ledger", "character_continuity_sequence",
    ]
    envelope = producer_envelope()
    envelope["module_id"] = "M02"
    envelope["task_id"] = "character-task-001"
    envelope["artifacts"] = [
        {
            "artifact_id": f"character-artifact-{index}",
            "artifact_type": artifact_type,
            "title": artifact_type.replace("_", " ").title(),
            "version": "1.0.0",
            "source_module_id": "M02",
            "source_task_id": "character-task-001",
            "content_ref": f"artifacts/{artifact_type}.json",
            "media_type": "application/json",
        }
        for index, artifact_type in enumerate(artifact_types)
    ]
    return envelope


def cinematography_envelope(artifact_types=None):
    artifact_types = artifact_types or [
        "shot_list", "camera_plan", "lighting_plan",
        "spatial_continuity_map", "shot_spatial_sequence",
    ]
    envelope = producer_envelope()
    envelope["module_id"] = "M03"
    envelope["task_id"] = "cinematography-task-001"
    envelope["artifacts"] = [
        {
            "artifact_id": f"cinematography-artifact-{index}",
            "artifact_type": artifact_type,
            "title": artifact_type.replace("_", " ").title(),
            "version": "1.0.0",
            "source_module_id": "M03",
            "source_task_id": "cinematography-task-001",
            "content_ref": f"artifacts/{artifact_type}.json",
            "media_type": "application/json",
        }
        for index, artifact_type in enumerate(artifact_types)
    ]
    return envelope


def video_prompt_envelope(artifact_types=None):
    artifact_types = artifact_types or [
        "video_prompt_package", "timed_shot_instruction",
        "generation_constraints", "model_compatibility_report", "cross_shot_continuity_sequence",
    ]
    envelope = producer_envelope()
    envelope["module_id"] = "M04"
    envelope["task_id"] = "video-prompt-task-001"
    envelope["artifacts"] = [
        {
            "artifact_id": f"video-prompt-artifact-{index}",
            "artifact_type": artifact_type,
            "title": artifact_type.replace("_", " ").title(),
            "version": "1.0.0",
            "source_module_id": "M04",
            "source_task_id": "video-prompt-task-001",
            "content_ref": f"artifacts/{artifact_type}.json",
            "media_type": "application/json",
        }
        for index, artifact_type in enumerate(artifact_types)
    ]
    return envelope


def audio_envelope(artifact_types=None):
    artifact_types = artifact_types or ["dialogue_track_plan", "audio_cue_sheet", "sync_reference_set", "audio_mix_spec"]
    envelope = producer_envelope()
    envelope["module_id"] = "M05"
    envelope["task_id"] = "audio-task-001"
    envelope["artifacts"] = [
        {
            "artifact_id": f"audio-artifact-{index}",
            "artifact_type": artifact_type,
            "title": artifact_type.replace("_", " ").title(),
            "version": "1.0.0",
            "source_module_id": "M05",
            "source_task_id": "audio-task-001",
            "content_ref": f"artifacts/{artifact_type}.json",
            "media_type": "application/json",
        }
        for index, artifact_type in enumerate(artifact_types)
    ]
    return envelope


def module_envelope(module_id, artifact_types):
    envelope = producer_envelope(artifact_types=artifact_types)
    envelope["module_id"] = module_id
    envelope["task_id"] = f"{module_id.lower()}-task-001"
    for index, artifact in enumerate(envelope["artifacts"]):
        artifact["artifact_id"] = f"{module_id.lower()}-artifact-{index}"
        artifact["source_module_id"] = module_id
        artifact["source_task_id"] = envelope["task_id"]
    return envelope


class WorkflowEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = WorkflowEngine()

    def test_catalog_artifact_schema_mappings_resolve_to_registered_schemas(self):
        produced_types = {
            artifact_type
            for module in self.engine.catalog["modules"]
            for artifact_type in module["produces"]
        }
        for artifact_type, schema_path in self.engine.catalog["artifact_schemas"].items():
            self.assertIn(artifact_type, produced_types)
            matching = [
                schema for schema in SCHEMAS.values()
                if schema.name == Path(schema_path).name
            ]
            self.assertEqual(
                len(matching), 1,
                f"{artifact_type} references unregistered or ambiguous schema {schema_path}",
            )
            self.assertTrue(matching[0].is_file())

    def test_catalog_exposes_seven_modules(self):
        self.assertEqual(len(self.engine.module_summary()), 7)

    def test_complete_story_to_character_handoff_passes(self):
        result = self.engine.check_handoff(producer_envelope(), "M02")
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(len(result["required_artifact_types"]), 3)

    def test_missing_required_artifact_blocks_handoff(self):
        envelope = producer_envelope(artifact_types=["scene_breakdown"])
        with self.assertRaisesRegex(WorkflowError, "missing required artifact types"):
            self.engine.check_handoff(envelope, "M02")

    def test_non_pass_producer_cannot_handoff(self):
        envelope = producer_envelope(status="NOT RUN")
        with self.assertRaisesRegex(WorkflowError, "producer status is NOT RUN"):
            self.engine.check_handoff(envelope, "M02")

    def test_undeclared_output_type_is_rejected(self):
        envelope = producer_envelope(artifact_types=["made_up_artifact"])
        errors = self.engine.validate_envelope(envelope)
        self.assertTrue(any("not declared as an output" in error for error in errors))

    def test_artifact_source_task_must_match_envelope_task(self):
        envelope = producer_envelope()
        envelope["artifacts"][0]["source_task_id"] = "different-task"
        errors = self.engine.validate_envelope(envelope)
        self.assertTrue(any("source_task_id must match envelope task_id" in error
                            for error in errors))

    def test_artifact_origin_must_match_envelope_module(self):
        envelope = producer_envelope()
        envelope["artifacts"][0]["source_module_id"] = "M02"
        errors = self.engine.validate_envelope(envelope)
        self.assertTrue(any("source_module_id must match" in error for error in errors))

    def test_cinematography_to_video_prompt_handoff_requires_spatial_sequence(self):
        envelope = cinematography_envelope([
            "shot_list", "camera_plan", "lighting_plan", "spatial_continuity_map"
        ])
        with self.assertRaisesRegex(WorkflowError, "shot_spatial_sequence"):
            self.engine.check_handoff(envelope, "M04")

    def test_complete_cinematography_to_video_prompt_handoff_passes(self):
        result = self.engine.check_handoff(cinematography_envelope(), "M04")
        self.assertEqual(result["status"], "PASS")
        self.assertIn("shot_spatial_sequence", result["required_artifact_types"])

    def test_complete_cinematography_to_validation_handoff_passes(self):
        result = self.engine.check_handoff(cinematography_envelope(), "M07")
        self.assertEqual(result["status"], "PASS")
        self.assertIn("shot_spatial_sequence", result["required_artifact_types"])

    def test_video_prompt_to_audio_handoff_requires_capability_report(self):
        envelope = video_prompt_envelope([
            "timed_shot_instruction", "generation_constraints"
        ])
        with self.assertRaisesRegex(WorkflowError, "model_compatibility_report"):
            self.engine.check_handoff(envelope, "M05")
        result = self.engine.check_handoff(video_prompt_envelope(), "M05")
        self.assertEqual(result["status"], "PASS")
        self.assertIn("model_compatibility_report", result["required_artifact_types"])

    def test_video_prompt_to_editing_handoff_requires_combined_sequence(self):
        envelope = video_prompt_envelope([
            "video_prompt_package", "timed_shot_instruction"
        ])
        with self.assertRaisesRegex(WorkflowError, "cross_shot_continuity_sequence"):
            self.engine.check_handoff(envelope, "M06")

    def test_complete_video_prompt_to_editing_handoff_passes(self):
        result = self.engine.check_handoff(video_prompt_envelope(), "M06")
        self.assertEqual(result["status"], "PASS")
        self.assertIn("cross_shot_continuity_sequence", result["required_artifact_types"])

    def test_video_prompt_to_validation_handoff_requires_combined_sequence(self):
        envelope = video_prompt_envelope([
            "video_prompt_package", "timed_shot_instruction", "generation_constraints"
        ])
        with self.assertRaisesRegex(WorkflowError, "cross_shot_continuity_sequence"):
            self.engine.check_handoff(envelope, "M07")

    def test_complete_video_prompt_to_validation_handoff_passes(self):
        result = self.engine.check_handoff(video_prompt_envelope(), "M07")
        self.assertEqual(result["status"], "PASS")
        self.assertIn("cross_shot_continuity_sequence", result["required_artifact_types"])

    def test_editing_to_validation_handoff_requires_decision_record(self):
        envelope = module_envelope("M06", ["edit_timeline", "edited_video", "sync_report", "export_manifest"])
        with self.assertRaisesRegex(WorkflowError, "edit_decision_list"):
            self.engine.check_handoff(envelope, "M07")
        complete = module_envelope("M06", ["edit_decision_list", "edit_timeline", "edited_video", "sync_report", "export_manifest"])
        result = self.engine.check_handoff(complete, "M07")
        self.assertEqual(result["status"], "PASS")
        self.assertIn("edit_decision_list", result["required_artifact_types"])

    def test_character_to_video_prompt_handoff_requires_continuity_sequence(self):
        envelope = character_envelope([
            "character_bible", "character_continuity_sheet", "prop_state_ledger"
        ])
        with self.assertRaisesRegex(WorkflowError, "character_continuity_sequence"):
            self.engine.check_handoff(envelope, "M04")

    def test_complete_character_to_video_prompt_handoff_passes(self):
        result = self.engine.check_handoff(character_envelope(), "M04")
        self.assertEqual(result["status"], "PASS")
        self.assertIn("character_continuity_sequence", result["required_artifact_types"])


    def test_conditional_audio_to_video_prompt_handoff_blocks_without_context(self):
        with self.assertRaisesRegex(WorkflowError, "native_audio_generation=true"):
            self.engine.check_handoff(audio_envelope(), "M04")

    def test_conditional_audio_to_video_prompt_handoff_blocks_for_post_produced_audio(self):
        with self.assertRaisesRegex(WorkflowError, "native_audio_generation=true"):
            self.engine.check_handoff(
                audio_envelope(), "M04", context={"native_audio_generation": False}
            )

    def test_audio_to_video_prompt_native_audio_handoff_passes_when_explicitly_enabled(self):
        result = self.engine.check_handoff(
            audio_envelope(), "M04", context={"native_audio_generation": True}
        )
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["required_artifact_types"], ["audio_cue_sheet", "dialogue_track_plan"])
        self.assertEqual(result["conditions_satisfied"], {"native_audio_generation": True})

    def test_conditional_audio_handoff_rejects_non_object_context(self):
        for invalid_context in ([], "native_audio_generation=true", 1):
            with self.subTest(context=invalid_context):
                with self.assertRaisesRegex(WorkflowError, "context must be a JSON object"):
                    self.engine.check_handoff(audio_envelope(), "M04", context=invalid_context)

    def test_conditional_audio_handoff_rejects_truthy_non_boolean_context(self):
        for invalid_value in (1, "true", "yes"):
            with self.subTest(value=invalid_value):
                with self.assertRaisesRegex(WorkflowError, "native_audio_generation=true"):
                    self.engine.check_handoff(
                        audio_envelope(), "M04",
                        context={"native_audio_generation": invalid_value},
                    )

    def test_audio_to_video_prompt_handoff_requires_cue_sheet(self):
        envelope = audio_envelope(["dialogue_track_plan", "sync_reference_set"])
        with self.assertRaisesRegex(WorkflowError, "audio_cue_sheet"):
            self.engine.check_handoff(
                envelope, "M04", context={"native_audio_generation": True}
            )

    def test_cli_check_handoff_accepts_explicit_native_audio_context(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            producer_path = root / "producer.json"
            context_path = root / "context.json"
            producer_path.write_text(json.dumps(audio_envelope()), encoding="utf-8")
            context_path.write_text(
                json.dumps({"native_audio_generation": True}), encoding="utf-8"
            )
            output = StringIO()
            argv = [
                "workflow_engine", "check-handoff",
                "--producer-envelope", str(producer_path),
                "--consumer", "M04",
                "--context", str(context_path),
            ]
            with patch("sys.argv", argv), redirect_stdout(output):
                exit_code = main()
            self.assertEqual(exit_code, 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(
                result["conditions_satisfied"], {"native_audio_generation": True}
            )

    def test_module_readiness_covers_root_character_and_cinematography_modules(self):
        root = self.engine.check_module_readiness([], "M01")
        self.assertEqual(root["status"], "PASS")
        self.assertEqual(root["required_producers"], [])
        story_for_character = self.engine.check_module_readiness(
            [producer_envelope()], "M02"
        )
        self.assertEqual(story_for_character["required_producers"], ["M01"])
        story_for_camera = producer_envelope(
            artifact_types=["narrative_outline", "scene_breakdown", "narrative_constraints"]
        )
        story_for_camera["artifacts"][0]["artifact_id"] = "camera-story-0"
        story_for_camera["artifacts"][1]["artifact_id"] = "camera-story-1"
        story_for_camera["artifacts"][2]["artifact_id"] = "camera-story-2"
        camera = self.engine.check_module_readiness([story_for_camera], "M03")
        self.assertEqual(camera["required_producers"], ["M01"])

    def _engine_with_artifact_root(self, root):
        contracts = root / "contracts"
        contracts.mkdir(parents=True, exist_ok=True)
        source_catalog = self.engine.root / "contracts/module-catalog.json"
        catalog_text = source_catalog.read_text(encoding="utf-8")
        (contracts / "module-catalog.json").write_text(catalog_text, encoding="utf-8")
        catalog = json.loads(catalog_text)
        for relative_schema in catalog.get("artifact_schemas", {}).values():
            source_schema = self.engine.root / relative_schema
            target_schema = root / relative_schema
            target_schema.parent.mkdir(parents=True, exist_ok=True)
            target_schema.write_text(source_schema.read_text(encoding="utf-8"), encoding="utf-8")
        return WorkflowEngine(root=root)

    def test_content_verification_blocks_m04_without_all_four_payloads(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            envelope = producer_envelope(artifact_types=[])
            envelope["module_id"] = "M04"
            envelope["task_id"] = "video-prompt-task-001"
            envelope["artifacts"] = []
            with self.assertRaisesRegex(
                WorkflowError, "M04 content verification requires all four structured payloads"
            ):
                engine._validate_artifact_contents(envelope)

    def test_content_verification_reads_json_and_reports_schema_coverage(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            envelope = producer_envelope(artifact_types=["narrative_constraints"])
            envelope["module_id"] = "SCHEMA_ONLY"  # Isolated schema-coverage test; full module bundles are tested separately.
            payload = {
                "project_id": "test-project", "register_id": "constraints-1",
                "global_constraints": {
                    "point_of_view": "Third-person limited", "tone": ["grounded"],
                    "continuity_policy": "Track states across shots",
                    "physical_realism_policy": "Actions obey ordinary physical laws"
                },
                "constraints": [{
                    "constraint_id": "constraint-1", "category": "spatial_continuity",
                    "scope": "sequence", "rule": "Keep the kitchen layout fixed",
                    "severity": "critical", "rationale": "Prevent geography drift",
                    "enforcement_method": "Use a fixed spatial reference map",
                    "validation_method": "Compare every shot against the spatial map",
                    "applies_to_ids": ["scene-1"], "evidence_ref": "story/constraints.md#1"
                }]
            }
            (artifacts_dir / "narrative_constraints.json").write_text(
                json.dumps(payload), encoding="utf-8"
            )
            result = engine._validate_artifact_contents(envelope)
            self.assertEqual(result["structure_only_artifact_ids"], [])
            self.assertEqual(result["schema_validated_artifact_ids"], ["artifact-0"])

    def test_content_verification_binds_m04_prompt_sources_to_actual_upstream_artifacts(self):
        import hashlib
        from test_m02_bundle_validator import M02BundleValidatorTests
        from test_m03_bundle_validator import M03BundleValidatorTests
        from test_m04_bundle_validator import M04BundleValidatorTests

        character = M02BundleValidatorTests()
        character.setUp()
        camera = M03BundleValidatorTests()
        camera.setUp()
        prompt = M04BundleValidatorTests()
        prompt.setUp()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            payloads = {
                "character_bible": character.bible,
                "character_continuity_sheet": character.sheet,
                "prop_state_ledger": character.props,
                "character_continuity_sequence": character.sequence,
                "shot_list": camera.shot_specs[0],
                "camera_plan": camera.camera_plan,
                "lighting_plan": camera.lighting_plan,
                "spatial_continuity_map": camera.spatial_map,
                "shot_spatial_sequence": camera.sequence,
            }
            prompt.package["project_id"] = "p"
            prompt.timed["project_id"] = "p"
            prompt.constraints["project_id"] = "p"
            prompt.compatibility["project_id"] = "p"
            input_sources = []
            source_refs = []
            for index, (artifact_type, payload) in enumerate(payloads.items()):
                path = artifacts_dir / f"{artifact_type}.json"
                path.write_text(json.dumps(payload), encoding="utf-8")
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                source_module = "M02" if artifact_type in {
                    "character_bible", "character_continuity_sheet", "prop_state_ledger",
                    "character_continuity_sequence",
                } else "M03"
                artifact_id = f"upstream-{index}"
                input_sources.append({
                    "artifact_id": artifact_id, "artifact_type": artifact_type,
                    "version": "1.0.0", "source_module_id": source_module,
                    "source_task_id": f"{source_module.lower()}-task",
                    "content_ref": f"artifacts/{artifact_type}.json",
                    "media_type": "application/json",
                })
                source_refs.append({
                    "artifact_id": artifact_id, "artifact_type": artifact_type,
                    "version": "1.0.0", "sha256": digest,
                })
            prompt.package["source_artifact_refs"] = source_refs
            output_payloads = {
                "video_prompt_package": prompt.package,
                "timed_shot_instruction": prompt.timed,
                "generation_constraints": prompt.constraints,
                "model_compatibility_report": prompt.compatibility,
            }
            envelope = module_envelope("M04", list(output_payloads))
            envelope["project_id"] = "p"
            envelope["input_artifacts"] = input_sources
            for artifact in envelope["artifacts"]:
                artifact["media_type"] = "application/json"
            for artifact_type, payload in output_payloads.items():
                (artifacts_dir / f"{artifact_type}.json").write_text(json.dumps(payload), encoding="utf-8")
            from tools.validate_artifact import validate
            self.assertEqual(validate("module_envelope", envelope), [])
            result = engine._validate_artifact_contents(envelope)
            self.assertEqual(result["m04_bundle_status"], "PASS")

            envelope["input_artifacts"][0]["source_module_id"] = "M01"
            with self.assertRaisesRegex(WorkflowError, "must originate from M02"):
                engine._validate_artifact_contents(envelope)
            envelope["input_artifacts"][0]["source_module_id"] = "M02"

            prompt.package["source_artifact_refs"][0]["sha256"] = "f" * 64
            (artifacts_dir / "video_prompt_package.json").write_text(
                json.dumps(prompt.package), encoding="utf-8"
            )
            with self.assertRaisesRegex(WorkflowError, "sha256 does not match the supplied upstream artifact"):
                engine._validate_artifact_contents(envelope)

    def test_content_verification_runs_m05_cross_module_audio_gate(self):
        import hashlib
        from test_m05_bundle_validator import M05BundleValidatorTests

        fixture = M05BundleValidatorTests()
        fixture.setUp()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            dialogue_path = artifacts_dir / "dialogue_script.json"
            dialogue_path.write_text(json.dumps(fixture.dialogue_script), encoding="utf-8")
            fixture.dialogue_plan["source_dialogue_refs"][0]["sha256"] = hashlib.sha256(
                dialogue_path.read_bytes()
            ).hexdigest()
            payloads = {
                "dialogue_track_plan": fixture.dialogue_plan,
                "audio_cue_sheet": {
                    "project_id": "p", "cue_sheet_id": "cue-sheet-1",
                    "version": "1.0.0", "cues": fixture.audio_cues,
                },
                "sync_reference_set": {
                    "project_id": "p", "reference_set_id": "sync-set-1",
                    "version": "1.0.0", "references": fixture.sync_references,
                },
                "audio_mix_spec": fixture.mix_spec,
                "dialogue_script": fixture.dialogue_script,
                "voice_identity_spec": fixture.voice_identity,
                "timed_shot_instruction": fixture.timed_shots,
            }
            envelope = module_envelope("M05", [
                "dialogue_track_plan", "audio_cue_sheet", "sync_reference_set",
                "audio_mix_spec", "audio_asset",
            ])
            envelope["project_id"] = "p"
            envelope["input_artifacts"] = [
                {
                    "artifact_id": artifact_id, "artifact_type": artifact_type,
                    "version": "1.0.0", "source_module_id": source_module,
                    "source_task_id": f"{source_module.lower()}-task",
                    "content_ref": f"artifacts/{artifact_type}.json",
                    "media_type": "application/json",
                }
                for artifact_id, artifact_type, source_module in [
                    ("script-1", "dialogue_script", "M01"),
                    ("voice-spec-1", "voice_identity_spec", "M02"),
                    ("timed-shots-1", "timed_shot_instruction", "M04"),
                ]
            ]
            for artifact in envelope["artifacts"]:
                artifact["content_ref"] = (
                    "artifacts/audio_asset.wav" if artifact["artifact_type"] == "audio_asset"
                    else f"artifacts/{artifact['artifact_type']}.json"
                )
                if artifact["artifact_type"] == "audio_asset":
                    artifact["artifact_id"] = "audio-1"
                    artifact["media_type"] = "audio/wav"
                else:
                    artifact["media_type"] = "application/json"
            for artifact_type, payload in payloads.items():
                (artifacts_dir / f"{artifact_type}.json").write_text(json.dumps(payload), encoding="utf-8")
            audio_bytes = b"fixture audio bytes"
            (artifacts_dir / "audio_asset.wav").write_bytes(audio_bytes)
            audio_artifact = next(a for a in envelope["artifacts"] if a["artifact_type"] == "audio_asset")
            audio_artifact["sha256"] = hashlib.sha256(audio_bytes).hexdigest()
            from tools.validate_artifact import validate
            self.assertEqual(validate("module_envelope", envelope), [])
            result = engine._validate_artifact_contents(envelope)
            self.assertEqual(result["m05_bundle_status"], "PASS")
            envelope["input_artifacts"][1]["source_module_id"] = "M01"
            with self.assertRaisesRegex(WorkflowError, "voice_identity_spec must originate from M02"):
                engine._validate_artifact_contents(envelope)

    def test_content_verification_runs_m06_edit_export_gate(self):
        import hashlib
        from test_m05_bundle_validator import M05BundleValidatorTests
        from test_m06_bundle_validator import M06BundleValidatorTests

        fixture = M06BundleValidatorTests()
        fixture.setUp()
        audio_fixture = M05BundleValidatorTests()
        audio_fixture.setUp()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            video_bytes, audio_bytes, source_audio_bytes = (
                b"edited video bytes", b"mixed audio bytes", b"source audio bytes"
            )
            video_path = artifacts_dir / "edited_video.mp4"
            audio_path = artifacts_dir / "audio_mix.wav"
            source_audio_path = artifacts_dir / "source_audio.wav"
            video_path.write_bytes(video_bytes)
            audio_path.write_bytes(audio_bytes)
            source_audio_path.write_bytes(source_audio_bytes)
            video_hash = hashlib.sha256(video_bytes).hexdigest()
            audio_hash = hashlib.sha256(audio_bytes).hexdigest()
            source_audio_hash = hashlib.sha256(source_audio_bytes).hexdigest()
            fixture.video_asset.update({"sha256": video_hash, "content_ref": "artifacts/edited_video.mp4"})
            fixture.audio_asset.update({"sha256": audio_hash, "content_ref": "artifacts/audio_mix.wav"})
            fixture.sync_report.update({"video_sha256": video_hash, "audio_sha256": audio_hash})
            fixture.sync_report["results"][0].update({
                "event_id": "phase-1", "cue_id": "cue-1",
                "expected_relationship": "simultaneous", "expected_offset": 0,
                "tolerance": 0.05, "measurement_unit": "seconds",
            })
            fixture.edit_timeline["tracks"][0]["clips"][0]["sync_event_refs"] = ["phase-1"]
            fixture.export_manifest["actual_output"].update({
                "sha256": video_hash, "content_ref": "artifacts/edited_video.mp4"
            })
            source_audio_ref = {
                "asset_id": "source-audio-1", "asset_type": "audio_asset",
                "version": "1.0.0", "sha256": source_audio_hash,
            }
            fixture.edl["source_asset_refs"].append(source_audio_ref)
            fixture.export_manifest["source_asset_refs"].append(dict(source_audio_ref))
            audio_fixture.mix_spec["stems"][0]["source_asset_ids"] = ["source-audio-1"]
            fixture.edl["decisions"].append({
                "decision_id": "decision-audio-1", "sequence": 2, "clip_id": "audio-clip-1",
                "source_asset_id": "source-audio-1", "source_asset_version": "1.0.0",
                "scene_id": "scene-1", "shot_id": "shot-1", "track_id": "dialogue-main",
                "source_in": 0, "source_out": 5, "timeline_start": 0, "timeline_end": 5,
                "narrative_purpose": "Place the synchronized dialogue cue.", "audio_behavior": "carry",
                "transition_in": {"type": "cut", "duration": 0},
                "transition_out": {"type": "cut", "duration": 0},
                "continuity_review_status": "PASS",
            })
            fixture.edit_timeline["tracks"].append({
                "track_id": "dialogue-main", "track_type": "dialogue",
                "clips": [{
                    "clip_id": "audio-clip-1", "source_asset_id": "source-audio-1",
                    "source_asset_version": "1.0.0", "source_in": 0, "source_out": 5,
                    "timeline_start": 0, "timeline_end": 5,
                    "audio_cue_refs": ["cue-1"], "sync_event_refs": [],
                }],
            })
            payloads = {
                "edit_decision_list": fixture.edl,
                "edit_timeline": fixture.edit_timeline,
                "cross_shot_continuity_sequence": fixture.continuity,
                "sync_report": fixture.sync_report,
                "export_manifest": fixture.export_manifest,
                "audio_cue_sheet": {
                    "project_id": "p", "cue_sheet_id": "cue-sheet-1",
                    "version": "1.0.0", "cues": audio_fixture.audio_cues,
                },
                "sync_reference_set": {
                    "project_id": "p", "reference_set_id": "sync-set-1",
                    "version": "1.0.0", "references": audio_fixture.sync_references,
                },
                "audio_mix_spec": audio_fixture.mix_spec,
            }
            envelope = module_envelope("M06", [
                "edit_decision_list", "edit_timeline", "sync_report",
                "export_manifest", "edited_video", "audio_mix",
            ])
            envelope["project_id"] = "p"
            envelope["input_artifacts"] = [
                {
                    "artifact_id": "continuity-sequence-ref-1",
                    "artifact_type": "cross_shot_continuity_sequence",
                    "version": "1.0.0", "source_module_id": "M04",
                    "source_task_id": "m04-task",
                    "content_ref": "artifacts/cross_shot_continuity_sequence.json",
                    "media_type": "application/json",
                },
                {
                    "artifact_id": "cue-sheet-1", "artifact_type": "audio_cue_sheet",
                    "version": "1.0.0", "source_module_id": "M05",
                    "source_task_id": "m05-task", "content_ref": "artifacts/audio_cue_sheet.json",
                    "media_type": "application/json",
                },
                {
                    "artifact_id": "sync-set-1", "artifact_type": "sync_reference_set",
                    "version": "1.0.0", "source_module_id": "M05",
                    "source_task_id": "m05-task", "content_ref": "artifacts/sync_reference_set.json",
                    "media_type": "application/json",
                },
                {
                    "artifact_id": "mix-spec-1", "artifact_type": "audio_mix_spec",
                    "version": "1.0.0", "source_module_id": "M05",
                    "source_task_id": "m05-task", "content_ref": "artifacts/audio_mix_spec.json",
                    "media_type": "application/json",
                },
                {
                    "artifact_id": "source-audio-1", "artifact_type": "audio_asset",
                    "version": "1.0.0", "source_module_id": "M05",
                    "source_task_id": "m05-task", "content_ref": "artifacts/source_audio.wav",
                    "media_type": "audio/wav",
                },
            ]
            for artifact in envelope["artifacts"]:
                if artifact["artifact_type"] == "edited_video":
                    artifact.update({
                        "artifact_id": "video-1", "content_ref": "artifacts/edited_video.mp4",
                        "media_type": "video/mp4", "sha256": video_hash,
                    })
                elif artifact["artifact_type"] == "audio_mix":
                    artifact.update({
                        "artifact_id": "audio-1", "content_ref": "artifacts/audio_mix.wav",
                        "media_type": "audio/wav", "sha256": audio_hash,
                    })
                else:
                    artifact["media_type"] = "application/json"
            for artifact_type, payload in payloads.items():
                (artifacts_dir / f"{artifact_type}.json").write_text(json.dumps(payload), encoding="utf-8")
            from tools.validate_artifact import validate
            self.assertEqual(validate("module_envelope", envelope), [])
            result = engine._validate_artifact_contents(envelope)
            self.assertEqual(result["m06_bundle_status"], "PASS")
            envelope["input_artifacts"][0]["source_module_id"] = "M03"
            with self.assertRaisesRegex(WorkflowError, "cross_shot_continuity_sequence must originate from M04"):
                engine._validate_artifact_contents(envelope)

    def test_content_verification_runs_m07_evidence_graph_gate(self):
        import hashlib
        from test_m07_bundle_validator import M07BundleValidatorTests

        fixture = M07BundleValidatorTests()
        fixture.setUp()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            envelope = module_envelope("M07", ["test_report", "defect_record", "evidence_bundle", "release_decision"])
            envelope["project_id"] = "p"
            # Exercise the isolated M07 evidence graph; production envelopes must include all upstream inputs.
            envelope.pop("input_artifacts", None)
            payloads = {
                "test_report": fixture.test_report,
                "defect_record": fixture.defect,
                "evidence_bundle": fixture.evidence_bundle,
                "release_decision": fixture.release,
            }
            for index, item in enumerate(fixture.evidence_bundle["items"]):
                evidence_path = root / item["content_ref"]
                evidence_path.parent.mkdir(parents=True, exist_ok=True)
                content = f"evidence-{index}".encode("utf-8")
                evidence_path.write_bytes(content)
                item["sha256"] = hashlib.sha256(content).hexdigest()
            fixture.release["candidate_asset_refs"][0]["sha256"] = next(
                item["sha256"] for item in fixture.evidence_bundle["items"] if item["evidence_type"] == "video"
            )
            for artifact_type, payload in payloads.items():
                (artifacts_dir / f"{artifact_type}.json").write_text(json.dumps(payload), encoding="utf-8")
            result = engine._validate_artifact_contents(envelope)
            self.assertEqual(result["m07_bundle_status"], "PASS")
            self.assertEqual(len(result["schema_validated_artifact_ids"]), 4)

    def test_content_verification_rejects_m07_missing_evidence_bytes(self):
        import hashlib
        from test_m07_bundle_validator import M07BundleValidatorTests

        fixture = M07BundleValidatorTests()
        fixture.setUp()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            envelope = module_envelope("M07", ["test_report", "defect_record", "evidence_bundle", "release_decision"])
            envelope["project_id"] = "p"
            # Exercise the isolated M07 evidence graph; production envelopes must include all upstream inputs.
            envelope.pop("input_artifacts", None)
            payloads = {
                "test_report": fixture.test_report,
                "defect_record": fixture.defect,
                "evidence_bundle": fixture.evidence_bundle,
                "release_decision": fixture.release,
            }
            for index, item in enumerate(fixture.evidence_bundle["items"]):
                evidence_path = root / item["content_ref"]
                evidence_path.parent.mkdir(parents=True, exist_ok=True)
                content = f"evidence-{index}".encode("utf-8")
                evidence_path.write_bytes(content)
                item["sha256"] = hashlib.sha256(content).hexdigest()
            fixture.release["candidate_asset_refs"][0]["sha256"] = next(
                item["sha256"] for item in fixture.evidence_bundle["items"] if item["evidence_type"] == "video"
            )
            (root / "logs" / "ci.txt").write_bytes(b"tampered")
            for artifact_type, payload in payloads.items():
                (artifacts_dir / f"{artifact_type}.json").write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(WorkflowError, "M07 cross-artifact governance acceptance failed"):
                engine._validate_artifact_contents(envelope)

    def test_content_verification_runs_m01_story_bundle_gate(self):
        from test_m01_bundle_validator import M01BundleValidatorTests

        fixture = M01BundleValidatorTests()
        fixture.setUp()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            artifact_types = [
                "story_concept", "narrative_outline", "scene_breakdown",
                "character_motivation_map", "dialogue_script", "causal_chain", "narrative_constraints",
            ]
            envelope = producer_envelope(artifact_types=artifact_types)
            envelope["project_id"] = "p"
            payloads = {
                "story_concept": fixture.story,
                "narrative_outline": fixture.outline,
                "scene_breakdown": fixture.scenes,
                "character_motivation_map": fixture.motivation,
                "dialogue_script": fixture.dialogue,
                "causal_chain": fixture.causal,
                "narrative_constraints": fixture.constraints,
            }
            for artifact_type, payload in payloads.items():
                (artifacts_dir / f"{artifact_type}.json").write_text(json.dumps(payload), encoding="utf-8")
            result = engine._validate_artifact_contents(envelope)
            self.assertEqual(result["m01_bundle_status"], "PASS")
            self.assertEqual(len(result["schema_validated_artifact_ids"]), 7)

    def test_content_verification_runs_m02_character_bundle_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            envelope = character_envelope(["character_bible", "character_continuity_sheet", "prop_state_ledger", "voice_identity_spec", "character_continuity_sequence"])
            payloads = {
                "character_bible": {
                    "project_id": "test-project", "bible_id": "bible-1", "version": "1.0.0",
                    "characters": [{
                        "character_id": "character-1", "canonical_name": "Mina", "role": "protagonist",
                        "age_range": "adult",
                        "physical_profile": {"height_build": "average", "face": "oval", "hair": "dark", "skin_tone": "warm", "posture": "upright"},
                        "distinctive_features": ["eyebrow scar"],
                        "voice_profile": {"pitch": "mid", "timbre": "warm", "accent": "Mandarin", "speech_rhythm": "measured", "vocal_mannerisms": []},
                        "personality_traits": ["observant"], "behavioral_patterns": ["checks exits"],
                        "relationships": [], "identity_anchors": ["eyebrow scar"], "evidence_ref": "character/mina.md"
                    }]
                },
                "character_continuity_sheet": {
                    "project_id": "test-project", "sheet_id": "sheet-1", "version": "1.0.0",
                    "characters": [{
                        "character_id": "character-1", "identity_ref": "character/mina.md",
                        "canonical_appearance": "Dark hair and eyebrow scar.",
                        "baseline_wardrobe": [{"garment_id": "coat-1", "description": "Navy coat", "color": "navy", "continuity_anchor": "Two buttons"}],
                        "states": [{
                            "state_id": "state-1", "sequence": 1, "scene_id": "scene-1", "shot_ids": ["shot-1"],
                            "appearance_delta": "Baseline", "wardrobe_state": ["Navy coat"], "accessory_state": ["Brass key"],
                            "physical_condition": "Uninjured", "action": "Standing by the door.", "evidence_ref": "states/1"
                        }]
                    }]
                },
                "prop_state_ledger": {
                    "project_id": "test-project", "ledger_id": "props-1", "version": "1.0.0",
                    "props": [{
                        "prop_id": "key-1", "canonical_name": "Brass key", "description": "Worn brass key.",
                        "initial_state": "On counter", "initial_location": "Kitchen counter",
                        "custodian_character_ids": ["character-1"], "state_transitions": [],
                        "continuity_anchors": ["Blue thread"], "evidence_ref": "props/key-1"
                    }]
                },
                "voice_identity_spec": {
                    "project_id": "test-project", "spec_id": "voice-1", "version": "1.0.0",
                    "voices": [{
                        "voice_id": "voice-1", "character_id": "character-1", "language": "zh-CN",
                        "accent": "Mandarin", "perceived_age": "Adult", "pitch_range": "Mid",
                        "timbre": "Warm", "resonance": "Balanced", "articulation": "Clear",
                        "speech_rhythm": "Measured", "emotional_baseline": "Restrained",
                        "pronunciation_rules": [], "consistency_anchors": ["Warm mid-register"],
                        "avoidance_rules": [], "reference_basis": "Approved voice brief."
                    }]
                },
                "character_continuity_sequence": {
                    "project_id": "test-project", "shot_order": ["shot-1"],
                    "states": [{"state_id": "state-1"}], "events": []
                }
            }
            from test_m01_bundle_validator import M01BundleValidatorTests
            story = M01BundleValidatorTests()
            story.setUp()
            story.motivation["project_id"] = "test-project"
            story.scenes["project_id"] = "test-project"
            story.constraints["project_id"] = "test-project"
            upstream_payloads = {
                "character_motivation_map": story.motivation,
                "scene_breakdown": story.scenes,
                "narrative_constraints": story.constraints,
            }
            envelope["input_artifacts"] = [
                {
                    "artifact_id": payload["map_id"] if artifact_type == "character_motivation_map"
                    else payload["breakdown_id"] if artifact_type == "scene_breakdown"
                    else payload["register_id"],
                    "artifact_type": artifact_type, "version": "1.0.0",
                    "source_module_id": "M01", "source_task_id": "m01-task",
                    "content_ref": f"artifacts/{artifact_type}.json",
                    "media_type": "application/json",
                }
                for artifact_type, payload in upstream_payloads.items()
            ]
            for artifact_type, payload in upstream_payloads.items():
                (artifacts_dir / f"{artifact_type}.json").write_text(json.dumps(payload), encoding="utf-8")
            for artifact_type, payload in payloads.items():
                (artifacts_dir / f"{artifact_type}.json").write_text(json.dumps(payload), encoding="utf-8")
            result = engine._validate_artifact_contents(envelope)
            self.assertEqual(result["m02_bundle_status"], "PASS")
            self.assertEqual(len(result["schema_validated_artifact_ids"]), 8)
            envelope["input_artifacts"][0]["source_module_id"] = "M02"
            with self.assertRaisesRegex(WorkflowError, "must originate from M01"):
                engine._validate_artifact_contents(envelope)

    def test_content_verification_uses_dedicated_m05_collection_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            envelope = audio_envelope(["audio_cue_sheet"])
            envelope["module_id"] = "SCHEMA_ONLY"
            payload = {
                "project_id": "test-project", "cue_sheet_id": "cue-sheet-1",
                "version": "1.0.0", "cues": [{
                    "project_id": "test-project", "scene_id": "scene-1", "shot_id": "shot-1",
                    "cue_id": "cue-1", "cue_type": "foley", "source_ref": "audio/foley.wav",
                    "timebase": {"unit": "seconds"}, "start_time": 0.5, "end_time": 1.0
                }]
            }
            (artifacts_dir / "audio_cue_sheet.json").write_text(
                json.dumps(payload), encoding="utf-8"
            )
            result = engine._validate_artifact_contents(envelope)
            self.assertEqual(result["schema_validated_artifact_ids"], ["audio-artifact-0"])
            self.assertEqual(result["structure_only_artifact_ids"], [])

    def test_content_verification_runs_m03_cross_artifact_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            envelope = cinematography_envelope()
            payloads = {
                "shot_list": {
                    "project_id": "test-project", "scene_id": "scene-1", "shot_id": "shot-1",
                    "duration_seconds": 5, "frame_rate_fps": 24,
                    "framing": {"shot_size": "wide", "angle": "Eye level", "start_frame": "Wide", "end_frame": "Wide"},
                    "camera": {
                        "camera_id": "camera-1", "lens": {"focal_length_mm": 35},
                        "movement": {
                            "type": "static", "start_position_m": {"x": 0, "y": 0, "z": 1},
                            "end_position_m": {"x": 0, "y": 0, "z": 1},
                            "path_m": [{"x": 0, "y": 0, "z": 1}, {"x": 0, "y": 0, "z": 1}],
                            "speed_mps": 0, "duration_seconds": 5
                        }
                    },
                    "lighting": {"key_light_direction": "Left", "continuity_notes": "Stable."},
                    "blocking": [], "continuity_constraints": []
                },
                "camera_plan": {
                    "project_id": "test-project", "plan_id": "camera-1", "version": "1.0.0",
                    "shots": [{
                        "shot_id": "shot-1", "scene_id": "scene-1", "story_purpose": "Establish geography.",
                        "framing": "Wide", "camera_height": "Eye level", "lens_intention": "Natural",
                        "focus_behavior": "Deep focus",
                        "movement": {"type": "static", "path": "Locked", "speed": "None", "start": "Wide", "end": "Wide"},
                        "start_framing": "Wide", "end_framing": "Wide", "screen_direction": "Left to right",
                        "axis_id": "axis-1", "camera_side": "A", "evidence_ref": "camera/shot-1"
                    }]
                },
                "lighting_plan": {
                    "project_id": "test-project", "plan_id": "lighting-1", "version": "1.0.0",
                    "setups": [{
                        "setup_id": "light-1", "scene_id": "scene-1", "key_source": "Window",
                        "direction": "Left", "quality": "Soft", "color_temperature": "5600K",
                        "exposure_intention": "Natural", "continuity_anchors": ["Window key from left"],
                        "evidence_ref": "lighting/scene-1"
                    }]
                },
                "spatial_continuity_map": {
                    "project_id": "test-project", "map_id": "space-1", "version": "1.0.0",
                    "spaces": [{
                        "space_id": "room-1", "scene_id": "scene-1", "orientation_anchor": "Window north",
                        "zones": [{"zone_id": "left", "description": "Left side"}],
                        "character_positions": [], "movement_paths": [], "evidence_ref": "space/room-1"
                    }]
                },
                "shot_spatial_sequence": {
                    "project_id": "test-project", "shot_order": ["shot-1"],
                    "shot_specs": [{"project_id": "test-project", "scene_id": "scene-1", "shot_id": "shot-1"}],
                    "shot_contexts": [{"shot_id": "shot-1", "scene_id": "scene-1", "axis_id": "axis-1", "camera_side": "A"}]
                }
            }
            from test_m01_bundle_validator import M01BundleValidatorTests
            from test_m02_bundle_validator import M02BundleValidatorTests
            story = M01BundleValidatorTests()
            story.setUp()
            character = M02BundleValidatorTests()
            character.setUp()
            story.scenes["project_id"] = "test-project"
            character.bible["project_id"] = "test-project"
            envelope["input_artifacts"] = [
                {
                    "artifact_id": "m01-scenes", "artifact_type": "scene_breakdown",
                    "version": "1.0.0", "source_module_id": "M01", "source_task_id": "m01-task",
                    "content_ref": "artifacts/scene_breakdown.json", "media_type": "application/json",
                },
                {
                    "artifact_id": "m02-characters", "artifact_type": "character_bible",
                    "version": "1.0.0", "source_module_id": "M02", "source_task_id": "m02-task",
                    "content_ref": "artifacts/character_bible.json", "media_type": "application/json",
                },
            ]
            (artifacts_dir / "scene_breakdown.json").write_text(json.dumps(story.scenes), encoding="utf-8")
            (artifacts_dir / "character_bible.json").write_text(json.dumps(character.bible), encoding="utf-8")
            for artifact_type, payload in payloads.items():
                (artifacts_dir / f"{artifact_type}.json").write_text(json.dumps(payload), encoding="utf-8")
            result = engine._validate_artifact_contents(envelope)
            self.assertEqual(result["m03_bundle_status"], "PASS")
            self.assertEqual(len(result["schema_validated_artifact_ids"]), 7)
            envelope["input_artifacts"][0]["source_module_id"] = "M03"
            with self.assertRaisesRegex(WorkflowError, "must originate from M01"):
                engine._validate_artifact_contents(envelope)

    def test_content_verification_rejects_m03_camera_spatial_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            envelope = cinematography_envelope()
            payloads = {
                "shot_list": {
                    "project_id": "test-project", "scene_id": "scene-1", "shot_id": "shot-1",
                    "duration_seconds": 5, "frame_rate_fps": 24,
                    "framing": {"shot_size": "wide", "angle": "Eye level", "start_frame": "Wide", "end_frame": "Wide"},
                    "camera": {"camera_id": "camera-1", "lens": {"focal_length_mm": 35}, "movement": {
                        "type": "static", "start_position_m": {"x": 0, "y": 0, "z": 1},
                        "end_position_m": {"x": 0, "y": 0, "z": 1},
                        "path_m": [{"x": 0, "y": 0, "z": 1}, {"x": 0, "y": 0, "z": 1}],
                        "speed_mps": 0, "duration_seconds": 5
                    }},
                    "lighting": {"key_light_direction": "Left", "continuity_notes": "Stable."},
                    "blocking": [], "continuity_constraints": []
                },
                "camera_plan": {
                    "project_id": "test-project", "plan_id": "camera-1", "version": "1.0.0",
                    "shots": [{"shot_id": "shot-1", "scene_id": "scene-1", "story_purpose": "Establish.",
                        "framing": "Wide", "camera_height": "Eye level", "lens_intention": "Natural",
                        "focus_behavior": "Deep", "movement": {"type": "static", "path": "Locked", "speed": "None", "start": "Wide", "end": "Wide"},
                        "start_framing": "Wide", "end_framing": "Wide", "screen_direction": "Left to right",
                        "axis_id": "axis-1", "camera_side": "A", "evidence_ref": "camera/shot-1"}]
                },
                "lighting_plan": {
                    "project_id": "test-project", "plan_id": "lighting-1", "version": "1.0.0",
                    "setups": [{"setup_id": "light-1", "scene_id": "scene-1", "key_source": "Window",
                        "direction": "Left", "quality": "Soft", "color_temperature": "5600K",
                        "exposure_intention": "Natural", "continuity_anchors": ["Window left"], "evidence_ref": "light/1"}]
                },
                "spatial_continuity_map": {
                    "project_id": "test-project", "map_id": "space-1", "version": "1.0.0",
                    "spaces": [{"space_id": "room-1", "scene_id": "scene-1", "orientation_anchor": "Window north",
                        "zones": [{"zone_id": "left", "description": "Left"}], "character_positions": [],
                        "movement_paths": [], "evidence_ref": "space/1"}]
                },
                "shot_spatial_sequence": {
                    "project_id": "test-project", "shot_order": ["shot-1"],
                    "shot_specs": [{"project_id": "test-project", "scene_id": "scene-1", "shot_id": "shot-1"}],
                    "shot_contexts": [{"shot_id": "shot-1", "scene_id": "scene-1", "axis_id": "axis-WRONG", "camera_side": "B"}]
                }
            }
            for artifact_type, payload in payloads.items():
                (artifacts_dir / f"{artifact_type}.json").write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(WorkflowError, "M03 cross-artifact acceptance failed"):
                engine._validate_artifact_contents(envelope)

    def test_content_verification_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            envelope = producer_envelope(artifact_types=["character_motivation_map"])
            envelope["artifacts"][0]["content_ref"] = "../outside.json"
            with self.assertRaisesRegex(WorkflowError, "unsafe repository-relative content_ref"):
                engine._validate_artifact_contents(envelope)

    def test_content_verification_rejects_project_mismatch_and_bad_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            envelope = producer_envelope(artifact_types=["character_motivation_map"])
            artifact_path = artifacts_dir / "character_motivation_map.json"
            artifact_path.write_text(
                json.dumps({"project_id": "wrong-project"}), encoding="utf-8"
            )
            with self.assertRaisesRegex(WorkflowError, "payload project_id"):
                engine._validate_artifact_contents(envelope)
            envelope["artifacts"][0]["sha256"] = "0" * 64
            artifact_path.write_text(
                json.dumps({"project_id": "test-project"}), encoding="utf-8"
            )
            with self.assertRaisesRegex(WorkflowError, "sha256 does not match"):
                engine._validate_artifact_contents(envelope)

    def test_content_verification_checks_nonempty_text_without_calling_it_binary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            envelope = module_envelope("M05", ["dialogue_track_plan"])
            envelope["module_id"] = "SCHEMA_ONLY"
            envelope["artifacts"][0]["media_type"] = "text/markdown"
            envelope["artifacts"][0]["content_ref"] = "artifacts/audio-plan.md"
            (artifacts_dir / "audio-plan.md").write_text("# Audio Plan\nA continuous ambience cue.", encoding="utf-8")
            result = engine._validate_artifact_contents(envelope)
            self.assertEqual(result["text_content_only_artifact_ids"], ["m05-artifact-0"])
            self.assertEqual(result["binary_integrity_only_artifact_ids"], [])

    def test_content_verification_treats_binary_media_as_integrity_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            envelope = module_envelope("M06", ["edited_video"])
            envelope["module_id"] = "SCHEMA_ONLY"
            envelope["artifacts"][0]["media_type"] = "video/mp4"
            (artifacts_dir / "edited_video.mp4").write_bytes(b"fake-media-bytes")
            envelope["artifacts"][0]["content_ref"] = "artifacts/edited_video.mp4"
            result = engine._validate_artifact_contents(envelope)
            self.assertEqual(result["binary_integrity_only_artifact_ids"], ["m06-artifact-0"])
            self.assertEqual(result["schema_validated_artifact_ids"], [])
            self.assertEqual(result["structure_only_artifact_ids"], [])

    def test_readiness_cli_can_enable_content_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            engine = self._engine_with_artifact_root(root)
            artifacts_dir = root / "artifacts"
            artifacts_dir.mkdir()
            from test_m01_bundle_validator import M01BundleValidatorTests
            fixture = M01BundleValidatorTests()
            fixture.setUp()
            artifact_types = [
                "story_concept", "narrative_outline", "scene_breakdown",
                "character_motivation_map", "dialogue_script", "causal_chain", "narrative_constraints",
            ]
            envelope = producer_envelope(artifact_types=artifact_types)
            envelope["project_id"] = "p"
            payloads = {
                "story_concept": fixture.story,
                "narrative_outline": fixture.outline,
                "scene_breakdown": fixture.scenes,
                "character_motivation_map": fixture.motivation,
                "dialogue_script": fixture.dialogue,
                "causal_chain": fixture.causal,
                "narrative_constraints": fixture.constraints,
            }
            for artifact in envelope["artifacts"]:
                (root / artifact["content_ref"]).write_text(
                    json.dumps(payloads[artifact["artifact_type"]]), encoding="utf-8"
                )
            envelope_path = root / "producer.json"
            envelope_path.write_text(json.dumps(envelope), encoding="utf-8")
            output = StringIO()
            argv = [
                "workflow_engine", "check-readiness",
                "--producer-envelope", str(envelope_path),
                "--consumer", "M02", "--verify-content",
            ]
            with patch("tools.workflow_engine.WorkflowEngine", return_value=engine), \
                    patch("sys.argv", argv), redirect_stdout(output):
                exit_code = main()
            self.assertEqual(exit_code, 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(
                result["content_validation"]["M01"]["structure_only_artifact_ids"],
                [],
            )
            self.assertEqual(
                result["content_validation"]["M01"]["schema_validated_artifact_ids"],
                [f"artifact-{index}" for index in range(7)],
            )
            self.assertEqual(result["content_validation"]["M01"]["m01_bundle_status"], "PASS")

    def test_readiness_cli_binds_consumer_envelope_to_producer_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            producer = producer_envelope()
            consumer = module_envelope("M02", [])
            consumer["status"] = "NOT RUN"
            consumer["artifacts"] = []
            consumer["validation_results"] = []
            required_types = {
                "character_motivation_map", "scene_breakdown", "narrative_constraints"
            }
            consumer["input_artifacts"] = [
                {key: value for key, value in artifact.items() if key != "title"}
                for artifact in producer["artifacts"]
                if artifact["artifact_type"] in required_types
            ]
            producer_path = root / "producer.json"
            consumer_path = root / "consumer.json"
            producer_path.write_text(json.dumps(producer), encoding="utf-8")
            consumer_path.write_text(json.dumps(consumer), encoding="utf-8")
            output = StringIO()
            argv = [
                "workflow_engine", "check-readiness",
                "--producer-envelope", str(producer_path),
                "--consumer", "M02",
                "--consumer-envelope", str(consumer_path),
            ]
            with patch("tools.workflow_engine.WorkflowEngine", return_value=self.engine), patch("sys.argv", argv), redirect_stdout(output):
                exit_code = main()
            self.assertEqual(exit_code, 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result["consumer_input_binding"]["status"], "PASS")

    def test_module_readiness_requires_all_character_and_cinematography_inputs(self):
        with self.assertRaisesRegex(WorkflowError, "missing producer envelope.*M03"):
            self.engine.check_module_readiness([character_envelope()], "M04")

    def test_module_readiness_passes_when_all_required_upstreams_are_present(self):
        result = self.engine.check_module_readiness(
            [character_envelope(), cinematography_envelope()], "M04"
        )
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["required_producers"], ["M02", "M03"])
        self.assertIn("character_continuity_sequence",
                      result["verified_artifacts_by_producer"]["M02"])
        self.assertIn("shot_spatial_sequence",
                      result["verified_artifacts_by_producer"]["M03"])

    def test_module_readiness_binds_consumer_input_refs_to_exact_producer_outputs(self):
        producer = producer_envelope()
        consumer = module_envelope("M02", [])
        consumer["status"] = "NOT RUN"
        consumer["artifacts"] = []
        consumer["validation_results"] = []
        required_types = {
            "character_motivation_map", "scene_breakdown", "narrative_constraints"
        }
        consumer["input_artifacts"] = [
            {key: value for key, value in artifact.items() if key != "title"}
            for artifact in producer["artifacts"]
            if artifact["artifact_type"] in required_types
        ]
        result = self.engine.check_module_readiness(
            [producer], "M02", consumer_envelope=consumer
        )
        self.assertEqual(result["consumer_input_binding"]["status"], "PASS")
        self.assertEqual(
            len(result["consumer_input_binding"]["bound_artifact_ids_by_producer"]["M01"]),
            3,
        )

    def test_module_readiness_rejects_missing_consumer_input_reference(self):
        producer = producer_envelope()
        consumer = module_envelope("M02", [])
        consumer["status"] = "NOT RUN"
        consumer["artifacts"] = []
        consumer["validation_results"] = []
        consumer["input_artifacts"] = [
            {key: value for key, value in artifact.items() if key != "title"}
            for artifact in producer["artifacts"]
            if artifact["artifact_type"] != "scene_breakdown"
        ]
        with self.assertRaisesRegex(WorkflowError, "missing input_artifacts from M01"):
            self.engine.check_module_readiness(
                [producer], "M02", consumer_envelope=consumer
            )

    def test_module_readiness_rejects_consumer_input_sha256_mismatch(self):
        producer = producer_envelope()
        producer["artifacts"][0]["sha256"] = "a" * 64
        consumer = module_envelope("M02", [])
        consumer["status"] = "NOT RUN"
        consumer["artifacts"] = []
        consumer["validation_results"] = []
        required_types = {
            "character_motivation_map", "scene_breakdown", "narrative_constraints"
        }
        consumer["input_artifacts"] = [
            {key: value for key, value in artifact.items() if key != "title"}
            for artifact in producer["artifacts"]
            if artifact["artifact_type"] in required_types
        ]
        consumer["input_artifacts"][0]["sha256"] = "b" * 64
        with self.assertRaisesRegex(WorkflowError, "sha256 does not match"):
            self.engine.check_module_readiness(
                [producer], "M02", consumer_envelope=consumer
            )

    def test_module_readiness_rejects_stale_consumer_input_reference(self):
        producer = producer_envelope()
        consumer = module_envelope("M02", [])
        consumer["status"] = "NOT RUN"
        consumer["artifacts"] = []
        consumer["validation_results"] = []
        consumer["input_artifacts"] = [
            {key: value for key, value in artifact.items() if key != "title"}
            for artifact in producer["artifacts"]
            if artifact["artifact_type"] in {
                "character_motivation_map", "scene_breakdown", "narrative_constraints"
            }
        ]
        consumer["input_artifacts"][0]["content_ref"] = "artifacts/stale-version.json"
        with self.assertRaisesRegex(WorkflowError, "content_ref does not match"):
            self.engine.check_module_readiness(
                [producer], "M02", consumer_envelope=consumer
            )

    def test_module_readiness_rejects_mixed_project_envelopes(self):
        camera = cinematography_envelope()
        camera["project_id"] = "another-project"
        with self.assertRaisesRegex(WorkflowError, "different project_id"):
            self.engine.check_module_readiness(
                [character_envelope(), camera], "M04"
            )

    def test_module_readiness_includes_native_audio_producer_only_when_enabled(self):
        base = [character_envelope(), cinematography_envelope()]
        ordinary = self.engine.check_module_readiness(
            base, "M04", context={"native_audio_generation": False}
        )
        self.assertEqual(ordinary["required_producers"], ["M02", "M03"])
        native = self.engine.check_module_readiness(
            base + [audio_envelope()], "M04",
            context={"native_audio_generation": True},
        )
        self.assertEqual(native["required_producers"], ["M02", "M03", "M05"])
        self.assertEqual(
            native["conditions_satisfied"], {"native_audio_generation": True}
        )

    def test_module_readiness_covers_audio_dependencies_for_m05(self):
        story = producer_envelope(
            artifact_types=["dialogue_script", "narrative_constraints"]
        )
        result = self.engine.check_module_readiness(
            [
                story,
                character_envelope([
                    "character_bible", "character_continuity_sheet",
                    "prop_state_ledger", "voice_identity_spec",
                    "character_continuity_sequence",
                ]),
                video_prompt_envelope(),
            ],
            "M05",
        )
        self.assertEqual(result["required_producers"], ["M01", "M02", "M04"])

    def test_module_readiness_covers_video_and_audio_dependencies_for_m06(self):
        result = self.engine.check_module_readiness(
            [
                video_prompt_envelope(),
                audio_envelope([
                    "dialogue_track_plan", "audio_cue_sheet", "audio_asset",
                    "sync_reference_set", "audio_mix_spec",
                ]),
            ],
            "M06",
        )
        self.assertEqual(result["required_producers"], ["M04", "M05"])

    def test_module_readiness_covers_all_six_producers_for_m07(self):
        producers = [
            producer_envelope(
                artifact_types=["narrative_outline", "scene_breakdown", "causal_chain"]
            ),
            character_envelope(),
            module_envelope("M03", [
                "shot_list", "camera_plan", "spatial_continuity_map",
                "shot_spatial_sequence",
            ]),
            video_prompt_envelope(),
            audio_envelope(),
            module_envelope("M06", [
                "edit_decision_list", "edit_timeline", "edited_video", "sync_report", "export_manifest",
            ]),
        ]
        result = self.engine.check_module_readiness(producers, "M07")
        self.assertEqual(
            result["required_producers"],
            ["M01", "M02", "M03", "M04", "M05", "M06"],
        )

    def test_module_readiness_rejects_missing_artifact_from_present_producer(self):
        incomplete = character_envelope([
            "character_bible", "character_continuity_sheet", "prop_state_ledger"
        ])
        with self.assertRaisesRegex(
            WorkflowError, "missing artifacts from M02.*character_continuity_sequence"
        ):
            self.engine.check_module_readiness(
                [incomplete, cinematography_envelope()], "M04"
            )

    def test_module_readiness_rejects_duplicate_producer_and_non_boolean_condition(self):
        with self.assertRaisesRegex(WorkflowError, "duplicate producer envelope for M02"):
            self.engine.check_module_readiness(
                [character_envelope(), character_envelope(), cinematography_envelope()],
                "M04",
            )
        with self.assertRaisesRegex(WorkflowError, "must be a JSON boolean"):
            self.engine.check_module_readiness(
                [character_envelope(), cinematography_envelope()],
                "M04", context={"native_audio_generation": "true"},
            )

    def test_module_readiness_cli_accepts_all_six_producers_for_m07(self):
        producers = [
            producer_envelope(
                artifact_types=["narrative_outline", "scene_breakdown", "causal_chain"]
            ),
            character_envelope(),
            cinematography_envelope(),
            video_prompt_envelope(),
            audio_envelope(),
            module_envelope("M06", [
                "edit_decision_list", "edit_timeline", "edited_video", "sync_report", "export_manifest",
            ]),
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = []
            for index, envelope in enumerate(producers):
                path = root / f"producer-{index}.json"
                path.write_text(json.dumps(envelope), encoding="utf-8")
                paths.append(path)
            output = StringIO()
            argv = ["workflow_engine", "check-readiness"]
            for path in paths:
                argv.extend(["--producer-envelope", str(path)])
            argv.extend(["--consumer", "M07"])
            with patch("sys.argv", argv), redirect_stdout(output):
                exit_code = main()
            self.assertEqual(exit_code, 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(
                result["required_producers"],
                ["M01", "M02", "M03", "M04", "M05", "M06"],
            )

    def test_module_readiness_cli_requires_native_audio_producer_when_enabled(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            envelopes = [character_envelope(), cinematography_envelope(), audio_envelope()]
            paths = []
            for index, envelope in enumerate(envelopes):
                path = root / f"producer-{index}.json"
                path.write_text(json.dumps(envelope), encoding="utf-8")
                paths.append(path)
            context_path = root / "context.json"
            context_path.write_text(
                json.dumps({"native_audio_generation": True}), encoding="utf-8"
            )
            output = StringIO()
            argv = ["workflow_engine", "check-readiness"]
            for path in paths:
                argv.extend(["--producer-envelope", str(path)])
            argv.extend(["--consumer", "M04", "--context", str(context_path)])
            with patch("sys.argv", argv), redirect_stdout(output):
                exit_code = main()
            self.assertEqual(exit_code, 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["required_producers"], ["M02", "M03", "M05"])
            self.assertEqual(
                result["conditions_satisfied"], {"native_audio_generation": True}
            )

    def test_module_readiness_cli_accepts_multiple_producer_envelopes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            character_path = root / "character.json"
            camera_path = root / "camera.json"
            character_path.write_text(
                json.dumps(character_envelope()), encoding="utf-8"
            )
            camera_path.write_text(
                json.dumps(cinematography_envelope()), encoding="utf-8"
            )
            output = StringIO()
            argv = [
                "workflow_engine", "check-readiness",
                "--producer-envelope", str(character_path),
                "--producer-envelope", str(camera_path),
                "--consumer", "M04",
            ]
            with patch("sys.argv", argv), redirect_stdout(output):
                exit_code = main()
            self.assertEqual(exit_code, 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["required_producers"], ["M02", "M03"])

    def test_undeclared_edge_is_rejected(self):
        with self.assertRaisesRegex(WorkflowError, "no catalog handoff"):
            self.engine.check_handoff(producer_envelope(), "M06")


if __name__ == "__main__":
    unittest.main()
