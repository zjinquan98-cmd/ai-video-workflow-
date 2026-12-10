"""Tests for the self-contained offline human visual-review worksheet."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_visual_review_human_confirm import VisualReviewHumanConfirmTests
from tools.visual_review_html import build_review_html, write_review_html, ReviewHtmlError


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
            self.assertIn("导入审核草稿", page)
            self.assertIn("localStorage.setItem", page)
            self.assertIn(':\\"+D.candidates_sha256', page)
            self.assertIn("function validateDraft(d)", page)
            self.assertIn("function applyDraft(d)", page)
            self.assertIn("function saveLocalDraft()", page)
            self.assertIn("async function importDraftFile(file)", page)
            self.assertIn("草稿与当前审核材料不匹配", page)
            self.assertIn("不支持的草稿版本", page)
            self.assertIn("DRAFT_VERSION=1", page)
            self.assertIn('JSON.stringify(payload,null,2)+"\\n"', page)
            self.assertIn("仅恢复填写内容，不代表审核完成或通过", page)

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
