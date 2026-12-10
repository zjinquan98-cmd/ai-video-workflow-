"""Tests for ordered workflow runner and catalog handoffs."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.workflow_runner import run_workflow, preflight_plan, _build_video_queue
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
        plan=json.loads((ROOT / "examples" / "full-production-workflow-plan.example.json").read_text(encoding="utf-8"))
        result=preflight_plan(plan)
        self.assertEqual(result["status"],"PASS",result["errors"])
        self.assertEqual(result["task_count"],7)

    def test_full_seven_module_workflow_routes_all_handoffs(self):
        """Exercise M01-M07 orchestration with an explicitly synthetic adapter."""
        plan = json.loads((ROOT / "examples" / "full-production-workflow-plan.example.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root = Path(directory)
            video_fixture = root / "fixture-final.mp4"
            video_fixture_bytes = b"synthetic MP4 fixture bytes; not playable media"
            video_fixture.write_bytes(video_fixture_bytes)
            video_fixture_ref = root / "video-fixture-reference.json"
            video_fixture_ref.write_text(json.dumps({
                "file_path": str(video_fixture.relative_to(ROOT)),
                "file_name": video_fixture.name,
                "video_asset_id": "video001",
                "size_bytes": len(video_fixture_bytes),
                "sha256": __import__("hashlib").sha256(video_fixture_bytes).hexdigest(),
            }), encoding="utf-8")
            plan["tasks"][-2]["input_artifacts"] = [{
                "artifact_id": "external-test-video-fixture-reference",
                "artifact_type": "test_video_fixture_reference",
                "version": "1.0.0",
                "source_module_id": "EXTERNAL",
                "source_task_id": "synthetic-video-fixture",
                "content_ref": str(video_fixture_ref.relative_to(ROOT)),
                "media_type": "application/json",
            }]
            audio_review_input = root / "audio-review-input-fixture.json"
            audio_categories = [
                "dialogue_accuracy", "speaker_attribution", "intelligibility_pronunciation",
                "voice_consistency", "foley_effects_realism_timing", "ambience_continuity",
                "music_balance", "clipping_distortion_noise", "stereo_channel_integrity",
                "audio_video_sync_perceived",
            ]
            audio_input_payload = {
                "project_id": plan["project_id"], "video_asset_id": "video001",
                "video_file_name": "fixture-final.mp4", "video_sha256": __import__("hashlib").sha256(video_fixture_bytes).hexdigest(),
                "audio_stream_ordinal": 0, "reviewer_ref": "synthetic-reviewer-fixture",
                "reviewed_at_utc": "2026-12-10T12:00:00+00:00",
                "playback_completed": True, "reviewed_duration_seconds": 10.0,
                "playback_method": "synthetic test fixture only",
                "assessments": {name: {"status": "PASS"} for name in audio_categories},
            }
            audio_review_bytes = json.dumps(audio_input_payload).encode("utf-8")
            audio_review_input.write_bytes(audio_review_bytes)
            plan["tasks"][-1]["input_artifacts"] = [{
                "artifact_id": "external-audio-review-input",
                "artifact_type": "audio_review_input",
                "version": "1.0.0",
                "source_module_id": "EXTERNAL",
                "source_task_id": "human-audio-review",
                "content_ref": str(audio_review_input.relative_to(ROOT)),
                "media_type": "application/json",
            }]
            adapter = root / "seven_module_fixture_adapter.py"
            adapter.write_text(
                "import json,sys\n"
                "data=json.loads(sys.stdin.read())\n"
                "req=data['request']\n"
                "module=req['module_id']\n"
                "audio_inputs=[item for item in data['input_artifacts'] if item['reference']['artifact_type']=='audio_review_input']\n"
                "audio_meta={'audio_review_input_count':len(audio_inputs),'audio_review_input_sha256':audio_inputs[0]['content_sha256'] if audio_inputs else None}\n"
                "artifacts=[]\n"
                "payloads={}\n"
                "for artifact_type in data['module']['declared_outputs']:\n"
                "  artifact_id=module.lower()+'-'+artifact_type.replace('_','-')\n"
                "  artifacts.append({'artifact_id':artifact_id,'artifact_type':artifact_type,"
                "'title':artifact_type,'version':'1.0.0','source_module_id':module,"
                "'source_task_id':req['task_id'],'content_ref':'placeholder'})\n"
                "  payloads[artifact_id]={'fixture_only':True,'module_id':module,"
                "'artifact_type':artifact_type}\n"
                "  if module=='M04' and artifact_type=='cross_shot_continuity_sequence': payloads[artifact_id]={'project_id':req['project_id'],'shot_order':['SH01'],'states':[{'state_id':'fixture-state-1'}],'events':[]}\\n"
                "  if module=='M04' and artifact_type=='video_generation_requests': payloads[artifact_id]={'schema_version':'1.0.0','shots':[{'shot_id':'SH01','platform':'muse','prompt':'Synthetic orchestration fixture prompt.','continuity_context':{'character_identity_and_state':'Fixture character unchanged.','wardrobe_and_accessories':'Fixture wardrobe unchanged.','props_and_ownership':'Fixture prop remains in hand.','spatial_blocking':'Fixture actor moves between marks.','camera_and_lens':'Fixture handheld eye-level camera.','lighting_and_exposure':'Fixture lighting remains stable.','audio_and_sync':'Fixture footsteps align to action.','continuity_constraints':'Fixture continuity preserved.'}}]}\\n"
                "  if module=='M05' and artifact_type=='shot_audio_context': payloads[artifact_id]={'schema_version':'1.0.0','project_id':req['project_id'],'shots':[{'shot_id':'SH01','audio_and_sync':'Synthetic room tone and sync context.','cue_ids':[]}]}\\n"
                "if module=='M06':\n"
                "  vr=next(item for item in data['input_artifacts'] if item['reference']['artifact_type']=='test_video_fixture_reference')\n"
                "  vf=json.loads(vr['content_text'])\n"
                "  vid='m06-edited-video'; eid='m06-export-manifest'\n"
                "  payloads[vid]={'report_version':'1.0.0','project_id':req['project_id'],'video_asset_id':vf['video_asset_id'],'file_name':vf['file_name'],'file_path':vf['file_path'],'media_type':'video/mp4','size_bytes':vf['size_bytes'],'sha256':vf['sha256']}\n"
                "  payloads[eid]={'report_version':'1.0.0','project_id':req['project_id'],'video_asset_id':vf['video_asset_id'],'edited_video_artifact_id':vid,'file_name':vf['file_name'],'media_type':'video/mp4','size_bytes':vf['size_bytes'],'sha256':vf['sha256'],'exported_at_utc':'2026-12-10T12:00:00+00:00','delivery':{'container':'mp4','video_codec':'h264','audio_codec':'aac','width':1920,'height':1080,'frame_rate_fps':30.0,'duration_seconds':10.0}}\n"
                "if module=='M07':\n"
                "  ai=json.loads(audio_inputs[0]['content_text'])\n"
                "  cats=['dialogue_accuracy','speaker_attribution','intelligibility_pronunciation','voice_consistency','foley_effects_realism_timing','ambience_continuity','music_balance','clipping_distortion_noise','stereo_channel_integrity','audio_video_sync_perceived']\n"
                "  audio_report={'report_version':'1.0.0','project_id':ai['project_id'],'video_asset_id':ai['video_asset_id'],'video_file_name':ai['video_file_name'],'video_sha256':ai['video_sha256'],'audio_stream_ordinal':ai['audio_stream_ordinal'],'reviewer_ref':ai['reviewer_ref'],'reviewed_at_utc':ai['reviewed_at_utc'],'playback_completed':False,'reviewed_duration_seconds':0.0,'playback_method':'No playback performed by synthetic fixture.','review_input_sha256':audio_inputs[0]['content_sha256'],'assessment_count':10,'category_summary':{name:{'PASS':0,'FAIL':0,'BLOCKED':0,'NOT RUN':1} for name in cats},'failed_assessments':[],'status':'NOT RUN','acceptance_boundary':'Synthetic adapter fixture; no real listening review was performed.'}\n"
                "  gate_ids=['source_media_identity','frame_plan_provenance','timeline_asset_provenance','structured_continuity','frame_evidence_integrity','visual_review_provenance','frame_shot_coverage','visual_review','audio_video_sync','technical_media_qc','shot_media_acceptance','render_provenance','source_render_frame_comparison','temporal_video_quality_review','audio_listening_review']\n"
                "  gate_report={'report_version':'1.0.0','project_id':ai['project_id'],'video_asset_id':ai['video_asset_id'],'video_file_name':ai['video_file_name'],'video_sha256':ai['video_sha256'],'generated_at_utc':'2026-12-10T12:01:00+00:00','status':'BLOCKED','check_count':len(gate_ids),'pass_count':0,'fail_count':0,'blocked_count':len(gate_ids),'review_required_count':0,'not_run_count':0,'checks':[{'check_id':name,'status':'BLOCKED','details':'Synthetic fixture only; trusted gate was not executed.'} for name in gate_ids],'scope_boundary':'Synthetic test fixture; not a real media release decision.'}\n"
                "  for item in artifacts:\n"
                "    if item['artifact_type']=='audio_review_report': payloads[item['artifact_id']]=audio_report\n"
                "    if item['artifact_type']=='release_gate_report': payloads[item['artifact_id']]=gate_report\n"
                "env={'schema_version':'1.0.0','project_id':req['project_id'],"
                "'task_id':req['task_id'],'module_id':module,'status':('BLOCKED' if module=='M07' else 'PASS'),"
                "'contract_version':data['contract_version'],'module_version':req['module_version'],"
                "'input_artifacts':req['input_artifacts'],'artifacts':artifacts,'decisions':[],"
                "'warnings':[],'errors':[],'validation_results':[{'check_id':'fixture-adapter',"
                "'status':'PASS','method':'SIMULATED','summary':'Synthetic orchestration fixture only.',"
                "'evidence_refs':['fixture://synthetic-adapter']}]}\n"
                "print(json.dumps({'envelope':env,'artifact_payloads':payloads,"
                "'adapter_metadata':{'execution_kind':'synthetic_test_fixture',**audio_meta}}))\n",
                encoding="utf-8",
            )
            output = root / "seven-module-output"
            report = run_workflow(plan, ["python", str(adapter)], output, repo_root=ROOT)

            self.assertEqual(report["status"], "BLOCKED", report["tasks"])
            self.assertEqual(report["task_count"], 7)
            self.assertEqual(report["pass_count"], 6, report["tasks"])
            self.assertEqual(report["blocked_count"], 1)
            self.assertEqual(report["not_run_count"], 0)
            self.assertIn("BLOCKED", report["tasks"][-1]["details"])

            expected_modules = [f"M0{i}" for i in range(1, 8)]
            self.assertEqual([item["module_id"] for item in report["tasks"]], expected_modules)
            for task in report["tasks"]:
                task_dir = output / task["task_id"]
                envelope = json.loads((task_dir / "module-envelope.json").read_text(encoding="utf-8"))
                record = json.loads((task_dir / "execution-record.json").read_text(encoding="utf-8"))
                expected_status = "BLOCKED" if task["module_id"] == "M07" else "PASS"
                self.assertEqual(envelope["status"], expected_status)
                self.assertEqual(record["status"], expected_status)
                self.assertEqual(record["scope"].split(".")[0], "External adapter process execution")
                self.assertTrue(all((task_dir / item["content_ref"]).is_file() for item in envelope["artifacts"]))

            final_envelope = json.loads(
                (output / plan["tasks"][-1]["task_id"] / "module-envelope.json").read_text(encoding="utf-8")
            )
            upstream_modules = {item["source_module_id"] for item in final_envelope["input_artifacts"] if item["source_module_id"] != "EXTERNAL"}
            self.assertEqual(upstream_modules, set(expected_modules[:-1]))
            self.assertGreaterEqual(len(final_envelope["input_artifacts"]), 20)
            external_audio_refs = [item for item in final_envelope["input_artifacts"] if item["artifact_type"] == "audio_review_input"]
            self.assertEqual(len(external_audio_refs), 1)
            self.assertEqual(external_audio_refs[0]["source_module_id"], "EXTERNAL")
            self.assertTrue((ROOT / external_audio_refs[0]["content_ref"]).is_file())
            final_record = json.loads((output / plan["tasks"][-1]["task_id"] / "execution-record.json").read_text(encoding="utf-8"))
            self.assertEqual(final_record["adapter_metadata"]["audio_review_input_count"], 1)
            self.assertEqual(final_record["adapter_metadata"]["audio_review_input_sha256"], hashlib.sha256(audio_review_bytes).hexdigest())
            self.assertIn("audio_review_report", {item["artifact_type"] for item in final_envelope["artifacts"]})
            self.assertEqual(validate("workflow_run_report", report), [])
            self.assertIn("synthetic adapter test is not live AI-provider execution", report["scope_boundary"])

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


    def test_optional_queue_stage_uses_m04_and_m05_outputs_without_provider_calls(self):
        import hashlib
        from tools.video_task_queue import _read

        context = {
            "character_identity_and_state": "Same character throughout.",
            "wardrobe_and_accessories": "Same jacket and accessories.",
            "props_and_ownership": "Key remains in the right hand.",
            "spatial_blocking": "Moves from kitchen to hallway, screen-left to screen-right.",
            "camera_and_lens": "Handheld eye-level medium shot, no cut.",
            "lighting_and_exposure": "Warm kitchen practical, darker hallway.",
            "audio_and_sync": "Room tone and footsteps.",
            "continuity_constraints": "No identity, prop, or spatial discontinuity."
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            successful = {}
            for module_id, artifact_type, filename, payload in (
                ("M04", "video_generation_requests", "visual.json", {
                    "schema_version": "1.0.0",
                    "shots": [{"shot_id": "shot-01", "platform": "muse",
                               "prompt": "A continuous naturalistic shot.",
                               "continuity_context": context}]
                }),
                ("M05", "shot_audio_context", "audio.json", {
                    "schema_version": "1.0.0", "project_id": "project001",
                    "shots": [{"shot_id": "shot-01",
                               "audio_and_sync": "Footsteps match visible contact; room tone continuous.",
                               "cue_ids": ["footstep-01"]}]
                })
            ):
                task_dir = root / module_id
                artifact_dir = task_dir / "artifacts"
                artifact_dir.mkdir(parents=True)
                payload_path = artifact_dir / filename
                payload_path.write_text(json.dumps(payload), encoding="utf-8")
                envelope = {
                    "project_id": "project001", "module_id": module_id, "status": "PASS",
                    "artifacts": [{
                        "artifact_id": filename.split(".")[0], "artifact_type": artifact_type,
                        "content_ref": f"artifacts/{filename}",
                        "sha256": hashlib.sha256(payload_path.read_bytes()).hexdigest()
                    }]
                }
                (task_dir / "module-envelope.json").write_text(json.dumps(envelope), encoding="utf-8")
                successful[module_id] = [{
                    "envelope": envelope, "output_directory": task_dir
                }]
            result = _build_video_queue(successful, root)
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["shot_count"], 1)
            self.assertFalse(result["provider_calls_performed"])
            queue = _read(root / "video-queue.json")
            self.assertEqual(queue["tasks"][0]["request"]["audio_cue_ids"], ["footstep-01"])

    def test_optional_queue_stage_blocks_if_m05_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _build_video_queue({}, Path(tmp))
            self.assertEqual(result["status"], "BLOCKED")
            self.assertFalse(result["paid_generation_submitted"])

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
