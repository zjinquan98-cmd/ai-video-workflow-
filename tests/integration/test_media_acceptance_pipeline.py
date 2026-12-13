"""End-to-end offline media acceptance pipeline using a synthetic local video."""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.media_acceptance_pipeline import run_acceptance_pipeline
from tools.media_archive import archive_video
from tools.visual_review_human_confirm import compile_human_review, sha256_file
from tools.visual_review_validator import validate_visual_review

ROOT = Path(__file__).resolve().parents[2]


def _run(*args, **kwargs):
    """Bound external media commands for deterministic integration failures."""
    kwargs.setdefault("timeout", 90)
    return subprocess.run(*args, **kwargs)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools are required")
class MediaAcceptancePipelineIntegrationTests(unittest.TestCase):
    def test_real_video_to_offline_review_workspace_without_provider_submission(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            video = root / "synthetic-cut.mp4"
            generated = _run([
                "ffmpeg", "-nostdin", "-v", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=25:duration=6",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=6",
                "-map", "0:v", "-map", "1:a", "-t", "6",
                "-c:v", "mpeg4", "-q:v", "3", "-c:a", "aac", str(video),
            ], capture_output=True, text=True, check=False)
            self.assertEqual(generated.returncode, 0, generated.stderr)

            timeline = {
                "project_id": "continuity-demo",
                "timeline_id": "pipeline-e2e",
                "timeline_version": "1",
                "timebase": {"unit": "seconds"},
                "tracks": [{
                    "track_id": "V1",
                    "track_type": "video",
                    "clips": [
                        {"clip_id": "clip01", "shot_id": "SH01", "source_asset_id": "asset01",
                         "source_asset_version": "1", "source_in": 0, "source_out": 3,
                         "timeline_start": 0, "timeline_end": 3},
                        {"clip_id": "clip02", "shot_id": "SH02", "source_asset_id": "asset02",
                         "source_asset_version": "1", "source_in": 0, "source_out": 3,
                         "timeline_start": 3, "timeline_end": 6},
                    ],
                }],
            }
            timeline_path = root / "edit-timeline.json"
            timeline_path.write_text(json.dumps(timeline), encoding="utf-8")
            continuity_path = ROOT / "examples" / "continuity-sequence.example.json"
            output_dir = root / "acceptance-run"
            archive_root = root / "source-archive"
            archive_root.mkdir()
            archive_video(video, archive_root, "continuity-demo", "SH01", "test",
                          asset_id="asset01", asset_version="1", asset_role="render")
            archive_video(video, archive_root, "continuity-demo", "SH02", "test",
                          asset_id="asset02", asset_version="1", asset_role="render")

            report = run_acceptance_pipeline(
                video, timeline_path, continuity_path, output_dir, "pipeline-e2e-video",
                asset_archive_root=archive_root,
            )

            self.assertEqual(report["status"], "READY_FOR_HUMAN_REVIEW")
            self.assertEqual(report["stages"]["timeline_asset_provenance"], "PASS")
            self.assertEqual(report["stages"]["source_render_frame_comparison"], "READY_FOR_HUMAN_REVIEW")
            self.assertEqual(report["stages"]["temporal_motion_review"], "READY_FOR_HUMAN_REVIEW")
            temporal_manifest_path = output_dir / "temporal-review" / "temporal-review-manifest.json"
            temporal_html_path = output_dir / "temporal-review" / "temporal-review.html"
            temporal_manifest = json.loads(temporal_manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(temporal_manifest["clip_count"], 2)
            self.assertEqual(temporal_manifest["cut_boundary_frame_count"], 11)
            self.assertGreater(temporal_manifest["temporal_sample_count"], 11)
            self.assertTrue(temporal_html_path.is_file())
            temporal_html = temporal_html_path.read_text(encoding="utf-8")
            self.assertIn("连续运动序列", temporal_html)
            self.assertIn("剪辑边界加密序列", temporal_html)
            self.assertIn("temporal_000000.jpg", temporal_html)
            comparison_manifest_path = output_dir / "source-render-comparison" / "source-render-frame-comparison.json"
            comparison_html_path = output_dir / "source-render-comparison" / "source-render-frame-comparison.html"
            comparison = json.loads(comparison_manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(comparison["source_clip_count"], 2)
            self.assertEqual(comparison["pair_count"], 6)
            self.assertTrue(comparison_html_path.is_file())
            comparison_html = comparison_html_path.read_text(encoding="utf-8")
            self.assertIn("原素材画面", comparison_html)
            self.assertIn("最终成片画面", comparison_html)
            self.assertIn("data:image/jpeg;base64,", comparison_html)
            self.assertEqual(
                report["artifacts"]["source_render_frame_comparison_manifest"],
                "source-render-comparison/source-render-frame-comparison.json",
            )
            self.assertEqual(report["frame_count"], 6)
            qc_report = json.loads(
                (output_dir / "media-technical-qc-report.json").read_text(encoding="utf-8")
            )
            self.assertIn(qc_report["status"], {"PASS", "REVIEW_REQUIRED"})
            self.assertEqual(report["stages"]["technical_media_qc"], qc_report["status"])
            self.assertEqual(report["technical_qc_finding_count"], qc_report["finding_count"])
            self.assertFalse(report["provider_submission_performed"])
            self.assertFalse(report["credits_or_cost_may_have_been_incurred"])
            self.assertFalse(report["release_decision_made"])
            self.assertTrue((output_dir / "media-technical-qc-report.json").is_file())
            provenance = json.loads((output_dir / "timeline-asset-provenance-report.json").read_text(encoding="utf-8"))
            self.assertEqual(provenance["verified_clip_count"], 2)
            self.assertTrue((output_dir / "frame-evidence" / "frame-evidence-manifest.json").is_file())
            self.assertTrue((output_dir / "frame-evidence" / "visual-review-assistant-packet.json").is_file())
            manual_candidates = json.loads(
                (output_dir / "manual-review-candidates.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manual_candidates, {"findings": [], "unobservable_categories": []})
            self.assertTrue((output_dir / "human-review-workspace.html").is_file())
            review_html = (output_dir / "human-review-workspace.html").read_text(encoding="utf-8")
            self.assertIn("人工视觉审核工作页", review_html)
            self.assertIn("data:image/jpeg;base64,", review_html)
            self.assertIn("本页面离线运行", review_html)
            self.assertEqual(report["artifacts"]["offline_human_review_workspace"], "human-review-workspace.html")

            # Exercise the real human-decision compiler and validator with a
            # synthetic fixture. This verifies the handoff mechanics only;
            # it is not evidence of a real person's review or media quality.
            packet_path = output_dir / "frame-evidence" / "visual-review-assistant-packet.json"
            manifest_path = output_dir / "frame-evidence" / "frame-evidence-manifest.json"
            candidates_path = output_dir / "manual-review-candidates.json"
            packet = json.loads(packet_path.read_text(encoding="utf-8"))
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            categories = (
                "character_identity", "wardrobe", "prop_continuity", "screen_direction",
                "eyeline", "spatial_continuity", "lighting_continuity", "camera_continuity",
            )
            decisions = {
                "project_id": packet["project_id"],
                "video_asset_id": packet["video_asset_id"],
                "packet_sha256": sha256_file(packet_path),
                "reviewer_ref": "synthetic-integration-fixture",
                "reviewed_at_utc": "2026-01-01T00:00:00Z",
                "candidate_findings": [],
                "unobservable_acknowledgements": [],
                "assessments": [
                    {
                        "sample_id": sample["sample_id"],
                        "sha256": sample["sha256"],
                        "categories": {category: {"status": "PASS", "notes": ""} for category in categories},
                    }
                    for sample in manifest["samples"]
                ],
            }
            decisions_path = output_dir / "synthetic-human-decisions.json"
            decisions_path.write_text(json.dumps(decisions), encoding="utf-8")
            review_input = compile_human_review(
                packet_path, candidates_path, decisions_path, manifest_path
            )
            review_input_path = output_dir / "visual-review-input.json"
            review_input_path.write_text(json.dumps(review_input), encoding="utf-8")
            visual_report = validate_visual_review(manifest_path, review_input_path)
            self.assertEqual(visual_report["status"], "PASS")
            self.assertEqual(visual_report["sample_count"], report["frame_count"])

            batch_manifest = json.loads(
                (output_dir / "vision-review-workspace" / "run-manifest.json").read_text(encoding="utf-8")
            )
            self.assertFalse(batch_manifest["provider_submission_performed"])
            self.assertFalse(batch_manifest["credits_or_cost_may_have_been_incurred"])


if __name__ == "__main__":
    unittest.main()
