"""Domain validation tests for M06 edit decisions, synchronization and export manifests."""
from __future__ import annotations

import unittest

from tools.validate_artifact import validate


class M06ArtifactValidationTests(unittest.TestCase):
    def edl(self):
        return {
            "project_id": "p", "edl_id": "edl-1", "version": "1.0.0",
            "timebase": {"unit": "seconds"}, "total_duration": 5,
            "source_asset_refs": [{
                "asset_id": "clip-asset-1", "asset_type": "video_clip",
                "version": "1.0.0", "sha256": "a" * 64
            }],
            "continuity_sequence_ref": "continuity-seq-1",
            "decisions": [{
                "decision_id": "decision-1", "sequence": 1, "clip_id": "clip-1",
                "source_asset_id": "clip-asset-1", "source_asset_version": "1.0.0",
                "scene_id": "scene-1", "shot_id": "shot-1", "track_id": "video-main",
                "source_in": 0, "source_out": 5, "timeline_start": 0, "timeline_end": 5,
                "narrative_purpose": "Establish the location.",
                "audio_behavior": "carry",
                "transition_in": {"type": "cut", "duration": 0},
                "transition_out": {"type": "cut", "duration": 0},
                "continuity_review_status": "PASS"
            }]
        }

    def sync(self):
        return {
            "project_id": "p", "report_id": "sync-1", "video_asset_id": "video-1",
            "audio_asset_id": "audio-1", "video_sha256": "b" * 64, "audio_sha256": "c" * 64,
            "timebase": {"unit": "seconds"}, "measurement_method": "waveform_analysis",
            "results": [{
                "event_id": "event-1", "cue_id": "cue-1", "description": "Door closes.",
                "visual_event_time": 1.0, "audio_event_time": 1.02,
                "expected_relationship": "simultaneous", "expected_offset": 0,
                "measured_offset": 0.02, "tolerance": 0.05, "measurement_unit": "seconds",
                "measurement_method": "waveform_analysis", "verification_status": "PASS",
                "evidence_refs": ["evidence/frame-1", "evidence/waveform-1"]
            }],
            "overall_status": "PASS"
        }

    def export(self):
        return {
            "project_id": "p", "manifest_id": "export-1", "version": "1.0.0",
            "export_status": "PASS", "export_job_id": "job-1", "exported_at": "2026-12-11T02:00:00Z",
            "source_asset_refs": [{
                "asset_id": "timeline-1", "asset_type": "edit_timeline",
                "version": "1.0.0", "sha256": "d" * 64
            }],
            "requested_profile": {
                "container": "mp4", "video_codec": "h264", "audio_codec": "aac",
                "resolution": "1920x1080", "frame_rate_fps": 24,
                "audio_sample_rate_hz": 48000, "channel_layout": "stereo",
                "target_duration_seconds": 5
            },
            "actual_output": {
                "file_name": "final.mp4", "content_ref": "exports/final.mp4", "sha256": "e" * 64,
                "file_size_bytes": 1000000, "container": "mp4", "video_codec": "h264", "audio_codec": "aac",
                "width": 1920, "height": 1080, "frame_rate_fps": 24,
                "duration_seconds": 5, "frame_count": 120,
                "audio_sample_rate_hz": 48000, "channel_layout": "stereo"
            },
            "validation_evidence_refs": ["evidence/ffprobe.json", "evidence/hash.txt"]
        }

    def test_valid_edit_decision_list_passes(self):
        self.assertEqual(validate("edit_decision_list", self.edl()), [])

    def test_edl_rejects_undeclared_source_and_invalid_timeline(self):
        data = self.edl()
        data["decisions"][0]["source_asset_id"] = "missing-asset"
        data["decisions"][0]["timeline_end"] = 6
        errors = validate("edit_decision_list", data)
        self.assertTrue(any("undeclared source_asset_id" in error for error in errors))
        self.assertTrue(any("exceeds total_duration" in error for error in errors))

    def test_edl_rejects_duplicate_sequence_and_source_version_mismatch(self):
        data = self.edl()
        second = dict(data["decisions"][0])
        second.update({"decision_id": "decision-2", "clip_id": "clip-2", "sequence": 1, "source_asset_version": "2.0.0"})
        data["decisions"].append(second)
        errors = validate("edit_decision_list", data)
        self.assertTrue(any("sequence values" in error for error in errors))
        self.assertTrue(any("source asset version does not match" in error for error in errors))

    def test_valid_measured_sync_report_passes(self):
        self.assertEqual(validate("sync_report", self.sync()), [])

    def test_sync_report_rejects_false_pass_and_inconsistent_offset(self):
        data = self.sync()
        data["results"][0]["measured_offset"] = 0.5
        errors = validate("sync_report", data)
        self.assertTrue(any("must equal audio_event_time - visual_event_time" in error for error in errors))
        self.assertTrue(any("cannot PASS outside its declared tolerance" in error for error in errors))

    def test_pass_sync_result_requires_actual_measurements_and_valid_offset_sign(self):
        data = self.sync()
        item = data["results"][0]
        item.pop("measured_offset")
        self.assertTrue(any("requires visual_event_time" in error for error in validate("sync_report", data)))
        item["measured_offset"] = 0.02
        item["expected_relationship"] = "audio_leads"
        item["expected_offset"] = 0.02
        self.assertTrue(any("audio_leads requires a negative" in error for error in validate("sync_report", data)))

    def test_blocked_sync_result_does_not_fabricate_measurement(self):
        data = self.sync()
        item = data["results"][0]
        for key in ("visual_event_time", "audio_event_time", "measured_offset", "measurement_method"):
            item.pop(key)
        item["verification_status"] = "BLOCKED"
        item["evidence_refs"] = []
        data["overall_status"] = "BLOCKED"
        self.assertEqual(validate("sync_report", data), [])

    def test_valid_export_manifest_matches_actual_output_to_requested_profile(self):
        self.assertEqual(validate("export_manifest", self.export()), [])

    def test_export_manifest_rejects_actual_output_mismatch(self):
        data = self.export()
        data["actual_output"]["width"] = 1280
        errors = validate("export_manifest", data)
        self.assertTrue(any("dimensions do not match" in error for error in errors))

    def test_pass_export_requires_actual_output_and_evidence(self):
        data = self.export()
        data.pop("actual_output")
        data["validation_evidence_refs"] = []
        errors = validate("export_manifest", data)
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()
