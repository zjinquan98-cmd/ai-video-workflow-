"""End-to-end synthetic visual-review pipeline using a local vision endpoint only."""
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from tools.visual_review_assistant_pack import build_packet, write_packet
from tools.vision_review_batch import run_batch_review
from tools.visual_review_human_confirm import compile_human_review
from tools.visual_review_validator import validate_visual_review
from tools.media_archive import archive_video
from tools.shot_media_acceptance import evaluate_shot_media, write_acceptance_report

ROOT = Path(__file__).resolve().parents[2]


class CandidateOnlyVisionEndpoint(BaseHTTPRequestHandler):
    captured = None

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        type(self).captured = json.loads(self.rfile.read(length).decode("utf-8"))
        user_content = type(self).captured["messages"][1]["content"]
        request_context = json.loads(user_content[0]["text"])
        sample_id = request_context["frames"][0]["sample_id"]
        candidate = {
            "findings": [{
                "sample_id": sample_id,
                "category": "wardrobe",
                "observation": "A possible wardrobe detail needs human inspection.",
                "evidence_detail": "Synthetic test candidate tied to the first extracted frame.",
                "confidence": "medium",
                "human_confirmation_required": True,
            }],
            "unobservable_categories": [],
        }
        response = {
            "id": "local-visual-review-e2e",
            "model": "fixture/vision",
            "choices": [{"message": {"content": json.dumps(candidate)}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
        }
        data = json.dumps(response).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        return


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools are required")
class VisualReviewPipelineIntegrationTests(unittest.TestCase):
    def test_frames_to_local_ai_candidates_to_human_confirmed_visual_review(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            video = root / "synthetic-review.mp4"
            generated = subprocess.run([
                "ffmpeg", "-nostdin", "-v", "error", "-y",
                "-f", "lavfi", "-i", "color=c=black:s=160x120:r=25:d=1",
                "-f", "lavfi", "-i", "color=c=white:s=160x120:r=25:d=1",
                "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=0.5",
                "-filter_complex",
                "[0:v][1:v]concat=n=2:v=1:a=0[v];[2:a]adelay=1000,apad=pad_dur=0.5[a]",
                "-map", "[v]", "-map", "[a]", "-t", "2",
                "-c:v", "mpeg4", "-q:v", "3", "-c:a", "aac", str(video),
            ], capture_output=True, text=True, check=False)
            self.assertEqual(generated.returncode, 0, generated.stderr)

            timeline_path = root / "edit-timeline.json"
            timeline_path.write_text(json.dumps({
                "project_id": "continuity-demo",
                "timeline_id": "visual-review-e2e",
                "timeline_version": "1",
                "timebase": {"unit": "seconds"},
                "delivery": {
                    "container": "mp4", "video_codec": "mpeg4", "resolution": "160x120",
                    "frame_rate_fps": 25, "audio_codec": "aac",
                    "audio_sample_rate_hz": 48000, "channel_count": 1,
                },
                "tracks": [{
                    "track_id": "V1",
                    "track_type": "video",
                    "clips": [
                        {"clip_id": "clip01", "shot_id": "SH01", "source_asset_id": "asset01",
                         "source_asset_version": "1", "source_in": 0, "source_out": 1,
                         "timeline_start": 0, "timeline_end": 1},
                        {"clip_id": "clip02", "shot_id": "SH02", "source_asset_id": "asset02",
                         "source_asset_version": "1", "source_in": 0, "source_out": 1,
                         "timeline_start": 1, "timeline_end": 2},
                    ],
                }],
            }), encoding="utf-8")
            plan_path = root / "frame-sample-plan.json"
            planned = subprocess.run([
                __import__("sys").executable, "-m", "tools.frame_sample_plan_builder",
                "--timeline", str(timeline_path),
                "--video-asset-id", "visual-review-e2e-video",
                "--output", str(plan_path),
            ], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(planned.returncode, 0, planned.stdout + planned.stderr)

            evidence_dir = root / "frame-evidence"
            extracted = subprocess.run([
                __import__("sys").executable, "-m", "tools.media_frame_sampler",
                "--video", str(video),
                "--plan", str(plan_path),
                "--output-dir", str(evidence_dir),
            ], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(extracted.returncode, 0, extracted.stdout + extracted.stderr)
            manifest_path = evidence_dir / "frame-evidence-manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["sample_count"], 6)

            continuity_path = ROOT / "examples" / "continuity-sequence.example.json"
            packet_path = evidence_dir / "visual-review-assistant-packet.json"
            packet = build_packet(manifest_path, continuity_path)
            write_packet(packet, packet_path)
            self.assertEqual(packet["frame_count"], 6)

            server = HTTPServer(("127.0.0.1", 0), CandidateOnlyVisionEndpoint)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            workspace = root / "vision-batch-workspace"
            try:
                run_manifest = run_batch_review(
                    packet_path,
                    workspace,
                    submit=True,
                    environ={
                        "AI_VIDEO_API_KEY": "local-test-key",
                        "AI_VIDEO_MODEL": "fixture/vision",
                        "AI_VIDEO_API_BASE_URL": f"http://127.0.0.1:{server.server_port}/v1",
                    },
                    frame_manifest_path=manifest_path,
                )
            finally:
                server.shutdown()
                thread.join(timeout=2)
                server.server_close()

            self.assertEqual(run_manifest["status"], "SUCCEEDED")
            self.assertTrue(run_manifest["provider_submission_performed"])
            self.assertEqual(run_manifest["human_review_workspace_status"], "READY")
            self.assertTrue((workspace / "human-review-workspace.html").is_file())
            self.assertEqual(len(CandidateOnlyVisionEndpoint.captured["messages"][1]["content"]), 13)

            candidates_path = workspace / run_manifest["deduplicated_candidate_file"]
            candidates = json.loads(candidates_path.read_text(encoding="utf-8"))
            self.assertEqual(len(candidates["findings"]), 1)
            self.assertTrue(candidates["findings"][0]["human_confirmation_required"])

            decisions = json.loads(
                (workspace / run_manifest["human_decision_template_file"]).read_text(encoding="utf-8")
            )
            decisions["reviewer_ref"] = "synthetic-human-reviewer"
            decisions["reviewed_at_utc"] = "2026-12-10T00:00:00+00:00"
            decisions["candidate_findings"][0]["disposition"] = "REJECTED"
            decisions["candidate_findings"][0]["reviewer_notes"] = (
                "Human reviewer inspected the cited frame and rejected this candidate."
            )
            categories = (
                "character_identity", "wardrobe", "prop_continuity", "screen_direction",
                "eyeline", "spatial_continuity", "lighting_continuity", "camera_continuity",
            )
            for assessment in decisions["assessments"]:
                for category in categories:
                    assessment["categories"][category] = {
                        "status": "PASS",
                        "notes": "Human inspected this frame against the approved continuity context.",
                    }
            decisions.pop("_instructions", None)
            decisions_path = workspace / "human-decisions.completed.json"
            decisions_path.write_text(json.dumps(decisions, ensure_ascii=False, indent=2), encoding="utf-8")

            review_input = compile_human_review(
                packet_path, candidates_path, decisions_path, manifest_path
            )
            review_input_path = workspace / "visual-review-input.json"
            review_input_path.write_text(
                json.dumps(review_input, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            report = validate_visual_review(manifest_path, review_input_path)
            self.assertEqual(report["status"], "PASS")
            self.assertEqual(report["sample_count"], 6)
            self.assertEqual(report["category_summary"]["wardrobe"]["PASS"], 6)
            visual_report_path = workspace / "visual-review-report.json"
            visual_report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
            )

            markers_path = root / "sync-markers.json"
            markers_path.write_text(json.dumps({
                "project_id": "continuity-demo",
                "video_asset_id": "visual-review-e2e-video",
                "markers": [{
                    "event_id": "VISUAL-EVENT-1",
                    "cue_id": "AUDIO-CUE-1",
                    "visual_event_time_seconds": 1.0,
                    "expected_offset_seconds": 0.0,
                    "tolerance_ms": 100,
                    "threshold_dbfs": -30.0,
                    "min_duration_ms": 30,
                    "search_before_ms": 100,
                    "search_after_ms": 400,
                    "review_note": "Synthetic transition at 1.0s; test fixture only.",
                }],
            }), encoding="utf-8")
            sync_path = root / "media-sync-report.json"
            sync_result = subprocess.run([
                __import__("sys").executable, "-m", "tools.media_sync_analyzer",
                "--video", str(video), "--markers", str(markers_path),
                "--output", str(sync_path),
            ], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(sync_result.returncode, 0, sync_result.stdout + sync_result.stderr)

            qc_path = root / "media-technical-qc-report.json"
            qc_result = subprocess.run([
                __import__("sys").executable, "-m", "tools.media_qc_analyzer",
                "--video", str(video),
                "--project-id", "continuity-demo",
                "--video-asset-id", "visual-review-e2e-video",
                "--output", str(qc_path),
                "--black-min-seconds", "10",
                "--freeze-min-seconds", "10",
                "--silence-min-seconds", "10",
            ], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(qc_result.returncode, 0, qc_result.stdout + qc_result.stderr)

            archive_root = root / "archive"
            acceptance_root = archive_root / "continuity-demo"
            for shot_id, asset_id in (("SH01", "asset01"), ("SH02", "asset02")):
                archived = archive_video(
                    video, archive_root, "continuity-demo", shot_id, "muse",
                    asset_id=asset_id, asset_version="1", asset_role="render",
                )
                acceptance = evaluate_shot_media({
                    "project_id": "continuity-demo",
                    "shot_id": shot_id,
                    "platform": "muse",
                    "aspect_ratio": "4:3",
                    "generate_audio": True,
                    "duration_seconds": 2.0,
                }, archived)
                self.assertEqual(acceptance["status"], "PASS")
                write_acceptance_report(
                    acceptance,
                    acceptance_root / shot_id / "shot-acceptance.json",
                )

            render_receipt_path = root / "render-provenance-receipt.json"
            render_receipt = subprocess.run([
                __import__("sys").executable, "-m", "tools.render_provenance",
                "--video", str(video),
                "--timeline", str(timeline_path),
                "--archive-root", str(archive_root),
                "--renderer", "synthetic-ffmpeg-fixture",
                "--renderer-version", "integration-test",
                "--output", str(render_receipt_path),
            ], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(render_receipt.returncode, 0, render_receipt.stdout + render_receipt.stderr)
            comparison_dir = root / "source-render-comparison"
            comparison = subprocess.run([
                __import__("sys").executable, "-m", "tools.source_render_frame_compare",
                "--video", str(video),
                "--timeline", str(timeline_path),
                "--archive-root", str(archive_root),
                "--output-dir", str(comparison_dir),
            ], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(comparison.returncode, 0, comparison.stdout + comparison.stderr)
            comparison_manifest_path = comparison_dir / "source-render-frame-comparison.json"
            temporal_dir = root / "temporal-review"
            temporal_build = subprocess.run([
                __import__("sys").executable, "-m", "tools.temporal_review", "build",
                "--video", str(video),
                "--timeline", str(timeline_path),
                "--archive-root", str(archive_root),
                "--output-dir", str(temporal_dir),
            ], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(temporal_build.returncode, 0, temporal_build.stdout + temporal_build.stderr)
            temporal_manifest_path = temporal_dir / "temporal-review-manifest.json"
            temporal_manifest = json.loads(temporal_manifest_path.read_text(encoding="utf-8"))
            temporal_categories = (
                "motion_coherence", "physical_plausibility", "temporal_stability",
                "anatomy_geometry_stability", "prompt_adherence", "style_fidelity",
            )
            temporal_input_path = temporal_dir / "temporal-review-input.json"
            temporal_input_path.write_text(json.dumps({
                "project_id": temporal_manifest["project_id"],
                "timeline_id": temporal_manifest["timeline_id"],
                "timeline_version": temporal_manifest["timeline_version"],
                "timeline_sha256": temporal_manifest["timeline_sha256"],
                "video_sha256": temporal_manifest["video_sha256"],
                "manifest_sha256": __import__("hashlib").sha256(temporal_manifest_path.read_bytes()).hexdigest(),
                "reviewer_ref": "integration-reviewer",
                "reviewed_at_utc": "2026-12-10T00:00:00+00:00",
                "assessments": [{
                    "clip_id": sequence["clip_id"], "shot_id": sequence["shot_id"],
                    "sequence_sha256": sequence["sequence_sha256"],
                    "categories": {category: {"status": "PASS"} for category in temporal_categories},
                } for sequence in temporal_manifest["sequences"]],
            }), encoding="utf-8")
            temporal_report_path = temporal_dir / "temporal-review-report.json"
            temporal_validate = subprocess.run([
                __import__("sys").executable, "-m", "tools.temporal_review", "validate",
                "--manifest", str(temporal_manifest_path),
                "--review", str(temporal_input_path),
                "--output", str(temporal_report_path),
            ], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(temporal_validate.returncode, 0, temporal_validate.stdout + temporal_validate.stderr)

            # Synthetic reviewer fixture exercises M07 wiring only; it is not real human listening evidence.
            from tools.media_sync_analyzer import probe_media
            audio_review_input_path = root / "audio-review-input.json"
            audio_review_report_path = root / "audio-review-report.json"
            audio_categories = (
                "dialogue_accuracy", "speaker_attribution", "intelligibility_pronunciation",
                "voice_consistency", "foley_effects_realism_timing", "ambience_continuity",
                "music_balance", "clipping_distortion_noise", "stereo_channel_integrity",
                "audio_video_sync_perceived",
            )
            audio_review_input_path.write_text(json.dumps({
                "project_id": "continuity-demo",
                "video_asset_id": "visual-review-e2e-video",
                "video_file_name": video.name,
                "video_sha256": __import__("hashlib").sha256(video.read_bytes()).hexdigest(),
                "audio_stream_ordinal": 0,
                "reviewer_ref": "synthetic-integration-fixture-not-human",
                "reviewed_at_utc": "2026-12-10T00:00:00Z",
                "playback_completed": True,
                "reviewed_duration_seconds": probe_media(video)["duration_seconds"],
                "playback_method": "Synthetic integration fixture; no human listening performed.",
                "assessments": {category: {"status": "PASS"} for category in audio_categories},
            }), encoding="utf-8")
            audio_review_validate = subprocess.run([
                __import__("sys").executable, "-m", "tools.audio_review_validator",
                "--video", str(video),
                "--review", str(audio_review_input_path),
                "--output", str(audio_review_report_path),
            ], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(audio_review_validate.returncode, 0, audio_review_validate.stdout + audio_review_validate.stderr)

            release_path = root / "m07-release-gate-report.json"
            release_result = subprocess.run([
                __import__("sys").executable, "-m", "tools.release_gate",
                "--video", str(video),
                "--continuity-sequence", str(continuity_path),
                "--frame-manifest", str(manifest_path),
                "--edit-timeline", str(timeline_path),
                "--frame-sample-plan", str(plan_path),
                "--visual-review-report", str(visual_report_path),
                "--visual-review-input", str(review_input_path),
                "--media-sync-report", str(sync_path),
                "--technical-qc-report", str(qc_path),
                "--shot-acceptance-dir", str(acceptance_root),
                "--asset-archive-dir", str(archive_root),
                "--render-receipt", str(render_receipt_path),
                "--source-render-comparison", str(comparison_manifest_path),
                "--temporal-review-manifest", str(temporal_manifest_path),
                "--temporal-review-input", str(temporal_input_path),
                "--temporal-review-report", str(temporal_report_path),
                "--audio-review-input", str(audio_review_input_path),
                "--audio-review-report", str(audio_review_report_path),
                "--output", str(release_path),
            ], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(release_result.returncode, 0, release_result.stdout + release_result.stderr)
            release_report = json.loads(release_path.read_text(encoding="utf-8"))
            self.assertEqual(release_report["status"], "PASS")
            self.assertEqual(release_report["pass_count"], 15)
            self.assertEqual(release_report["not_run_count"], 0)


if __name__ == "__main__":
    unittest.main()
