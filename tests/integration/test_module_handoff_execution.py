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
from tools.workflow_engine import WorkflowEngine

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
    })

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


if __name__ == "__main__":
    unittest.main()
