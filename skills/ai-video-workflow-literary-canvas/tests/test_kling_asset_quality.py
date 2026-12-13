"""Offline quality-gate unit and real-media integration tests."""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SKILL_DIR = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "test_kling_asset_quality", SKILL_DIR / "tools" / "kling_asset_quality.py"
)
QUALITY = importlib.util.module_from_spec(spec)
spec.loader.exec_module(QUALITY)


def write_manifest(media: Path, *, name=None, media_meta=None):
    data = media.read_bytes()
    manifest = {
        "schema_version": 1,
        "provider": "kling",
        "model_id": "kling-4.0",
        "file_name": name or media.name,
        "size_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "media": media_meta or {
            "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
            "duration_seconds": 10.0, "width": 1920, "height": 1080,
        },
        "provenance": {"job_id": "provider-task-1", "shot_id": "S001",
                       "plan_hash": "a" * 64, "approval_hash": "b" * 64},
    }
    sidecar = Path(str(media) + ".asset.json")
    sidecar.write_text(json.dumps(manifest), encoding="utf-8")
    return sidecar


def fake_probe(*args, **kwargs):
    return {
        "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
        "duration_seconds": 10.0, "video_duration_seconds": 10.0,
        "width": 1920, "height": 1080,
        "fps": 24.0, "avg_frame_rate": 24.0, "nominal_frame_rate": 24.0,
        "frame_rate_mode": "CFR", "min_frame_interval_seconds": 1 / 24,
        "max_frame_interval_seconds": 1 / 24, "median_frame_interval_seconds": 1 / 24,
        "frame_interval_tolerance_seconds": 1 / 2400, "video_frame_count": 240,
        "video_codec": "h264", "audio_streams": 1,
        "audio_codecs": ["aac"], "audio_channels": [2], "sample_rates": ["48000"],
        "audio_duration_seconds": [10.0],
    }


def clean_scan(*args, **kwargs):
    return {"black_intervals": [], "freeze_intervals": [], "silence_intervals": []}


class QualityGateTests(unittest.TestCase):
    def test_probe_uses_video_stream_timing_not_longer_container_duration(self):
        payload = {
            "format": {"format_name": "mov,mp4", "duration": "12.0"},
            "frames": [
                {"media_type": "video", "best_effort_timestamp_time": "0.000000"},
                {"media_type": "video", "best_effort_timestamp_time": "0.041708"},
                {"media_type": "video", "best_effort_timestamp_time": "0.083417"},
            ],
            "streams": [{
                "codec_type": "video", "codec_name": "h264",
                "width": 1920, "height": 1080, "duration": "N/A",
                "duration_ts": 240000, "time_base": "1/24000",
                "avg_frame_rate": "24000/1001", "r_frame_rate": "24/1",
            }, {
                "codec_type": "audio", "codec_name": "aac", "duration": "12.0",
                "sample_rate": "48000", "channels": 2,
            }],
        }
        fd = os.open(os.devnull, os.O_RDONLY)
        try:
            completed = subprocess.CompletedProcess([], 0, json.dumps(payload), "")
            with patch.object(QUALITY, "_run", return_value=completed):
                result = QUALITY._probe(fd, "ffprobe")
        finally:
            os.close(fd)
        self.assertEqual(result["duration_seconds"], 12.0)
        self.assertEqual(result["video_duration_seconds"], 10.0)
        self.assertAlmostEqual(result["avg_frame_rate"], 24000 / 1001)
        self.assertEqual(result["nominal_frame_rate"], 24.0)
        self.assertEqual(result["fps"], 24000 / 1001)
        self.assertEqual(result["frame_rate_mode"], "CFR")
        self.assertEqual(result["video_frame_count"], 3)

    def test_frame_rate_profile_classifies_constant_and_variable_timestamps(self):
        cfr = [{"media_type": "video", "best_effort_timestamp_time": str(index / 24)}
               for index in range(5)]
        vfr_times = [0.0, 1 / 24, 2 / 24, 3 / 24 + 0.008, 4 / 24 + 0.008]
        vfr = [{"media_type": "video", "best_effort_timestamp_time": str(value)}
               for value in vfr_times]
        self.assertEqual(QUALITY._frame_rate_profile(cfr)["frame_rate_mode"], "CFR")
        profile = QUALITY._frame_rate_profile(vfr)
        self.assertEqual(profile["frame_rate_mode"], "VFR")
        self.assertGreater(profile["max_frame_interval_seconds"],
                           profile["min_frame_interval_seconds"])

    def test_frame_rate_profile_rejects_missing_or_non_monotonic_timestamps(self):
        with self.assertRaisesRegex(QUALITY.AssetQualityError, "timestamp is missing"):
            QUALITY._frame_rate_profile([
                {"media_type": "video", "best_effort_timestamp_time": "0"},
                {"media_type": "video", "best_effort_timestamp_time": "N/A"},
            ])
        with self.assertRaisesRegex(QUALITY.AssetQualityError, "strictly increasing"):
            QUALITY._frame_rate_profile([
                {"media_type": "video", "best_effort_timestamp_time": "0"},
                {"media_type": "video", "best_effort_timestamp_time": "0"},
            ])

    def test_requested_fps_rejects_variable_frame_rate_even_when_average_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"test-bytes")
            write_manifest(media)
            variable = dict(fake_probe(), frame_rate_mode="VFR")
            with patch.object(QUALITY, "_probe", return_value=variable), \
                 patch.object(QUALITY, "_run_content_scan", side_effect=clean_scan):
                result = QUALITY.evaluate_asset(media, expected_fps=24)
            self.assertIn("frame_rate_mode", result["failed_checks"])
            self.assertIn("fps", result["failed_checks"])

    def test_probe_normalizes_invalid_time_base_without_traceback(self):
        payload = {
            "format": {"format_name": "mov,mp4", "duration": "12.0"},
            "streams": [{
                "codec_type": "video", "codec_name": "h264",
                "width": 1920, "height": 1080, "duration": "N/A",
                "duration_ts": 240000, "time_base": "1/0",
                "avg_frame_rate": "24/1", "r_frame_rate": "24/1",
            }],
        }
        fd = os.open(os.devnull, os.O_RDONLY)
        try:
            completed = subprocess.CompletedProcess([], 0, json.dumps(payload), "")
            with patch.object(QUALITY, "_run", return_value=completed):
                with self.assertRaisesRegex(QUALITY.AssetQualityError, "invalid media metadata"):
                    QUALITY._probe(fd, "ffprobe")
        finally:
            os.close(fd)

    def test_probe_fails_closed_when_video_stream_duration_is_unavailable(self):
        payload = {
            "format": {"format_name": "mov,mp4", "duration": "12.0"},
            "streams": [{
                "codec_type": "video", "codec_name": "h264",
                "width": 1920, "height": 1080, "duration": "N/A",
                "avg_frame_rate": "24/1", "r_frame_rate": "24/1",
            }],
        }
        fd = os.open(os.devnull, os.O_RDONLY)
        try:
            completed = subprocess.CompletedProcess([], 0, json.dumps(payload), "")
            with patch.object(QUALITY, "_run", return_value=completed):
                with self.assertRaisesRegex(QUALITY.AssetQualityError, "invalid media metadata"):
                    QUALITY._probe(fd, "ffprobe")
        finally:
            os.close(fd)

    def test_ffmpeg_detector_parser_accepts_spaces_after_timestamp_labels(self):
        parsed = QUALITY._parse_intervals(
            "[blackdetect @ 0x1] black_start:0 black_end:0.25 black_duration:0.25\\n"
            "[freezedetect @ 0x1] lavfi.freezedetect.freeze_start: 0.958333\\n"
            "[silencedetect @ 0x1] silence_start: 1.000042\\n"
            "[silencedetect @ 0x1] silence_end: 2.005333 | silence_duration: 1.005292",
            2.0,
        )
        self.assertEqual(parsed["black_intervals"][0]["duration"], 0.25)
        self.assertAlmostEqual(parsed["freeze_intervals"][0]["duration"], 1.041667, places=5)
        self.assertAlmostEqual(parsed["silence_intervals"][0]["duration"], 1.005292, places=5)

    def test_trailing_freeze_start_is_extended_to_measured_video_end(self):
        parsed = QUALITY._parse_intervals(
            "[freezedetect @ 0x1] lavfi.freezedetect.freeze_start:0.958333",
            2.0,
        )
        self.assertEqual(len(parsed["freeze_intervals"]), 1)
        self.assertAlmostEqual(parsed["freeze_intervals"][0]["duration"], 1.041667, places=5)


    def test_content_scan_uses_fatal_decode_error_mode(self):
        with tempfile.NamedTemporaryFile() as media:
            fd = os.open(media.name, os.O_RDONLY)
            try:
                completed = subprocess.CompletedProcess(
                    args=["ffmpeg"], returncode=0, stdout="", stderr=""
                )
                with patch.object(QUALITY, "_run", return_value=completed) as run:
                    QUALITY._run_content_scan(fd, "ffmpeg", False, 2.0)
                command = run.call_args.args[0]
                self.assertIn("-xerror", command)
            finally:
                os.close(fd)

    def test_passes_hash_metadata_and_clean_content_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"not-decoded-in-this-unit-test")
            write_manifest(media)
            with patch.object(QUALITY, "_probe", side_effect=fake_probe), \
                 patch.object(QUALITY, "_run_content_scan", side_effect=clean_scan):
                result = QUALITY.evaluate_asset(
                    media, expected_duration=10, expected_width=1920,
                    expected_height=1080, expected_fps=24,
                    expected_resolution="1080p", expected_aspect_ratio="16:9",
                    audio_policy="required",
                )
            self.assertEqual(result["status"], "PASS")
            self.assertEqual(result["failed_checks"], [])
            self.assertEqual(result["media"]["audio_streams"], 1)
            self.assertEqual({item["code"]: item["status"] for item in result["findings"]}["resolution_tier"], "PASS")
            self.assertEqual({item["code"]: item["status"] for item in result["findings"]}["aspect_ratio"], "PASS")

    def test_plan_mismatch_is_fail_not_exception(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"test-bytes")
            write_manifest(media)
            with patch.object(QUALITY, "_probe", side_effect=fake_probe), \
                 patch.object(QUALITY, "_run_content_scan", side_effect=clean_scan):
                result = QUALITY.evaluate_asset(
                    media, expected_duration=8, expected_width=1280,
                    expected_height=720, expected_fps=30,
                )
            self.assertEqual(result["status"], "FAIL")
            self.assertEqual(set(result["failed_checks"]), {"duration", "resolution", "fps"})

    def test_detected_black_freeze_and_silence_exceed_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"test-bytes")
            write_manifest(media)
            scan = {
                "black_intervals": [{"start": 0.0, "end": 2.0, "duration": 2.0}],
                "freeze_intervals": [{"start": 1.0, "end": 3.0, "duration": 2.0}],
                "silence_intervals": [{"start": 0.0, "end": 3.0, "duration": 3.0}],
            }
            with patch.object(QUALITY, "_probe", side_effect=fake_probe), \
                 patch.object(QUALITY, "_run_content_scan", return_value=scan):
                result = QUALITY.evaluate_asset(
                    media, max_black_seconds=1, max_freeze_seconds=1,
                    max_silence_seconds=1,
                )
            self.assertEqual(result["status"], "FAIL")
            self.assertEqual(set(result["failed_checks"]),
                             {"black_frames", "frozen_frames", "audio_silence"})

    def test_sidecar_provenance_must_match_protected_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"test-bytes")
            write_manifest(media)
            with patch.object(QUALITY, "_probe") as probe:
                with self.assertRaisesRegex(QUALITY.AssetQualityError, "protected Kling ledger"):
                    QUALITY.evaluate_asset(
                        media, expected_provenance={"job_id": "different-provider-task"}
                    )
                probe.assert_not_called()

    def test_hash_mismatch_blocks_analysis(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"original")
            write_manifest(media)
            media.write_bytes(b"tampered")
            with patch.object(QUALITY, "_probe") as probe:
                with self.assertRaisesRegex(QUALITY.AssetQualityError, "do not match"):
                    QUALITY.evaluate_asset(media)
                probe.assert_not_called()

    def test_sidecar_media_metadata_must_match_fresh_ffprobe(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"test-bytes")
            sidecar = write_manifest(media)
            payload = json.loads(sidecar.read_text(encoding="utf-8"))
            payload["media"]["width"] = 1280
            sidecar.write_text(json.dumps(payload), encoding="utf-8")
            with patch.object(QUALITY, "_probe", side_effect=fake_probe), \
                 patch.object(QUALITY, "_run_content_scan", side_effect=clean_scan):
                with self.assertRaisesRegex(QUALITY.AssetQualityError, "media metadata mismatch: width"):
                    QUALITY.evaluate_asset(media)

    def test_duplicate_sidecar_json_keys_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"test-bytes")
            sidecar = write_manifest(media)
            sidecar.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
            with self.assertRaisesRegex(QUALITY.AssetQualityError, "invalid JSON"):
                QUALITY.evaluate_asset(media)

    def test_multiple_audio_streams_fail_closed_until_every_track_is_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"test-bytes")
            write_manifest(media)
            multi_audio = dict(fake_probe())
            multi_audio.update({
                "audio_streams": 2,
                "audio_codecs": ["aac", "aac"],
                "audio_channels": [2, 2],
                "sample_rates": ["48000", "48000"],
                "audio_duration_seconds": [10.0, 10.0],
            })
            with patch.object(QUALITY, "_probe", return_value=multi_audio), \
                 patch.object(QUALITY, "_run_content_scan") as scan:
                with self.assertRaisesRegex(QUALITY.AssetQualityError, "multi-track audio"):
                    QUALITY.evaluate_asset(media)
            scan.assert_not_called()

    def test_open_ended_silence_uses_audio_stream_duration_not_container_duration(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"test-bytes")
            write_manifest(media, media_meta={
                "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
                "duration_seconds": 12.0, "width": 1920, "height": 1080,
            })
            probe = dict(fake_probe())
            probe.update({
                "duration_seconds": 12.0,
                "video_duration_seconds": 10.0,
                "audio_duration_seconds": [11.0],
            })
            open_silence = {
                "black_intervals": [], "freeze_intervals": [],
                "silence_intervals": [{"start": 10.5, "end": None, "duration": None}],
            }
            with patch.object(QUALITY, "_probe", return_value=probe), \
                 patch.object(QUALITY, "_run_content_scan", return_value=open_silence):
                result = QUALITY.evaluate_asset(media, max_silence_seconds=1.0)
            finding = next(item for item in result["findings"]
                           if item["code"] == "audio_silence")
            self.assertEqual(finding["observed"], 0.5)
            self.assertEqual(finding["status"], "PASS")

    def test_audio_video_duration_mismatch_fails_quality_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"test-bytes")
            write_manifest(media)
            mismatch = dict(fake_probe())
            mismatch["audio_duration_seconds"] = [7.0]
            with patch.object(QUALITY, "_probe", return_value=mismatch), \
                 patch.object(QUALITY, "_run_content_scan", side_effect=clean_scan):
                result = QUALITY.evaluate_asset(media)
            self.assertEqual(result["status"], "FAIL")
            self.assertIn("audio_video_duration", result["failed_checks"])

    def test_audio_longer_than_video_stream_fails_even_when_container_duration_matches_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"test-bytes")
            write_manifest(media, media_meta={
                "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
                "duration_seconds": 12.0, "width": 1920, "height": 1080,
            })
            extended_audio = dict(fake_probe())
            extended_audio.update({
                "duration_seconds": 12.0,
                "video_duration_seconds": 10.0,
                "audio_duration_seconds": [12.0],
            })
            with patch.object(QUALITY, "_probe", return_value=extended_audio), \
                 patch.object(QUALITY, "_run_content_scan", side_effect=clean_scan):
                result = QUALITY.evaluate_asset(media, expected_duration=10)
            self.assertEqual(result["status"], "FAIL")
            self.assertIn("audio_video_duration", result["failed_checks"])
            duration_finding = next(item for item in result["findings"]
                                    if item["code"] == "duration")
            self.assertEqual(duration_finding["observed"], 10.0)
            self.assertEqual(duration_finding["expected"], 10.0)
            self.assertEqual(duration_finding["status"], "PASS")
            finding = next(item for item in result["findings"]
                           if item["code"] == "audio_video_duration")
            self.assertEqual(finding["observed"], [2.0])

    def test_audio_required_and_forbidden_policies(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"test-bytes")
            write_manifest(media)
            no_audio = dict(fake_probe())
            no_audio["audio_streams"] = 0
            no_audio["audio_codecs"] = []
            no_audio["audio_channels"] = []
            no_audio["sample_rates"] = []
            no_audio["audio_duration_seconds"] = []
            with patch.object(QUALITY, "_probe", return_value=no_audio), \
                 patch.object(QUALITY, "_run_content_scan", side_effect=clean_scan):
                with self.assertRaisesRegex(QUALITY.AssetQualityError, "audio is required"):
                    QUALITY.evaluate_asset(media, audio_policy="required")
            with patch.object(QUALITY, "_probe", side_effect=fake_probe), \
                 patch.object(QUALITY, "_run_content_scan", side_effect=clean_scan):
                with self.assertRaisesRegex(QUALITY.AssetQualityError, "audio is forbidden"):
                    QUALITY.evaluate_asset(media, audio_policy="forbidden")

    def test_sidecar_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            media = root / "shot.mp4"
            media.write_bytes(b"test-bytes")
            real_manifest = write_manifest(media)
            link_manifest = root / "linked.asset.json"
            link_manifest.symlink_to(real_manifest)
            with patch.object(QUALITY, "_probe") as probe:
                with self.assertRaisesRegex(QUALITY.AssetQualityError, "symlinked"):
                    QUALITY.evaluate_asset(media, manifest_path=link_manifest)
                probe.assert_not_called()

    def test_media_mutation_during_scan_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"test-bytes")
            write_manifest(media)
            def mutate(*args, **kwargs):
                media.write_bytes(b"changed-bytes")
                return clean_scan()
            with patch.object(QUALITY, "_probe", side_effect=fake_probe), \
                 patch.object(QUALITY, "_run_content_scan", side_effect=mutate):
                with self.assertRaisesRegex(QUALITY.AssetQualityError, "changed during"):
                    QUALITY.evaluate_asset(media)

    def test_approved_resolution_tier_and_aspect_ratio_are_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"test-bytes")
            portrait = dict(fake_probe())
            portrait.update({"width": 720, "height": 1280})
            write_manifest(media, media_meta={
                "format_name": portrait["format_name"],
                "duration_seconds": portrait["duration_seconds"],
                "width": portrait["width"], "height": portrait["height"],
            })
            with patch.object(QUALITY, "_probe", return_value=portrait), \
                 patch.object(QUALITY, "_run_content_scan", side_effect=clean_scan):
                result = QUALITY.evaluate_asset(
                    media, expected_resolution="1080p", expected_aspect_ratio="16:9"
                )
            self.assertEqual(result["status"], "FAIL")
            self.assertIn("resolution_tier", result["failed_checks"])
            self.assertIn("aspect_ratio", result["failed_checks"])

    def test_media_parent_directory_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            real = root / "real"
            real.mkdir()
            media = real / "shot.mp4"
            media.write_bytes(b"test-bytes")
            write_manifest(media)
            alias = root / "alias"
            alias.symlink_to(real, target_is_directory=True)
            with self.assertRaisesRegex(QUALITY.AssetQualityError, "parent directory"):
                QUALITY.evaluate_asset(alias / "shot.mp4")

    def test_custom_manifest_must_share_pinned_media_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            media_dir = root / "media"
            other_dir = root / "other"
            media_dir.mkdir()
            other_dir.mkdir()
            media = media_dir / "shot.mp4"
            media.write_bytes(b"test-bytes")
            write_manifest(media)
            external = other_dir / "external.asset.json"
            external.write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(QUALITY.AssetQualityError, "same pinned directory"):
                QUALITY.evaluate_asset(media, manifest_path=external)

    def test_symlink_media_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            actual = root / "actual.mp4"
            actual.write_bytes(b"test-bytes")
            write_manifest(actual)
            link = root / "link.mp4"
            link.symlink_to(actual)
            with self.assertRaisesRegex(QUALITY.AssetQualityError, "without following symlinks"):
                QUALITY.evaluate_asset(link)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "ffmpeg and ffprobe are required for real-media quality integration")
class RealMediaQualityIntegrationTests(unittest.TestCase):
    def test_real_mp4_with_audio_passes_real_ffprobe_and_ffmpeg_scans(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "quality-test.mp4"
            subprocess.run([
                "ffmpeg", "-v", "error",
                "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=24:duration=2",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest", "-movflags", "+faststart",
                "-y", str(media),
            ], check=True, capture_output=True, timeout=45)
            fd = os.open(media, os.O_RDONLY)
            try:
                real_metadata = QUALITY._probe(fd, "ffprobe")
            finally:
                os.close(fd)
            write_manifest(media, media_meta=real_metadata)
            result = QUALITY.evaluate_asset(
                media, expected_duration=2, expected_width=320,
                expected_height=240, expected_fps=24, audio_policy="required",
            )
            self.assertEqual(result["status"], "PASS", result)
            self.assertEqual(result["media"]["audio_streams"], 1)
            self.assertEqual(result["media"]["width"], 320)
            self.assertEqual(result["media"]["height"], 240)


    def test_real_black_video_is_rejected_by_ffmpeg_blackdetect(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "black-with-audio.mp4"
            subprocess.run([
                "ffmpeg", "-v", "error",
                "-f", "lavfi", "-i", "color=c=black:s=320x240:r=24:d=2",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest", "-y", str(media),
            ], check=True, capture_output=True, timeout=45)
            fd = os.open(media, os.O_RDONLY)
            try:
                real_metadata = QUALITY._probe(fd, "ffprobe")
            finally:
                os.close(fd)
            write_manifest(media, media_meta=real_metadata)
            result = QUALITY.evaluate_asset(
                media, expected_duration=2, audio_policy="required",
                max_black_seconds=0.25,
            )
            self.assertEqual(result["status"], "FAIL", result)
            self.assertIn("black_frames", result["failed_checks"])
            black = next(item for item in result["findings"] if item["code"] == "black_frames")
            self.assertGreater(black["observed"], 1.0)

    def test_real_frozen_video_and_silent_audio_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "freeze-and-silence.mp4"
            subprocess.run([
                "ffmpeg", "-v", "error",
                "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=24:duration=1",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
                "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=1",
                "-filter_complex",
                "[0:v]tpad=stop_mode=clone:stop_duration=1[v];[1:a][2:a]concat=n=2:v=0:a=1[a]",
                "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest", "-y", str(media),
            ], check=True, capture_output=True, timeout=45)
            fd = os.open(media, os.O_RDONLY)
            try:
                real_metadata = QUALITY._probe(fd, "ffprobe")
            finally:
                os.close(fd)
            write_manifest(media, media_meta=real_metadata)
            result = QUALITY.evaluate_asset(
                media, expected_duration=2, audio_policy="required",
                max_freeze_seconds=0.25, max_silence_seconds=0.25,
            )
            self.assertEqual(result["status"], "FAIL", result)
            self.assertIn("frozen_frames", result["failed_checks"])
            self.assertIn("audio_silence", result["failed_checks"])
            freeze = next(item for item in result["findings"] if item["code"] == "frozen_frames")
            silence = next(item for item in result["findings"] if item["code"] == "audio_silence")
            self.assertGreater(freeze["observed"], 0.5)
            self.assertGreater(silence["observed"], 0.5)



class NonRegularFileOpenTests(unittest.TestCase):
    def test_quality_scan_rejects_fifo_media_without_blocking(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            os.mkfifo(media, 0o600)
            with self.assertRaisesRegex(QUALITY.AssetQualityError, "not a regular file"):
                QUALITY.evaluate_asset(media)

    def test_quality_scan_rejects_fifo_sidecar_without_blocking(self):
        with tempfile.TemporaryDirectory() as tmp:
            media = Path(tmp) / "shot.mp4"
            media.write_bytes(b"video")
            sidecar = Path(str(media) + ".asset.json")
            os.mkfifo(sidecar, 0o600)
            directory_fd = os.open(tmp, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
            try:
                with self.assertRaisesRegex(QUALITY.AssetQualityError, "regular file"):
                    QUALITY._load_manifest(directory_fd, sidecar.name)
            finally:
                os.close(directory_fd)


if __name__ == "__main__":
    unittest.main()
