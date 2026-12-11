"""Guard model-adapter documentation against overstating live generation evidence."""
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"


class ModelAdapterDocumentationTests(unittest.TestCase):
    def test_kling_regression_cases_remain_explicitly_not_run(self):
        text = (DOCS / "kling-prompt-regression-tests.md").read_text(encoding="utf-8")
        for case_id in (f"K{i:02d}" for i in range(1, 11)):
            self.assertRegex(text, rf"## {case_id} —")
            match = re.search(
                rf"## {case_id} —.*?(?=\n## K\d{{2}} —|\Z)",
                text,
                flags=re.DOTALL,
            )
            self.assertIsNotNone(match, case_id)
            self.assertRegex(match.group(0), r"\*\*Execution:\*\* NOT RUN")
        self.assertIn("route capability remains BLOCKED", text)

    def test_kling_adapter_keeps_consumer_and_api_routes_distinct(self):
        text = (DOCS / "kling-model-adapter.md").read_text(encoding="utf-8")
        self.assertIn("Consumer app", text)
        self.assertIn("Developer API", text)
        self.assertIn("actual account controls remain to be checked in the live UI", text)
        self.assertIn("model_version_status=unknown", text)

    def test_kling_adapter_documents_executable_asset_preflight(self):
        text = (DOCS / "kling-model-adapter.md").read_text(encoding="utf-8")
        self.assertIn("tools.model_route_preflight.validate_reference_assets", text)
        self.assertIn("reference_asset_count_limit", text)
        self.assertIn("video_reference_duration_limit", text)
        self.assertIn("does not upload files", text)

    def test_kling_adapter_documents_voice_profile_and_shared_asset_quotas(self):
        text = (DOCS / "kling-model-adapter.md").read_text(encoding="utf-8")
        self.assertIn("Up to 3 voice profiles", text)
        self.assertIn("Up to 15 reference assets total", text)
        self.assertIn("combined video duration no greater than 30 seconds", text)

    def test_kling_adapter_documents_voice_profile_only_audio_reference(self):
        text = (DOCS / "kling-model-adapter.md").read_text(encoding="utf-8")
        self.assertIn("voice-profile reference only", text)
        self.assertIn("background-music and sound-effect files cannot be uploaded", text)

    def test_seedance_adapter_guards_modelark_face_and_draft_constraints(self):
        text = (DOCS / "seedance-model-adapter.md").read_text(encoding="utf-8")
        self.assertIn("does not support directly uploading reference images or reference videos containing real human faces", text)
        self.assertIn("Draft mode", text)
        self.assertIn("not Seedance 2.5 Flash", text)
        self.assertIn("BytePlus ModelArk", text)
        self.assertIn("consumer UI", text)

    def test_seedance_regression_pack_does_not_claim_generation(self):
        text = (DOCS / "seedance-prompt-regression-tests.md").read_text(encoding="utf-8")
        for case_id in ("S01", "S02", "S03", "S04", "S05"):
            self.assertIn(f"## Case {case_id}", text)
        self.assertIn("no Seedance generation or rendered-media inspection has been performed", text)
        self.assertIn("Current status for S01–S05: **NOT RUN**", text)


if __name__ == "__main__":
    unittest.main()
