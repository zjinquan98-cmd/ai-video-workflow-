"""Cross-artifact integration tests for the M05→M06 handoff."""
from __future__ import annotations

import unittest

from tools.validate_m05_m06_handoff import validate_handoff


class M05M06HandoffTests(unittest.TestCase):
    def bundle(self):
        return {
            "dialogue_track_plan": {
                "project_id": "p", "duration": 5, "timebase": {"unit": "seconds"},
                "tracks": [{"track_id": "dialogue-1", "lines": [{"line_id": "line-1", "start": 1, "end": 2}]}]
            },
            "audio_cue_sheet": {
                "project_id": "p", "cues": [{
                    "cue_id": "cue-1", "cue_type": "dialogue", "source_line_id": "line-1",
                    "timebase": {"unit": "seconds"}, "start_time": 1, "end_time": 2
                }]
            },
            "sync_reference_set": {
                "project_id": "p", "reference_set_id": "sync-1", "version": "1.0.0",
                "references": [{
                    "project_id": "p", "scene_id": "scene-1", "shot_id": "shot-1",
                    "cue_id": "cue-1", "cue_type": "dialogue", "source_ref": "line-1",
                    "timebase": {"unit": "seconds"}, "start_time": 1, "end_time": 2,
                    "visual_event_id": "event-1",
                    "synchronization": {
                        "offset_convention": "audio_event_time - visual_event_time",
                        "expected_relationship": "simultaneous", "expected_offset": 0, "tolerance": 0.05
                    }
                }]
            },
            "audio_mix_spec": {
                "project_id": "p", "stems": [{"stem_id": "dialogue", "source_asset_ids": ["audio-1"]}]
            },
            "edit_decision_list": {
                "project_id": "p", "timebase": {"unit": "seconds"},
                "source_asset_refs": [
                    {"asset_id": "video-1", "asset_type": "video_clip", "version": "1.0.0"},
                    {"asset_id": "audio-1", "asset_type": "audio_asset", "version": "1.0.0"}
                ]
            },
            "edit_timeline": {
                "project_id": "p", "timebase": {"unit": "seconds"},
                "tracks": [
                    {"track_id": "video-1", "clips": [{
                        "source_asset_id": "video-1", "source_asset_version": "1.0.0",
                        "audio_cue_refs": [], "sync_event_refs": ["event-1"]
                    }]},
                    {"track_id": "dialogue", "clips": [{
                        "source_asset_id": "audio-1", "source_asset_version": "1.0.0",
                        "audio_cue_refs": ["cue-1"], "sync_event_refs": []
                    }]}
                ]
            },
            "sync_report": {
                "project_id": "p", "timebase": {"unit": "seconds"},
                "results": [{"event_id": "event-1", "cue_id": "cue-1"}]
            }
        }

    def test_valid_cross_module_handoff_passes(self):
        self.assertEqual(validate_handoff(self.bundle()), [])


    def test_requires_m05_sync_events_and_cues_to_be_bound_into_edit_timeline(self):
        data = self.bundle()
        data["edit_timeline"]["tracks"][0]["clips"][0]["sync_event_refs"] = []
        errors = validate_handoff(data)
        self.assertTrue(any("missing M05 sync event reference" in error for error in errors), errors)

        data = self.bundle()
        data["edit_timeline"]["tracks"][1]["clips"][0]["audio_cue_refs"] = []
        errors = validate_handoff(data)
        self.assertTrue(any("missing M05 audio cue reference" in error for error in errors), errors)

    def test_rejects_unresolved_cue_and_sync_references(self):
        data = self.bundle()
        data["edit_timeline"]["tracks"][1]["clips"][0]["audio_cue_refs"] = ["missing-cue"]
        data["edit_timeline"]["tracks"][0]["clips"][0]["sync_event_refs"] = ["missing-event"]
        errors = validate_handoff(data)
        self.assertTrue(any("unknown audio cue" in error for error in errors))
        self.assertTrue(any("unknown sync event" in error for error in errors))

    def test_rejects_mix_asset_missing_from_edl_and_timeline_version_drift(self):
        data = self.bundle()
        data["audio_mix_spec"]["stems"][0]["source_asset_ids"] = ["missing-audio"]
        data["edit_timeline"]["tracks"][1]["clips"][0]["source_asset_version"] = "2.0.0"
        errors = validate_handoff(data)
        self.assertTrue(any("absent from EDL" in error for error in errors))
        self.assertTrue(any("source asset/version is not declared" in error for error in errors))

    def test_rejects_sync_report_pair_drift_and_project_mismatch(self):
        data = self.bundle()
        data["sync_report"]["results"][0]["event_id"] = "invented-event"
        data["edit_timeline"]["project_id"] = "other-project"
        errors = validate_handoff(data)
        self.assertTrue(any("not declared by sync_reference_set" in error for error in errors))
        self.assertTrue(any("missing sync_reference_set event/cue pair" in error for error in errors))
        self.assertTrue(any("project_id must match" in error for error in errors))

    def test_rejects_missing_dialogue_cue_and_unknown_marker_cue(self):
        data = self.bundle()
        data["audio_cue_sheet"]["cues"] = []
        data["sync_reference_set"]["references"][0]["cue_id"] = "missing-cue"
        errors = validate_handoff(data)
        self.assertTrue(any("has no dialogue cue" in error for error in errors))
        self.assertTrue(any("references unknown audio cue" in error for error in errors))

    def test_rejects_dialogue_line_outside_declared_duration(self):
        data = self.bundle()
        data["dialogue_track_plan"]["tracks"][0]["lines"][0]["end"] = 6
        self.assertTrue(any("exceeds plan duration" in error for error in validate_handoff(data)))


if __name__ == "__main__":
    unittest.main()
