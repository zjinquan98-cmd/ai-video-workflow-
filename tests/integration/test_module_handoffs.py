"""Executable producer-to-consumer handoff integration tests.

These tests use complete, schema-valid structured module outputs written to disk.
They validate the M01 -> M02 handoff through the catalog router and the consumer's
real content/bundle gate. They do not invoke an LLM or external creative provider.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

UNIT_DIR = Path(__file__).resolve().parents[1] / "unit"
if str(UNIT_DIR) not in sys.path:
    sys.path.insert(0, str(UNIT_DIR))

from test_m01_bundle_validator import M01BundleValidatorTests
from test_m02_bundle_validator import M02BundleValidatorTests
from tools.workflow_engine import WorkflowEngine


ROOT = Path(__file__).resolve().parents[2]


def artifact_record(module_id: str, task_id: str, artifact_type: str, artifact_id: str) -> dict:
    return {
        "artifact_id": artifact_id,
        "artifact_type": artifact_type,
        "title": artifact_type.replace("_", " ").title(),
        "version": "1.0.0",
        "source_module_id": module_id,
        "source_task_id": task_id,
        "content_ref": f"artifacts/{artifact_id}.json",
        "media_type": "application/json",
    }


def write_payload(root: Path, record: dict, payload: dict) -> None:
    path = root / record["content_ref"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


class ModuleHandoffIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.story = M01BundleValidatorTests()
        self.story.setUp()
        self.character = M02BundleValidatorTests()
        self.character.setUp()

    def test_int_002_real_m01_scene_output_is_consumed_by_m03(self):
        from test_m03_bundle_validator import M03BundleValidatorTests

        cinematography = M03BundleValidatorTests()
        cinematography.setUp()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            contracts = root / "contracts"
            contracts.mkdir()
            (contracts / "module-catalog.json").write_text(
                (ROOT / "contracts/module-catalog.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            engine = WorkflowEngine(root=root)

            story_payloads = {
                "story_concept": self.story.story,
                "narrative_outline": self.story.outline,
                "scene_breakdown": self.story.scenes,
                "character_motivation_map": self.story.motivation,
                "dialogue_script": self.story.dialogue,
                "causal_chain": self.story.causal,
                "narrative_constraints": self.story.constraints,
            }
            story_task = "integration-int002-m01"
            story_records = [
                artifact_record("M01", story_task, kind, f"int002-m01-{kind}")
                for kind in story_payloads
            ]
            for record, payload in zip(story_records, story_payloads.values()):
                write_payload(root, record, payload)
            story_envelope = {
                "schema_version": "1.0.0", "project_id": "p",
                "task_id": story_task, "module_id": "M01", "status": "PASS",
                "contract_version": "1.0.0", "module_version": "1.0.0",
                "input_artifacts": [], "artifacts": story_records,
                "decisions": [], "warnings": [], "errors": [],
                "validation_results": [{
                    "check_id": "INT-002-M01", "status": "PASS",
                    "method": "TOOL_EXECUTION",
                    "summary": "M01 story bundle validated before cinematography handoff.",
                    "evidence_refs": ["test-output://INT-002/M01"],
                }],
            }
            self.assertEqual(
                engine._validate_artifact_contents(story_envelope)["m01_bundle_status"],
                "PASS",
            )
            readiness = engine.check_module_readiness([story_envelope], "M03")
            self.assertEqual(readiness["status"], "PASS")

            m03_payloads = {
                "shot_list": cinematography.shot_specs[0],
                "camera_plan": cinematography.camera_plan,
                "lighting_plan": cinematography.lighting_plan,
                "spatial_continuity_map": cinematography.spatial_map,
                "shot_spatial_sequence": cinematography.sequence,
            }
            m03_task = "integration-int002-m03"
            m03_records = [
                artifact_record("M03", m03_task, kind, f"int002-m03-{kind}")
                for kind in m03_payloads
            ]
            for record, payload in zip(m03_records, m03_payloads.values()):
                write_payload(root, record, payload)
            scene_record = next(
                record for record in story_records
                if record["artifact_type"] == "scene_breakdown"
            )
            m03_envelope = {
                "project_id": "p", "task_id": m03_task, "module_id": "M03",
                "input_artifacts": [dict(scene_record)],
                "artifacts": m03_records,
            }
            result = engine._validate_artifact_contents(m03_envelope)
            self.assertEqual(result["m03_bundle_status"], "PASS")
            self.assertEqual(len(result["schema_validated_artifact_ids"]), 6)

            tampered = json.loads(json.dumps(m03_envelope))
            tampered["input_artifacts"][0]["source_module_id"] = "M02"
            with self.assertRaisesRegex(ValueError, "must originate from M01"):
                engine._validate_artifact_contents(tampered)

    def test_int_003_int_004_m02_and_m03_sources_are_bound_into_m04_prompt_package(self):
        import hashlib
        from test_m03_bundle_validator import M03BundleValidatorTests
        from test_m04_bundle_validator import M04BundleValidatorTests

        cinematography = M03BundleValidatorTests()
        cinematography.setUp()
        prompt = M04BundleValidatorTests()
        prompt.setUp()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            contracts = root / "contracts"
            contracts.mkdir()
            (contracts / "module-catalog.json").write_text(
                (ROOT / "contracts/module-catalog.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            engine = WorkflowEngine(root=root)

            character_payloads = {
                "character_bible": self.character.bible,
                "character_continuity_sheet": self.character.sheet,
                "prop_state_ledger": self.character.props,
                "character_continuity_sequence": self.character.sequence,
            }
            cinematography_payloads = {
                "shot_list": cinematography.shot_specs[0],
                "camera_plan": cinematography.camera_plan,
                "lighting_plan": cinematography.lighting_plan,
                "spatial_continuity_map": cinematography.spatial_map,
                "shot_spatial_sequence": cinematography.sequence,
            }
            for payload in [*character_payloads.values(), *cinematography_payloads.values()]:
                payload["project_id"] = "project-1"

            for nested_shot in cinematography.sequence.get("shot_specs", []):
                nested_shot["project_id"] = "project-1"

            upstream_records = []
            producer_envelopes = []
            for module_id, task_id, payloads in (
                ("M02", "integration-int003-m02", character_payloads),
                ("M03", "integration-int004-m03", cinematography_payloads),
            ):
                records = []
                for kind, payload in payloads.items():
                    matching_ref = next(
                        item for item in prompt.package["source_artifact_refs"]
                        if item["artifact_type"] == kind
                    )
                    record = artifact_record(
                        module_id, task_id, kind, matching_ref["artifact_id"]
                    )
                    write_payload(root, record, payload)
                    records.append(record)
                    upstream_records.append(record)
                producer_envelopes.append({
                    "schema_version": "1.0.0", "project_id": "project-1",
                    "task_id": task_id, "module_id": module_id, "status": "PASS",
                    "contract_version": "1.0.0", "module_version": "1.0.0",
                    "input_artifacts": [], "artifacts": records,
                    "decisions": [], "warnings": [], "errors": [],
                    "validation_results": [{
                        "check_id": f"{module_id}-fixture-bundle",
                        "status": "PASS", "method": "TOOL_EXECUTION",
                        "summary": "Fixture producer payloads are schema-valid and bundle-validated in their dedicated integration/unit gates.",
                        "evidence_refs": [f"test-output://{module_id}/fixture"],
                    }],
                })

            self.story.motivation["project_id"] = "project-1"
            self.story.scenes["project_id"] = "project-1"
            self.character.voices["project_id"] = "project-1"
            from tools.m02_bundle_validator import validate_m02_bundle
            from tools.m03_bundle_validator import validate_m03_bundle
            self.assertEqual(
                validate_m02_bundle(
                    self.character.bible, self.character.sheet, self.character.props,
                    self.character.voices, self.character.sequence,
                    character_motivation_map=self.story.motivation,
                    scene_breakdown=self.story.scenes,
                ),
                [],
            )
            self.assertEqual(
                validate_m03_bundle(
                    cinematography.shot_specs, cinematography.camera_plan,
                    cinematography.lighting_plan, cinematography.spatial_map,
                    cinematography.sequence,
                    scene_breakdown=self.story.scenes,
                    character_bible=self.character.bible,
                ),
                [],
            )

            readiness = engine.check_module_readiness(producer_envelopes, "M04")
            self.assertEqual(readiness["status"], "PASS")
            self.assertEqual(readiness["required_producers"], ["M02", "M03"])

            prompt.package["project_id"] = "project-1"
            prompt.timed["project_id"] = "project-1"
            prompt.constraints["project_id"] = "project-1"
            prompt.compatibility["project_id"] = "project-1"
            for source_ref in prompt.package["source_artifact_refs"]:
                record = next(
                    item for item in upstream_records
                    if item["artifact_id"] == source_ref["artifact_id"]
                )
                digest = hashlib.sha256((root / record["content_ref"]).read_bytes()).hexdigest()
                source_ref["artifact_type"] = record["artifact_type"]
                source_ref["version"] = record["version"]
                source_ref["sha256"] = digest

            m04_payloads = {
                "video_prompt_package": prompt.package,
                "timed_shot_instruction": prompt.timed,
                "generation_constraints": prompt.constraints,
                "model_compatibility_report": prompt.compatibility,
            }
            m04_task = "integration-int003-int004-m04"
            m04_records = [
                artifact_record("M04", m04_task, kind, f"int003-int004-m04-{kind}")
                for kind in m04_payloads
            ]
            for record, payload in zip(m04_records, m04_payloads.values()):
                write_payload(root, record, payload)

            m04_inputs = []
            for record in upstream_records:
                input_record = dict(record)
                input_record.pop("title", None)
                m04_inputs.append(input_record)
            m04_envelope = {
                "project_id": "project-1", "task_id": m04_task, "module_id": "M04",
                "input_artifacts": m04_inputs, "artifacts": m04_records,
            }
            result = engine._validate_artifact_contents(m04_envelope)
            self.assertEqual(result["m04_bundle_status"], "PASS")
            self.assertEqual(len(result["schema_validated_artifact_ids"]), 13)

            tampered = json.loads(json.dumps(m04_envelope))
            tampered_record = next(
                item for item in tampered["input_artifacts"]
                if item["artifact_type"] == "character_bible"
            )
            tampered_record["source_module_id"] = "M01"
            with self.assertRaisesRegex(ValueError, "must originate from M02"):
                engine._validate_artifact_contents(tampered)

    def test_int_001_real_m01_outputs_are_consumed_and_accepted_by_m02(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            contracts = root / "contracts"
            contracts.mkdir()
            (contracts / "module-catalog.json").write_text(
                (ROOT / "contracts/module-catalog.json").read_text(encoding="utf-8"),
                encoding="utf-8",
            )
            engine = WorkflowEngine(root=root)

            m01_payloads = {
                "story_concept": self.story.story,
                "narrative_outline": self.story.outline,
                "scene_breakdown": self.story.scenes,
                "character_motivation_map": self.story.motivation,
                "dialogue_script": self.story.dialogue,
                "causal_chain": self.story.causal,
                "narrative_constraints": self.story.constraints,
            }
            m01_task = "integration-m01-story"
            m01_records = [
                artifact_record("M01", m01_task, kind, f"m01-{kind}")
                for kind in m01_payloads
            ]
            for record, payload in zip(m01_records, m01_payloads.values()):
                write_payload(root, record, payload)

            m01_envelope = {
                "schema_version": "1.0.0",
                "project_id": "p",
                "task_id": m01_task,
                "module_id": "M01",
                "status": "PASS",
                "contract_version": "1.0.0",
                "module_version": "1.0.0",
                "input_artifacts": [],
                "artifacts": m01_records,
                "decisions": [],
                "warnings": [],
                "errors": [],
                "validation_results": [{
                    "check_id": "INT-001-M01-BUNDLE",
                    "status": "PASS",
                    "method": "TOOL_EXECUTION",
                    "summary": "M01 payload schemas and cross-artifact bundle validated.",
                    "evidence_refs": ["test-output://INT-001/M01"],
                }],
            }
            m01_result = engine._validate_artifact_contents(m01_envelope)
            self.assertEqual(m01_result["m01_bundle_status"], "PASS")
            self.assertEqual(len(m01_result["schema_validated_artifact_ids"]), 7)

            readiness = engine.check_module_readiness([m01_envelope], "M02")
            self.assertEqual(readiness["status"], "PASS")
            self.assertEqual(readiness["verified_artifacts_by_producer"]["M01"], sorted([
                "character_motivation_map", "scene_breakdown", "narrative_constraints"
            ]))

            m02_payloads = {
                "character_bible": self.character.bible,
                "character_continuity_sheet": self.character.sheet,
                "prop_state_ledger": self.character.props,
                "voice_identity_spec": self.character.voices,
                "character_continuity_sequence": self.character.sequence,
            }
            m02_task = "integration-m02-character"
            m02_records = [
                artifact_record("M02", m02_task, kind, f"m02-{kind}")
                for kind in m02_payloads
            ]
            for record, payload in zip(m02_records, m02_payloads.values()):
                write_payload(root, record, payload)

            required_m01_types = {
                "character_motivation_map", "scene_breakdown", "narrative_constraints"
            }
            m02_inputs = [
                dict(record, title=None)
                for record in m01_records
                if record["artifact_type"] in required_m01_types
            ]
            for record in m02_inputs:
                record.pop("title", None)

            m02_envelope = {
                "project_id": "p",
                "task_id": m02_task,
                "module_id": "M02",
                "input_artifacts": m02_inputs,
                "artifacts": m02_records,
            }
            m02_result = engine._validate_artifact_contents(m02_envelope)
            self.assertEqual(m02_result["m02_bundle_status"], "PASS")
            self.assertEqual(len(m02_result["schema_validated_artifact_ids"]), 8)

            # The consumer must fail closed if an upstream record is relabeled.
            tampered = json.loads(json.dumps(m02_envelope))
            tampered["input_artifacts"][0]["source_module_id"] = "M03"
            with self.assertRaisesRegex(ValueError, "must originate from M01"):
                engine._validate_artifact_contents(tampered)


if __name__ == "__main__":
    unittest.main()
