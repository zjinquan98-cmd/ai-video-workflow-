"""End-to-end M07 release gate integration using synthetic but real FFmpeg media."""
from __future__ import annotations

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
class ReleaseGateIntegrationTests(unittest.TestCase):
    def setUp(self):
        from tools.m04_video_acceptance import prepare_acceptance_bundle
        from tools.media_qc_analyzer import probe as probe_media
        from tools.media_sync_analyzer import analyze as analyze_sync
        from tools.release_gate import build_release_report
        from tools.visual_review_validator import validate_visual_review

        self.temp = tempfile.TemporaryDirectory(prefix="release-gate-")
        self.root = Path(self.temp.name)
        self.video = self.root / "release-fixture.mp4"
        command = [
            "ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=24:duration=6",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=6",
            "-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=0.6",
            "-filter_complex",
            "[1:a]volume=-20dB[bg];[2:a]adelay=3000,volume=-5dB[evt];"
            "[bg][evt]amix=inputs=2:duration=first:normalize=0[a]",
            "-map", "0:v:0", "-map", "[a]",
            "-c:v", "mpeg4", "-q:v", "3", "-c:a", "aac", "-t", "6",
            str(self.video),
        ]
        created = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(created.returncode, 0, created.stdout + created.stderr)

        self.continuity_path = self.root / "continuity-sequence.json"
        continuity = json.loads(
            (ROOT / "examples" / "continuity-sequence.example.json").read_text(encoding="utf-8")
        )
        self.continuity_path.write_text(json.dumps(continuity), encoding="utf-8")

        plan = {
            "project_id": "continuity-demo",
            "video_asset_id": "video-release-v1",
            "samples": [
                {"sample_id": "SH01-MID", "shot_id": "SH01", "timestamp_seconds": 1.5, "purpose": "shot_midpoint"},
                {"sample_id": "SH02-MID", "shot_id": "SH02", "timestamp_seconds": 4.5, "purpose": "shot_midpoint"},
            ],
        }
        self.frame_plan_path = self.root / "frame-sample-plan.json"
        self.frame_plan_path.write_text(json.dumps(plan), encoding="utf-8")
        video_hash = hashlib.sha256(self.video.read_bytes()).hexdigest()
        probed_container_format = probe_media(self.video)["container_format"]
        task_result = {
            "result_version": "1.0.0", "provider": "Kling",
            "task_id": "synthetic-task-001", "task_status": "succeeded",
            "task_message": "Synthetic integration fixture; no live provider task was submitted.",
            "video_outputs": [{
                "provider_video_id": "synthetic-video-001",
                "url": "https://cdn.example.test/synthetic-video-001.mp4",
                "duration_seconds": "6.0",
            }],
            "billing_status": "NOT_RETURNED", "billing": [],
            "usage_status": "NOT_RETURNED", "usage": None,
            "generation_status": "GENERATED",
            "media_technical_qc_status": "NOT_RUN",
            "visual_continuity_review_status": "NOT_RUN",
            "review_boundary": "Synthetic provider evidence for integration testing only.",
        }
        self.task_result_path = self.root / "kling-task-result.json"
        self.task_result_path.write_text(json.dumps(task_result), encoding="utf-8")
        download_report = {
            "download_version": "1.0.0", "provider": "Kling",
            "task_id": "synthetic-task-001", "provider_video_id": "synthetic-video-001",
            "source_url": "https://cdn.example.test/synthetic-video-001.mp4",
            "local_file_name": self.video.name, "local_path": str(self.video.resolve()),
            "sha256": video_hash, "size_bytes": self.video.stat().st_size,
            "content_type": "video/mp4", "container_format": probed_container_format,
            "duration_seconds": 6.0, "video_stream_count": 1,
            "downloaded_at_utc": "2026-12-11T00:00:00Z",
            "download_status": "DOWNLOADED_AND_PROBED",
            "technical_qc_status": "NOT_RUN",
            "visual_continuity_review_status": "NOT_RUN",
            "review_boundary": "Synthetic provider download receipt for integration testing only.",
        }
        self.download_report_path = self.root / "kling-download-report.json"
        self.download_report_path.write_text(json.dumps(download_report), encoding="utf-8")
        self.acceptance_dir = self.root / "kling-acceptance"
        self.acceptance_bundle = prepare_acceptance_bundle(
            self.task_result_path, self.download_report_path, self.video,
            self.frame_plan_path, self.acceptance_dir,
            project_id="continuity-demo", video_asset_id="video-release-v1",
        )
        self.manifest_path = self.acceptance_dir / "frame-evidence" / "frame-evidence-manifest.json"
        self.qc_path = self.acceptance_dir / "technical-qc-report.json"
        manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))

        categories = (
            "character_identity", "wardrobe", "prop_continuity", "screen_direction",
            "eyeline", "spatial_continuity", "lighting_continuity", "camera_continuity",
        )
        review = {
            "project_id": "continuity-demo",
            "video_asset_id": "video-release-v1",
            "reviewer_ref": "reviewer-integration-test",
            "reviewed_at_utc": "2026-12-11T00:00:00Z",
            "assessments": [
                {
                    "sample_id": sample["sample_id"],
                    "sha256": sample["sha256"],
                    "categories": {category: {"status": "PASS"} for category in categories},
                }
                for sample in manifest["samples"]
            ],
        }
        self.review_input_path = self.root / "visual-review-input.json"
        self.review_input_path.write_text(json.dumps(review), encoding="utf-8")
        visual_report = validate_visual_review(self.manifest_path, self.review_input_path)
        self.visual_report_path = self.root / "visual-review-report.json"
        self.visual_report_path.write_text(json.dumps(visual_report), encoding="utf-8")

        markers = {
            "project_id": "continuity-demo",
            "video_asset_id": "video-release-v1",
            "markers": [{
                "event_id": "VISUAL-EVENT-1",
                "cue_id": "AUDIO-CUE-1",
                "visual_event_time_seconds": 3.0,
                "expected_offset_seconds": 0.0,
                "tolerance_ms": 100,
                "threshold_dbfs": -30.0,
                "min_duration_ms": 30,
                "search_before_ms": 100,
                "search_after_ms": 400,
            }],
        }
        sync_report = analyze_sync(self.video, markers)
        self.sync_path = self.root / "media-sync-report.json"
        self.sync_path.write_text(json.dumps(sync_report), encoding="utf-8")

        self.build_release_report = build_release_report

    def tearDown(self):
        self.temp.cleanup()

    def test_release_gate_passes_on_exact_real_media_and_evidence_chain(self):
        report = self.build_release_report(
            self.video, self.continuity_path, self.manifest_path,
            self.visual_report_path, self.review_input_path,
            self.sync_path, self.qc_path,
            self.acceptance_dir / "acceptance-bundle.json",
            self.task_result_path, self.download_report_path,
        )
        from tools.validate_artifact import validate
        self.assertEqual(validate("release_gate_report", report), [])
        self.assertEqual(report["status"], "PASS", report["checks"])
        self.assertEqual(report["pass_count"], 6)
        self.assertEqual(report["fail_count"], 0)
        self.assertEqual(report["video_sha256"], hashlib.sha256(self.video.read_bytes()).hexdigest())
        self.assertEqual(
            {item["check_id"]: item["status"] for item in report["checks"]},
            {
                "source_media_identity": "PASS",
                "structured_continuity": "PASS",
                "visual_review": "PASS",
                "audio_video_sync": "PASS",
                "technical_media_qc": "PASS",
                "provider_output_acceptance": "PASS",
            },
        )

        cli_output_path = self.root / "release-gate-cli-report.json"
        cli_command = [
            sys.executable, "-m", "tools.release_gate",
            "--video", str(self.video),
            "--continuity-sequence", str(self.continuity_path),
            "--frame-manifest", str(self.manifest_path),
            "--visual-review-report", str(self.visual_report_path),
            "--visual-review-input", str(self.review_input_path),
            "--media-sync-report", str(self.sync_path),
            "--technical-qc-report", str(self.qc_path),
            "--kling-acceptance-bundle", str(self.acceptance_dir / "acceptance-bundle.json"),
            "--kling-task-result", str(self.task_result_path),
            "--kling-download-report", str(self.download_report_path),
            "--output", str(cli_output_path),
        ]
        cli_result = subprocess.run(
            cli_command, cwd=ROOT, capture_output=True, text=True, check=False
        )
        self.assertEqual(cli_result.returncode, 0, cli_result.stdout + cli_result.stderr)
        self.assertEqual(json.loads(cli_result.stdout)["status"], "PASS")
        cli_report = json.loads(cli_output_path.read_text(encoding="utf-8"))
        self.assertEqual(cli_report["status"], "PASS")
        self.assertEqual(cli_report["pass_count"], 6)

        duration_task = json.loads(self.task_result_path.read_text(encoding="utf-8"))
        duration_task["video_outputs"][0]["duration_seconds"] = "7.0"
        duration_task_path = self.root / "duration-mismatch-task-result.json"
        duration_task_path.write_text(json.dumps(duration_task), encoding="utf-8")
        duration_bundle = json.loads(
            (self.acceptance_dir / "acceptance-bundle.json").read_text(encoding="utf-8")
        )
        duration_bundle["evidence"]["task_result_sha256"] = hashlib.sha256(
            duration_task_path.read_bytes()
        ).hexdigest()
        duration_bundle_path = self.root / "duration-mismatch-acceptance-bundle.json"
        duration_bundle_path.write_text(json.dumps(duration_bundle), encoding="utf-8")
        duration_mismatch_release = self.build_release_report(
            self.video, self.continuity_path, self.manifest_path,
            self.visual_report_path, self.review_input_path,
            self.sync_path, self.qc_path,
            duration_bundle_path, duration_task_path, self.download_report_path,
        )
        self.assertEqual(duration_mismatch_release["status"], "FAIL")
        provider_check = next(
            item for item in duration_mismatch_release["checks"]
            if item["check_id"] == "provider_output_acceptance"
        )
        self.assertEqual(provider_check["status"], "FAIL")
        self.assertIn("duration", provider_check["details"].lower())

        for label, mutate, expected_detail in (
            (
                "container",
                lambda item: item.update({"container_format": "matroska"}),
                "container",
            ),
            (
                "local-path",
                lambda item: item.update({"local_path": str(self.root / "other.mp4")}),
                "local path",
            ),
        ):
            bad_download = json.loads(self.download_report_path.read_text(encoding="utf-8"))
            mutate(bad_download)
            bad_download_path = self.root / f"bad-{label}-download-report.json"
            bad_download_path.write_text(json.dumps(bad_download), encoding="utf-8")
            bad_bundle = json.loads(
                (self.acceptance_dir / "acceptance-bundle.json").read_text(encoding="utf-8")
            )
            bad_bundle["evidence"]["download_report_sha256"] = hashlib.sha256(
                bad_download_path.read_bytes()
            ).hexdigest()
            bad_bundle_path = self.root / f"bad-{label}-acceptance-bundle.json"
            bad_bundle_path.write_text(json.dumps(bad_bundle), encoding="utf-8")
            bad_release = self.build_release_report(
                self.video, self.continuity_path, self.manifest_path,
                self.visual_report_path, self.review_input_path,
                self.sync_path, self.qc_path,
                bad_bundle_path, self.task_result_path, bad_download_path,
            )
            self.assertEqual(bad_release["status"], "FAIL")
            bad_provider_check = next(
                item for item in bad_release["checks"]
                if item["check_id"] == "provider_output_acceptance"
            )
            self.assertEqual(bad_provider_check["status"], "FAIL")
            self.assertIn(expected_detail, bad_provider_check["details"].lower())

        tampered_sync = json.loads(self.sync_path.read_text(encoding="utf-8"))
        tampered_sync["video_sha256"] = "f" * 64
        tampered_path = self.root / "tampered-media-sync-report.json"
        tampered_path.write_text(json.dumps(tampered_sync), encoding="utf-8")
        tampered_release = self.build_release_report(
            self.video, self.continuity_path, self.manifest_path,
            self.visual_report_path, self.review_input_path,
            tampered_path, self.qc_path,
            self.acceptance_dir / "acceptance-bundle.json",
            self.task_result_path, self.download_report_path,
        )
        self.assertEqual(tampered_release["status"], "FAIL")
        self.assertEqual(tampered_release["checks"][0]["status"], "FAIL")

