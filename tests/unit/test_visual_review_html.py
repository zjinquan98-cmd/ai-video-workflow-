"""Tests for the self-contained offline human visual-review worksheet."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_visual_review_human_confirm import VisualReviewHumanConfirmTests
from tools.visual_review_html import build_review_html, write_review_html, ReviewHtmlError
from tools.validate_artifact import validate as validate_artifact


class VisualReviewHtmlTests(unittest.TestCase):
    def setUp(self):
        self.fixture = VisualReviewHumanConfirmTests()

    def test_builds_offline_html_with_verified_embedded_frames_and_all_review_controls(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest, packet, candidates, _, _, _ = self.fixture.make_fixture(Path(directory))
            with patch("tools.visual_review_html.probe_frame", return_value={"width": 160, "height": 120}):
                page = build_review_html(packet, candidates, manifest)
            self.assertIn("data:image/jpeg;base64,", page)
            self.assertIn("导出人工审核 JSON", page)
            self.assertIn("逐帧八类连续性审核", page)
            self.assertIn("NEEDS_RECHECK", page)
            self.assertIn("character_identity", page)
            self.assertIn("human-decisions.json", page)
            self.assertIn("default-src 'none'", page)
            self.assertNotIn("https://", page)
            self.assertNotIn("image_path", page)
            self.assertIn("frame_manifest_sha256", page)
            self.assertIn("candidates_sha256", page)
            self.assertIn("导出审核草稿", page)
            self.assertIn('setAttribute("aria-label",cat+"：人工评估状态")', page)
            self.assertIn('setAttribute("aria-label",cat+"：审核备注")', page)
            self.assertIn('setAttribute("role","group")', page)
            self.assertIn('AI 建议 #"+(index+1)+"：人工结论', page)
            self.assertIn("导入审核草稿", page)
            self.assertIn("localStorage.setItem", page)
            self.assertIn(':"+D.candidates_sha256', page)
            self.assertIn("function validateDraft(d)", page)
            self.assertIn("function applyDraft(d)", page)
            self.assertIn("function saveLocalDraft()", page)
            self.assertIn("async function importDraftFile(file)", page)
            self.assertIn("草稿与当前审核材料不匹配", page)
            self.assertIn("不支持的草稿版本", page)
            self.assertIn("DRAFT_VERSION=1", page)
            self.assertIn('JSON.stringify(payload,null,2)+"\\n"', page)
            self.assertIn("仅恢复填写内容，不代表审核完成或通过", page)
            self.assertIn("@media(max-width:640px)", page)
            self.assertIn("scroll-margin-top:250px", page)
            self.assertIn("min-height:44px", page)
            self.assertIn("快速定位", page)
            self.assertIn("jump-button", page)
            self.assertIn('card.id="frame-"+id', page)
            self.assertIn("scrollIntoView", page)
            self.assertIn("即将导出正式人工审核决定", page)
            self.assertIn("exportButton.disabled=true", page)
            self.assertIn("function hasReviewEntries()", page)
            self.assertIn("导入草稿会覆盖当前内容", page)

    def _draft_fixture(self):
        categories = {
            name: {"status": "", "notes": ""}
            for name in (
                "character_identity", "wardrobe", "prop_continuity",
                "screen_direction", "eyeline", "spatial_continuity",
                "lighting_continuity", "camera_continuity",
            )
        }
        return {
            "draft_version": 1,
            "project_id": "p1",
            "video_asset_id": "v1",
            "packet_sha256": "a" * 64,
            "frame_manifest_sha256": "b" * 64,
            "candidates_sha256": "c" * 64,
            "saved_at_utc": "2026-12-10T00:00:00+00:00",
            "reviewer_ref": "",
            "candidate_findings": [{"disposition": "", "reviewer_notes": "partial note"}],
            "unobservable_acknowledgements": [],
            "assessments": {"s01": categories},
        }

    def test_partial_review_draft_is_valid_without_becoming_final_decisions(self):
        draft = self._draft_fixture()
        self.assertEqual(validate_artifact("visual_review_draft", draft), [])
        self.assertNotIn("reviewed_at_utc", draft)
        self.assertNotIn("human_review_input", draft)

    def test_review_draft_schema_rejects_wrong_version_and_invalid_hash(self):
        draft = self._draft_fixture()
        draft["draft_version"] = 2
        self.assertTrue(validate_artifact("visual_review_draft", draft))
        draft = self._draft_fixture()
        draft["packet_sha256"] = "not-a-sha256"
        self.assertTrue(validate_artifact("visual_review_draft", draft))

    def test_review_draft_schema_requires_all_eight_categories_per_frame(self):
        draft = self._draft_fixture()
        del draft["assessments"]["s01"]["wardrobe"]
        errors = validate_artifact("visual_review_draft", draft)
        self.assertTrue(errors)
        self.assertTrue(any("wardrobe" in error for error in errors))

    def test_tampered_frame_is_rejected_before_html_creation(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest, packet, candidates, _, image, _ = self.fixture.make_fixture(Path(directory))
            image.write_bytes(b"changed-frame")
            with self.assertRaisesRegex(ReviewHtmlError, "size invalid|SHA-256 mismatch"):
                with patch("tools.visual_review_html.probe_frame", return_value={"width": 160, "height": 120}):
                    build_review_html(packet, candidates, manifest)

    def test_non_jpeg_or_decode_failure_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest, packet, candidates, _, _, _ = self.fixture.make_fixture(Path(directory))
            with patch("tools.visual_review_html.probe_frame", side_effect=ValueError("decode failed")):
                with self.assertRaisesRegex(ReviewHtmlError, "fully decodable JPEG"):
                    build_review_html(packet, candidates, manifest)

    def test_output_refuses_overwrite_and_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "review.html"
            output.write_text("existing", encoding="utf-8")
            with self.assertRaisesRegex(ReviewHtmlError, "refusing overwrite"):
                write_review_html("<html></html>", output)
            self.assertEqual(output.read_text(encoding="utf-8"), "existing")

    def test_output_writes_new_file(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "nested" / "review.html"
            write_review_html("<html>offline</html>", output)
            self.assertEqual(output.read_text(encoding="utf-8"), "<html>offline</html>")


if __name__ == "__main__":
    unittest.main()
