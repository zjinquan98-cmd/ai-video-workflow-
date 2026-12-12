"""End-to-end M07 release gate integration using synthetic but real FFmpeg media."""
from __future__ import annotations

import hashlib
import json
import os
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
            "video_sha256": manifest["video_sha256"],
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

        from tools.m07_bundle_validator import validate_m07_bundle

        evidence_root = self.root / "m07-evidence-root"
        audio_mix_path = self.root / "final-audio-mix.wav"
        audio_extract = subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(self.video),
            "-map", "0:a:0", "-vn", "-c:a", "pcm_s16le", str(audio_mix_path),
        ], capture_output=True, text=True, check=False)
        self.assertEqual(audio_extract.returncode, 0, audio_extract.stdout + audio_extract.stderr)
        tested_commit = os.environ.get("GITHUB_SHA", "a" * 40)
        evidence_items = []

        def add_evidence(evidence_id, evidence_type, source_path, content_ref, media_type, source_asset_id=None):
            destination = evidence_root / content_ref
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, destination)
            item = {
                "evidence_id": evidence_id,
                "evidence_type": evidence_type,
                "content_ref": content_ref,
                "media_type": media_type,
                "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
                "description": f"Integration evidence: {evidence_id}.",
                "source_commit": tested_commit,
            }
            if source_asset_id:
                item["source_asset_id"] = source_asset_id
            evidence_items.append(item)
            return content_ref

        log_source = self.root / "synthetic-ci.log"
        log_source.write_text("M07 end-to-end release gate integration passed.\\n", encoding="utf-8")
        ci_ref = add_evidence("ci-log", "test_log", log_source, "logs/ci.txt", "text/plain")
        evidence_items[-1]["related_test_ids"] = ["release-gate-e2e"]
        release_ref = add_evidence(
            "release-report", "measurement_report", cli_output_path,
            "reports/release-gate-report.json", "application/json", "video-release-v1",
        )
        evidence_items[-1]["related_test_ids"] = ["release-gate-e2e"]
        continuity_ref = add_evidence(
            "continuity-sequence", "continuity_sequence", self.continuity_path,
            "inputs/continuity-sequence.json", "application/json", "video-release-v1",
        )
        video_ref = add_evidence(
            "video-asset", "video", self.video,
            "exports/release-fixture.mp4", "video/mp4", "video-release-v1",
        )
        audio_mix_ref = add_evidence(
            "audio-mix-asset", "audio", audio_mix_path,
            "exports/final-audio-mix.wav", "audio/wav", "audio-mix-v1",
        )
        frame_ref = add_evidence(
            "frame-manifest", "media_frame", self.manifest_path,
            "frames/frame-evidence-manifest.json", "application/json", "video-release-v1",
        )
        review_input_ref = add_evidence(
            "visual-review-input", "inspection_note", self.review_input_path,
            "review/visual-review-input.json", "application/json", "video-release-v1",
        )
        review_report_ref = add_evidence(
            "visual-review-report", "inspection_note", self.visual_report_path,
            "review/visual-review-report.json", "application/json", "video-release-v1",
        )
        sync_ref = add_evidence(
            "media-sync-report", "measurement_report", self.sync_path,
            "reports/media-sync-report.json", "application/json", "video-release-v1",
        )
        qc_ref = add_evidence(
            "technical-qc-report", "measurement_report", self.qc_path,
            "reports/technical-qc-report.json", "application/json", "video-release-v1",
        )
        kling_bundle_ref = add_evidence(
            "kling-acceptance", "inspection_note",
            self.acceptance_dir / "acceptance-bundle.json",
            "kling/acceptance-bundle.json", "application/json",
        )
        task_result_ref = add_evidence(
            "kling-task-result", "inspection_note", self.task_result_path,
            "kling/task-result.json", "application/json",
        )
        download_report_ref = add_evidence(
            "kling-download-report", "inspection_note", self.download_report_path,
            "kling/download-report.json", "application/json",
        )

        governance_test_report = {
            "project_id": "continuity-demo", "report_id": "m07-tests-001",
            "version": "1.0.0", "tested_commit": tested_commit,
            "scope": "M07 release-gate and provider-evidence end-to-end acceptance.",
            "environment": {
                "platform": sys.platform, "python_version": sys.version.split()[0],
                "tool_versions": {"ffmpeg": "CI-installed", "ffprobe": "CI-installed"},
            },
            "tests": [{
                "test_id": "release-gate-e2e", "category": "end_to_end",
                "objective": "Verify exact media, review, synchronization, QC and provider evidence binding.",
                "method": "automated_test",
                "expected_result": "All required release gates pass and all referenced evidence bytes rehash.",
                "actual_result": "M07 release gate and provider acceptance passed on the synthetic FFmpeg fixture.",
                "status": "PASS", "executed_at": "2026-12-11T00:00:00Z",
                "evidence_refs": [ci_ref, release_ref], "defect_refs": [],
            }],
            "summary": {"total": 1, "PASS": 1, "FAIL": 0, "BLOCKED": 0, "NOT RUN": 0},
        }
        governance_evidence_bundle = {
            "project_id": "continuity-demo", "bundle_id": "m07-evidence-001",
            "version": "1.0.0", "tested_commit": tested_commit,
            "created_at": "2026-12-11T00:00:00Z", "items": evidence_items,
        }
        governance_release_decision = {
            "project_id": "continuity-demo", "release_id": "m07-release-001",
            "version": "1.0.0",
            "candidate_asset_refs": [
                {
                    "asset_id": "video-release-v1", "asset_type": "edited_video",
                    "version": "1.0.0",
                    "sha256": hashlib.sha256(self.video.read_bytes()).hexdigest(),
                },
                {
                    "asset_id": "audio-mix-v1", "asset_type": "audio_mix",
                    "version": "1.0.0",
                    "sha256": hashlib.sha256(audio_mix_path.read_bytes()).hexdigest(),
                },
            ],
            "evidence_bundle_ref": "m07-evidence-001",
            "test_report_refs": ["m07-tests-001"],
            "gate_checks": [
                {"check_id": "source_media_identity", "required": True, "status": "PASS",
                 "summary": "Exact candidate video bytes are bound.", "evidence_refs": [video_ref, release_ref]},
                {"check_id": "structured_continuity", "required": True, "status": "PASS",
                 "summary": "Structured continuity evidence is complete.", "evidence_refs": [continuity_ref]},
                {"check_id": "visual_review", "required": True, "status": "PASS",
                 "summary": "Human review covers all sampled frames.", "evidence_refs": [review_input_ref, review_report_ref, frame_ref]},
                {"check_id": "audio_video_sync", "required": True, "status": "PASS",
                 "summary": "Measured audio event is within tolerance.", "evidence_refs": [sync_ref, audio_mix_ref]},
                {"check_id": "technical_media_qc", "required": True, "status": "PASS",
                 "summary": "Technical media QC passed.", "evidence_refs": [qc_ref]},
                {"check_id": "provider_output_acceptance", "required": True, "status": "PASS",
                 "summary": "Kling task, download, and acceptance evidence match.", "evidence_refs": [release_ref, kling_bundle_ref, task_result_ref, download_report_ref]},
            ],
            "defect_dispositions": [], "decision": "APPROVE",
            "decision_rationale": "All required evidence and release checks passed.",
            "decided_by": "integration-test", "decided_at": "2026-12-11T00:00:00Z",
        }
        self.assertEqual(
            validate_m07_bundle(
                governance_test_report, governance_evidence_bundle,
                governance_release_decision, [], evidence_root,
            ), [],
        )

        governance_dir = self.root / "m07-governance"
        governance_dir.mkdir()
        governance_test_path = governance_dir / "test-report.json"
        governance_evidence_path = governance_dir / "evidence-bundle.json"
        governance_release_path = governance_dir / "release-decision.json"
        governance_test_path.write_text(json.dumps(governance_test_report), encoding="utf-8")
        governance_evidence_path.write_text(json.dumps(governance_evidence_bundle), encoding="utf-8")
        governance_release_path.write_text(json.dumps(governance_release_decision), encoding="utf-8")
        governance_cli = subprocess.run([
            sys.executable, "-m", "tools.m07_bundle_validator",
            "--test-report", str(governance_test_path),
            "--evidence-bundle", str(governance_evidence_path),
            "--release-decision", str(governance_release_path),
            "--evidence-root", str(evidence_root),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(governance_cli.returncode, 0, governance_cli.stdout + governance_cli.stderr)
        self.assertEqual(json.loads(governance_cli.stdout)["status"], "PASS")

        (evidence_root / "logs" / "ci.txt").write_text("tampered\\n", encoding="utf-8")
        tampered_governance_cli = subprocess.run([
            sys.executable, "-m", "tools.m07_bundle_validator",
            "--test-report", str(governance_test_path),
            "--evidence-bundle", str(governance_evidence_path),
            "--release-decision", str(governance_release_path),
            "--evidence-root", str(evidence_root),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(tampered_governance_cli.returncode, 1, tampered_governance_cli.stdout + tampered_governance_cli.stderr)
        self.assertEqual(json.loads(tampered_governance_cli.stdout)["status"], "FAIL")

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

