"""Real ffmpeg/ffprobe integration test using a generated audiovisual fixture."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.media_frame_sampler import probe_frame, FrameSamplerError
from tools.media_archive import archive_video
from tools.shot_media_acceptance import evaluate_shot_media, write_acceptance_report

ROOT = Path(__file__).resolve().parents[2]


def _run(*args, **kwargs):
    """Bound external media/CLI commands so integration tests fail diagnostically."""
    kwargs.setdefault("timeout", 90)
    return subprocess.run(*args, **kwargs)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe not installed")
class MediaSyncCliIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.directory = Path(cls.temp.name)
        cls.video = cls.directory / "known-event.mp4"
        command = [
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=160x120:r=25:d=1",
            "-f", "lavfi", "-i", "color=c=white:s=160x120:r=25:d=1",
            "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=0.5",
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0[v];[2:a]adelay=1000,apad=pad_dur=0.5[a]",
            "-map", "[v]", "-map", "[a]", "-t", "2",
            "-c:v", "mpeg4", "-q:v", "3", "-c:a", "aac", str(cls.video),
        ]
        result = _run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"could not create synthetic AV fixture: {result.stderr}")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_analyzer(self, visual_time, name):
        marker_path = self.directory / f"{name}.markers.json"
        output_path = self.directory / f"{name}.report.json"
        marker_path.write_text(json.dumps({
            "project_id": "continuity-demo",
            "video_asset_id": "known-event-v1",
            "markers": [{
                "event_id": "VISUAL-EVENT-1",
                "cue_id": "AUDIO-CUE-1",
                "visual_event_time_seconds": visual_time,
                "expected_offset_seconds": 0.0,
                "tolerance_ms": 100,
                "threshold_dbfs": -30.0,
                "min_duration_ms": 30,
                "search_before_ms": 100,
                "search_after_ms": 400,
                "review_note": "Synthetic fixture transition at 1.0s; used only for integration testing."
            }]
        }), encoding="utf-8")
        result = _run([
            sys.executable, "-m", "tools.media_sync_analyzer",
            "--video", str(self.video),
            "--markers", str(marker_path),
            "--output", str(output_path),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        return result, json.loads(output_path.read_text(encoding="utf-8"))

    def test_frame_sampler_extracts_hash_addressed_review_frame(self):
        plan_path = self.directory / "frame-plan.json"
        output_dir = self.directory / "frame-evidence"
        timeline_path = self.directory / "edit-timeline.json"
        timeline_path.write_text(json.dumps({
            "project_id": "continuity-demo",
            "timeline_id": "integration-timeline",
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
                     "timeline_start": 1, "timeline_end": 2}
                ]
            }]
        }), encoding="utf-8")
        build_plan = _run([
            sys.executable, "-m", "tools.frame_sample_plan_builder",
            "--timeline", str(timeline_path),
            "--video-asset-id", "known-event-v1",
            "--output", str(plan_path),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(build_plan.returncode, 0, build_plan.stdout + build_plan.stderr)
        result = _run([
            sys.executable, "-m", "tools.media_frame_sampler",
            "--video", str(self.video),
            "--plan", str(plan_path),
            "--output-dir", str(output_dir),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        manifest = json.loads((output_dir / "frame-evidence-manifest.json").read_text(encoding="utf-8"))
        frame_path = output_dir / manifest["samples"][0]["image_file"]
        self.assertEqual(frame_path.read_bytes()[:3], b"\xff\xd8\xff")
        decoded_dimensions = probe_frame(frame_path)
        self.assertEqual(decoded_dimensions, {"width": 160, "height": 120})
        self.assertEqual(len(manifest["samples"][0]["sha256"]), 64)
        self.assertEqual(manifest["samples"][0]["width"], 160)
        self.assertEqual(manifest["samples"][0]["height"], 120)
        self.assertEqual(manifest["video_sha256"], __import__("hashlib").sha256(self.video.read_bytes()).hexdigest())

        categories = (
            "character_identity", "wardrobe", "prop_continuity", "screen_direction",
            "eyeline", "spatial_continuity", "lighting_continuity", "camera_continuity"
        )
        review_path = self.directory / "frame-review.json"
        review_path.write_text(json.dumps({
            "project_id": manifest["project_id"],
            "video_asset_id": manifest["video_asset_id"],
            "reviewer_ref": "integration-reviewer",
            "reviewed_at_utc": "2026-12-10T00:00:00+00:00",
            "assessments": [{
                "sample_id": sample["sample_id"],
                "sha256": sample["sha256"],
                "categories": {category: {"status": "PASS"} for category in categories}
            } for sample in manifest["samples"]]
        }), encoding="utf-8")
        review_report = self.directory / "visual-review-report.json"
        review_result = _run([
            sys.executable, "-m", "tools.visual_review_validator",
            "--manifest", str(output_dir / "frame-evidence-manifest.json"),
            "--review", str(review_path),
            "--output", str(review_report),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(review_result.returncode, 0, review_result.stdout + review_result.stderr)
        visual_report = json.loads(review_report.read_text(encoding="utf-8"))
        self.assertEqual(visual_report["status"], "PASS")
        self.assertEqual(visual_report["category_summary"]["camera_continuity"]["PASS"], 6)

        sync_result, _ = self.run_analyzer(1.0, "release-sync")
        self.assertEqual(sync_result.returncode, 0, sync_result.stdout + sync_result.stderr)
        clean_qc_path = self.directory / "release-qc-clean.json"
        clean_qc = _run([
            sys.executable, "-m", "tools.media_qc_analyzer",
            "--video", str(self.video),
            "--project-id", "continuity-demo",
            "--video-asset-id", "known-event-v1",
            "--output", str(clean_qc_path),
            "--black-min-seconds", "10",
            "--freeze-min-seconds", "10",
            "--silence-min-seconds", "10",
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(clean_qc.returncode, 0, clean_qc.stdout + clean_qc.stderr)
        archive_root = self.directory / "archive"
        acceptance_root = archive_root / "continuity-demo"
        archived_video_paths = []
        for shot_id, asset_id in (("SH01", "asset01"), ("SH02", "asset02")):
            archived = archive_video(
                self.video, archive_root, "continuity-demo", shot_id, "muse",
                asset_id=asset_id, asset_version="1", asset_role="render",
            )
            request = {
                "project_id": "continuity-demo",
                "shot_id": shot_id,
                "platform": "muse",
                "aspect_ratio": "4:3",
                "generate_audio": True,
                "duration_seconds": 2.0,
            }
            acceptance = evaluate_shot_media(request, archived)
            self.assertEqual(acceptance["status"], "PASS")
            self.assertEqual(
                {item["name"]: item["status"] for item in acceptance["checks"]},
                {"aspect_ratio": "PASS", "audio_stream": "PASS", "duration_observation": "INFO"},
            )
            write_acceptance_report(
                acceptance, acceptance_root / shot_id / "shot-acceptance.json"
            )
            archived_video_paths.append(Path(archived["video_path"]))
        render_receipt_path = self.directory / "render-provenance-receipt.json"
        render_receipt = _run([
            sys.executable, "-m", "tools.render_provenance",
            "--video", str(self.video),
            "--timeline", str(timeline_path),
            "--archive-root", str(archive_root),
            "--renderer", "synthetic-ffmpeg-fixture",
            "--renderer-version", "integration-test",
            "--output", str(render_receipt_path),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(render_receipt.returncode, 0, render_receipt.stdout + render_receipt.stderr)
        comparison_dir = self.directory / "source-render-comparison"
        comparison = _run([
            sys.executable, "-m", "tools.source_render_frame_compare",
            "--video", str(self.video),
            "--timeline", str(timeline_path),
            "--archive-root", str(archive_root),
            "--output-dir", str(comparison_dir),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(comparison.returncode, 0, comparison.stdout + comparison.stderr)
        comparison_manifest_path = comparison_dir / "source-render-frame-comparison.json"
        temporal_dir = self.directory / "temporal-review"
        temporal_build = _run([
            sys.executable, "-m", "tools.temporal_review", "build",
            "--video", str(self.video),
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
        temporal_validate = _run([
            sys.executable, "-m", "tools.temporal_review", "validate",
            "--manifest", str(temporal_manifest_path),
            "--review", str(temporal_input_path),
            "--output", str(temporal_report_path),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(temporal_validate.returncode, 0, temporal_validate.stdout + temporal_validate.stderr)

        # Synthetic reviewer fixture exercises the gate wiring only; it is not real human listening evidence.
        from tools.media_sync_analyzer import probe_media
        audio_review_input_path = self.directory / "audio-review-input.json"
        audio_review_report_path = self.directory / "audio-review-report.json"
        audio_categories = (
            "dialogue_accuracy", "speaker_attribution", "intelligibility_pronunciation",
            "voice_consistency", "foley_effects_realism_timing", "ambience_continuity",
            "music_balance", "clipping_distortion_noise", "stereo_channel_integrity",
            "audio_video_sync_perceived",
        )
        audio_review_input_path.write_text(json.dumps({
            "project_id": "continuity-demo",
            "video_asset_id": "known-event-v1",
            "video_file_name": self.video.name,
            "video_sha256": __import__("hashlib").sha256(self.video.read_bytes()).hexdigest(),
            "audio_stream_ordinal": 0,
            "reviewer_ref": "synthetic-integration-fixture-not-human",
            "reviewed_at_utc": "2026-12-10T00:00:00Z",
            "playback_completed": True,
            "reviewed_duration_seconds": probe_media(self.video)["duration_seconds"],
            "playback_method": "Synthetic integration fixture; no human listening performed.",
            "assessments": {category: {"status": "PASS"} for category in audio_categories},
        }), encoding="utf-8")
        audio_review_validate = _run([
            sys.executable, "-m", "tools.audio_review_validator",
            "--video", str(self.video),
            "--review", str(audio_review_input_path),
            "--output", str(audio_review_report_path),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(audio_review_validate.returncode, 0, audio_review_validate.stdout + audio_review_validate.stderr)

        release_path = self.directory / "release-gate-report.json"
        release = _run([
            sys.executable, "-m", "tools.release_gate",
            "--video", str(self.video),
            "--continuity-sequence", str(ROOT / "examples" / "continuity-sequence.example.json"),
            "--frame-manifest", str(output_dir / "frame-evidence-manifest.json"),
            "--edit-timeline", str(timeline_path),
            "--frame-sample-plan", str(plan_path),
            "--visual-review-report", str(review_report),
            "--visual-review-input", str(review_path),
            "--media-sync-report", str(self.directory / "release-sync.report.json"),
            "--technical-qc-report", str(clean_qc_path),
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
        self.assertEqual(release.returncode, 0, release.stdout + release.stderr)
        release_report = json.loads(release_path.read_text(encoding="utf-8"))
        self.assertEqual(release_report["status"], "PASS")
        self.assertEqual(release_report["pass_count"], 15)
        audio_check = next(item for item in release_report["checks"] if item["check_id"] == "audio_listening_review")
        self.assertEqual(audio_check["status"], "PASS")
        temporal_check = next(item for item in release_report["checks"] if item["check_id"] == "temporal_video_quality_review")
        self.assertEqual(temporal_check["status"], "PASS")
        self.assertIn("temporal evidence frames", temporal_check["details"])
        plan_check = next(item for item in release_report["checks"] if item["check_id"] == "frame_plan_provenance")
        self.assertEqual(plan_check["status"], "PASS")
        provenance_check = next(item for item in release_report["checks"] if item["check_id"] == "visual_review_provenance")
        self.assertEqual(provenance_check["status"], "PASS")
        integrity_check = next(item for item in release_report["checks"] if item["check_id"] == "frame_evidence_integrity")
        self.assertEqual(integrity_check["status"], "PASS")

        review_qc_path = self.directory / "release-qc-review.json"
        review_qc = _run([
            sys.executable, "-m", "tools.media_qc_analyzer",
            "--video", str(self.video),
            "--project-id", "continuity-demo",
            "--video-asset-id", "known-event-v1",
            "--output", str(review_qc_path),
            "--black-min-seconds", "0.2",
            "--freeze-min-seconds", "0.4",
            "--silence-min-seconds", "0.2",
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(review_qc.returncode, 1, review_qc.stdout + review_qc.stderr)
        review_release_path = self.directory / "release-review-required.json"
        review_release = _run([
            sys.executable, "-m", "tools.release_gate",
            "--video", str(self.video),
            "--continuity-sequence", str(ROOT / "examples" / "continuity-sequence.example.json"),
            "--frame-manifest", str(output_dir / "frame-evidence-manifest.json"),
            "--edit-timeline", str(timeline_path),
            "--frame-sample-plan", str(plan_path),
            "--visual-review-report", str(review_report),
            "--visual-review-input", str(review_path),
            "--media-sync-report", str(self.directory / "release-sync.report.json"),
            "--technical-qc-report", str(review_qc_path),
            "--shot-acceptance-dir", str(acceptance_root),
            "--asset-archive-dir", str(archive_root),
            "--render-receipt", str(render_receipt_path),
            "--source-render-comparison", str(comparison_manifest_path),
            "--temporal-review-manifest", str(temporal_manifest_path),
            "--temporal-review-input", str(temporal_input_path),
            "--temporal-review-report", str(temporal_report_path),
            "--audio-review-input", str(audio_review_input_path),
            "--audio-review-report", str(audio_review_report_path),
            "--output", str(review_release_path),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(review_release.returncode, 1, review_release.stdout + review_release.stderr)
        review_gate_report = json.loads(review_release_path.read_text(encoding="utf-8"))
        self.assertEqual(review_gate_report["status"], "REVIEW_REQUIRED")
        temporal_review_check = next(item for item in review_gate_report["checks"] if item["check_id"] == "temporal_video_quality_review")
        self.assertEqual(temporal_review_check["status"], "PASS")

        def run_clean_release(output_name):
            output = self.directory / output_name
            result = _run([
                sys.executable, "-m", "tools.release_gate",
                "--video", str(self.video),
                "--continuity-sequence", str(ROOT / "examples" / "continuity-sequence.example.json"),
                "--frame-manifest", str(output_dir / "frame-evidence-manifest.json"),
                "--edit-timeline", str(timeline_path),
                "--frame-sample-plan", str(plan_path),
                "--visual-review-report", str(review_report),
                "--visual-review-input", str(review_path),
                "--media-sync-report", str(self.directory / "release-sync.report.json"),
                "--technical-qc-report", str(clean_qc_path),
                "--shot-acceptance-dir", str(acceptance_root),
                "--asset-archive-dir", str(archive_root),
                "--render-receipt", str(render_receipt_path),
                "--source-render-comparison", str(comparison_manifest_path),
                "--temporal-review-manifest", str(temporal_manifest_path),
                "--temporal-review-input", str(temporal_input_path),
                "--temporal-review-report", str(temporal_report_path),
            "--audio-review-input", str(audio_review_input_path),
            "--audio-review-report", str(audio_review_report_path),
                "--output", str(output),
            ], cwd=ROOT, capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            return json.loads(output.read_text(encoding="utf-8"))

        original_review = review_path.read_bytes()
        changed_review = json.loads(original_review.decode("utf-8"))
        changed_review["reviewer_ref"] = "tampered-reviewer"
        review_path.write_text(json.dumps(changed_review), encoding="utf-8")
        provenance_failure = run_clean_release("release-tampered-review-input.json")
        provenance_check = next(
            item for item in provenance_failure["checks"]
            if item["check_id"] == "visual_review_provenance"
        )
        self.assertEqual(provenance_check["status"], "FAIL")
        self.assertEqual(provenance_failure["status"], "FAIL")
        review_path.write_bytes(original_review)

        archived_video_paths[0].write_bytes(
            archived_video_paths[0].read_bytes() + b"tampered-archive"
        )
        archive_failure = run_clean_release("release-tampered-shot-archive.json")
        archive_check = next(
            item for item in archive_failure["checks"]
            if item["check_id"] == "shot_media_acceptance"
        )
        self.assertEqual(archive_check["status"], "FAIL")
        self.assertEqual(archive_failure["status"], "FAIL")

        frame_path.write_bytes(frame_path.read_bytes() + b"tampered-frame")
        frame_failure = run_clean_release("release-tampered-frame-evidence.json")
        frame_check = next(
            item for item in frame_failure["checks"]
            if item["check_id"] == "frame_evidence_integrity"
        )
        self.assertEqual(frame_check["status"], "FAIL")
        self.assertEqual(frame_failure["status"], "FAIL")

    def test_frame_integrity_probe_rejects_non_jpeg_bytes_using_real_ffmpeg(self):
        invalid = self.directory / "not-a-jpeg.jpg"
        invalid.write_bytes(b"This is not a JPEG image, despite the extension.")
        with self.assertRaises(FrameSamplerError):
            probe_frame(invalid)

    def test_media_qc_reports_detected_black_freeze_and_silence_segments(self):
        output_path = self.directory / "technical-qc.json"
        result = _run([
            sys.executable, "-m", "tools.media_qc_analyzer",
            "--video", str(self.video),
            "--project-id", "continuity-demo",
            "--video-asset-id", "known-event-v1",
            "--output", str(output_path),
            "--black-min-seconds", "0.2",
            "--freeze-min-seconds", "0.4",
            "--silence-min-seconds", "0.2",
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        report = json.loads(output_path.read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "REVIEW_REQUIRED")
        self.assertEqual(report["video_sha256"], __import__("hashlib").sha256(self.video.read_bytes()).hexdigest())
        self.assertGreater(report["finding_count"], 0)
        self.assertTrue(report["findings"]["black_segments"])
        self.assertTrue(report["findings"]["silence_segments"])

    def test_actual_ffmpeg_extraction_and_offset_measurement_pass(self):
        result, report = self.run_analyzer(1.0, "aligned")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["measurement_method"], "ffmpeg_pcm_rms_threshold_onset_vs_frame_review_marker")
        self.assertEqual(report["video_sha256"], __import__("hashlib").sha256(self.video.read_bytes()).hexdigest())
        self.assertTrue(report["results"][0]["detection"]["detected"])
        self.assertLessEqual(abs(report["results"][0]["deviation_from_expected_ms"]), 100)
        self.assertIn("ffmpeg", report["media"]["tool_versions"])

    def test_actual_ffmpeg_extraction_detects_missing_event_in_search_window(self):
        result, report = self.run_analyzer(0.2, "missing")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["fail_count"], 1)
        self.assertFalse(report["results"][0]["detection"]["detected"])


if __name__ == "__main__":
    unittest.main()
