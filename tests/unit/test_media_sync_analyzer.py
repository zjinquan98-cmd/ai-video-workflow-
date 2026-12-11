"""Unit tests for waveform onset measurement and sync offset evaluation."""
import json
import math
import tempfile
import unittest
import wave
from array import array
from pathlib import Path
from unittest.mock import patch

from tools.media_sync_analyzer import (
    MediaToolError, _fraction_seconds, _stream_timeline, analyze, detect_audio_onset, evaluate_marker, validate_m05_audio_artifact_pair, validate_marker_cue_sheet, validate_marker_sync_reference_set, validate_markers,
)
from tools.validate_artifact import semantic_errors, validate

BASE_MARKER = {
    "event_id": "VIS-001",
    "cue_id": "SFX-001",
    "visual_event_time_seconds": 1.0,
    "expected_offset_seconds": 0.0,
    "tolerance_ms": 40,
    "threshold_dbfs": -30.0,
    "min_duration_ms": 30,
    "search_before_ms": 300,
    "search_after_ms": 500,
}


def write_test_wav(path: Path, onset_seconds: float | None, duration: float = 2.0):
    sample_rate = 16000
    samples = array("h")
    for index in range(int(sample_rate * duration)):
        time_seconds = index / sample_rate
        amplitude = 0 if onset_seconds is None or time_seconds < onset_seconds else 12000
        samples.append(amplitude)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(samples.tobytes())


class MediaSyncAnalyzerTests(unittest.TestCase):

    def test_timestamp_tick_conversion_preserves_pts_dts_and_missing_duration_fallbacks(self):
        self.assertEqual(_fraction_seconds(90000, "1/90000"), 1.0)
        self.assertEqual(_fraction_seconds(48000, "1/48000"), 1.0)
        timeline = _stream_timeline(
            {"time_base": "1/48000", "start_pts": "0", "duration_ts": "96000", "duration": "N/A"},
            {"pts": "0", "dts": "-1024", "duration": "1024"},
        )
        self.assertEqual(timeline["first_packet_pts"], 0)
        self.assertEqual(timeline["first_packet_pts_seconds"], 0.0)
        self.assertEqual(timeline["first_packet_dts"], -1024)
        self.assertAlmostEqual(timeline["first_packet_dts_seconds"], -1024 / 48000, places=9)
        self.assertAlmostEqual(timeline["first_packet_duration_seconds"], 1024 / 48000, places=9)
        self.assertEqual(timeline["stream_duration_seconds"], 2.0)

    def test_waveform_onset_is_measured_from_pcm(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.wav"
            write_test_wav(path, 1.12)
            result = detect_audio_onset(path, BASE_MARKER)
        self.assertTrue(result["detected"])
        self.assertAlmostEqual(result["audio_onset_seconds"], 1.12, delta=0.011)



    def test_analyzer_fails_closed_when_stream_timeline_origin_is_unknown(self):
        with tempfile.TemporaryDirectory() as directory:
            video = Path(directory) / "placeholder.mp4"
            video.write_bytes(b"synthetic placeholder")
            media = {
                "timeline": {
                    "video": {"stream_start_time_seconds": None},
                    "audio": {"stream_start_time_seconds": 0.0},
                }
            }
            with patch("tools.media_sync_analyzer.probe_media", return_value=media):
                with self.assertRaisesRegex(MediaToolError, "cannot map extracted WAV samples"):
                    analyze(video, {"project_id": "p", "video_asset_id": "v", "markers": [BASE_MARKER]})

    def test_audio_origin_before_video_is_mapped_back_to_video_clock(self):
        marker = dict(BASE_MARKER)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.wav"
            write_test_wav(path, 1.25)
            detection = detect_audio_onset(path, marker, timeline_offset_seconds=-0.25)
        self.assertTrue(detection["detected"])
        self.assertAlmostEqual(detection["audio_onset_seconds"], 1.0, delta=0.011)

    def test_audio_lead_produces_negative_offset(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.wav"
            write_test_wav(path, 0.94)
            detection = detect_audio_onset(path, BASE_MARKER)
        result = evaluate_marker(BASE_MARKER, detection)
        self.assertEqual(result["status"], "FAIL")
        self.assertLess(result["measured_offset_seconds"], 0)

    def test_audio_following_within_tolerance_passes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.wav"
            write_test_wav(path, 1.02)
            detection = detect_audio_onset(path, BASE_MARKER)
        result = evaluate_marker(BASE_MARKER, detection)
        self.assertEqual(result["status"], "PASS")
        self.assertAlmostEqual(result["measured_offset_seconds"], 0.02, delta=0.011)

    def test_continuous_audio_before_search_window_is_not_misreported_as_onset(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.wav"
            write_test_wav(path, 0.0)
            detection = detect_audio_onset(path, BASE_MARKER)
        self.assertFalse(detection["detected"])
        self.assertIn("already exceeds threshold before search window", detection["reason"])

    def test_event_missing_from_search_window_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.wav"
            write_test_wav(path, None)
            detection = detect_audio_onset(path, BASE_MARKER)
        result = evaluate_marker(BASE_MARKER, detection)
        self.assertFalse(detection["detected"])
        self.assertEqual(result["status"], "FAIL")


    def test_measured_report_schema_and_semantics_accept_consistent_pass(self):
        report = {
            "report_version": "1.0.0",
            "project_id": "p1",
            "video_asset_id": "v1",
            "video_file_name": "render.mp4",
            "video_sha256": "a" * 64,
            "measurement_method": "ffmpeg_pcm_rms_threshold_onset_vs_frame_review_marker",
            "measured_at_utc": "2026-12-10T00:00:00+00:00",
            "media": {
                "tool_versions": {"ffmpeg": "ffmpeg test", "ffprobe": "ffprobe test"},
                "container_format": "mov,mp4", "audio_source_mode": "embedded_video_stream",
                "duration_seconds": 2.0,
                "video": {"codec": "h264", "width": 160, "height": 120, "frame_rate": "25/1", "time_base": "1/12800"},
                "audio": {"codec": "aac", "sample_rate_hz": 48000, "channel_count": 2, "time_base": "1/48000"},
                "timeline": {
                    "video": {"time_base":"1/12800","stream_start_pts":0,"stream_start_time_seconds":0.0,"first_packet_pts":0,"first_packet_pts_seconds":0.0,"first_packet_dts":-1024,"first_packet_dts_seconds":-0.08,"first_packet_duration_ts":512,"first_packet_duration_seconds":0.04,"stream_duration_ts":25600,"stream_duration_seconds":2.0},
                    "audio": {"time_base":"1/48000","stream_start_pts":0,"stream_start_time_seconds":0.0,"first_packet_pts":0,"first_packet_pts_seconds":0.0,"first_packet_dts":-1024,"first_packet_dts_seconds":-0.021333333,"first_packet_duration_ts":1024,"first_packet_duration_seconds":0.021333333,"stream_duration_ts":96000,"stream_duration_seconds":2.0},
                    "av_start_offset_seconds":0.0,"av_duration_delta_seconds":0.0,"audio_to_video_timeline_offset_seconds":0.0
                }
            },
            "analysis_parameters": {
                "extracted_sample_rate_hz": 16000,
                "analysis_window_ms": 10,
                "visual_timestamp_source": "reviewer_supplied_frame_review_markers",
                "limitations": ["visual timestamp is reviewer supplied"]
            },
            "status": "PASS", "event_count": 1, "pass_count": 1, "fail_count": 0,
            "results": [{
                "event_id": "e1", "cue_id": "c1",
                "visual_event_time_seconds": 1.0, "expected_offset_seconds": 0.0,
                "tolerance_ms": 50, "status": "PASS",
                "measured_offset_seconds": 0.01, "deviation_from_expected_ms": 10.0,
                "detection": {"detected": True, "audio_onset_seconds": 1.01,
                              "peak_window_dbfs": -18.0, "threshold_dbfs": -30.0,
                              "window_ms": 10, "sustained_windows": 3,
                              "audio_duration_seconds": 2.0}
            }]
        }

        self.assertEqual(validate("media_sync_report", report), [])
        negative_timeline_report = json.loads(json.dumps(report))
        negative_timeline_report["results"][0]["visual_event_time_seconds"] = 0.0
        negative_timeline_report["results"][0]["expected_offset_seconds"] = -0.1
        negative_timeline_report["results"][0]["measured_offset_seconds"] = -0.1
        negative_timeline_report["results"][0]["detection"]["audio_onset_seconds"] = -0.1
        self.assertEqual(validate("media_sync_report", negative_timeline_report), [])


    def test_report_cannot_claim_pass_when_event_counts_disagree(self):
        report = {
            "report_version": "1.0.0", "project_id": "p1", "video_asset_id": "v1",
            "video_file_name": "render.mp4",
            "measurement_method": "ffmpeg_pcm_rms_threshold_onset_vs_frame_review_marker",
            "measured_at_utc": "2026-12-10T00:00:00+00:00",
            "media": {"tool_versions":{"ffmpeg":"f","ffprobe":"p"},"container_format":"mp4","audio_source_mode":"embedded_video_stream",
                      "duration_seconds":2.0,
                      "video":{"codec":"h264","width":160,"height":120,"frame_rate":"25/1","time_base":"1/1"},
                      "audio":{"codec":"aac","sample_rate_hz":48000,"channel_count":2,"time_base":"1/1"},
                      "timeline":{"video":{"time_base":"1/1","stream_start_pts":0,"stream_start_time_seconds":0.0,"first_packet_pts":0,"first_packet_pts_seconds":0.0,"first_packet_dts":0,"first_packet_dts_seconds":0.0,"first_packet_duration_ts":1,"first_packet_duration_seconds":1.0,"stream_duration_ts":2,"stream_duration_seconds":2.0},
                                 "audio":{"time_base":"1/1","stream_start_pts":0,"stream_start_time_seconds":0.0,"first_packet_pts":0,"first_packet_pts_seconds":0.0,"first_packet_dts":0,"first_packet_dts_seconds":0.0,"first_packet_duration_ts":1,"first_packet_duration_seconds":1.0,"stream_duration_ts":2,"stream_duration_seconds":2.0},
                                 "av_start_offset_seconds":0.0,"av_duration_delta_seconds":0.0,"audio_to_video_timeline_offset_seconds":0.0}},
            "analysis_parameters":{"extracted_sample_rate_hz":16000,"analysis_window_ms":10,
                                   "visual_timestamp_source":"reviewer_supplied_frame_review_markers","limitations":[]},
            "status":"PASS","event_count":2,"pass_count":2,"fail_count":0,
            "results":[{
                "event_id":"e1","cue_id":"c1","visual_event_time_seconds":1.0,
                "expected_offset_seconds":0.0,"tolerance_ms":50,"status":"PASS",
                "measured_offset_seconds":0.0,"deviation_from_expected_ms":0.0,
                "detection":{"detected":True}
            }]
        }
        errors = semantic_errors("media_sync_report", report)
        self.assertTrue(any("event_count" in error for error in errors), errors)


    def _audio_cue_sheet(self, **overrides):
        cue = {
            "project_id": "p1", "scene_id": "sc01", "shot_id": "sh01",
            "cue_id": "SFX-001", "cue_type": "sound_effect", "source_ref": "asset-sfx-01",
            "timebase": {"unit": "milliseconds"}, "start_time": 1000, "end_time": 1400,
            "visual_event_id": "VIS-001",
            "synchronization": {
                "offset_convention": "audio_event_time - visual_event_time",
                "expected_relationship": "audio_follows",
                "expected_offset": 20,
                "tolerance": 40,
                "measurement_unit": "milliseconds"
            }
        }
        cue.update(overrides)
        return {"project_id": "p1", "cue_sheet_id": "cs01", "version": "1.0.0", "cues": [cue]}


    def test_audio_cue_sheet_identity_validation_does_not_require_optional_sync_object(self):
        cue_sheet = self._audio_cue_sheet()
        cue_sheet["cues"][0].pop("synchronization")
        result = validate_marker_cue_sheet(
            {"project_id": "p1", "video_asset_id": "v1", "markers": [BASE_MARKER]},
            cue_sheet,
        )
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["matched_marker_count"], 1)

    def test_m05_cue_sheet_handoff_converts_milliseconds_to_m06_seconds(self):
        marker = dict(BASE_MARKER, expected_offset_seconds=0.02, tolerance_ms=40)
        result = validate_marker_cue_sheet(
            {"project_id": "p1", "video_asset_id": "v1", "markers": [marker]},
            self._audio_cue_sheet(),
        )
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["cue_sheet_id"], "cs01")
        self.assertEqual(result["matched_marker_count"], 1)

    def test_m05_cue_sheet_handoff_converts_frames_using_declared_rate(self):
        cue = {
            "project_id": "p1", "scene_id": "sc01", "shot_id": "sh01",
            "cue_id": "SFX-001", "cue_type": "sound_effect", "source_ref": "asset-sfx-01",
            "timebase": {"unit": "frames", "frame_rate_fps": 25},
            "start_time": 25, "end_time": 35, "visual_event_id": "VIS-001",
            "synchronization": {
                "offset_convention": "audio_event_time - visual_event_time",
                "expected_relationship": "audio_leads", "expected_offset": -1,
                "tolerance": 1, "measurement_unit": "frames"
            }
        }
        marker = dict(BASE_MARKER, expected_offset_seconds=-0.04, tolerance_ms=40)
        result = validate_marker_cue_sheet(
            {"project_id": "p1", "video_asset_id": "v1", "markers": [marker]},
            {"project_id": "p1", "cue_sheet_id": "cs02", "version": "1.0.0", "cues": [cue]},
        )
        self.assertEqual(result["status"], "PASS")

    def test_m05_cue_sheet_handoff_rejects_project_cue_and_event_mismatches(self):
        marker = dict(BASE_MARKER, expected_offset_seconds=0.02, tolerance_ms=40)
        marker_payload = {"project_id": "p1", "video_asset_id": "v1", "markers": [marker]}
        with self.assertRaisesRegex(ValueError, "project_id"):
            validate_marker_cue_sheet(marker_payload, dict(self._audio_cue_sheet(), project_id="other"))
        unrelated_cue_sheet = self._audio_cue_sheet()
        unrelated_cue_sheet["cues"][0]["cue_id"] = "UNRELATED-CUE"
        with self.assertRaisesRegex(ValueError, "unknown audio cue_id"):
            validate_marker_cue_sheet(marker_payload, unrelated_cue_sheet)
        bad_event = self._audio_cue_sheet()
        bad_event["cues"][0]["visual_event_id"] = "VIS-OTHER"
        with self.assertRaisesRegex(ValueError, "visual_event_id"):
            validate_marker_cue_sheet(marker_payload, bad_event)

    def test_m05_cue_sheet_handoff_rejects_offset_and_tolerance_drift(self):
        marker_payload = {
            "project_id": "p1", "video_asset_id": "v1",
            "markers": [dict(BASE_MARKER, expected_offset_seconds=0.0, tolerance_ms=50)]
        }
        with self.assertRaisesRegex(ValueError, "expected_offset_seconds"):
            validate_marker_cue_sheet(marker_payload, self._audio_cue_sheet())
        marker_payload["markers"][0]["expected_offset_seconds"] = 0.02
        with self.assertRaisesRegex(ValueError, "tolerance_ms"):
            validate_marker_cue_sheet(marker_payload, self._audio_cue_sheet())


    def test_m05_sync_reference_set_handoff_maps_frame_offsets_and_visual_event_ids(self):
        reference = {
            "project_id": "p1", "scene_id": "sc01", "shot_id": "sh01",
            "cue_id": "SFX-001", "cue_type": "sound_effect", "source_ref": "asset-sfx-01",
            "timebase": {"unit": "frames", "frame_rate_fps": 25},
            "start_time": 25, "end_time": 35, "visual_event_id": "VIS-001",
            "synchronization": {
                "offset_convention": "audio_event_time - visual_event_time",
                "expected_relationship": "audio_leads", "expected_offset": -1,
                "tolerance": 1, "measurement_unit": "frames"
            }
        }
        marker = dict(BASE_MARKER, expected_offset_seconds=-0.04, tolerance_ms=40)
        result = validate_marker_sync_reference_set(
            {"project_id": "p1", "video_asset_id": "v1", "markers": [marker]},
            {"project_id": "p1", "reference_set_id": "refs01", "version": "1.0.0", "references": [reference]},
        )
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["reference_set_id"], "refs01")

    def test_m05_sync_reference_set_handoff_rejects_cue_event_and_offset_drift(self):
        reference = {
            "project_id": "p1", "scene_id": "sc01", "shot_id": "sh01",
            "cue_id": "SFX-001", "cue_type": "sound_effect", "source_ref": "asset-sfx-01",
            "timebase": {"unit": "milliseconds"}, "start_time": 1000, "end_time": 1400,
            "visual_event_id": "VIS-001",
            "synchronization": {
                "offset_convention": "audio_event_time - visual_event_time",
                "expected_relationship": "audio_follows", "expected_offset": 20,
                "tolerance": 40, "measurement_unit": "milliseconds"
            }
        }
        refs = {"project_id": "p1", "reference_set_id": "refs01", "version": "1.0.0", "references": [reference]}
        marker = dict(BASE_MARKER, expected_offset_seconds=0.02, tolerance_ms=40)
        marker_payload = {"project_id": "p1", "video_asset_id": "v1", "markers": [marker]}
        marker["event_id"] = "VIS-OTHER"
        with self.assertRaisesRegex(ValueError, "visual_event_id"):
            validate_marker_sync_reference_set(marker_payload, refs)
        marker["event_id"] = "VIS-001"
        marker["expected_offset_seconds"] = 0.03
        with self.assertRaisesRegex(ValueError, "expected_offset_seconds"):
            validate_marker_sync_reference_set(marker_payload, refs)


    def test_m05_cue_sheet_and_sync_reference_set_must_describe_same_cue_events(self):
        cue_sheet = self._audio_cue_sheet()
        reference = {
            "project_id": "p1", "scene_id": "sc01", "shot_id": "sh01",
            "cue_id": "SFX-001", "cue_type": "sound_effect", "source_ref": "asset-sfx-01",
            "timebase": {"unit": "milliseconds"}, "start_time": 1000, "end_time": 1400,
            "visual_event_id": "VIS-001",
            "synchronization": {
                "offset_convention": "audio_event_time - visual_event_time",
                "expected_relationship": "audio_follows", "expected_offset": 20,
                "tolerance": 40, "measurement_unit": "milliseconds"
            }
        }
        reference_set = {
            "project_id": "p1", "reference_set_id": "refs01",
            "version": "1.0.0", "references": [reference]
        }
        validate_m05_audio_artifact_pair(cue_sheet, reference_set)
        cue_sheet["cues"][0]["visual_event_id"] = "VIS-OTHER"
        with self.assertRaisesRegex(ValueError, "visual_event_id differs"):
            validate_m05_audio_artifact_pair(cue_sheet, reference_set)
        cue_sheet["cues"][0]["visual_event_id"] = "VIS-001"
        reference_set["references"][0]["cue_id"] = "OTHER-CUE"
        with self.assertRaisesRegex(ValueError, "cue IDs differ"):
            validate_m05_audio_artifact_pair(cue_sheet, reference_set)

    def test_marker_ids_must_be_unique(self):
        payload = {"project_id": "p1", "video_asset_id": "v1",
                   "markers": [BASE_MARKER, dict(BASE_MARKER)]}
        with self.assertRaisesRegex(ValueError, "unique"):
            validate_markers(payload)

    def test_invalid_threshold_is_rejected(self):
        marker = dict(BASE_MARKER, threshold_dbfs=2)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.wav"
            write_test_wav(path, 1.0)
            with self.assertRaisesRegex(ValueError, "threshold_dbfs"):
                validate_markers({"project_id":"p","video_asset_id":"v","markers":[marker]})

    def test_stereo_wav_is_rejected_as_noncanonical_input(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "stereo.wav"
            with wave.open(str(path), "wb") as wav:
                wav.setnchannels(2)
                wav.setsampwidth(2)
                wav.setframerate(16000)
                wav.writeframes(array("h", [0, 0] * 1000).tobytes())
            with self.assertRaisesRegex(MediaToolError, "mono 16-bit"):
                detect_audio_onset(path, BASE_MARKER)


if __name__ == "__main__":
    unittest.main()
