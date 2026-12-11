"""Cross-artifact M06 EDL, timeline, continuity, sync and export tests."""
from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from tools.m06_bundle_validator import validate_m06_bundle


class M06BundleValidatorTests(unittest.TestCase):
    def setUp(self):
        self.edl = {
            "project_id": "p", "edl_id": "edl-1", "version": "1.0.0",
            "timebase": {"unit": "seconds"}, "total_duration": 5,
            "source_asset_refs": [{"asset_id": "source-1", "asset_type": "video_clip", "version": "1.0.0", "sha256": "a" * 64}],
            "continuity_sequence_ref": "continuity-sequence-ref-1",
            "decisions": [{
                "decision_id": "decision-1", "sequence": 1, "clip_id": "clip-1",
                "source_asset_id": "source-1", "source_asset_version": "1.0.0",
                "scene_id": "scene-1", "shot_id": "shot-1", "track_id": "video-main",
                "source_in": 0, "source_out": 5, "timeline_start": 0, "timeline_end": 5,
                "narrative_purpose": "Establish the scene.", "audio_behavior": "carry",
                "transition_in": {"type": "cut", "duration": 0},
                "transition_out": {"type": "cut", "duration": 0},
                "continuity_review_status": "PASS"
            }]
        }
        self.edit_timeline = {
            "project_id": "p", "timeline_id": "timeline-1", "timeline_version": "1.0.0",
            "timebase": {"unit": "seconds"},
            "tracks": [{
                "track_id": "video-main", "track_type": "video",
                "clips": [{
                    "clip_id": "clip-1", "source_asset_id": "source-1", "source_asset_version": "1.0.0",
                    "source_in": 0, "source_out": 5, "timeline_start": 0, "timeline_end": 5,
                    "sync_event_refs": ["event-1"],
                    "transition_in": "cut", "transition_out": "cut", "continuity_review_status": "PASS"
                }]
            }]
        }
        self.continuity = {
            "project_id": "p", "shot_order": ["shot-1"], "states": [{"state_id": "state-1"}], "events": []
        }
        self.video_asset = {
            "project_id": "p", "asset_id": "video-1", "version": "1.0.0",
            "sha256": "b" * 64, "content_ref": "exports/final.mp4"
        }
        self.audio_asset = {
            "project_id": "p", "asset_id": "audio-1", "version": "1.0.0",
            "sha256": "c" * 64, "content_ref": "exports/final.wav"
        }
        self.sync_report = {
            "project_id": "p", "report_id": "sync-1",
            "video_asset_id": "video-1", "audio_asset_id": "audio-1",
            "video_sha256": "b" * 64, "audio_sha256": "c" * 64,
            "timebase": {"unit": "seconds"}, "measurement_method": "waveform_analysis",
            "results": [{
                "event_id": "event-1", "description": "Door closes.",
                "visual_event_time": 1.0, "audio_event_time": 1.02,
                "expected_relationship": "simultaneous", "expected_offset": 0,
                "measured_offset": 0.02, "tolerance": 0.05, "measurement_unit": "seconds",
                "measurement_method": "waveform_analysis", "verification_status": "PASS",
                "evidence_refs": ["sync/frame.png", "sync/waveform.png"]
            }],
            "overall_status": "PASS"
        }
        self.export_manifest = {
            "project_id": "p", "manifest_id": "export-1", "version": "1.0.0",
            "export_status": "PASS", "export_job_id": "job-1", "exported_at": "2026-12-11T02:00:00Z",
            "source_asset_refs": [{"asset_id": "source-1", "asset_type": "video_clip", "version": "1.0.0", "sha256": "a" * 64}],
            "requested_profile": {
                "container": "mp4", "video_codec": "h264", "audio_codec": "aac",
                "resolution": "1920x1080", "frame_rate_fps": 24,
                "audio_sample_rate_hz": 48000, "channel_layout": "stereo"
            },
            "actual_output": {
                "file_name": "final.mp4", "content_ref": "exports/final.mp4", "sha256": "b" * 64,
                "file_size_bytes": 1000000, "container": "mp4", "video_codec": "h264", "audio_codec": "aac",
                "width": 1920, "height": 1080, "frame_rate_fps": 24,
                "duration_seconds": 5, "frame_count": 120,
                "audio_sample_rate_hz": 48000, "channel_layout": "stereo"
            },
            "validation_evidence_refs": ["export/ffprobe.json"]
        }


    def add_m05_audio_timeline_clip(self):
        self.edl["decisions"].append({
            "decision_id": "decision-audio-1", "sequence": 2, "clip_id": "audio-clip-1",
            "source_asset_id": "source-audio-1", "source_asset_version": "1.0.0",
            "scene_id": "scene-1", "shot_id": "shot-1", "track_id": "dialogue-main",
            "source_in": 0, "source_out": 5, "timeline_start": 0, "timeline_end": 5,
            "narrative_purpose": "Place the synchronized dialogue cue.",
            "audio_behavior": "carry",
            "transition_in": {"type": "cut", "duration": 0},
            "transition_out": {"type": "cut", "duration": 0},
            "continuity_review_status": "PASS",
        })
        self.edit_timeline["tracks"].append({
            "track_id": "dialogue-main", "track_type": "dialogue",
            "clips": [{
                "clip_id": "audio-clip-1", "source_asset_id": "source-audio-1",
                "source_asset_version": "1.0.0", "source_in": 0, "source_out": 5,
                "timeline_start": 0, "timeline_end": 5,
                "audio_cue_refs": ["cue-1"], "sync_event_refs": [],
            }],
        })

    def run_bundle(self, root=None, **kwargs):
        return validate_m06_bundle(
            self.edl, self.edit_timeline, self.continuity,
            self.sync_report, self.export_manifest,
            self.video_asset, self.audio_asset, root, **kwargs
        )

    def test_valid_m06_bundle_passes(self):
        self.assertEqual(self.run_bundle(), [])

    def test_edl_and_timeline_clip_positions_must_match(self):
        self.edit_timeline["tracks"][0]["clips"][0]["timeline_start"] = 1
        self.assertTrue(any("timeline_start differs" in error for error in self.run_bundle()))

    def test_edl_shot_order_must_match_approved_continuity(self):
        self.continuity["shot_order"] = ["shot-2"]
        self.assertTrue(any("must match the approved continuity_sequence.shot_order" in error for error in self.run_bundle()))

    def test_sync_report_must_identify_exact_actual_media_hashes(self):
        self.sync_report["video_sha256"] = "f" * 64
        self.assertTrue(any("video_sha256 does not match" in error for error in self.run_bundle()))

    def test_export_manifest_must_identify_actual_video_bytes(self):
        self.export_manifest["actual_output"]["sha256"] = "f" * 64
        self.assertTrue(any("actual_output SHA-256 does not match" in error for error in self.run_bundle()))

    def test_edl_must_reference_the_exact_supplied_continuity_artifact(self):
        errors = validate_m06_bundle(
            self.edl, self.edit_timeline, self.continuity, self.sync_report,
            self.export_manifest, self.video_asset, self.audio_asset,
            continuity_sequence_artifact_id="different-continuity-artifact"
        )
        self.assertTrue(any("does not identify the supplied approved continuity sequence" in error for error in errors))


    def test_sync_event_must_resolve_to_video_clip_and_fall_inside_its_timeline_range(self):
        self.sync_report["results"][0]["visual_event_time"] = 6.0
        self.sync_report["results"][0]["audio_event_time"] = 6.02
        errors = self.run_bundle()
        self.assertTrue(any("falls outside its M04 video clip interval" in error for error in errors), errors)

        self.sync_report["results"][0]["visual_event_time"] = 1.0
        self.sync_report["results"][0]["audio_event_time"] = 1.02
        self.edit_timeline["tracks"][0]["clips"][0]["sync_event_refs"] = []
        errors = self.run_bundle()
        self.assertTrue(any("must resolve to exactly one M04 video timeline clip" in error for error in errors), errors)

    def test_sync_event_time_is_compared_across_distinct_frame_and_seconds_timebases(self):
        self.edit_timeline["timebase"] = {"unit": "frames", "frame_rate_fps": 25}
        self.edit_timeline["tracks"][0]["clips"][0]["timeline_start"] = 0
        self.edit_timeline["tracks"][0]["clips"][0]["timeline_end"] = 125
        self.edit_timeline["tracks"][0]["clips"][0]["source_out"] = 125
        self.sync_report["results"][0]["visual_event_time"] = 1.0
        self.assertEqual(self.run_bundle(), [])

    def test_pass_sync_report_requires_every_event_measured_within_tolerance(self):
        self.sync_report["results"][0]["measured_offset"] = 0.2
        self.sync_report["results"][0]["audio_event_time"] = 1.2
        self.assertTrue(any("cannot PASS outside its declared tolerance" in error for error in self.run_bundle()))
        self.sync_report["results"][0]["measured_offset"] = 0.02
        self.sync_report["results"][0]["audio_event_time"] = 1.02
        self.sync_report["results"][0]["verification_status"] = "NOT RUN"
        self.assertTrue(any("overall_status PASS requires every synchronization result to PASS" in error for error in self.run_bundle()))

    def test_pass_export_requires_evidence_and_matching_output_profile(self):
        self.export_manifest["validation_evidence_refs"] = []
        errors = self.run_bundle()
        self.assertTrue(any("validation_evidence_refs" in error for error in errors))
        self.export_manifest["validation_evidence_refs"] = ["export/ffprobe.json"]
        self.export_manifest["actual_output"]["video_codec"] = "prores"
        errors = self.run_bundle()
        self.assertTrue(any("actual_output.video_codec does not match requested_profile.video_codec" in error for error in errors))

    def test_m06_sync_results_must_reconcile_with_m05_audio_cues(self):
        from test_m05_bundle_validator import M05BundleValidatorTests

        audio = M05BundleValidatorTests()
        audio.setUp()
        source_audio = {
            "project_id": "p", "asset_id": "source-audio-1",
            "version": "1.0.0", "sha256": "d" * 64,
            "content_ref": "audio/source.wav",
        }
        source_ref = {
            "asset_id": "source-audio-1", "asset_type": "audio_asset",
            "version": "1.0.0", "sha256": "d" * 64,
        }
        self.edl["source_asset_refs"].append(source_ref)
        self.export_manifest["source_asset_refs"].append(dict(source_ref))
        audio.mix_spec["stems"][0]["source_asset_ids"] = ["source-audio-1"]
        self.add_m05_audio_timeline_clip()
        self.sync_report["results"][0].update({
            "event_id": "phase-1", "cue_id": "cue-1",
            "expected_relationship": "simultaneous", "expected_offset": 0,
            "tolerance": 0.05, "measurement_unit": "seconds",
        })
        self.edit_timeline["tracks"][0]["clips"][0]["sync_event_refs"] = ["phase-1"]
        kwargs = {
            "audio_cue_sheet": {
                "project_id": "p", "cue_sheet_id": "cue-sheet-1",
                "version": "1.0.0", "cues": audio.audio_cues,
            },
            "sync_reference_set": {
                "project_id": "p", "reference_set_id": "sync-set-1",
                "version": "1.0.0", "references": audio.sync_references,
            },
            "audio_mix_spec": audio.mix_spec,
            "source_audio_asset": source_audio,
        }
        self.assertEqual(self.run_bundle(**kwargs), [])

        audio_clip = self.edit_timeline["tracks"][1]["clips"][0]
        audio_decision = self.edl["decisions"][1]
        audio_clip["timeline_start"] = 1.1
        audio_decision["timeline_start"] = 1.1
        errors = self.run_bundle(**kwargs)
        self.assertTrue(any("audio_event_time" in error and "outside its timeline clip interval" in error for error in errors), errors)
        audio_clip["timeline_start"] = 0
        audio_decision["timeline_start"] = 0
        audio_clip["audio_cue_refs"] = []
        errors = self.run_bundle(**kwargs)
        self.assertTrue(any("missing audio_cue_ref" in error for error in errors), errors)
        audio_clip["audio_cue_refs"] = ["cue-1"]

        self.edit_timeline["timebase"] = {"unit": "frames", "frame_rate_fps": 25}
        for track in self.edit_timeline["tracks"]:
            for clip in track["clips"]:
                clip["source_out"] = 125
                clip["timeline_end"] = 125
        self.assertEqual(self.run_bundle(**kwargs), [])
        self.edit_timeline["timebase"] = {"unit": "seconds"}
        for track in self.edit_timeline["tracks"]:
            for clip in track["clips"]:
                clip["source_out"] = 5
                clip["timeline_end"] = 5

        self.sync_report["results"][0]["event_id"] = "different-visual-event"
        self.assertTrue(any("event_id differs from M05 visual_event_id" in error for error in self.run_bundle(**kwargs)))
        result = self.sync_report["results"][0]
        result["event_id"] = "phase-1"

        for field, invalid_value, expected_error in (
            ("expected_relationship", "overlap", "expected_relationship"),
            ("expected_offset", 0.1, "simultaneous relationship must target zero offset"),
            ("tolerance", 0.1, "tolerance"),
            ("measurement_unit", "frames", "cannot compare frames measurements"),
        ):
            original_value = result[field]
            result[field] = invalid_value
            errors = self.run_bundle(**kwargs)
            self.assertTrue(any(expected_error in error for error in errors), (field, errors))
            result[field] = original_value

        original_cue_id = result.pop("cue_id")
        errors = self.run_bundle(**kwargs)
        self.assertTrue(any("omits M05 synchronization cues" in error for error in errors), errors)
        result["cue_id"] = original_cue_id

        extra_result = dict(result, cue_id="unmapped-cue", event_id="unmapped-event")
        self.sync_report["results"].append(extra_result)
        errors = self.run_bundle(**kwargs)
        self.assertTrue(any("cues absent from M05 synchronization references" in error for error in errors), errors)
        self.sync_report["results"].pop()

        duplicate_result = dict(result, event_id="phase-1-duplicate")
        self.sync_report["results"].append(duplicate_result)
        errors = self.run_bundle(**kwargs)
        self.assertTrue(any("duplicate sync report cue_id" in error for error in errors), errors)
        self.sync_report["results"].pop()


    def test_m06_pass_tolerance_converts_milliseconds_to_seconds(self):
        from test_m05_bundle_validator import M05BundleValidatorTests

        audio = M05BundleValidatorTests()
        audio.setUp()
        source_audio = {
            "project_id": "p", "asset_id": "source-audio-1",
            "version": "1.0.0", "sha256": "d" * 64,
            "content_ref": "audio/source.wav",
        }
        source_ref = {
            "asset_id": "source-audio-1", "asset_type": "audio_asset",
            "version": "1.0.0", "sha256": "d" * 64,
        }
        self.edl["source_asset_refs"].append(source_ref)
        self.export_manifest["source_asset_refs"].append(dict(source_ref))
        audio.mix_spec["stems"][0]["source_asset_ids"] = ["source-audio-1"]
        audio.sync_references[0]["synchronization"].update({
            "tolerance": 50, "measurement_unit": "milliseconds",
        })
        self.add_m05_audio_timeline_clip()
        self.edit_timeline["tracks"][0]["clips"][0]["sync_event_refs"] = ["phase-1"]
        self.sync_report["results"][0].update({
            "event_id": "phase-1", "cue_id": "cue-1",
            "expected_relationship": "simultaneous", "expected_offset": 0,
            "tolerance": 50, "measurement_unit": "milliseconds",
            "verification_status": "PASS",
        })
        kwargs = {
            "audio_cue_sheet": {
                "project_id": "p", "cue_sheet_id": "cue-sheet-1",
                "version": "1.0.0", "cues": audio.audio_cues,
            },
            "sync_reference_set": {
                "project_id": "p", "reference_set_id": "sync-set-1",
                "version": "1.0.0", "references": audio.sync_references,
            },
            "audio_mix_spec": audio.mix_spec,
            "source_audio_asset": source_audio,
        }
        self.assertEqual(self.run_bundle(**kwargs), [])

        self.sync_report["results"][0]["measured_offset"] = 0.06
        self.sync_report["results"][0]["audio_event_time"] = 0.06
        self.assertTrue(
            any("cannot PASS outside its declared tolerance" in error
                for error in self.run_bundle(**kwargs)),
            self.run_bundle(**kwargs),
        )


    def test_generated_media_sync_report_passes_full_m06_bundle_handoff(self):
        from test_m05_bundle_validator import M05BundleValidatorTests
        from tools.media_sync_analyzer import build_edit_sync_report
        from tools.validate_artifact import validate

        audio = M05BundleValidatorTests()
        audio.setUp()
        source_audio = {
            "project_id": "p", "asset_id": "source-audio-1",
            "version": "1.0.0", "sha256": "d" * 64,
            "content_ref": "audio/source.wav",
        }
        source_ref = {
            "asset_id": "source-audio-1", "asset_type": "audio_asset",
            "version": "1.0.0", "sha256": "d" * 64,
        }
        self.edl["source_asset_refs"].append(source_ref)
        self.export_manifest["source_asset_refs"].append(dict(source_ref))
        audio.mix_spec["stems"][0]["source_asset_ids"] = ["source-audio-1"]
        self.add_m05_audio_timeline_clip()
        self.edit_timeline["tracks"][0]["clips"][0]["sync_event_refs"] = ["phase-1"]

        marker_payload = {
            "project_id": "p", "video_asset_id": "video-1",
            "markers": [{
                "event_id": "phase-1", "cue_id": "cue-1",
                "visual_event_time_seconds": 1.0, "expected_offset_seconds": 0.0,
                "tolerance_ms": 50, "review_note": "Frame-reviewed door close.",
            }],
        }
        reference_payload = {
            "project_id": "p", "reference_set_id": "sync-set-1",
            "version": "1.0.0", "references": audio.sync_references,
        }
        media_report = {
            "project_id": "p", "video_asset_id": "video-1",
            "video_sha256": "b" * 64, "audio_asset_id": "audio-1",
            "audio_sha256": "c" * 64,
            "measured_at_utc": "2026-12-11T00:00:00+00:00",
            "analysis_parameters": {"limitations": ["Synthetic unit-test measurement only."]},
            "results": [{
                "event_id": "phase-1", "cue_id": "cue-1", "status": "PASS",
                "measured_offset_seconds": 0.02,
                "detection": {"detected": True, "audio_onset_seconds": 1.02},
            }],
        }
        self.sync_report = build_edit_sync_report(
            media_report, marker_payload, reference_payload,
            "media-sync.json", "markers.json", "sync-references.json",
        )
        self.assertEqual(validate("sync_report", self.sync_report), [])
        self.assertEqual(self.run_bundle(
            audio_cue_sheet={
                "project_id": "p", "cue_sheet_id": "cue-sheet-1",
                "version": "1.0.0", "cues": audio.audio_cues,
            },
            sync_reference_set=reference_payload,
            audio_mix_spec=audio.mix_spec,
            source_audio_asset=source_audio,
        ), [])

        extra_media_report = dict(media_report)
        extra_media_report["results"] = list(media_report["results"]) + [{
            "event_id": "orphan-event", "cue_id": "orphan-cue", "status": "PASS",
            "measured_offset_seconds": 0.0,
            "detection": {"detected": True, "audio_onset_seconds": 1.0},
        }]
        with self.assertRaisesRegex(ValueError, "extra measurements"):
            build_edit_sync_report(
                extra_media_report, marker_payload, reference_payload,
                "media-sync.json", "markers.json", "sync-references.json",
            )
        mismatched_media_report = dict(media_report, project_id="other-project")
        with self.assertRaisesRegex(ValueError, "project_id does not match"):
            build_edit_sync_report(
                mismatched_media_report, marker_payload, reference_payload,
                "media-sync.json", "markers.json", "sync-references.json",
            )

    def test_m06_rejects_duplicate_m05_cue_and_sync_reference_ids(self):
        from test_m05_bundle_validator import M05BundleValidatorTests

        audio = M05BundleValidatorTests()
        audio.setUp()
        source_audio = {
            "project_id": "p", "asset_id": "source-audio-1",
            "version": "1.0.0", "sha256": "d" * 64,
            "content_ref": "audio/source.wav",
        }
        source_ref = {
            "asset_id": "source-audio-1", "asset_type": "audio_asset",
            "version": "1.0.0", "sha256": "d" * 64,
        }
        self.edl["source_asset_refs"].append(source_ref)
        self.export_manifest["source_asset_refs"].append(dict(source_ref))
        audio.mix_spec["stems"][0]["source_asset_ids"] = ["source-audio-1"]
        self.add_m05_audio_timeline_clip()
        self.sync_report["results"][0].update({
            "event_id": "phase-1", "cue_id": "cue-1",
            "expected_relationship": "simultaneous", "expected_offset": 0,
            "tolerance": 0.05, "measurement_unit": "seconds",
        })
        kwargs = {
            "audio_cue_sheet": {
                "project_id": "p", "cue_sheet_id": "cue-sheet-1",
                "version": "1.0.0", "cues": audio.audio_cues,
            },
            "sync_reference_set": {
                "project_id": "p", "reference_set_id": "sync-set-1",
                "version": "1.0.0", "references": audio.sync_references,
            },
            "audio_mix_spec": audio.mix_spec,
            "source_audio_asset": source_audio,
        }
        audio.audio_cues.append(dict(audio.audio_cues[0]))
        errors = self.run_bundle(**kwargs)
        self.assertTrue(any("cue_id" in error.lower() and "unique" in error.lower() for error in errors), errors)
        audio.audio_cues.pop()
        audio.sync_references.append(dict(audio.sync_references[0]))
        errors = self.run_bundle(**kwargs)
        self.assertTrue(any("cue_id" in error.lower() and "primary sync reference" in error.lower() for error in errors), errors)

    def test_edl_decisions_must_have_unique_contiguous_order(self):
        second = dict(self.edl["decisions"][0])
        second.update({
            "decision_id": "decision-2", "clip_id": "clip-2", "sequence": 1,
            "source_in": 0, "source_out": 5, "timeline_start": 0, "timeline_end": 5,
        })
        self.edl["decisions"].append(second)
        self.assertTrue(any("decision sequence values must be unique" in error for error in self.run_bundle()))

    def test_edl_decisions_must_resolve_to_declared_source_assets(self):
        self.edl["decisions"][0]["source_asset_id"] = "missing-source"
        self.assertTrue(any("references undeclared source_asset_id" in error for error in self.run_bundle()))

    def test_edl_clip_ranges_and_timeline_duration_must_be_valid(self):
        self.edl["decisions"][0]["source_in"] = 1
        self.edl["decisions"][0]["source_out"] = 0.5
        self.assertTrue(any("source_out must be greater than source_in" in error for error in self.run_bundle()))
        self.edl["decisions"][0]["source_in"] = 0
        self.edl["decisions"][0]["source_out"] = 5
        self.edl["total_duration"] = 6
        self.assertTrue(any("maximum end time must match EDL total_duration" in error for error in self.run_bundle()))

    def test_optional_asset_root_rehashes_actual_video_and_audio(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            video_path = root / self.video_asset["content_ref"]
            audio_path = root / self.audio_asset["content_ref"]
            video_path.parent.mkdir(parents=True, exist_ok=True)
            video_path.write_bytes(b"actual video bytes")
            audio_path.write_bytes(b"actual audio bytes")
            self.video_asset["sha256"] = hashlib.sha256(video_path.read_bytes()).hexdigest()
            self.audio_asset["sha256"] = hashlib.sha256(audio_path.read_bytes()).hexdigest()
            self.sync_report["video_sha256"] = self.video_asset["sha256"]
            self.sync_report["audio_sha256"] = self.audio_asset["sha256"]
            self.export_manifest["actual_output"]["sha256"] = self.video_asset["sha256"]
            self.assertEqual(self.run_bundle(root), [])
            video_path.write_bytes(b"tampered video")
            self.assertTrue(any("video asset SHA-256 does not match" in error for error in self.run_bundle(root)))


if __name__ == "__main__":
    unittest.main()
