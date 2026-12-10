"""Tests for FFmpeg technical media QC diagnostic parsing."""
import unittest
from tools.media_qc_analyzer import parse_ffmpeg_diagnostics


SAMPLE_LOG = """
[blackdetect] black_start:0 black_end:1.000000 black_duration:1.000000
[freezedetect] lavfi.freezedetect.freeze_start: 0
[freezedetect] lavfi.freezedetect.freeze_duration: 1.000000
[freezedetect] lavfi.freezedetect.freeze_end: 1.000000
[silencedetect] silence_start: 0
[silencedetect] silence_end: 1.000000 | silence_duration: 1.000000
[volumedetect] mean_volume: -22.4 dB
[volumedetect] max_volume: -3.1 dB
"""


class MediaQCDiagnosticTests(unittest.TestCase):
    def test_parses_black_freeze_silence_and_audio_levels(self):
        result = parse_ffmpeg_diagnostics(SAMPLE_LOG)
        self.assertEqual(result["black_segments"][0]["duration_seconds"], 1.0)
        self.assertEqual(result["freeze_segments"][0]["end_seconds"], 1.0)
        self.assertEqual(result["silence_segments"][0]["duration_seconds"], 1.0)
        self.assertEqual(result["audio_levels"]["mean_volume_db"], -22.4)
        self.assertEqual(result["audio_levels"]["sample_peak_db"], -3.1)

    def test_empty_log_returns_empty_findings_and_unknown_levels(self):
        result = parse_ffmpeg_diagnostics("")
        self.assertEqual(result["black_segments"], [])
        self.assertEqual(result["freeze_segments"], [])
        self.assertEqual(result["silence_segments"], [])
        self.assertIsNone(result["audio_levels"]["mean_volume_db"])
        self.assertIsNone(result["audio_levels"]["sample_peak_db"])


if __name__ == "__main__":
    unittest.main()
