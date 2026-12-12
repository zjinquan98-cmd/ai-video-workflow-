"""Real ffmpeg/ffprobe integration test using a generated audiovisual fixture."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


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
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"could not create synthetic AV fixture: {result.stderr}")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def run_analyzer(self, visual_time, name, video_path=None, audio_path=None, audio_asset_id=None, audio_offset_seconds=None, audio_cue_sheet_path=None, sync_reference_set_path=None, edit_sync_output_path=None, search_before_ms=100):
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
                "search_before_ms": search_before_ms,
                "search_after_ms": 400,
                "review_note": "Synthetic fixture transition at 1.0s; used only for integration testing."
            }]
        }), encoding="utf-8")
        command = [
            sys.executable, "-m", "tools.media_sync_analyzer",
            "--video", str(video_path or self.video),
            "--markers", str(marker_path),
        ]
        if audio_path:
            command.extend(["--audio", str(audio_path)])
        if audio_asset_id:
            command.extend(["--audio-asset-id", audio_asset_id])
        if audio_offset_seconds is not None:
            command.extend(["--audio-offset-seconds", str(audio_offset_seconds)])
        if audio_cue_sheet_path:
            command.extend(["--audio-cue-sheet", str(audio_cue_sheet_path)])
        if sync_reference_set_path:
            command.extend(["--sync-reference-set", str(sync_reference_set_path)])
        if edit_sync_output_path:
            command.extend(["--edit-sync-output", str(edit_sync_output_path)])
        command.extend(["--output", str(output_path)])
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        report = json.loads(output_path.read_text(encoding="utf-8")) if output_path.exists() else None
        return result, report

    def test_kling_acceptance_bundle_binds_download_to_real_qc_and_frame_evidence(self):
        import hashlib
        from tools.m04_video_acceptance import prepare_acceptance_bundle
        task_result = {
            "result_version": "1.0.0", "provider": "Kling", "task_id": "synthetic-task",
            "task_status": "succeeded", "task_message": "", "request_id": "synthetic-request",
            "create_time_ms": 1790000000000, "update_time_ms": 1790000005000,
            "video_outputs": [{
                "provider_video_id": "synthetic-video",
                "url": "https://cdn.example/synthetic.mp4",
                "duration_seconds": "2.0", "watermark_url": None
            }],
            "usage": None, "usage_status": "NOT_RETURNED", "billing": [], "billing_status": "NOT_RETURNED",
            "generation_status": "GENERATED", "media_technical_qc_status": "NOT_RUN",
            "visual_continuity_review_status": "NOT_RUN",
            "review_boundary": "Synthetic provider-shaped fixture only; no live Kling task was created."
        }
        video_hash = hashlib.sha256(self.video.read_bytes()).hexdigest()
        download_report = {
            "download_version": "1.0.0", "provider": "Kling",
            "task_id": "synthetic-task", "provider_video_id": "synthetic-video",
            "source_url": "https://cdn.example/synthetic.mp4",
            "local_file_name": self.video.name, "local_path": str(self.video.resolve()),
            "sha256": video_hash, "size_bytes": self.video.stat().st_size,
            "content_type": "video/mp4", "container_format": "mov,mp4",
            "duration_seconds": 2.0, "video_stream_count": 1,
            "downloaded_at_utc": "2026-12-11T00:00:00+00:00",
            "download_status": "DOWNLOADED_AND_PROBED", "technical_qc_status": "NOT_RUN",
            "visual_continuity_review_status": "NOT_RUN",
            "review_boundary": "Synthetic fixture evidence; not an actual provider download."
        }
        plan = {
            "project_id": "continuity-demo", "video_asset_id": "known-event-v1",
            "samples": [
                {"sample_id": "accept_start", "shot_id": "shot01", "timestamp_seconds": 0.1, "purpose": "shot_start"},
                {"sample_id": "accept_end", "shot_id": "shot01", "timestamp_seconds": 1.5, "purpose": "shot_end"}
            ]
        }
        paths = []
        for name, payload in (
            ("synthetic-task-result.json", task_result),
            ("synthetic-download-report.json", download_report),
            ("acceptance-frame-plan.json", plan),
        ):
            path = self.directory / name
            path.write_text(json.dumps(payload), encoding="utf-8")
            paths.append(path)
        bundle_dir = self.directory / "kling-acceptance-bundle"
        bundle = prepare_acceptance_bundle(
            paths[0], paths[1], self.video, paths[2], bundle_dir,
            project_id="continuity-demo", video_asset_id="known-event-v1"
        )
        self.assertEqual(bundle["status"], "TECHNICAL_REVIEW_REQUIRED")
        self.assertEqual(bundle["technical_qc_status"], "REVIEW_REQUIRED")
        self.assertEqual(bundle["duration_match_status"], "MATCH")
        self.assertEqual(bundle["visual_review_status"], "NOT_RUN")
        self.assertEqual(bundle["release_gate_status"], "NOT_RUN")
        self.assertEqual(bundle["frame_sample_count"], 2)
        self.assertEqual(bundle["video_sha256"], video_hash)
        self.assertTrue((bundle_dir / "technical-qc-report.json").is_file())
        frame_manifest = json.loads((bundle_dir / "frame-evidence" / "frame-evidence-manifest.json").read_text())
        self.assertEqual(frame_manifest["video_sha256"], video_hash)
        self.assertEqual(frame_manifest["sample_count"], 2)

        # A stale/tampered download-duration claim must be reconciled against a fresh FFprobe pass.
        mismatched_download = json.loads(paths[1].read_text(encoding="utf-8"))
        mismatched_download["duration_seconds"] = 1.0
        mismatched_download_path = self.directory / "synthetic-download-duration-mismatch.json"
        mismatched_download_path.write_text(json.dumps(mismatched_download), encoding="utf-8")
        mismatch_bundle = prepare_acceptance_bundle(
            paths[0], mismatched_download_path, self.video, paths[2],
            self.directory / "kling-acceptance-duration-mismatch",
            project_id="continuity-demo", video_asset_id="known-event-v1"
        )
        self.assertEqual(mismatch_bundle["duration_match_status"], "MISMATCH")
        self.assertEqual(mismatch_bundle["provider_duration_match_status"], "MATCH")
        self.assertEqual(mismatch_bundle["download_report_duration_status"], "MISMATCH")
        self.assertEqual(mismatch_bundle["status"], "TECHNICAL_REVIEW_REQUIRED")

        # A clean technical QC result must still be review-required when duration evidence mismatches.
        from tools.validate_artifact import validate as validate_artifact
        clean_qc_duration_mismatch = dict(mismatch_bundle)
        clean_qc_duration_mismatch["technical_qc_status"] = "PASS"
        clean_qc_duration_mismatch["status"] = "TECHNICAL_REVIEW_REQUIRED"
        self.assertFalse(
            validate_artifact("kling_video_acceptance_bundle", clean_qc_duration_mismatch),
            "duration mismatch must not conflict with the schema's clean-QC conditional",
        )

    def test_frame_sampler_extracts_hash_addressed_review_frame(self):
        plan_path = self.directory / "frame-plan.json"
        output_dir = self.directory / "frame-evidence"
        plan_path.write_text(json.dumps({
            "project_id": "continuity-demo",
            "video_asset_id": "known-event-v1",
            "samples": [{
                "sample_id": "shot01_transition",
                "shot_id": "shot01",
                "timestamp_seconds": 1.0,
                "purpose": "visual_event",
                "review_note": "Synthetic black-to-white transition."
            }]
        }), encoding="utf-8")
        result = subprocess.run([
            sys.executable, "-m", "tools.media_frame_sampler",
            "--video", str(self.video),
            "--plan", str(plan_path),
            "--output-dir", str(output_dir),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        manifest = json.loads((output_dir / "frame-evidence-manifest.json").read_text(encoding="utf-8"))
        frame_path = output_dir / manifest["samples"][0]["image_file"]
        self.assertEqual(frame_path.read_bytes()[:3], b"\xff\xd8\xff")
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
            "video_sha256": manifest["video_sha256"],
            "reviewer_ref": "integration-reviewer",
            "reviewed_at_utc": "2026-12-10T00:00:00+00:00",
            "assessments": [{
                "sample_id": manifest["samples"][0]["sample_id"],
                "sha256": manifest["samples"][0]["sha256"],
                "categories": {category: {"status": "PASS"} for category in categories}
            }]
        }), encoding="utf-8")
        review_report = self.directory / "visual-review-report.json"
        review_result = subprocess.run([
            sys.executable, "-m", "tools.visual_review_validator",
            "--manifest", str(output_dir / "frame-evidence-manifest.json"),
            "--review", str(review_path),
            "--output", str(review_report),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(review_result.returncode, 0, review_result.stdout + review_result.stderr)
        visual_report = json.loads(review_report.read_text(encoding="utf-8"))
        self.assertEqual(visual_report["status"], "PASS")
        self.assertEqual(visual_report["category_summary"]["camera_continuity"]["PASS"], 1)

        sync_result, _ = self.run_analyzer(1.0, "release-sync")
        self.assertEqual(sync_result.returncode, 0, sync_result.stdout + sync_result.stderr)
        clean_qc_path = self.directory / "release-qc-clean.json"
        clean_qc = subprocess.run([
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
        # Bind a synthetic Kling-shaped acceptance bundle to this exact clean release run.
        frame_manifest_path = output_dir / "frame-evidence-manifest.json"
        frame_manifest_payload = json.loads(frame_manifest_path.read_text(encoding="utf-8"))
        kling_bundle = {
            "bundle_version": "1.0.0",
            "provider": "Kling",
            "task_id": "synthetic-task",
            "provider_video_id": "synthetic-video",
            "project_id": "continuity-demo",
            "video_asset_id": "known-event-v1",
            "video_file_name": self.video.name,
            "video_sha256": hashlib.sha256(self.video.read_bytes()).hexdigest(),
            "video_size_bytes": self.video.stat().st_size,
            "prepared_at_utc": "2026-12-11T00:00:00+00:00",
            "status": "AWAITING_VISUAL_REVIEW",
            "technical_qc_status": "PASS",
            "provider_duration_seconds": 2.0,
            "downloaded_duration_seconds": 2.0,
            "ffprobe_duration_seconds": 2.0,
            "provider_duration_match_status": "MATCH",
            "download_report_duration_status": "MATCH",
            "duration_match_status": "MATCH",
            "visual_review_status": "NOT_RUN",
            "release_gate_status": "NOT_RUN",
            "frame_sample_count": frame_manifest_payload["sample_count"],
            "evidence": {
                "task_result_sha256": "a" * 64,
                "download_report_sha256": "b" * 64,
                "technical_qc_report_sha256": hashlib.sha256(clean_qc_path.read_bytes()).hexdigest(),
                "frame_manifest_sha256": hashlib.sha256(frame_manifest_path.read_bytes()).hexdigest(),
            },
            "artifact_paths": {
                "technical_qc_report": clean_qc_path.name,
                "frame_manifest": str(Path("frame-evidence") / frame_manifest_path.name),
            },
            "next_action": "Synthetic integration fixture only.",
            "acceptance_boundary": "Synthetic provider-shaped evidence; no live Kling task was created.",
        }
        task_result_path = self.directory / "kling-task-result.json"
        task_result = {
            "result_version": "1.0.0", "provider": "Kling",
            "task_id": "synthetic-task", "task_status": "succeeded",
            "task_message": "Synthetic fixture only.", "request_id": None,
            "create_time_ms": None, "update_time_ms": None,
            "video_outputs": [{
                "provider_video_id": "synthetic-video",
                "url": "https://cdn.example.test/synthetic-video.mp4",
                "duration_seconds": "2.0"
            }],
            "billing_status": "NOT_RETURNED", "billing": [],
            "usage_status": "NOT_RETURNED", "usage": None,
            "generation_status": "GENERATED",
            "media_technical_qc_status": "NOT_RUN",
            "visual_continuity_review_status": "NOT_RUN",
            "review_boundary": "Synthetic integration fixture only; no live Kling task."
        }
        task_result_path.write_text(json.dumps(task_result), encoding="utf-8")
        download_report_path = self.directory / "kling-download-report.json"
        download_report = {
            "download_version": "1.0.0", "provider": "Kling",
            "task_id": "synthetic-task", "provider_video_id": "synthetic-video",
            "source_url": "https://cdn.example.test/synthetic-video.mp4",
            "local_file_name": self.video.name, "local_path": str(self.video),
            "sha256": hashlib.sha256(self.video.read_bytes()).hexdigest(),
            "size_bytes": self.video.stat().st_size, "content_type": "video/mp4",
            "container_format": json.loads(clean_qc_path.read_text(encoding="utf-8"))["media"]["container_format"], "duration_seconds": 2.0,
            "video_stream_count": 1, "downloaded_at_utc": "2026-12-11T00:00:00+00:00",
            "download_status": "DOWNLOADED_AND_PROBED",
            "technical_qc_status": "NOT_RUN",
            "visual_continuity_review_status": "NOT_RUN",
            "review_boundary": "Synthetic integration fixture only; no live CDN download."
        }
        download_report_path.write_text(json.dumps(download_report), encoding="utf-8")
        kling_bundle["evidence"]["task_result_sha256"] = hashlib.sha256(task_result_path.read_bytes()).hexdigest()
        kling_bundle["evidence"]["download_report_sha256"] = hashlib.sha256(download_report_path.read_bytes()).hexdigest()
        kling_bundle_path = self.directory / "kling-acceptance-bundle.json"
        kling_bundle_path.write_text(json.dumps(kling_bundle), encoding="utf-8")

        release_path = self.directory / "release-gate-report.json"
        release = subprocess.run([
            sys.executable, "-m", "tools.release_gate",
            "--video", str(self.video),
            "--continuity-sequence", str(ROOT / "examples" / "continuity-sequence.example.json"),
            "--frame-manifest", str(output_dir / "frame-evidence-manifest.json"),
            "--visual-review-report", str(review_report),
            "--visual-review-input", str(review_path),
            "--media-sync-report", str(self.directory / "release-sync.report.json"),
            "--technical-qc-report", str(clean_qc_path),
            "--kling-acceptance-bundle", str(kling_bundle_path),
            "--kling-task-result", str(task_result_path),
            "--kling-download-report", str(download_report_path),
            "--output", str(release_path),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(release.returncode, 0, release.stdout + release.stderr)
        release_report = json.loads(release_path.read_text(encoding="utf-8"))
        self.assertEqual(release_report["status"], "PASS")
        self.assertEqual(release_report["pass_count"], 6)
        self.assertEqual(release_report["check_count"], 6)
        self.assertEqual(release_report["checks"][-1]["check_id"], "provider_output_acceptance")
        self.assertEqual(release_report["checks"][-1]["status"], "PASS")
        evidence_hashes = release_report["evidence_hashes"]
        for key, path in {
            "continuity_sequence": ROOT / "examples" / "continuity-sequence.example.json",
            "frame_manifest": output_dir / "frame-evidence-manifest.json",
            "visual_review_input": review_path,
            "visual_review_report": review_report,
            "media_sync_report": self.directory / "release-sync.report.json",
            "technical_qc_report": clean_qc_path,
            "kling_acceptance_bundle": kling_bundle_path,
            "kling_task_result": task_result_path,
            "kling_download_report": download_report_path,
        }.items():
            self.assertEqual(
                evidence_hashes[key],
                hashlib.sha256(path.read_bytes()).hexdigest(),
                f"release report must bind {key} to exact input bytes",
            )

        # Tampering with provider task/output identity evidence must fail the optional Kling gate.
        tampered_kling = json.loads(kling_bundle_path.read_text(encoding="utf-8"))
        tampered_kling["video_sha256"] = "0" * 64
        tampered_kling_path = self.directory / "kling-acceptance-tampered.json"
        tampered_kling_path.write_text(json.dumps(tampered_kling), encoding="utf-8")
        tampered_kling_release_path = self.directory / "release-tampered-kling.json"
        tampered_kling_release = subprocess.run([
            sys.executable, "-m", "tools.release_gate",
            "--video", str(self.video),
            "--continuity-sequence", str(ROOT / "examples" / "continuity-sequence.example.json"),
            "--frame-manifest", str(output_dir / "frame-evidence-manifest.json"),
            "--visual-review-report", str(review_report),
            "--visual-review-input", str(review_path),
            "--media-sync-report", str(self.directory / "release-sync.report.json"),
            "--technical-qc-report", str(clean_qc_path),
            "--kling-acceptance-bundle", str(tampered_kling_path),
            "--kling-task-result", str(task_result_path),
            "--kling-download-report", str(download_report_path),
            "--output", str(tampered_kling_release_path),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(tampered_kling_release.returncode, 1, tampered_kling_release.stdout + tampered_kling_release.stderr)
        tampered_kling_report = json.loads(tampered_kling_release_path.read_text(encoding="utf-8"))
        self.assertEqual(tampered_kling_report["status"], "FAIL")
        self.assertEqual(tampered_kling_report["checks"][-1]["status"], "FAIL")

        # Status labels cannot conceal numeric duration disagreement.
        tampered_duration_bundle = json.loads(kling_bundle_path.read_text(encoding="utf-8"))
        tampered_duration_bundle["provider_duration_seconds"] = 9.0
        tampered_duration_path = self.directory / "kling-acceptance-duration-tampered.json"
        tampered_duration_path.write_text(json.dumps(tampered_duration_bundle), encoding="utf-8")
        tampered_duration_report_path = self.directory / "release-tampered-duration.json"
        tampered_duration_release = subprocess.run([
            sys.executable, "-m", "tools.release_gate",
            "--video", str(self.video),
            "--continuity-sequence", str(ROOT / "examples" / "continuity-sequence.example.json"),
            "--frame-manifest", str(output_dir / "frame-evidence-manifest.json"),
            "--visual-review-report", str(review_report),
            "--visual-review-input", str(review_path),
            "--media-sync-report", str(self.directory / "release-sync.report.json"),
            "--technical-qc-report", str(clean_qc_path),
            "--kling-acceptance-bundle", str(tampered_duration_path),
            "--kling-task-result", str(task_result_path),
            "--kling-download-report", str(download_report_path),
            "--output", str(tampered_duration_report_path),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(tampered_duration_release.returncode, 1, tampered_duration_release.stdout + tampered_duration_release.stderr)
        tampered_duration_report = json.loads(tampered_duration_report_path.read_text(encoding="utf-8"))
        self.assertEqual(tampered_duration_report["checks"][-1]["status"], "FAIL")

        def run_kling_release(bundle_path, task_path, download_path, output_path):
            return subprocess.run([
                sys.executable, "-m", "tools.release_gate",
                "--video", str(self.video),
                "--continuity-sequence", str(ROOT / "examples" / "continuity-sequence.example.json"),
                "--frame-manifest", str(output_dir / "frame-evidence-manifest.json"),
                "--visual-review-report", str(review_report),
                "--visual-review-input", str(review_path),
                "--media-sync-report", str(self.directory / "release-sync.report.json"),
                "--technical-qc-report", str(clean_qc_path),
                "--kling-acceptance-bundle", str(bundle_path),
                "--kling-task-result", str(task_path),
                "--kling-download-report", str(download_path),
                "--output", str(output_path),
            ], cwd=ROOT, capture_output=True, text=True, check=False)

        # Replacing the raw task-result file without updating the bundle hash is rejected.
        replaced_task = json.loads(task_result_path.read_text(encoding="utf-8"))
        replaced_task["task_id"] = "attacker-substituted-task"
        replaced_task_path = self.directory / "kling-task-result-replaced.json"
        replaced_task_path.write_text(json.dumps(replaced_task), encoding="utf-8")
        replaced_task_output = self.directory / "release-replaced-task.json"
        replaced_task_run = run_kling_release(
            kling_bundle_path, replaced_task_path, download_report_path, replaced_task_output
        )
        self.assertEqual(replaced_task_run.returncode, 1, replaced_task_run.stdout + replaced_task_run.stderr)
        replaced_task_report = json.loads(replaced_task_output.read_text(encoding="utf-8"))
        self.assertEqual(replaced_task_report["checks"][-1]["status"], "FAIL")
        self.assertIn("task-result evidence hash", replaced_task_report["checks"][-1]["details"])

        # Replacing the download receipt is rejected even when the video bytes are untouched.
        replaced_download = json.loads(download_report_path.read_text(encoding="utf-8"))
        replaced_download["source_url"] = "https://cdn.example.test/other-task.mp4"
        replaced_download_path = self.directory / "kling-download-report-replaced.json"
        replaced_download_path.write_text(json.dumps(replaced_download), encoding="utf-8")
        replaced_download_output = self.directory / "release-replaced-download.json"
        replaced_download_run = run_kling_release(
            kling_bundle_path, task_result_path, replaced_download_path, replaced_download_output
        )
        self.assertEqual(replaced_download_run.returncode, 1, replaced_download_run.stdout + replaced_download_run.stderr)
        replaced_download_report = json.loads(replaced_download_output.read_text(encoding="utf-8"))
        self.assertEqual(replaced_download_report["checks"][-1]["status"], "FAIL")
        self.assertIn("download-report evidence hash", replaced_download_report["checks"][-1]["details"])

        # Even with a freshly recomputed task-result hash, cross-task evidence cannot be spliced.
        cross_task = json.loads(task_result_path.read_text(encoding="utf-8"))
        cross_task["task_id"] = "different-provider-task"
        cross_task_path = self.directory / "kling-task-result-cross-task.json"
        cross_task_path.write_text(json.dumps(cross_task), encoding="utf-8")
        cross_task_bundle = json.loads(kling_bundle_path.read_text(encoding="utf-8"))
        cross_task_bundle["evidence"]["task_result_sha256"] = hashlib.sha256(
            cross_task_path.read_bytes()
        ).hexdigest()
        cross_task_bundle_path = self.directory / "kling-bundle-cross-task.json"
        cross_task_bundle_path.write_text(json.dumps(cross_task_bundle), encoding="utf-8")
        cross_task_output = self.directory / "release-cross-task.json"
        cross_task_run = run_kling_release(
            cross_task_bundle_path, cross_task_path, download_report_path, cross_task_output
        )
        self.assertEqual(cross_task_run.returncode, 1, cross_task_run.stdout + cross_task_run.stderr)
        cross_task_report = json.loads(cross_task_output.read_text(encoding="utf-8"))
        self.assertEqual(cross_task_report["checks"][-1]["status"], "FAIL")
        self.assertIn("same succeeded task/output", cross_task_report["checks"][-1]["details"])

        # The release gate must independently re-validate the original reviewer
        # input, not trust a report whose input hash or category summary was altered.
        original_review_report = json.loads(review_report.read_text(encoding="utf-8"))
        tampered_review_report = dict(original_review_report)
        tampered_review_report["review_input_sha256"] = "0" * 64
        review_report.write_text(json.dumps(tampered_review_report), encoding="utf-8")
        tampered_release_path = self.directory / "release-tampered-review.json"
        tampered_release = subprocess.run([
            sys.executable, "-m", "tools.release_gate",
            "--video", str(self.video),
            "--continuity-sequence", str(ROOT / "examples" / "continuity-sequence.example.json"),
            "--frame-manifest", str(output_dir / "frame-evidence-manifest.json"),
            "--visual-review-report", str(review_report),
            "--visual-review-input", str(review_path),
            "--media-sync-report", str(self.directory / "release-sync.report.json"),
            "--technical-qc-report", str(clean_qc_path),
            "--output", str(tampered_release_path),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(tampered_release.returncode, 2, tampered_release.stdout + tampered_release.stderr)
        self.assertIn("does not match independently validated review input", tampered_release.stdout)
        review_report.write_text(json.dumps(original_review_report), encoding="utf-8")

        review_qc_path = self.directory / "release-qc-review.json"
        review_qc = subprocess.run([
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
        review_release = subprocess.run([
            sys.executable, "-m", "tools.release_gate",
            "--video", str(self.video),
            "--continuity-sequence", str(ROOT / "examples" / "continuity-sequence.example.json"),
            "--frame-manifest", str(output_dir / "frame-evidence-manifest.json"),
            "--visual-review-report", str(review_report),
            "--visual-review-input", str(review_path),
            "--media-sync-report", str(self.directory / "release-sync.report.json"),
            "--technical-qc-report", str(review_qc_path),
            "--output", str(review_release_path),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(review_release.returncode, 1, review_release.stdout + review_release.stderr)
        review_gate_report = json.loads(review_release_path.read_text(encoding="utf-8"))
        self.assertEqual(review_gate_report["status"], "REVIEW_REQUIRED")

    def test_media_qc_reports_detected_black_freeze_and_silence_segments(self):
        output_path = self.directory / "technical-qc.json"
        result = subprocess.run([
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


    def test_cli_validates_m05_audio_cue_sheet_handoff_before_media_measurement(self):
        cue_sheet_path = self.directory / "m05-audio-cue-sheet.json"
        cue_sheet = {
            "project_id": "continuity-demo",
            "cue_sheet_id": "cue-sheet-v1",
            "version": "1.0.0",
            "cues": [{
                "project_id": "continuity-demo", "scene_id": "scene-01", "shot_id": "shot-01",
                "cue_id": "AUDIO-CUE-1", "cue_type": "sound_effect", "source_ref": "sfx-asset-01",
                "timebase": {"unit": "seconds"}, "start_time": 1.0, "end_time": 1.5,
                "visual_event_id": "VISUAL-EVENT-1",
                "synchronization": {
                    "offset_convention": "audio_event_time - visual_event_time",
                    "expected_relationship": "simultaneous", "expected_offset": 0.0,
                    "tolerance": 0.1, "measurement_unit": "seconds"
                }
            }]
        }
        cue_sheet_path.write_text(json.dumps(cue_sheet), encoding="utf-8")
        result, report = self.run_analyzer(1.0, "m05-handoff-valid", audio_cue_sheet_path=cue_sheet_path)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        handoff = report["analysis_parameters"]["audio_cue_sheet_handoff"]
        self.assertEqual(handoff["status"], "PASS")
        self.assertEqual(handoff["cue_sheet_id"], "cue-sheet-v1")
        self.assertEqual(handoff["matched_marker_count"], 1)

        cue_sheet["cues"][0]["synchronization"]["tolerance"] = 0.05
        cue_sheet_path.write_text(json.dumps(cue_sheet), encoding="utf-8")
        rejected, rejected_report = self.run_analyzer(
            1.0, "m05-handoff-invalid", audio_cue_sheet_path=cue_sheet_path
        )
        self.assertEqual(rejected.returncode, 2, rejected.stdout + rejected.stderr)
        self.assertIsNone(rejected_report)
        self.assertIn("tolerance_ms does not match", rejected.stdout)


    def test_cli_validates_authoritative_m05_sync_reference_set(self):
        reference_path = self.directory / "m05-sync-reference-set.json"
        reference = {
            "project_id": "continuity-demo",
            "reference_set_id": "sync-reference-v1",
            "version": "1.0.0",
            "references": [{
                "project_id": "continuity-demo", "scene_id": "scene-01", "shot_id": "shot-01",
                "cue_id": "AUDIO-CUE-1", "cue_type": "sound_effect", "source_ref": "sfx-asset-01",
                "timebase": {"unit": "seconds"}, "start_time": 1.0, "end_time": 1.5,
                "visual_event_id": "VISUAL-EVENT-1",
                "synchronization": {
                    "offset_convention": "audio_event_time - visual_event_time",
                    "expected_relationship": "simultaneous", "expected_offset": 0.0,
                    "tolerance": 0.1, "measurement_unit": "seconds"
                }
            }]
        }
        reference_path.write_text(json.dumps(reference), encoding="utf-8")
        result, report = self.run_analyzer(
            1.0, "m05-sync-reference-valid", sync_reference_set_path=reference_path
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        handoff = report["analysis_parameters"]["sync_reference_set_handoff"]
        self.assertEqual(handoff["status"], "PASS")
        self.assertEqual(handoff["reference_set_id"], "sync-reference-v1")
        self.assertEqual(handoff["matched_marker_count"], 1)


    def test_cli_validates_audio_cue_sheet_and_sync_reference_set_as_one_m05_handoff(self):
        cue_sheet_path = self.directory / "paired-m05-audio-cue-sheet.json"
        reference_path = self.directory / "paired-m05-sync-reference-set.json"
        cue_sheet = {
            "project_id": "continuity-demo", "cue_sheet_id": "paired-cue-sheet",
            "version": "1.0.0", "cues": [{
                "project_id": "continuity-demo", "scene_id": "scene-01", "shot_id": "shot-01",
                "cue_id": "AUDIO-CUE-1", "cue_type": "sound_effect", "source_ref": "sfx-asset-01",
                "timebase": {"unit": "seconds"}, "start_time": 1.0, "end_time": 1.5,
                "visual_event_id": "VISUAL-EVENT-1"
            }]
        }
        reference_set = {
            "project_id": "continuity-demo", "reference_set_id": "paired-sync-set",
            "version": "1.0.0", "references": [{
                "project_id": "continuity-demo", "scene_id": "scene-01", "shot_id": "shot-01",
                "cue_id": "AUDIO-CUE-1", "cue_type": "sound_effect", "source_ref": "sfx-asset-01",
                "timebase": {"unit": "seconds"}, "start_time": 1.0, "end_time": 1.5,
                "visual_event_id": "VISUAL-EVENT-1",
                "synchronization": {
                    "offset_convention": "audio_event_time - visual_event_time",
                    "expected_relationship": "simultaneous", "expected_offset": 0.0,
                    "tolerance": 0.1, "measurement_unit": "seconds"
                }
            }]
        }
        cue_sheet_path.write_text(json.dumps(cue_sheet), encoding="utf-8")
        reference_path.write_text(json.dumps(reference_set), encoding="utf-8")
        result, report = self.run_analyzer(
            1.0, "paired-m05-handoff",
            audio_cue_sheet_path=cue_sheet_path,
            sync_reference_set_path=reference_path,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(report["analysis_parameters"]["audio_cue_sheet_handoff"]["status"], "PASS")
        self.assertEqual(report["analysis_parameters"]["sync_reference_set_handoff"]["status"], "PASS")


    def test_external_audio_asset_is_measured_against_video_only_asset(self):
        video_only = self.directory / "video-only.mp4"
        audio_asset = self.directory / "final-mix.wav"
        video_result = subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(self.video),
            "-map", "0:v:0", "-an", "-c:v", "copy", str(video_only)
        ], capture_output=True, text=True, check=False)
        self.assertEqual(video_result.returncode, 0, video_result.stdout + video_result.stderr)
        audio_result = subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=0.5",
            "-af", "adelay=1000,apad=pad_dur=0.5", "-t", "2",
            "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(audio_asset)
        ], capture_output=True, text=True, check=False)
        self.assertEqual(audio_result.returncode, 0, audio_result.stdout + audio_result.stderr)

        reference_path = self.directory / "external-audio-sync-reference.json"
        reference_set = {
            "project_id": "continuity-demo", "reference_set_id": "external-sync-v1",
            "version": "1.0.0", "references": [{
                "project_id": "continuity-demo", "scene_id": "scene-01", "shot_id": "shot-01",
                "cue_id": "AUDIO-CUE-1", "cue_type": "sound_effect", "source_ref": "sfx-asset-01",
                "timebase": {"unit": "milliseconds"}, "start_time": 1000, "end_time": 1500,
                "visual_event_id": "VISUAL-EVENT-1",
                "synchronization": {
                    "offset_convention": "audio_event_time - visual_event_time",
                    "expected_relationship": "simultaneous", "expected_offset": 0,
                    "tolerance": 100, "measurement_unit": "milliseconds"
                }
            }]
        }
        reference_path.write_text(json.dumps(reference_set), encoding="utf-8")
        edit_sync_path = self.directory / "external-audio-aligned.edit-sync.json"
        result, report = self.run_analyzer(
            1.0, "external-audio-aligned",
            video_path=video_only, audio_path=audio_asset,
            audio_asset_id="final-audio-mix-v1", audio_offset_seconds=0.0,
            sync_reference_set_path=reference_path, edit_sync_output_path=edit_sync_path,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["audio_asset_id"], "final-audio-mix-v1")
        self.assertEqual(report["audio_file_name"], audio_asset.name)
        self.assertEqual(report["audio_sha256"], hashlib.sha256(audio_asset.read_bytes()).hexdigest())
        self.assertEqual(report["media"]["audio_source_mode"], "external_audio_asset")
        self.assertIsNone(report["media"]["timeline"]["av_start_offset_seconds"])
        self.assertEqual(report["media"]["timeline"]["audio_to_video_timeline_offset_seconds"], 0.0)
        self.assertAlmostEqual(report["results"][0]["detection"]["audio_onset_seconds"], 1.0, delta=0.08)
        edit_sync_report = json.loads(edit_sync_path.read_text(encoding="utf-8"))
        self.assertEqual(edit_sync_report["overall_status"], "PASS")
        self.assertEqual(edit_sync_report["audio_asset_id"], "final-audio-mix-v1")
        self.assertEqual(edit_sync_report["audio_sha256"], report["audio_sha256"])
        self.assertEqual(edit_sync_report["timebase"]["unit"], "seconds")
        self.assertEqual(edit_sync_report["results"][0]["measurement_unit"], "milliseconds")
        self.assertEqual(edit_sync_report["results"][0]["verification_status"], "PASS")
        self.assertAlmostEqual(edit_sync_report["results"][0]["measured_offset"], 0.0, delta=0.08)
        from tools.validate_artifact import validate
        self.assertEqual(validate("sync_report", edit_sync_report), [])

        frame_reference_path = self.directory / "external-audio-frame-sync-reference.json"
        frame_reference_set = json.loads(json.dumps(reference_set))
        frame_reference_set["reference_set_id"] = "external-frame-sync-v1"
        frame_reference_set["references"][0]["timebase"] = {
            "unit": "frames", "frame_rate_fps": 25
        }
        frame_reference_set["references"][0]["synchronization"].update({
            "tolerance": 2.5, "measurement_unit": "frames"
        })
        frame_reference_path.write_text(json.dumps(frame_reference_set), encoding="utf-8")
        frame_edit_sync_path = self.directory / "external-audio-frame.edit-sync.json"
        frame_result, frame_media_report = self.run_analyzer(
            1.0, "external-audio-frame-based",
            video_path=video_only, audio_path=audio_asset,
            audio_asset_id="final-audio-mix-v1", audio_offset_seconds=0.0,
            sync_reference_set_path=frame_reference_path,
            edit_sync_output_path=frame_edit_sync_path,
        )
        self.assertEqual(frame_result.returncode, 0, frame_result.stdout + frame_result.stderr)
        frame_edit_sync = json.loads(frame_edit_sync_path.read_text(encoding="utf-8"))
        self.assertEqual(frame_edit_sync["overall_status"], "PASS")
        self.assertEqual(frame_edit_sync["timebase"]["unit"], "seconds")
        self.assertEqual(frame_edit_sync["timebase"]["frame_rate_fps"], 25)
        self.assertEqual(frame_edit_sync["results"][0]["measurement_unit"], "frames")
        self.assertEqual(frame_edit_sync["results"][0]["tolerance"], 2.5)
        self.assertEqual(validate("sync_report", frame_edit_sync), [])

        shifted_edit_sync_path = self.directory / "external-audio-shifted.edit-sync.json"
        shifted, shifted_report = self.run_analyzer(
            1.0, "external-audio-shifted",
            video_path=video_only, audio_path=audio_asset,
            audio_asset_id="final-audio-mix-v1", audio_offset_seconds=0.2,
            sync_reference_set_path=reference_path, edit_sync_output_path=shifted_edit_sync_path,
        )
        self.assertEqual(shifted.returncode, 1, shifted.stdout + shifted.stderr)
        self.assertEqual(shifted_report["status"], "FAIL")
        self.assertGreater(shifted_report["results"][0]["measured_offset_seconds"], 0.1)
        shifted_edit_sync = json.loads(shifted_edit_sync_path.read_text(encoding="utf-8"))
        self.assertEqual(shifted_edit_sync["overall_status"], "FAIL")
        self.assertEqual(shifted_edit_sync["results"][0]["verification_status"], "FAIL")
        self.assertGreater(shifted_edit_sync["results"][0]["measured_offset"], 0.1)
        self.assertEqual(validate("sync_report", shifted_edit_sync), [])

        leading_edit_sync_path = self.directory / "external-audio-leading.edit-sync.json"
        leading, leading_media_report = self.run_analyzer(
            1.0, "external-audio-leading",
            video_path=video_only, audio_path=audio_asset,
            audio_asset_id="final-audio-mix-v1", audio_offset_seconds=-0.2,
            sync_reference_set_path=reference_path,
            edit_sync_output_path=leading_edit_sync_path, search_before_ms=400,
        )
        self.assertEqual(leading.returncode, 1, leading.stdout + leading.stderr)
        self.assertLess(leading_media_report["results"][0]["measured_offset_seconds"], -0.1)
        leading_edit_sync = json.loads(leading_edit_sync_path.read_text(encoding="utf-8"))
        self.assertEqual(leading_edit_sync["overall_status"], "FAIL")
        self.assertEqual(leading_edit_sync["results"][0]["verification_status"], "FAIL")
        self.assertGreater(leading_edit_sync["results"][0]["audio_event_time"], 0)
        self.assertLess(leading_edit_sync["results"][0]["measured_offset"], -0.1)
        self.assertEqual(validate("sync_report", leading_edit_sync), [])

        prezero_edit_sync_path = self.directory / "external-audio-before-video-zero.edit-sync.json"
        prezero, prezero_media_report = self.run_analyzer(
            1.0, "external-audio-before-video-zero",
            video_path=video_only, audio_path=audio_asset,
            audio_asset_id="final-audio-mix-v1", audio_offset_seconds=-1.2,
            sync_reference_set_path=reference_path,
            edit_sync_output_path=prezero_edit_sync_path, search_before_ms=1500,
        )
        self.assertEqual(prezero.returncode, 1, prezero.stdout + prezero.stderr)
        self.assertLess(prezero_media_report["results"][0]["detection"]["audio_onset_seconds"], 0)
        prezero_edit_sync = json.loads(prezero_edit_sync_path.read_text(encoding="utf-8"))
        self.assertEqual(prezero_edit_sync["overall_status"], "BLOCKED")
        self.assertEqual(prezero_edit_sync["results"][0]["verification_status"], "BLOCKED")
        self.assertNotIn("audio_event_time", prezero_edit_sync["results"][0])
        self.assertNotIn("measured_offset", prezero_edit_sync["results"][0])
        self.assertEqual(validate("sync_report", prezero_edit_sync), [])

        blocked_edit_sync_path = self.directory / "external-audio-undetected.edit-sync.json"
        blocked, blocked_media_report = self.run_analyzer(
            0.2, "external-audio-undetected",
            video_path=video_only, audio_path=audio_asset,
            audio_asset_id="final-audio-mix-v1", audio_offset_seconds=0.0,
            sync_reference_set_path=reference_path,
            edit_sync_output_path=blocked_edit_sync_path,
        )
        self.assertEqual(blocked.returncode, 1, blocked.stdout + blocked.stderr)
        self.assertFalse(blocked_media_report["results"][0]["detection"]["detected"])
        blocked_edit_sync = json.loads(blocked_edit_sync_path.read_text(encoding="utf-8"))
        self.assertEqual(blocked_edit_sync["overall_status"], "BLOCKED")
        self.assertEqual(blocked_edit_sync["results"][0]["verification_status"], "BLOCKED")
        self.assertNotIn("audio_event_time", blocked_edit_sync["results"][0])
        self.assertNotIn("measured_offset", blocked_edit_sync["results"][0])
        self.assertEqual(validate("sync_report", blocked_edit_sync), [])

        missing_offset, missing_offset_report = self.run_analyzer(
            1.0, "external-audio-missing-offset",
            video_path=video_only, audio_path=audio_asset,
            audio_asset_id="final-audio-mix-v1",
        )
        self.assertEqual(missing_offset.returncode, 2, missing_offset.stdout + missing_offset.stderr)
        self.assertIsNone(missing_offset_report)
        self.assertIn("requires a finite --audio-offset-seconds", missing_offset.stdout)

        missing_asset_id, missing_asset_report = self.run_analyzer(
            1.0, "external-audio-missing-asset-id",
            video_path=video_only, audio_path=audio_asset,
            audio_offset_seconds=0.0,
        )
        self.assertEqual(missing_asset_id.returncode, 2, missing_asset_id.stdout + missing_asset_id.stderr)
        self.assertIsNone(missing_asset_report)
        self.assertIn("requires a non-empty --audio-asset-id", missing_asset_id.stdout)

    def test_actual_ffmpeg_extraction_and_offset_measurement_pass(self):
        result, report = self.run_analyzer(1.0, "aligned")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["measurement_method"], "ffmpeg_pcm_rms_threshold_onset_vs_frame_review_marker")
        self.assertEqual(report["video_sha256"], __import__("hashlib").sha256(self.video.read_bytes()).hexdigest())
        self.assertTrue(report["results"][0]["detection"]["detected"])
        self.assertLessEqual(abs(report["results"][0]["deviation_from_expected_ms"]), 100)
        self.assertIn("ffmpeg", report["media"]["tool_versions"])
        timeline = report["media"]["timeline"]
        self.assertEqual(timeline["video"]["time_base"], report["media"]["video"]["time_base"])
        self.assertEqual(timeline["audio"]["time_base"], report["media"]["audio"]["time_base"])
        self.assertIsNotNone(timeline["video"]["first_packet_pts"])
        self.assertIsNotNone(timeline["video"]["first_packet_dts"])
        self.assertIsNotNone(timeline["audio"]["first_packet_pts"])
        self.assertIsNotNone(timeline["audio"]["first_packet_dts"])
        self.assertAlmostEqual(timeline["av_start_offset_seconds"], 0.0, delta=0.05)
        self.assertIsNotNone(timeline["av_duration_delta_seconds"])




    def test_analyzer_selects_first_audio_stream_deterministically(self):
        multitrack = self.directory / "multiple-audio-tracks.mp4"
        command = [
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=160x120:r=25:d=2",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100:duration=2",
            "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=2",
            "-map", "0:v:0", "-map", "1:a:0", "-map", "2:a:0",
            "-c:v", "mpeg4", "-q:v", "3", "-c:a", "aac", "-t", "2",
            str(multitrack),
        ]
        created = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(created.returncode, 0, created.stdout + created.stderr)

        from tools.media_sync_analyzer import probe_media
        media = probe_media(multitrack)
        self.assertEqual(media["audio"]["sample_rate_hz"], 44100)
        self.assertEqual(media["timeline"]["audio"]["time_base"], "1/44100")

    def test_first_packet_negative_dts_does_not_replace_presentation_pts(self):
        bframe_video = self.directory / "bframe-negative-dts.mp4"
        command = [
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=25:duration=2",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2",
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "mpeg4", "-bf", "2", "-g", "12",
            "-c:a", "aac", "-t", "2", str(bframe_video),
        ]
        created = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(created.returncode, 0, created.stdout + created.stderr)

        from tools.media_sync_analyzer import probe_media
        media = probe_media(bframe_video)
        video_timeline = media["timeline"]["video"]
        self.assertIsNotNone(video_timeline["first_packet_pts"])
        self.assertIsNotNone(video_timeline["first_packet_dts"])
        self.assertLess(video_timeline["first_packet_dts"], video_timeline["first_packet_pts"])
        self.assertLess(video_timeline["first_packet_dts_seconds"], video_timeline["first_packet_pts_seconds"])

    def test_audio_stream_start_offset_is_preserved_after_wav_extraction(self):
        offset_video = self.directory / "audio-starts-late.mp4"
        command = [
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=160x120:r=25:d=3",
            "-itsoffset", "1.0", "-f", "lavfi", "-i",
            "sine=frequency=880:sample_rate=48000:duration=1.0",
            "-map", "0:v:0", "-map", "1:a:0", "-t", "3",
            "-c:v", "mpeg4", "-q:v", "3", "-c:a", "aac",
            str(offset_video),
        ]
        created = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(created.returncode, 0, created.stdout + created.stderr)

        result, report = self.run_analyzer(1.0, "late-audio-stream-start", offset_video)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        timeline = report["media"]["timeline"]
        self.assertGreater(timeline["av_start_offset_seconds"], 0.8)
        self.assertAlmostEqual(
            timeline["audio_to_video_timeline_offset_seconds"],
            timeline["av_start_offset_seconds"],
            delta=0.02,
        )
        detection = report["results"][0]["detection"]
        self.assertTrue(detection["detected"])
        self.assertAlmostEqual(detection["audio_onset_seconds"], 1.0, delta=0.08)
        self.assertEqual(report["status"], "PASS")

    def test_actual_ffmpeg_extraction_flags_event_outside_declared_tolerance(self):
        # The synthetic audio begins at 1.0s, while this marker places the visual
        # event at 0.8s. The 200ms late audio onset must fail a 100ms tolerance.
        result, report = self.run_analyzer(0.8, "late")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["fail_count"], 1)
        measurement = report["results"][0]
        self.assertTrue(measurement["detection"]["detected"])
        self.assertGreater(measurement["deviation_from_expected_ms"], 100)

    def test_actual_ffmpeg_extraction_detects_missing_event_in_search_window(self):
        result, report = self.run_analyzer(0.2, "missing")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["fail_count"], 1)
        self.assertFalse(report["results"][0]["detection"]["detected"])


if __name__ == "__main__":
    unittest.main()
