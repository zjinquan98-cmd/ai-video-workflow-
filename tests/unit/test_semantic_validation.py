"""Executable schema and cross-field validation tests."""
import unittest

from tools.validate_artifact import validate


class SemanticValidationTests(unittest.TestCase):
    def test_valid_audio_sync_measurement_passes(self):
        payload = {
            "project_id": "demo",
            "scene_id": "S01",
            "shot_id": "SH01",
            "cue_id": "A01",
            "cue_type": "foley",
            "source_ref": "asset://audio/footstep.wav",
            "timebase": {"unit": "seconds"},
            "start_time": 1.0,
            "end_time": 1.3,
            "visual_event_id": "V01",
            "synchronization": {
                "offset_convention": "audio_event_time - visual_event_time",
                "expected_relationship": "simultaneous",
                "expected_offset": 0.0,
                "measured_offset": 0.02,
                "tolerance": 0.04,
                "measurement_unit": "seconds",
                "measurement_method": "waveform_analysis",
                "verification_status": "PASS",
            },
        }
        self.assertEqual(validate("audio_cue", payload), [])

    def test_audio_sync_outside_tolerance_fails(self):
        payload = {
            "project_id": "demo", "scene_id": "S01", "shot_id": "SH01",
            "cue_id": "A01", "cue_type": "foley", "source_ref": "asset://a.wav",
            "timebase": {"unit": "seconds"}, "start_time": 1, "end_time": 2,
            "synchronization": {
                "offset_convention": "audio_event_time - visual_event_time",
                "expected_relationship": "simultaneous", "expected_offset": 0,
                "measured_offset": 0.12, "tolerance": 0.04,
                "measurement_unit": "seconds", "measurement_method": "waveform_analysis",
                "verification_status": "PASS",
            },
        }
        errors = validate("audio_cue", payload)
        self.assertTrue(any("exceeds tolerance" in error for error in errors))


    def test_sync_report_converts_millisecond_expectations_to_seconds_timebase(self):
        payload = {
            "project_id": "demo", "report_id": "sync-1",
            "video_asset_id": "video-1", "audio_asset_id": "audio-1",
            "video_sha256": "a" * 64, "audio_sha256": "b" * 64,
            "timebase": {"unit": "seconds"},
            "measurement_method": "waveform_analysis",
            "overall_status": "FAIL",
            "results": [{
                "event_id": "VIS-1", "cue_id": "CUE-1", "description": "Door closes",
                "expected_relationship": "audio_follows", "expected_offset": 20,
                "tolerance": 40, "measurement_unit": "milliseconds",
                "verification_status": "FAIL", "evidence_refs": ["media-sync-report#results/0"],
                "visual_event_time": 1.0, "audio_event_time": 1.5,
                "measured_offset": 0.5, "measurement_method": "waveform_analysis"
            }]
        }
        self.assertEqual(validate("sync_report", payload), [])

        payload["results"][0]["verification_status"] = "PASS"
        errors = validate("sync_report", payload)
        self.assertTrue(any("cannot PASS outside its declared tolerance" in error for error in errors), errors)

    def test_sync_report_converts_frame_expectations_using_report_frame_rate(self):
        payload = {
            "project_id": "demo", "report_id": "sync-frames",
            "video_asset_id": "video-1", "audio_asset_id": "audio-1",
            "video_sha256": "a" * 64, "audio_sha256": "b" * 64,
            "timebase": {"unit": "seconds", "frame_rate_fps": 25},
            "measurement_method": "waveform_analysis", "overall_status": "FAIL",
            "results": [{
                "event_id": "VIS-1", "cue_id": "CUE-1", "description": "Door closes",
                "expected_relationship": "audio_follows", "expected_offset": 1,
                "tolerance": 1, "measurement_unit": "frames",
                "verification_status": "FAIL", "evidence_refs": ["media-sync-report#results/0"],
                "visual_event_time": 1.0, "audio_event_time": 1.09,
                "measured_offset": 0.09, "measurement_method": "waveform_analysis"
            }]
        }
        self.assertEqual(validate("sync_report", payload), [])

    def test_frame_based_audio_requires_frame_rate(self):
        payload = {
            "project_id": "demo", "scene_id": "S01", "shot_id": "SH01",
            "cue_id": "A01", "cue_type": "dialogue", "source_ref": "asset://voice.wav",
            "timebase": {"unit": "frames"}, "start_time": 10, "end_time": 20,
        }
        errors = validate("audio_cue", payload)
        self.assertTrue(any("frame_rate_fps" in error for error in errors))

    def test_pass_envelope_requires_evidence(self):
        payload = {
            "schema_version": "1.0.0", "project_id": "demo", "task_id": "task-1",
            "module_id": "M07", "status": "PASS", "contract_version": "1.0.0",
            "module_version": "0.1.0", "input_artifacts": [], "artifacts": [],
            "decisions": [], "warnings": [], "errors": [],
            "validation_results": [{
                "check_id": "CHK-1", "status": "PASS", "method": "STATIC",
                "summary": "static check passed",
            }],
        }
        errors = validate("module_envelope", payload)
        self.assertTrue(any("evidence_refs" in error for error in errors))

    def test_visual_review_report_status_must_match_category_precedence(self):
        categories = (
            "character_identity", "wardrobe", "prop_continuity", "screen_direction",
            "eyeline", "spatial_continuity", "lighting_continuity", "camera_continuity",
        )
        payload = {
            "report_version": "1.0.0",
            "project_id": "demo",
            "video_asset_id": "video-1",
            "video_sha256": "c" * 64,
            "reviewer_ref": "reviewer-1",
            "reviewed_at_utc": "2026-12-11T00:00:00Z",
            "generated_at_utc": "2026-12-11T00:00:01Z",
            "frame_manifest_sha256": "a" * 64,
            "review_input_sha256": "b" * 64,
            "sample_count": 1,
            "assessment_count": 1,
            "category_summary": {
                category: {
                    "PASS": 0, "FAIL": 0, "BLOCKED": 0, "NOT RUN": 1,
                    "NOT APPLICABLE": 0,
                }
                for category in categories
            },
            "failed_assessments": [],
            "status": "BLOCKED",
            "acceptance_boundary": "Reviewer-authored findings only.",
        }
        errors = validate("visual_review_report", payload)
        self.assertTrue(
            any("status must be NOT RUN" in error for error in errors),
            errors,
        )
        payload["status"] = "NOT RUN"
        self.assertEqual(validate("visual_review_report", payload), [])

    def test_timeline_rejects_non_positive_clip_ranges(self):
        payload = {
            "project_id": "demo", "timeline_id": "TL1", "timeline_version": "1",
            "timebase": {"unit": "seconds"},
            "tracks": [{
                "track_id": "V1", "track_type": "video",
                "clips": [{
                    "clip_id": "C1", "source_asset_id": "asset-1",
                    "source_asset_version": "1", "source_in": 3, "source_out": 2,
                    "timeline_start": 4, "timeline_end": 4,
                }],
            }],
        }
        errors = validate("edit_timeline", payload)
        self.assertTrue(any("source_out must be greater" in error for error in errors))
        self.assertTrue(any("timeline_end must be greater" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
