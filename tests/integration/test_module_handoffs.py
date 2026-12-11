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
