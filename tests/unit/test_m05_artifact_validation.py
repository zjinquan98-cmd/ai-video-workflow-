"""Domain validation tests for M05 dialogue-track and audio-mix artifacts."""
from __future__ import annotations

import unittest

from tools.validate_artifact import validate


class M05ArtifactValidationTests(unittest.TestCase):
    def dialogue(self):
        return {
            "project_id": "p", "plan_id": "dialogue-1", "version": "1.0.0",
            "language": "zh-CN", "timebase": {"unit": "seconds"},
            "source_dialogue_refs": [{
                "artifact_id": "script-1", "artifact_type": "dialogue_script",
                "version": "1.0.0", "sha256": "a" * 64
            }],
            "tracks": [{
                "track_id": "track-1", "track_type": "dialogue",
                "speaker_id": "character-1", "voice_id": "voice-1",
                "voice_profile_ref": "voice-profile-1",
                "lines": [{
                    "line_id": "line-1", "source_beat_id": "beat-1",
                    "exact_text": "你好。", "start": 0.5, "end": 1.2,
                    "delivery": {"intent": "A restrained greeting", "pace": "natural", "intensity": "conversational"},
                    "is_nonverbal": False, "shot_ids": ["shot-1"]
                }]
            }],
            "duration": 5
        }

    def mix(self):
        return {
            "project_id": "p", "mix_spec_id": "mix-1", "version": "1.0.0",
            "timebase": "seconds",
            "stems": [
                {"stem_id": "dialogue", "category": "dialogue", "source_asset_ids": ["asset-1"], "bus_id": "master", "gain_db": 0, "pan": 0, "mute_by_default": False},
                {"stem_id": "ambience", "category": "ambience", "source_asset_ids": ["asset-2"], "bus_id": "master", "gain_db": -12, "pan": 0, "mute_by_default": False}
            ],
            "master_bus": {"bus_id": "master", "routing_stem_ids": ["dialogue", "ambience"], "processing": []},
            "delivery": {"container": "wav", "codec": "pcm_s24le", "sample_rate_hz": 48000, "bit_depth": 24, "channel_layout": "stereo"}
        }

    def test_valid_dialogue_track_plan_passes(self):
        self.assertEqual(validate("dialogue_track_plan", self.dialogue()), [])

    def test_dialogue_plan_rejects_duplicate_line_ids_and_invalid_intervals(self):
        data = self.dialogue()
        duplicate = dict(data["tracks"][0]["lines"][0])
        duplicate["start"], duplicate["end"] = 1.5, 1.0
        data["tracks"][0]["lines"].append(duplicate)
        errors = validate("dialogue_track_plan", data)
        self.assertTrue(any("line_id values must be unique" in error for error in errors))
        self.assertTrue(any("end must be greater than start" in error for error in errors))

    def test_dialogue_plan_requires_integer_frame_boundaries_and_frame_rate(self):
        data = self.dialogue()
        data["timebase"] = {"unit": "frames"}
        data["tracks"][0]["lines"][0]["start"] = 0.5
        errors = validate("dialogue_track_plan", data)
        self.assertTrue(any("frame_rate_fps" in error for error in errors))
        data["timebase"]["frame_rate_fps"] = 24
        errors = validate("dialogue_track_plan", data)
        self.assertTrue(any("frame boundaries must be integers" in error for error in errors))

    def test_overlapping_dialogue_lines_require_shared_overlap_group(self):
        data = self.dialogue()
        second = dict(data["tracks"][0]["lines"][0])
        second.update({"line_id": "line-2", "start": 0.8, "end": 1.5})
        data["tracks"][0]["lines"].append(second)
        errors = validate("dialogue_track_plan", data)
        self.assertTrue(any("without a shared overlap_group" in error for error in errors))
        data["tracks"][0]["lines"][0]["overlap_group"] = "overlap-1"
        data["tracks"][0]["lines"][1]["overlap_group"] = "overlap-1"
        self.assertFalse(any("without a shared overlap_group" in error for error in validate("dialogue_track_plan", data)))

    def test_empty_dialogue_text_must_be_explicitly_nonverbal(self):
        data = self.dialogue()
        data["tracks"][0]["lines"][0]["exact_text"] = ""
        self.assertTrue(any("explicitly nonverbal" in error for error in validate("dialogue_track_plan", data)))

    def cue_sheet(self):
        return {
            "project_id": "p", "cue_sheet_id": "cues-1", "version": "1.0.0",
            "cues": [{
                "project_id": "p", "scene_id": "scene-1", "shot_id": "shot-1",
                "cue_id": "cue-1", "cue_type": "dialogue", "source_ref": "audio/dialogue.wav",
                "source_line_id": "line-1", "track_id": "track-1",
                "timebase": {"unit": "seconds"}, "start_time": 0.5, "end_time": 1.2
            }]
        }

    def sync_reference_set(self):
        cue = self.cue_sheet()["cues"][0]
        cue.pop("source_line_id")
        cue.pop("track_id")
        cue["visual_event_id"] = "event-1"
        cue["synchronization"] = {
            "offset_convention": "audio_event_time - visual_event_time",
            "expected_relationship": "simultaneous", "expected_offset": 0, "tolerance": 0.05
        }
        return {
            "project_id": "p", "reference_set_id": "sync-1", "version": "1.0.0",
            "references": [cue]
        }

    def test_audio_cue_sheet_has_collection_schema_and_unique_timed_cues(self):
        self.assertEqual(validate("audio_cue_sheet", self.cue_sheet()), [])
        data = self.cue_sheet()
        data["cues"].append(dict(data["cues"][0]))
        errors = validate("audio_cue_sheet", data)
        self.assertTrue(any("cue_id values must be unique" in error for error in errors))

    def test_sync_reference_set_has_dedicated_schema_and_unique_event_ids(self):
        self.assertEqual(validate("sync_reference_set", self.sync_reference_set()), [])
        data = self.sync_reference_set()
        duplicate = dict(data["references"][0])
        duplicate["cue_id"] = "cue-2"
        data["references"].append(duplicate)
        self.assertTrue(any("visual_event_id values must be unique" in error for error in validate("sync_reference_set", data)))

    def test_valid_audio_mix_spec_passes(self):
        self.assertEqual(validate("audio_mix_spec", self.mix()), [])

    def test_mix_rejects_duplicate_stems_and_incomplete_master_routing(self):
        data = self.mix()
        data["stems"].append(dict(data["stems"][0]))
        data["stems"][2]["stem_id"] = "dialogue"
        data["master_bus"]["routing_stem_ids"] = ["dialogue"]
        errors = validate("audio_mix_spec", data)
        self.assertTrue(any("stem_id values must be unique" in error for error in errors))
        self.assertTrue(any("routing_stem_ids must include every declared stem" in error for error in errors))

    def test_mix_rejects_frame_timebase_without_rate_and_invalid_pan(self):
        data = self.mix()
        data["timebase"] = "frames"
        data["stems"][0]["pan"] = 1.5
        errors = validate("audio_mix_spec", data)
        self.assertTrue(any("frame_rate_fps" in error for error in errors))
        self.assertTrue(any("pan" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
