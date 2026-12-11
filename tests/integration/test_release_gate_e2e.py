"""End-to-end M07 release gate integration using synthetic but real FFmpeg media."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe not installed")
class ReleaseGateIntegrationTests(unittest.TestCase):
    def setUp(self):
        from tools.media_frame_sampler import sample_frames
        from tools.media_qc_analyzer import analyze as analyze_qc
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
            "[1:a]volume=-40dB[bg];[2:a]adelay=3000,volume=-15dB[evt];"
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

        self.frame_dir = self.root / "frames"
        plan = {
            "project_id": "continuity-demo",
            "video_asset_id": "video-release-v1",
            "samples": [
                {"sample_id": "SH01-MID", "shot_id": "SH01", "timestamp_seconds": 1.5, "purpose": "shot_midpoint"},
                {"sample_id": "SH02-MID", "shot_id": "SH02", "timestamp_seconds": 4.5, "purpose": "shot_midpoint"},
            ],
        }
        manifest = sample_frames(self.video, plan, self.frame_dir)
        self.manifest_path = self.frame_dir / "frame-evidence-manifest.json"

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

        technical_report = analyze_qc(
            self.video, "continuity-demo", "video-release-v1",
            black_min_seconds=0.5, freeze_min_seconds=1.0,
            silence_min_seconds=0.5, silence_threshold_db=-50.0,
        )
        self.qc_path = self.root / "technical-qc-report.json"
        self.qc_path.write_text(json.dumps(technical_report), encoding="utf-8")
        self.build_release_report = build_release_report

    def tearDown(self):
        self.temp.cleanup()

    def test_release_gate_passes_on_exact_real_media_and_evidence_chain(self):
        report = self.build_release_report(
            self.video, self.continuity_path, self.manifest_path,
            self.visual_report_path, self.review_input_path,
            self.sync_path, self.qc_path,
        )
        from tools.validate_artifact import validate
        self.assertEqual(validate("release_gate_report", report), [])
        self.assertEqual(report["status"], "PASS", report["checks"])
        self.assertEqual(report["pass_count"], 5)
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
            },
        )

        tampered_sync = json.loads(self.sync_path.read_text(encoding="utf-8"))
        tampered_sync["video_sha256"] = "f" * 64
        tampered_path = self.root / "tampered-media-sync-report.json"
        tampered_path.write_text(json.dumps(tampered_sync), encoding="utf-8")
        tampered_release = self.build_release_report(
            self.video, self.continuity_path, self.manifest_path,
            self.visual_report_path, self.review_input_path,
            tampered_path, self.qc_path,
        )
        self.assertEqual(tampered_release["status"], "FAIL")
        self.assertEqual(tampered_release["checks"][0]["status"], "FAIL")

