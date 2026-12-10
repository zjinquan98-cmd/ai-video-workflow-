"""Tests for external module adapter protocol and persisted artifacts."""
import json
import tempfile
import unittest
from pathlib import Path

from tools.module_executor import execute_module, ModuleExecutionError

ROOT = Path(__file__).resolve().parents[2]


def adapter_script(path: Path, *, wrong_project=False, wrong_output=False):
    envelope = {
        "schema_version":"1.0.0","project_id":"wrong-project" if wrong_project else "p1",
        "task_id":"t1","module_id":"M01","status":"PASS","contract_version":"1.0.0",
        "module_version":"1.0.0","input_artifacts":[],
        "artifacts":[{
            "artifact_id":"story001","artifact_type":"story_concept" if not wrong_output else "unknown_output",
            "title":"Test story","version":"1.0.0","source_module_id":"M01",
            "source_task_id":"t1","content_ref":"placeholder"
        }],
        "decisions":[],"warnings":[],"errors":[],
        "validation_results":[{
            "check_id":"adapter-fixture","status":"PASS","method":"TOOL_EXECUTION",
            "summary":"Synthetic adapter fixture returned a structured result.",
            "evidence_refs":["adapter-fixture://result"]
        }]
    }
    response={"envelope":envelope,"artifact_payloads":{"story001":{"title":"Fixture story","beats":["A","B"]}},"adapter_metadata":{"provider_protocol":"synthetic-test","model":"fixture-model"}}
    path.write_text(
        "import json,sys\n"
        "sys.stdin.read()\n"
        "print("+repr(json.dumps(response))+")\n",
        encoding="utf-8"
    )


class ModuleExecutorTests(unittest.TestCase):
    def request(self):
        return {
            "request_version":"1.0.0","project_id":"p1","task_id":"t1","module_id":"M01",
            "module_version":"1.0.0","user_instruction":"Create a concise story concept.",
            "input_artifacts":[]
        }

    def test_adapter_envelope_and_artifact_payload_are_persisted_with_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            adapter_script(adapter)
            output=root/"result"
            record=execute_module(self.request(),["python",str(adapter)],output,repo_root=ROOT)
            envelope=json.loads((output/"module-envelope.json").read_text(encoding="utf-8"))
            artifact_path=output/envelope["artifacts"][0]["content_ref"]
            self.assertTrue(artifact_path.is_file())
            self.assertEqual(record["status"],"PASS")
            self.assertEqual(record["adapter_metadata"]["model"],"fixture-model")
            self.assertEqual(len(envelope["artifacts"][0]["sha256"]),64)
            self.assertEqual(json.loads(artifact_path.read_text(encoding="utf-8"))["title"],"Fixture story")

    def test_adapter_project_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            adapter_script(adapter,wrong_project=True)
            with self.assertRaisesRegex(ModuleExecutionError,"project_id"):
                execute_module(self.request(),["python",str(adapter)],root/"result",repo_root=ROOT)

    def test_adapter_undeclared_output_type_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            adapter_script(adapter,wrong_output=True)
            with self.assertRaisesRegex(ModuleExecutionError,"not declared"):
                execute_module(self.request(),["python",str(adapter)],root/"result",repo_root=ROOT)

    def test_existing_output_directory_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            adapter_script(adapter)
            output=root/"result"
            output.mkdir()
            with self.assertRaisesRegex(ValueError,"already exists"):
                execute_module(self.request(),["python",str(adapter)],output,repo_root=ROOT)

    def test_adapter_command_must_be_an_argv_array(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "string array"):
                execute_module(self.request(),"python adapter.py",Path(directory)/"result",repo_root=ROOT)

    def test_input_artifact_path_cannot_escape_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            adapter_script(adapter)
            request=self.request()
            request["input_artifacts"]=[{
                "artifact_id":"bad","artifact_type":"narrative_outline","version":"1.0.0",
                "source_module_id":"M01","source_task_id":"t0","content_ref":"../outside.json"
            }]
            with self.assertRaisesRegex(ValueError,"escapes repository root"):
                execute_module(request,["python",str(adapter)],root/"result",repo_root=ROOT)

    def test_shell_command_is_not_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            adapter_script(adapter)
            with self.assertRaisesRegex(ValueError,"string array"):
                execute_module(self.request(),[],root/"result",repo_root=ROOT)


if __name__ == "__main__":
    unittest.main()
