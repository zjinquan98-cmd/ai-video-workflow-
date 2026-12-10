"""Process-level integration coverage for producer-to-consumer module handoffs.

These fixtures exercise the real module executor and filesystem persistence with
local synthetic adapters. They do not execute an AI model or external provider.
"""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.module_executor import execute_module
from tools.workflow_engine import WorkflowEngine, WorkflowError

ROOT = Path(__file__).resolve().parents[2]
CATALOG = json.loads((ROOT / "contracts" / "module-catalog.json").read_text(encoding="utf-8"))


def write_synthetic_adapter(path: Path) -> None:
    """Create a subprocess adapter that echoes traceable upstream context."""
    source = r'''
import json
import sys

payload = json.load(sys.stdin)
request = payload["request"]
module = payload["module"]
module_id = request["module_id"]
task_id = request["task_id"]
project_id = request["project_id"]
input_refs = request["input_artifacts"]
input_payloads = [item["content_text"] for item in payload["input_artifacts"]]

artifacts = []
artifact_payloads = {}
for index, artifact_type in enumerate(module["declared_outputs"], start=1):
    artifact_id = f"{module_id.lower()}-artifact-{index:02d}"
    artifacts.append({
        "artifact_id": artifact_id,
        "artifact_type": artifact_type,
        "title": f"{module_id} {artifact_type}",
        "version": "1.0.0",
        "source_module_id": module_id,
        "source_task_id": task_id,
        "content_ref": "adapter-placeholder",
    })
    artifact_payloads[artifact_id] = {
        "project_id": project_id,
        "artifact_type": artifact_type,
        "producer_module_id": module_id,
        "consumed_input_count": len(input_payloads),
        "upstream_artifact_types": [item["artifact_type"] for item in input_refs],
        "upstream_payload_sha256": [
            __import__("hashlib").sha256(text.encode("utf-8")).hexdigest()
            for text in input_payloads
        ],
        "fixture_marker": "local-process-handoff-integration",
    }

    # Supply schema-valid synthetic fixtures for the M04/M05 creative handoff
    # artifacts now enforced by the production executor. These remain fixtures,
    # not provider-generated content.
    if module_id == "M04" and artifact_type == "cross_shot_continuity_sequence":
        artifact_payloads[artifact_id] = {
            "project_id": project_id,
            "shot_order": ["SH01"],
            "states": [{"state_id": "fixture-state-1"}],
            "events": [],
        }
    elif module_id == "M04" and artifact_type == "video_generation_requests":
        artifact_payloads[artifact_id] = {
            "schema_version": "1.0.0",
            "shots": [{
                "shot_id": "SH01",
                "platform": "muse",
                "prompt": "Synthetic integration fixture prompt.",
                "continuity_context": {
                    "character_identity_and_state": "Fixture character remains identical.",
                    "wardrobe_and_accessories": "Fixture wardrobe remains unchanged.",
                    "props_and_ownership": "Fixture prop remains in the same hand.",
                    "spatial_blocking": "Fixture actor moves from mark A to mark B.",
                    "camera_and_lens": "Fixture handheld camera, fixed field of view.",
                    "lighting_and_exposure": "Fixture lighting remains consistent.",
                    "audio_and_sync": "Fixture footsteps align with visible steps.",
                    "continuity_constraints": "Fixture continuity is maintained.",
                },
            }],
        }
    elif module_id == "M05" and artifact_type == "shot_audio_context":
        artifact_payloads[artifact_id] = {
            "schema_version": "1.0.0",
            "project_id": project_id,
            "shots": [{
                "shot_id": "SH01",
                "audio_and_sync": "Synthetic room tone and sync context.",
                "cue_ids": [],
            }],
        }

envelope = {
    "schema_version": "1.0.0",
    "project_id": project_id,
    "task_id": task_id,
    "module_id": module_id,
    "status": "PASS",
    "contract_version": payload["contract_version"],
    "module_version": request["module_version"],
    "input_artifacts": input_refs,
    "artifacts": artifacts,
    "decisions": [],
    "warnings": [],
    "errors": [],
    "validation_results": [{
        "check_id": "synthetic-process-handoff",
        "status": "PASS",
        "method": "TOOL_EXECUTION",
        "summary": "Local synthetic adapter process consumed the declared inputs.",
        "evidence_refs": ["fixture://local-process-handoff"],
    }],
}
print(json.dumps({
    "envelope": envelope,
    "artifact_payloads": artifact_payloads,
    "adapter_metadata": {"provider_protocol": "synthetic-local-process"},
}))
'''
    path.write_text(source, encoding="utf-8")


def request_for(module_id: str, task_id: str, inputs: list[dict]) -> dict:
    return {
        "request_version": "1.0.0",
        "project_id": "handoff-integration-project",
        "task_id": task_id,
        "module_id": module_id,
        "module_version": "1.0.0",
        "user_instruction": f"Integration fixture for {module_id}; preserve upstream provenance.",
        "input_artifacts": inputs,
    }


class ModuleHandoffExecutionIntegrationTests(unittest.TestCase):
    def test_m01_outputs_are_persisted_and_consumed_by_m02_and_m03(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary)
            adapter = workspace / "synthetic_adapter.py"
            write_synthetic_adapter(adapter)
            command = [__import__("sys").executable, str(adapter)]

            m01_record = execute_module(
                request_for("M01", "task-m01", []),
                command,
                workspace / "m01-output",
                repo_root=ROOT,
            )
            self.assertEqual(m01_record["status"], "PASS")
            self.assertEqual(m01_record["artifact_count"], len(CATALOG["modules"][0]["produces"]))

            m01_envelope_path = workspace / "m01-output" / "module-envelope.json"
            m01_envelope = json.loads(m01_envelope_path.read_text(encoding="utf-8"))
            produced = {item["artifact_type"]: item for item in m01_envelope["artifacts"]}
            self.assertTrue({
                "character_motivation_map", "scene_breakdown", "narrative_constraints",
                "narrative_outline",
            }.issubset(produced))

            for consumer_id, required_types in (
                ("M02", {"character_motivation_map", "scene_breakdown", "narrative_constraints"}),
                ("M03", {"narrative_outline", "scene_breakdown", "narrative_constraints"}),
            ):
                selected = [produced[name] for name in sorted(required_types)]
                consumer_inputs = [{
                    "artifact_id": item["artifact_id"],
                    "artifact_type": item["artifact_type"],
                    "version": item["version"],
                    "source_module_id": item["source_module_id"],
                    "source_task_id": item["source_task_id"],
                    "content_ref": f"m01-output/{item['content_ref']}",
                    "media_type": item["media_type"],
                } for item in selected]

                # The executor resolves inputs from the repository root. Stage
                # the producer output under a temporary repository-local path
                # without mutating the checked-out source tree.
                staged_repo = workspace / f"repo-{consumer_id.lower()}"
                staged_repo.mkdir()
                import shutil
                shutil.copytree(ROOT / "contracts", staged_repo / "contracts")
                shutil.copytree(ROOT / "skills", staged_repo / "skills")
                shutil.copytree(workspace / "m01-output", staged_repo / "m01-output")
                handoff = WorkflowEngine(root=staged_repo).check_handoff(m01_envelope, consumer_id)
                self.assertEqual(handoff["status"], "PASS")
                self.assertEqual(set(handoff["required_artifact_types"]), required_types)

                result = execute_module(
                    request_for(consumer_id, f"task-{consumer_id.lower()}", consumer_inputs),
                    command,
                    workspace / f"{consumer_id.lower()}-output",
                    repo_root=staged_repo,
                )
                self.assertEqual(result["status"], "PASS")
                self.assertEqual(result["artifact_count"], len(
                    next(item for item in CATALOG["modules"] if item["module_id"] == consumer_id)["produces"]
                ))

                consumer_envelope = json.loads(
                    (workspace / f"{consumer_id.lower()}-output" / "module-envelope.json").read_text(encoding="utf-8")
                )
                self.assertEqual(
                    {item["artifact_type"] for item in consumer_envelope["input_artifacts"]},
                    required_types,
                )
                self.assertEqual(consumer_envelope["input_artifacts"], consumer_inputs)

                for output_ref in consumer_envelope["artifacts"]:
                    output_path = workspace / f"{consumer_id.lower()}-output" / output_ref["content_ref"]
                    payload = json.loads(output_path.read_text(encoding="utf-8"))
                    self.assertEqual(payload["producer_module_id"], consumer_id)
                    self.assertEqual(payload["upstream_artifact_types"], [item["artifact_type"] for item in consumer_inputs])
                    self.assertEqual(hashlib.sha256(output_path.read_bytes()).hexdigest(), output_ref["sha256"])

            # INT-003 / INT-004: execute M02 and M03 outputs into M04.
            staged_m04 = workspace / "repo-m04"
            staged_m04.mkdir()
            import shutil
            shutil.copytree(ROOT / "contracts", staged_m04 / "contracts")
            shutil.copytree(ROOT / "skills", staged_m04 / "skills")
            shutil.copytree(workspace / "m02-output", staged_m04 / "m02-output")
            shutil.copytree(workspace / "m03-output", staged_m04 / "m03-output")

            m04_inputs = []
            for producer_id, required_types in (
                ("M02", {"character_bible", "character_continuity_sheet", "prop_state_ledger", "character_continuity_sequence"}),
                ("M03", {"shot_list", "camera_plan", "lighting_plan", "spatial_continuity_map", "shot_spatial_sequence"}),
            ):
                producer_dir = workspace / f"{producer_id.lower()}-output"
                producer_envelope = json.loads((producer_dir / "module-envelope.json").read_text(encoding="utf-8"))
                handoff = WorkflowEngine(root=staged_m04).check_handoff(producer_envelope, "M04")
                self.assertEqual(handoff["status"], "PASS")
                self.assertEqual(set(handoff["required_artifact_types"]), required_types)
                available = {item["artifact_type"]: item for item in producer_envelope["artifacts"]}
                self.assertTrue(required_types.issubset(available))
                for artifact_type in sorted(required_types):
                    item = available[artifact_type]
                    m04_inputs.append({
                        "artifact_id": item["artifact_id"],
                        "artifact_type": item["artifact_type"],
                        "version": item["version"],
                        "source_module_id": item["source_module_id"],
                        "source_task_id": item["source_task_id"],
                        "content_ref": f"{producer_id.lower()}-output/{item['content_ref']}",
                        "media_type": item["media_type"],
                    })

            m04_record = execute_module(
                request_for("M04", "task-m04", m04_inputs),
                command,
                workspace / "m04-output",
                repo_root=staged_m04,
            )
            self.assertEqual(m04_record["status"], "PASS")
            self.assertEqual(m04_record["artifact_count"], len(
                next(item for item in CATALOG["modules"] if item["module_id"] == "M04")["produces"]
            ))
            m04_envelope = json.loads(
                (workspace / "m04-output" / "module-envelope.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                {item["artifact_type"] for item in m04_envelope["input_artifacts"]},
                {item["artifact_type"] for item in m04_inputs},
            )
            for artifact in m04_envelope["artifacts"]:
                artifact_path = workspace / "m04-output" / artifact["content_ref"]
                payload = json.loads(artifact_path.read_text(encoding="utf-8"))
                self.assertEqual(artifact["source_module_id"], "M04")
                # Schema-constrained M04 manifests intentionally contain only
                # their declared contract fields; generic provenance belongs
                # in the module envelope, not as forbidden payload properties.
                if artifact["artifact_type"] not in {
                    "cross_shot_continuity_sequence", "video_generation_requests"
                }:
                    self.assertEqual(payload["producer_module_id"], "M04")
                    self.assertEqual(payload["consumed_input_count"], len(m04_inputs))
                    self.assertEqual(
                        set(payload["upstream_artifact_types"]),
                        {item["artifact_type"] for item in m04_inputs},
                    )
                self.assertEqual(hashlib.sha256(artifact_path.read_bytes()).hexdigest(), artifact["sha256"])

            # INT-005: reconcile story dialogue, character voice identity,
            # and timed video instructions in the M05 audio handoff.
            staged_m05 = workspace / "repo-m05"
            staged_m05.mkdir()
            import shutil
            shutil.copytree(ROOT / "contracts", staged_m05 / "contracts")
            shutil.copytree(ROOT / "skills", staged_m05 / "skills")
            for producer_id in ("M01", "M02", "M04"):
                shutil.copytree(workspace / f"{producer_id.lower()}-output", staged_m05 / f"{producer_id.lower()}-output")

            m05_requirements = {
                "M01": {"dialogue_script", "narrative_constraints"},
                "M02": {"voice_identity_spec"},
                "M04": {"timed_shot_instruction", "generation_constraints", "video_generation_requests"},
            }
            m05_inputs = []
            for producer_id, required_types in m05_requirements.items():
                producer_dir = workspace / f"{producer_id.lower()}-output"
                producer_envelope = json.loads((producer_dir / "module-envelope.json").read_text(encoding="utf-8"))
                handoff = WorkflowEngine(root=staged_m05).check_handoff(producer_envelope, "M05")
                self.assertEqual(handoff["status"], "PASS")
                self.assertEqual(set(handoff["required_artifact_types"]), required_types)
                available = {item["artifact_type"]: item for item in producer_envelope["artifacts"]}
                self.assertTrue(required_types.issubset(available))
                for artifact_type in sorted(required_types):
                    item = available[artifact_type]
                    m05_inputs.append({
                        "artifact_id": item["artifact_id"],
                        "artifact_type": item["artifact_type"],
                        "version": item["version"],
                        "source_module_id": item["source_module_id"],
                        "source_task_id": item["source_task_id"],
                        "content_ref": f"{producer_id.lower()}-output/{item['content_ref']}",
                        "media_type": item["media_type"],
                    })

            m05_record = execute_module(
                request_for("M05", "task-m05", m05_inputs),
                command,
                workspace / "m05-output",
                repo_root=staged_m05,
            )
            self.assertEqual(m05_record["status"], "PASS")
            self.assertEqual(m05_record["artifact_count"], len(
                next(item for item in CATALOG["modules"] if item["module_id"] == "M05")["produces"]
            ))
            m05_envelope = json.loads(
                (workspace / "m05-output" / "module-envelope.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                {item["artifact_type"] for item in m05_envelope["input_artifacts"]},
                {item["artifact_type"] for item in m05_inputs},
            )
            for artifact in m05_envelope["artifacts"]:
                artifact_path = workspace / "m05-output" / artifact["content_ref"]
                payload = json.loads(artifact_path.read_text(encoding="utf-8"))
                self.assertEqual(artifact["source_module_id"], "M05")
                # The M05 shot-audio payload is schema-constrained; provenance
                # is asserted on the envelope artifact record instead.
                if artifact["artifact_type"] != "shot_audio_context":
                    self.assertEqual(payload["producer_module_id"], "M05")
                    self.assertEqual(payload["consumed_input_count"], len(m05_inputs))
                    self.assertEqual(
                        set(payload["upstream_artifact_types"]),
                        {item["artifact_type"] for item in m05_inputs},
                    )
                self.assertEqual(hashlib.sha256(artifact_path.read_bytes()).hexdigest(), artifact["sha256"])




            # INT-006 / INT-007 boundary: execute the real executor with all
            # catalog-required M04 and M05 inputs, then prove NOT RUN cannot
            # cross the M06 -> M07 release handoff.
            staged_m06 = workspace / "repo-m06"
            staged_m06.mkdir()
            import shutil
            shutil.copytree(ROOT / "contracts", staged_m06 / "contracts")
            shutil.copytree(ROOT / "skills", staged_m06 / "skills")
            shutil.copytree(workspace / "m04-output", staged_m06 / "m04-output")
            shutil.copytree(workspace / "m05-output", staged_m06 / "m05-output")

            m04_envelope = json.loads((workspace / "m04-output" / "module-envelope.json").read_text(encoding="utf-8"))
            m05_envelope = json.loads((workspace / "m05-output" / "module-envelope.json").read_text(encoding="utf-8"))
            required_by_producer = {
                "M04": {"video_prompt_package", "timed_shot_instruction", "cross_shot_continuity_sequence"},
                "M05": {"audio_cue_sheet", "audio_asset", "sync_reference_set", "audio_mix_spec"},
            }
            m06_inputs = []
            for producer_id, envelope in (("M04", m04_envelope), ("M05", m05_envelope)):
                handoff = WorkflowEngine(root=staged_m06).check_handoff(envelope, "M06")
                self.assertEqual(handoff["status"], "PASS")
                required = required_by_producer[producer_id]
                self.assertEqual(set(handoff["required_artifact_types"]), required)
                available = {item["artifact_type"]: item for item in envelope["artifacts"]}
                self.assertTrue(required.issubset(available))
                for artifact_type in sorted(required):
                    item = available[artifact_type]
                    m06_inputs.append({
                        "artifact_id": item["artifact_id"],
                        "artifact_type": item["artifact_type"],
                        "version": item["version"],
                        "source_module_id": item["source_module_id"],
                        "source_task_id": item["source_task_id"],
                        "content_ref": f"{producer_id.lower()}-output/{item['content_ref']}",
                        "media_type": item["media_type"],
                    })

            nonpassing_adapter = workspace / "nonpassing_m06_adapter.py"
            write_synthetic_adapter(nonpassing_adapter)
            nonpassing_adapter.write_text(
                nonpassing_adapter.read_text(encoding="utf-8").replace('"status": "PASS",', '"status": "NOT RUN",'),
                encoding="utf-8",
            )
            m06_record = execute_module(
                request_for("M06", "task-m06-not-run", m06_inputs),
                [__import__("sys").executable, str(nonpassing_adapter)],
                workspace / "m06-output",
                repo_root=staged_m06,
            )
            self.assertEqual(m06_record["status"], "NOT RUN")
            m06_envelope = json.loads(
                (workspace / "m06-output" / "module-envelope.json").read_text(encoding="utf-8")
            )
            self.assertEqual(
                {item["artifact_type"] for item in m06_envelope["input_artifacts"]},
                required_by_producer["M04"] | required_by_producer["M05"],
            )
            self.assertEqual(len(m06_envelope["input_artifacts"]), 7)
            with self.assertRaisesRegex(WorkflowError, "producer status is NOT RUN"):
                WorkflowEngine(root=staged_m06).check_handoff(m06_envelope, "M07")


if __name__ == "__main__":
    unittest.main()
