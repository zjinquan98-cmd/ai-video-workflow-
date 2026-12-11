"""FFmpeg integration tests for aligned clip-prefix similarity detection."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg/ffprobe not installed")
class ClipPrefixSimilarityIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.long_clip = self.directory / "long.mp4"
        self.short_clip = self.directory / "short.mp4"
        self.different_clip = self.directory / "different.mp4"

        base = subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24:duration=8",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(self.long_clip),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(base.returncode, 0, base.stderr)
        prefix = subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-i", str(self.long_clip), "-t", "4",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18",
            "-pix_fmt", "yuv420p", str(self.short_clip),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(prefix.returncode, 0, prefix.stderr)
        different = subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=c=red:size=320x180:rate=24:duration=4",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(self.different_clip),
        ], cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(different.returncode, 0, different.stderr)

    def tearDown(self):
        self.temp.cleanup()

    def run_analyzer(self, a, b, output, *extra):
        return subprocess.run([
            sys.executable, "-m", "tools.clip_prefix_similarity",
            "--clip-a", str(a), "--clip-b", str(b),
            "--output", str(output), *extra,
        ], cwd=ROOT, capture_output=True, text=True, check=False)

    def test_same_opening_prefix_is_flagged_for_review_and_hash_bound(self):
        output = self.directory / "similarity.json"
        result = self.run_analyzer(self.short_clip, self.long_clip, output)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "REVIEW_REQUIRED")
        self.assertGreater(report["mean_ssim"], 0.99)
        self.assertGreater(report["frame_count"], 0)
        self.assertEqual(len(report["clip_a"]["sha256"]), 64)
        self.assertEqual(len(report["clip_b"]["sha256"]), 64)

    def test_different_opening_content_passes(self):
        output = self.directory / "different.json"
        result = self.run_analyzer(self.short_clip, self.different_clip, output)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(report["status"], "PASS")
        self.assertLess(report["mean_ssim"], 0.99)

    def test_comparison_window_cannot_exceed_shorter_clip(self):
        output = self.directory / "invalid.json"
        result = self.run_analyzer(
            self.short_clip, self.long_clip, output, "--window-seconds", "7"
        )
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("window_seconds", result.stdout)
        self.assertFalse(output.exists())
