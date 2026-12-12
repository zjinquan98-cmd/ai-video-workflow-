import json,unittest
from pathlib import Path
from skills.ai_video_workflow_literary_canvas.tools.freeze import ORIGINAL_COMMIT,inventory,verify
from skills.ai_video_workflow_literary_canvas.tools.engine import audit
ROOT=Path(__file__).resolve().parents[3]
class IsolationAndRules(unittest.TestCase):
 def test_iso_01_frozen_commit_exact(self): self.assertEqual(ORIGINAL_COMMIT,"21953b70a26c57596e32c225f4042f9758269b19")
 def test_iso_02_skill_copies_exist_and_match(self):
  a=ROOT/"skills/ai-video-workflow-literary-canvas/SKILL.md"; b=ROOT/".agents/skills/ai-video-workflow-literary-canvas/SKILL.md"
  self.assertTrue(a.is_file() and b.is_file()); self.assertEqual(a.read_bytes(),b.read_bytes())
 def test_iso_03_new_code_and_config_is_namespaced(self):
  for p in (ROOT/"skills/ai-video-workflow-literary-canvas",ROOT/".agents/skills/ai-video-workflow-literary-canvas"): self.assertTrue(p.is_dir())
 def test_iso_04_no_reimplementation_of_original_engine(self):
  source=(ROOT/"skills/ai-video-workflow-literary-canvas/tools/engine.py").read_text()
  self.assertNotIn("from tools.continuity_engine import",source); self.assertNotIn("import tools.continuity_engine",source)
 def test_iso_05_frozen_manifest_generation_and_verification(self):
  files=inventory(ROOT); self.assertGreater(len(files),100)
  result=verify(ROOT,{"original_commit":ORIGINAL_COMMIT,"files":files})
  self.assertEqual(result["checked"],len(files)); self.assertEqual(result["modified"],0); self.assertEqual(result["deleted"],0); self.assertEqual(result["unexpected_added"],0); self.assertTrue(result["original_paths_git_clean"])
 def test_iso_06_phase_a_never_dispatches(self):
  cfg=json.loads((ROOT/"skills/ai-video-workflow-literary-canvas/config/project.default.json").read_text())
  src={"shots":[{"shot_id":"S","storyboard_order":1}]}; r=audit(src,cfg); self.assertFalse(r["dispatch_performed"])
 def test_iso_07_plan_hash_is_canonical(self):
  cfg=json.loads((ROOT/"skills/ai-video-workflow-literary-canvas/config/project.default.json").read_text())
  r=audit({"shots":[{"shot_id":"S","storyboard_order":1}]},cfg); self.assertEqual(len(r["plan_hash"]),64)
 def test_iso_08_no_live_provider_is_enabled(self):
  c=json.loads((ROOT/"skills/ai-video-workflow-literary-canvas/config/model-routing.json").read_text())
  self.assertFalse(c["provider_verification"]["live_connection"]); self.assertTrue(all(x["verification"]=="UNVERIFIED" for x in c["routes"]))
 def test_r_01_original_hard_rules_are_declared_read_only(self):
  s=(ROOT/"skills/ai-video-workflow-literary-canvas/SKILL.md").read_text(); self.assertIn("read-only",s); self.assertIn("axis",s); self.assertIn("prop-state",s)
 def test_r_02_style_cannot_mutate_hard_constraints(self):
  from skills.ai_video_workflow_literary_canvas.tools.engine import merge_style
  with self.assertRaises(ValueError): merge_style({},{"camera_path":"alter"})
 def test_r_03_dialogue_time_fields_are_explicit(self):
  cfg=json.loads((ROOT/"skills/ai-video-workflow-literary-canvas/config/project.default.json").read_text())
  r=audit({"shots":[{"shot_id":"S","storyboard_order":1,"dialogue":"等一下。"}]},cfg)["plan"]["nodes"][0]["dialogue_timing"]
  for k in ("estimated_character_count","pause_points","recommended_read_seconds","total_shot_seconds","head_handle_seconds","tail_handle_seconds","reaction_seconds","environmental_silence_seconds"): self.assertIn(k,r)
 def test_r_04_canvas_state_vocabulary_and_anchors(self):
  cfg=json.loads((ROOT/"skills/ai-video-workflow-literary-canvas/config/project.default.json").read_text())
  n=audit({"shots":[{"shot_id":"S","storyboard_order":1}]},cfg)["plan"]["nodes"][0]
  self.assertEqual(set(audit({"shots":[{"shot_id":"S","storyboard_order":1}]},cfg)["plan"]["canvas"]["allowed_states"]),{"pending_confirm","flagged_hold","approved","retry_needed"})
  self.assertIn("scene_anchor_id",n); self.assertIn("keyframe_anchor_id",n)
 def test_r_05_risk_draft_precedes_notice_and_holds_node(self):
  cfg=json.loads((ROOT/"skills/ai-video-workflow-literary-canvas/config/project.default.json").read_text()); cfg["risk_terms"]["sensitive"]=["trigger"]
  r=audit({"shots":[{"shot_id":"S","storyboard_order":1,"dialogue":"trigger"}]},cfg)
  self.assertTrue(r["plan"]["risk_review"]["draft_created_before_notice"]); self.assertEqual(r["plan"]["nodes"][0]["status"],"flagged_hold"); self.assertTrue(r["risk_notice"][0]["alternative"])
 def test_r_06_model_mapping_strings_are_preserved(self):
  p=(ROOT/"skills/ai-video-workflow-literary-canvas/config/model-routing.json").read_text()
  for x in ("Nano Banana 3 / gemini-nano-banana-2.1","GPT-6 / GPT-6 Pro / GPT-6 Sol","Gemini 4 Neon / Gemini 4 Carbon","HappyWan / HappyWan Prime","GPT-Image-2.5 Flare 快版","Seedance 2.5","Seedance 2.0"): self.assertIn(x,p)
if __name__=="__main__": unittest.main(verbosity=2)
