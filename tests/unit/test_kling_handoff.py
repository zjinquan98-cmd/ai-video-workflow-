"""Tests for copy-ready Kling consumer-app handoffs; no provider calls."""
import hashlib
import unittest
from tools.kling_handoff import KlingHandoffError, build_handoff


class KlingHandoffTests(unittest.TestCase):
    def request(self, shot="shot-01"):
        return {"schema_version":"1.0.0","project_id":"project-1","shot_id":shot,
                "platform":"kling","prompt":"完整中文提示词：保留人物、动作、镜头和声音要求，不得改写。",
                "duration_seconds":10,"aspect_ratio":"16:9","resolution":"1080p",
                "generate_audio":True,
                "reference_assets":[{"kind":"reference_image","path":"refs/actor.png"}]}

    def test_handoff_preserves_prompt_and_requires_ui_cost_preflight(self):
        result=build_handoff([self.request()])
        self.assertIn("完整中文提示词：保留人物、动作、镜头和声音要求，不得改写。",result)
        self.assertIn("displayed credit/cost impact",result)
        self.assertIn("preserve verbatim",result)
        self.assertIn("refs/actor.png",result)
        self.assertIn("consumer-app handoff",result)
        expected = hashlib.sha256(self.request()["prompt"].encode("utf-8")).hexdigest()
        self.assertIn(f"Canonical prompt UTF-8 SHA-256: {expected}", result)

    def test_prompt_and_continuity_data_cannot_close_markdown_fences(self):
        request=self.request()
        prompt="第一段\n~~~json\n这是提示词正文，必须原样保留。\n~~~~"
        context={
            "character_identity_and_state":"包含围栏：~~~json\nnot a real block",
            "wardrobe_and_accessories":"稳定服装",
            "props_and_ownership":"道具状态稳定",
            "spatial_blocking":"空间位置稳定",
            "camera_and_lens":"摄影机参数稳定",
            "lighting_and_exposure":"曝光稳定",
            "audio_and_sync":"声音同步",
            "continuity_constraints":"连续性约束"
        }
        request["prompt"]=prompt
        request["continuity_context"]=context
        result=build_handoff([request])
        self.assertIn(prompt,result)
        self.assertIn('"character_identity_and_state": "包含围栏：~~~json\\nnot a real block"',result)
        self.assertIn("`"*3+"text\n"+prompt+"\n"+"`"*3,result)
        self.assertIn("`"*3+"json\n",result)

    def test_rejects_non_kling_request_and_duplicate_shots(self):
        request=self.request(); request["platform"]="muse"
        with self.assertRaisesRegex(KlingHandoffError,"not kling"): build_handoff([request])
        request=self.request()
        with self.assertRaisesRegex(KlingHandoffError,"duplicate"): build_handoff([request,request])

    def test_rejects_mixed_projects(self):
        a=self.request("shot-01"); b=self.request("shot-02"); b["project_id"]="project-2"
        with self.assertRaisesRegex(KlingHandoffError,"same project"): build_handoff([a,b])


if __name__=="__main__":
    unittest.main()
