"""Tests for ordered workflow runner and catalog handoffs."""
import json
import tempfile
import unittest
from pathlib import Path

from tools.workflow_runner import run_workflow, preflight_plan
from tools.validate_artifact import validate

ROOT = Path(__file__).resolve().parents[2]


def make_adapter(path: Path, omit_m01_requirements=False):
    def artifact(artifact_id, artifact_type, task_id):
        return {
            "artifact_id":artifact_id,"artifact_type":artifact_type,"title":artifact_type,
            "version":"1.0.0","source_module_id":"M01" if task_id=="t1" else "M02",
            "source_task_id":task_id,"content_ref":"placeholder"
        }
    path.write_text(
        "import json,sys\n"
        "data=json.loads(sys.stdin.read())\n"
        "req=data['request']\n"
        "if req['module_id']=='M01':\n"
        "  types=['scene_breakdown'] if "+repr(omit_m01_requirements)+" else ['character_motivation_map','scene_breakdown','narrative_constraints']\n"
        "  ids=['out'+str(i) for i in range(len(types))]\n"
        "  artifacts=[{'artifact_id':i,'artifact_type':t,'title':t,'version':'1.0.0','source_module_id':'M01','source_task_id':req['task_id'],'content_ref':'placeholder'} for i,t in zip(ids,types)]\n"
        "else:\n"
        "  ids=['char-out']; artifacts=[{'artifact_id':'char-out','artifact_type':'character_bible','title':'Character Bible','version':'1.0.0','source_module_id':'M02','source_task_id':req['task_id'],'content_ref':'placeholder'}]\n"
        "env={'schema_version':'1.0.0','project_id':req['project_id'],'task_id':req['task_id'],'module_id':req['module_id'],'status':'PASS','contract_version':data['contract_version'],'module_version':req['module_version'],'input_artifacts':req['input_artifacts'],'artifacts':artifacts,'decisions':[],'warnings':[],'errors':[],'validation_results':[{'check_id':'adapter-static-check','status':'PASS','method':'STATIC','summary':'Adapter fixture self-check.','evidence_refs':['adapter-fixture://output']}]}\n"
        "print(json.dumps({'envelope':env,'artifact_payloads':{i:{'artifact_type':a['artifact_type'],'value':'fixture'} for i,a in zip(ids,artifacts)}}))\n",
        encoding="utf-8"
    )


class WorkflowRunnerTests(unittest.TestCase):
    def plan(self):
        return {
            "plan_version":"1.0.0","workflow_id":"wf001","project_id":"project001",
            "tasks":[
                {"task_id":"t1","module_id":"M01","module_version":"1.0.0","user_instruction":"Create story."},
                {"task_id":"t2","module_id":"M02","module_version":"1.0.0","user_instruction":"Create characters."}
            ]
        }

    def test_dry_run_preflight_passes_for_ordered_dependencies_without_adapter(self):
        result=preflight_plan(self.plan())
        self.assertEqual(result["status"],"PASS")
        self.assertFalse(result["adapter_invocations_performed"])
        self.assertEqual(result["tasks"][1]["required_producers"],["M01"])

    def test_dry_run_preflight_blocks_consumer_before_producer(self):
        plan=self.plan()
        plan["tasks"].reverse()
        result=preflight_plan(plan)
        self.assertEqual(result["status"],"BLOCKED")
        self.assertTrue(any("M01" in error for error in result["errors"]))

    def test_dry_run_preflight_requires_both_character_and_spatial_producers_for_m04(self):
        plan={
            "plan_version":"1.0.0","workflow_id":"wf-preflight","project_id":"p1",
            "tasks":[
                {"task_id":"story","module_id":"M01","module_version":"1.0.0","user_instruction":"story"},
                {"task_id":"characters","module_id":"M02","module_version":"1.0.0","user_instruction":"characters"},
                {"task_id":"prompt","module_id":"M04","module_version":"1.0.0","user_instruction":"prompt"}
            ]
        }
        result=preflight_plan(plan)
        self.assertEqual(result["status"],"BLOCKED")
        self.assertTrue(any("M03" in error for error in result["errors"]))

    def test_full_seven_module_plan_has_valid_dependency_order(self):
        modules=["M01","M02","M03","M04","M05","M06","M07"]
        plan={
            "plan_version":"1.0.0","workflow_id":"wf-full","project_id":"p1",
            "tasks":[{"task_id":f"task-{module}","module_id":module,"module_version":"1.0.0","user_instruction":f"execute {module}"} for module in modules]
        }
        result=preflight_plan(plan)
        self.assertEqual(result["status"],"PASS",result["errors"])
        self.assertEqual(result["task_count"],7)

    def test_two_module_workflow_executes_and_routes_required_artifacts(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            make_adapter(adapter)
            output=root/"workflow-output"
            report=run_workflow(self.plan(),["python",str(adapter)],output,repo_root=ROOT)
            self.assertEqual(report["status"],"PASS")
            self.assertEqual(report["pass_count"],2)
            m02=json.loads((output/"t2"/"module-envelope.json").read_text(encoding="utf-8"))
            types={item["artifact_type"] for item in m02["input_artifacts"]}
            self.assertEqual(types,{"character_motivation_map","scene_breakdown","narrative_constraints"})
            self.assertTrue(all((ROOT/item["content_ref"]).is_file() for item in m02["input_artifacts"]))
            self.assertEqual(validate("workflow_run_report",report),[])

    def test_missing_required_upstream_artifact_blocks_downstream_and_stops(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            make_adapter(adapter,omit_m01_requirements=True)
            output=root/"workflow-output"
            report=run_workflow(self.plan(),["python",str(adapter)],output,repo_root=ROOT)
            self.assertEqual(report["status"],"BLOCKED")
            self.assertEqual(report["pass_count"],1)
            self.assertEqual(report["blocked_count"],1)
            self.assertEqual(report["tasks"][1]["status"],"BLOCKED")

    def test_workflow_report_status_cannot_claim_pass_with_blocked_task(self):
        report={
            "report_version":"1.0.0","workflow_id":"wf001","project_id":"p1",
            "started_at_utc":"2026-12-10T00:00:00+00:00","completed_at_utc":"2026-12-10T00:00:01+00:00",
            "status":"PASS","task_count":1,"pass_count":0,"fail_count":0,"blocked_count":1,"not_run_count":0,
            "tasks":[{"task_id":"t1","module_id":"M01","status":"BLOCKED","details":"blocked",
                      "artifact_count":0,"output_directory":None,"adapter_metadata":{}}],
            "scope_boundary":"test"
        }
        errors=validate("workflow_run_report",report)
        self.assertTrue(any("overall workflow status" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
