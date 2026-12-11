"""Cross-artifact M05 dialogue, voice, timing, cue and mix tests."""
from __future__ import annotations

import unittest

from tools.m05_bundle_validator import validate_m05_bundle


class M05BundleValidatorTests(unittest.TestCase):
    def setUp(self):
        self.dialogue_script = {
            "project_id": "p", "script_id": "script-1", "language": "zh-CN",
            "scenes": [{
                "scene_id": "scene-1", "sequence": 1, "setting_context": "Kitchen interior.",
                "beats": [{
                    "beat_id": "beat-1", "sequence": 1, "speaker_id": "character-1",
                    "delivery_intent": "A quiet greeting.", "text": "你好。",
                    "subtext": "The character is relieved.", "response_to_beat_ids": [],
                    "performance_notes": "Natural pace."
                }]
            }]
        }
        self.dialogue_script_ref = {"artifact_id": "script-1", "version": "1.0.0", "sha256": "a" * 64}
        self.voice_identity = {
            "project_id": "p", "spec_id": "voice-spec-1", "version": "1.0.0",
            "voices": [{
                "voice_id": "voice-1", "character_id": "character-1", "language": "zh-CN",
                "accent": "Standard Mandarin", "perceived_age": "Adult", "pitch_range": "Mid",
                "timbre": "Warm", "resonance": "Balanced", "articulation": "Clear",
                "speech_rhythm": "Measured", "emotional_baseline": "Calm",
                "pronunciation_rules": [], "consistency_anchors": ["Warm mid-register tone"],
                "avoidance_rules": [], "reference_basis": "Approved character voice brief."
            }]
        }
        self.timed_shots = {
            "project_id": "p", "sequence_id": "seq-1", "timebase": "seconds", "total_duration": 5,
            "shots": [{
                "shot_id": "shot-1", "sequence": 1, "start": 0, "end": 5,
                "narrative_purpose": "Establish the scene.", "starting_state": "Kitchen is quiet.",
                "ending_state": "Character speaks.", "audio_event_refs": ["cue-1"],
                "action_phases": [{
                    "phase_id": "phase-1", "start": 0, "end": 5,
                    "action": "Character enters and greets.", "actor_ids": ["character-1"],
                    "resulting_state": "Character stands by the table."
                }],
                "camera_timing": {"movement": "Static", "start": 0, "end": 5, "start_framing": "Wide", "end_framing": "Wide"}
            }]
        }
        self.dialogue_plan = {
            "project_id": "p", "plan_id": "dialogue-1", "version": "1.0.0",
            "language": "zh-CN", "timebase": {"unit": "seconds"},
            "source_dialogue_refs": [{
                "artifact_id": "script-1", "artifact_type": "dialogue_script",
                "version": "1.0.0", "sha256": "a" * 64
            }],
            "tracks": [{
                "track_id": "track-1", "track_type": "dialogue",
                "speaker_id": "character-1", "voice_id": "voice-1", "voice_profile_ref": "voice-spec-1",
                "lines": [{
                    "line_id": "line-1", "source_beat_id": "beat-1", "exact_text": "你好。",
                    "start": 0.5, "end": 1.2,
                    "delivery": {"intent": "Quiet greeting", "pace": "natural", "intensity": "soft"},
                    "is_nonverbal": False, "shot_ids": ["shot-1"]
                }]
            }],
            "duration": 5
        }
        self.audio_cues = [{
            "project_id": "p", "scene_id": "scene-1", "shot_id": "shot-1",
            "cue_id": "cue-1", "cue_type": "dialogue", "source_ref": "line-1",
            "speaker_id": "character-1", "dialogue_text": "你好。",
            "timebase": {"unit": "seconds"}, "start_time": 0.5, "end_time": 1.2,
            "visual_event_id": "phase-1"
        }]
        self.sync_references = [{
            "project_id": "p", "scene_id": "scene-1", "shot_id": "shot-1",
            "cue_id": "cue-1", "cue_type": "dialogue", "source_ref": "line-1",
            "timebase": {"unit": "seconds"}, "start_time": 0.5, "end_time": 1.2,
            "visual_event_id": "phase-1",
            "synchronization": {
                "offset_convention": "audio_event_time - visual_event_time",
                "expected_relationship": "simultaneous", "expected_offset": 0, "tolerance": 0.05
            }
        }]
        self.mix_spec = {
            "project_id": "p", "mix_spec_id": "mix-1", "version": "1.0.0",
            "timebase": "seconds",
            "stems": [{
                "stem_id": "dialogue-stem", "category": "dialogue", "source_asset_ids": ["audio-1"],
                "bus_id": "master", "gain_db": 0, "pan": 0, "mute_by_default": False
            }],
            "master_bus": {"bus_id": "master", "routing_stem_ids": ["dialogue-stem"], "processing": []},
            "delivery": {"container": "wav", "codec": "pcm_s24le", "sample_rate_hz": 48000, "bit_depth": 24, "channel_layout": "stereo"}
        }
        self.audio_assets = [{"asset_id": "audio-1", "version": "1.0.0", "sha256": "b" * 64}]

    def run_bundle(self):
        return validate_m05_bundle(
            self.dialogue_plan, self.dialogue_script, self.dialogue_script_ref,
            self.voice_identity, self.timed_shots, self.audio_cues,
            self.sync_references, self.mix_spec, self.audio_assets
        )

    def test_valid_m05_bundle_passes(self):
        self.assertEqual(self.run_bundle(), [])

    def test_catalogued_cue_sheet_and_sync_reference_objects_are_accepted(self):
        audio_cue_sheet = {
            "project_id": "p", "cue_sheet_id": "cue-sheet-1", "version": "1.0.0",
            "cues": self.audio_cues
        }
        sync_reference_set = {
            "project_id": "p", "reference_set_id": "sync-set-1", "version": "1.0.0",
            "references": self.sync_references
        }
        errors = validate_m05_bundle(
            self.dialogue_plan, self.dialogue_script, self.dialogue_script_ref,
            self.voice_identity, self.timed_shots, audio_cue_sheet,
            sync_reference_set, self.mix_spec, self.audio_assets
        )
        self.assertEqual(errors, [])

    def test_dialogue_must_match_approved_script_text_and_speaker(self):
        self.dialogue_plan["tracks"][0]["lines"][0]["exact_text"] = "再见。"
        self.assertTrue(any("differs from approved source beat" in error for error in self.run_bundle()))

    def test_voice_id_must_resolve_to_matching_character(self):
        self.dialogue_plan["tracks"][0]["voice_id"] = "unknown-voice"
        self.assertTrue(any("unknown voice_id" in error for error in self.run_bundle()))

    def test_cues_must_resolve_to_shots_and_dialogue_lines(self):
        self.audio_cues[0]["shot_id"] = "missing-shot"
        self.assertTrue(any("unknown timed shot" in error for error in self.run_bundle()))
        self.audio_cues[0]["shot_id"] = "shot-1"
        self.audio_cues[0]["source_ref"] = "missing-line"
        self.assertTrue(any("must identify a dialogue line_id" in error for error in self.run_bundle()))

    def test_dialogue_cue_must_cover_each_line_at_matching_time(self):
        self.audio_cues[0]["end_time"] = 1.4
        self.assertTrue(any("timing does not match" in error for error in self.run_bundle()))
        self.audio_cues[0]["end_time"] = 1.2
        self.audio_cues.clear()
        self.assertTrue(any("missing corresponding dialogue cues" in error for error in self.run_bundle()))

    def test_sync_reference_must_resolve_to_cue_and_timed_visual_event(self):
        self.sync_references[0]["visual_event_id"] = "missing-phase"
        self.assertTrue(any("does not resolve to a timed action phase" in error for error in self.run_bundle()))

    def test_sync_reference_must_match_source_audio_cue_identity_and_timing(self):
        self.sync_references[0]["shot_id"] = "other-shot"
        self.assertTrue(any("shot_id differs from its audio cue" in error for error in self.run_bundle()))
        self.sync_references[0]["shot_id"] = "shot-1"
        self.sync_references[0]["source_ref"] = "other-line"
        self.assertTrue(any("source_ref differs from its audio cue" in error for error in self.run_bundle()))
        self.sync_references[0]["source_ref"] = "line-1"
        self.sync_references[0]["start_time"] = 0.6
        self.assertTrue(any("timing differs from its audio cue" in error for error in self.run_bundle()))

    def test_sync_reference_may_use_equivalent_timebase_units(self):
        self.sync_references[0]["timebase"] = {"unit": "milliseconds"}
        self.sync_references[0]["start_time"] = 500
        self.sync_references[0]["end_time"] = 1200
        self.assertEqual(self.run_bundle(), [])

    def test_m05_design_cannot_claim_measured_sync(self):
        self.sync_references[0]["synchronization"]["measured_offset"] = 0
        self.sync_references[0]["synchronization"]["measurement_method"] = "waveform_analysis"
        self.sync_references[0]["synchronization"]["measurement_unit"] = "seconds"
        self.sync_references[0]["synchronization"]["verification_status"] = "PASS"
        self.assertTrue(any("cannot claim measured synchronization" in error for error in self.run_bundle()))

    def test_mix_stems_must_resolve_to_declared_audio_assets(self):
        self.mix_spec["stems"][0]["source_asset_ids"] = ["missing-audio"]
        self.assertTrue(any("references unknown audio asset" in error for error in self.run_bundle()))

    def test_all_m05_artifacts_must_share_project_identity(self):
        self.mix_spec["project_id"] = "other"
        self.assertTrue(any("share one project_id" in error for error in self.run_bundle()))


if __name__ == "__main__":
    unittest.main()
