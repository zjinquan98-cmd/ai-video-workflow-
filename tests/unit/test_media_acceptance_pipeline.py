import tempfile
import unittest
from pathlib import Path

from tools.media_acceptance_pipeline import (
    MediaAcceptancePipelineError,
    run_acceptance_pipeline,
)


class MediaAcceptancePipelineGuardTests(unittest.TestCase):
    def test_refuses_existing_output_directory_before_processing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            video = root / "video.mp4"
            timeline = root / "timeline.json"
            continuity = root / "continuity.json"
            output = root / "output"
            for path in (video, timeline, continuity):
                path.write_text("{}", encoding="utf-8")
            output.mkdir()
            with self.assertRaisesRegex(MediaAcceptancePipelineError, "already exists"):
                run_acceptance_pipeline(video, timeline, continuity, output, "asset-1")

    def test_refuses_symlink_video(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            target = root / "target.mp4"
            target.write_bytes(b"not a real video")
            video = root / "video.mp4"
            video.symlink_to(target)
            timeline = root / "timeline.json"
            continuity = root / "continuity.json"
            timeline.write_text("{}", encoding="utf-8")
            continuity.write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(MediaAcceptancePipelineError, "non-symlink"):
                run_acceptance_pipeline(video, timeline, continuity, root / "output", "asset-1")


if __name__ == "__main__":
    unittest.main()
