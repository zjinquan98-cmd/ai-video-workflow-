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


    def test_cross_shot_continuity_sequence_uses_its_schema(self):
        valid = {
            "project_id": "demo",
            "shot_order": ["SH01"],
            "states": [{"state_id": "state-1"}],
            "events": [],
        }
        self.assertEqual(validate("cross_shot_continuity_sequence", valid), [])
        invalid = {"project_id": "demo", "states": [], "events": []}
        self.assertTrue(validate("cross_shot_continuity_sequence", invalid))

    def test_shot_audio_context_uses_its_schema(self):
        valid = {
            "schema_version": "1.0.0",
            "project_id": "demo",
            "shots": [{"shot_id": "SH01", "audio_and_sync": "room tone", "cue_ids": []}],
        }
        self.assertEqual(validate("shot_audio_context", valid), [])
        invalid = {"schema_version": "1.0.0", "project_id": "demo", "shots": [{}]}
        self.assertTrue(validate("shot_audio_context", invalid))

    def test_shot_spatial_sequence_uses_its_schema(self):
        valid = {
            "project_id": "demo",
            "shot_order": ["SH01"],
            "shot_specs": [{"project_id": "demo", "scene_id": "SC01", "shot_id": "SH01"}],
            "shot_contexts": [{
                "shot_id": "SH01", "scene_id": "SC01",
                "axis_id": "AX01", "camera_side": "A",
            }],
        }
        self.assertEqual(validate("shot_spatial_sequence", valid), [])
        invalid = {"project_id": "demo", "shot_order": ["SH01"], "shot_specs": [], "shot_contexts": [{}]}
        self.assertTrue(validate("shot_spatial_sequence", invalid))


    def test_video_generation_requests_uses_manifest_schema(self):
        valid = {
            "schema_version": "1.0.0",
            "shots": [{
                "shot_id": "shot-001",
                "platform": "muse",
                "prompt": "A continuous handheld family video.",
                "continuity_context": {
                    "character_identity_and_state": "Same adult character throughout.",
                    "wardrobe_and_accessories": "Same gray shirt and dark trousers.",
                    "props_and_ownership": "White cup remains in the right hand.",
                    "spatial_blocking": "Moves from kitchen toward hallway.",
                    "camera_and_lens": "Handheld camera, fixed field of view.",
                    "lighting_and_exposure": "Warm kitchen light, darker hallway.",
                    "audio_and_sync": "Footsteps align with visible steps.",
                    "continuity_constraints": "No cuts or prop teleportation."
                }
            }]
        }
        self.assertEqual(validate("video_generation_requests", valid), [])
        invalid = {"schema_version": "1.0.0", "shots": [{"shot_id": "shot-001"}]}
        self.assertTrue(validate("video_generation_requests", invalid))


if __name__ == "__main__":
    unittest.main()
