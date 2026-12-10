"""Unit tests for waveform onset measurement and sync offset evaluation."""
import json
import math
import tempfile
import unittest
import wave
from array import array
from pathlib import Path

from tools.media_sync_analyzer import (
    MediaToolError, detect_audio_onset, evaluate_marker, validate_markers,
)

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
    def test_waveform_onset_is_measured_from_pcm(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.wav"
            write_test_wav(path, 1.12)
            result = detect_audio_onset(path, BASE_MARKER)
        self.assertTrue(result["detected"])
        self.assertAlmostEqual(result["audio_onset_seconds"], 1.12, delta=0.011)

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

    def test_event_missing_from_search_window_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.wav"
            write_test_wav(path, None)
            detection = detect_audio_onset(path, BASE_MARKER)
        result = evaluate_marker(BASE_MARKER, detection)
        self.assertFalse(detection["detected"])
        self.assertEqual(result["status"], "FAIL")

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
