"""Domain validation tests for M04 prompt, timing, constraints and model capability artifacts."""
from __future__ import annotations

import unittest

from tools.validate_artifact import validate


class M04ArtifactValidationTests(unittest.TestCase):
    def test_valid_prompt_package_passes(self):
        data = {
            "project_id": "project-1", "package_id": "prompt-1", "version": "1.0.0",
            "language": "zh-CN", "generation_mode": "text_to_video",
            "universal_intent": {
                "narrative_intent": "A person enters the kitchen and turns off the light.",
                "visual_style": "Naturalistic handheld documentary",
                "scene_intent": "Preserve the same kitchen geography.",
                "must_preserve": ["Blue mug remains on the table"],
                "must_change": ["Room transitions from lit to dark"]
            },
            "target": {
                "provider": "Example", "model_id": "model-x", "interface": "consumer_app",
                "model_version": "2.1", "model_version_status": "verified"
            },
            "shots": [{
                "shot_id": "shot-1", "sequence": 1,
                "canonical_prompt": "A person enters the kitchen.",
                "adapter_notes": "Use the app's documented text prompt field.",
                "prompt_character_count": 31
            }],
            "source_artifact_refs": [{
                "artifact_id": "camera-1", "artifact_type": "camera_plan",
                "version": "1.0.0", "sha256": "a" * 64
            }],
            "compatibility_report_ref": "reports/compatibility-1.json"
        }
        data["shots"][0]["prompt_character_count"] = len(data["shots"][0]["canonical_prompt"])
        self.assertEqual(validate("video_prompt_package", data), [])

    def test_prompt_package_rejects_duplicate_shots_and_wrong_prompt_count(self):
        data = {
            "project_id": "p", "package_id": "pkg", "version": "1.0.0", "language": "zh-CN",
            "generation_mode": "text_to_video",
            "universal_intent": {"narrative_intent": "x", "visual_style": "x", "scene_intent": "x", "must_preserve": [], "must_change": []},
            "target": {"provider": "P", "model_id": "M", "interface": "consumer_app", "model_version_status": "unknown"},
            "shots": [
                {"shot_id": "s1", "sequence": 1, "canonical_prompt": "hello", "adapter_notes": "", "prompt_character_count": 99},
                {"shot_id": "s1", "sequence": 2, "canonical_prompt": "world", "adapter_notes": ""}
            ],
            "source_artifact_refs": [{"artifact_id": "a", "artifact_type": "shot_list", "version": "1", "sha256": "b" * 64}],
            "compatibility_report_ref": "compat.json"
        }
        errors = validate("video_prompt_package", data)
        self.assertTrue(any("shot_id values must be unique" in error for error in errors))
        self.assertTrue(any("prompt_character_count" in error for error in errors))

    def test_valid_timed_shot_instruction_passes(self):
        data = {
            "project_id": "p", "sequence_id": "seq-1", "timebase": "seconds", "total_duration": 5,
            "shots": [{
                "shot_id": "s1", "sequence": 1, "start": 0, "end": 5,
                "narrative_purpose": "Reveal the dark kitchen.",
                "starting_state": "The kitchen is lit.", "ending_state": "The kitchen is dark.",
                "action_phases": [
                    {"phase_id": "p1", "start": 0, "end": 2, "action": "The person enters.", "actor_ids": ["c1"], "resulting_state": "The person stands beside the switch."},
                    {"phase_id": "p2", "start": 2, "end": 5, "action": "The person turns off the switch.", "actor_ids": ["c1"], "contact_or_trigger": "Finger presses the switch.", "resulting_state": "The room is dark."}
                ],
                "camera_timing": {"movement": "Static tripod", "start": 0, "end": 5, "start_framing": "Wide", "end_framing": "Wide"}
            }]
        }
        self.assertEqual(validate("timed_shot_instruction", data), [])

    def test_timed_shots_reject_overlap_and_out_of_shot_phase(self):
        data = {
            "project_id": "p", "sequence_id": "seq", "timebase": "frames", "frame_rate_fps": 24, "total_duration": 100,
            "shots": [
                {"shot_id": "s1", "sequence": 1, "start": 0, "end": 60, "narrative_purpose": "A", "starting_state": "A", "ending_state": "B",
                 "action_phases": [{"phase_id": "p1", "start": 0, "end": 70, "action": "Act", "actor_ids": [], "resulting_state": "B"}],
                 "camera_timing": {"movement": "Static", "start": 0, "end": 60, "start_framing": "Wide", "end_framing": "Wide"}},
                {"shot_id": "s2", "sequence": 2, "start": 50, "end": 100, "narrative_purpose": "B", "starting_state": "B", "ending_state": "C",
                 "action_phases": [{"phase_id": "p2", "start": 50, "end": 100, "action": "Act", "actor_ids": [], "resulting_state": "C"}],
                 "camera_timing": {"movement": "Static", "start": 50, "end": 100, "start_framing": "Wide", "end_framing": "Wide"}}
            ]
        }
        errors = validate("timed_shot_instruction", data)
        self.assertTrue(any("overlaps or precedes" in error for error in errors))
        self.assertTrue(any("inside its shot" in error for error in errors))

    def test_frame_timebase_requires_frame_rate(self):
        data = {
            "project_id": "p", "sequence_id": "seq", "timebase": "frames", "total_duration": 24,
            "shots": [{
                "shot_id": "s1", "sequence": 1, "start": 0, "end": 24, "narrative_purpose": "x",
                "starting_state": "x", "ending_state": "y",
                "action_phases": [{"phase_id": "p1", "start": 0, "end": 24, "action": "x", "actor_ids": [], "resulting_state": "y"}],
                "camera_timing": {"movement": "Static", "start": 0, "end": 24, "start_framing": "Wide", "end_framing": "Wide"}
            }]
        }
        self.assertTrue(any("frame_rate_fps" in error for error in validate("timed_shot_instruction", data)))

    def test_generation_constraints_bind_to_declared_shots_and_fail_closed(self):
        data = {
            "project_id": "p", "constraint_set_id": "cs1", "version": "1.0.0",
            "target_route": {"provider": "provider", "model_id": "model", "interface": "consumer_app", "model_version_status": "unknown"}, "shot_ids": ["s1"],
            "constraints": [{
                "constraint_id": "c1", "category": "identity", "severity": "hard",
                "requirement": "Keep the same face.", "applies_to_shot_ids": ["s2"],
                "enforcement": "Use the approved identity reference.",
                "failure_behavior": "allow_with_warning"
            }]
        }
        errors = validate("generation_constraints", data)
        self.assertTrue(any("undeclared shot IDs" in error for error in errors))
        self.assertTrue(any("hard constraints cannot use allow_with_warning" in error for error in errors))

    def test_verified_supported_required_capabilities_can_be_ready(self):
        data = {
            "project_id": "p", "report_id": "r9",
            "target_route": {"provider": "P", "model_id": "M", "interface": "consumer_app", "model_version_status": "verified", "model_version": "4.0"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "text-video", "capability": "text_to_video",
                "status": "SUPPORTED", "criticality": "required", "evidence_status": "verified",
                "evidence_refs": ["https://provider.example/docs"]
            }],
            "overall_status": "READY"
        }
        self.assertEqual(validate("model_compatibility_report", data), [])

    def test_unknown_model_version_cannot_support_a_blocked_route_claim(self):
        data = {
            "project_id": "p", "report_id": "r13",
            "target_route": {"provider": "P", "model_id": "M", "interface": "consumer_app", "model_version_status": "unknown"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "keyframes", "capability": "first_last_frame",
                "status": "UNSUPPORTED", "criticality": "required", "evidence_status": "verified",
                "evidence_refs": ["https://provider.example/docs/flash-limit"]
            }],
            "overall_status": "BLOCKED"
        }
        errors = validate("model_compatibility_report", data)
        self.assertTrue(any("overall_status must be UNKNOWN" in error for error in errors))

    def test_unknown_model_version_cannot_be_declared_ready(self):
        data = {
            "project_id": "p", "report_id": "r11",
            "target_route": {"provider": "P", "model_id": "M", "interface": "consumer_app", "model_version_status": "unknown"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "text-video", "capability": "text_to_video",
                "status": "SUPPORTED", "criticality": "required", "evidence_status": "verified",
                "evidence_refs": ["https://provider.example/docs"]
            }],
            "overall_status": "READY"
        }
        errors = validate("model_compatibility_report", data)
        self.assertTrue(any("overall_status must be UNKNOWN" in error for error in errors))

    def test_verified_model_version_status_requires_exact_version_value(self):
        data = {
            "project_id": "p", "report_id": "r14",
            "target_route": {"provider": "P", "model_id": "M", "interface": "consumer_app", "model_version_status": "verified"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "text-video", "capability": "text_to_video",
                "status": "SUPPORTED", "criticality": "required", "evidence_status": "verified",
                "evidence_refs": ["https://provider.example/docs"]
            }],
            "overall_status": "UNKNOWN"
        }
        errors = validate("model_compatibility_report", data)
        self.assertTrue(any("requires an exact model_version" in error for error in errors))
        self.assertFalse(any("overall_status must be" in error for error in errors))

    def test_unknown_interface_cannot_be_declared_ready(self):
        data = {
            "project_id": "p", "report_id": "r12",
            "target_route": {"provider": "P", "model_id": "M", "interface": "unknown", "model_version_status": "verified", "model_version": "4.0"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "text-video", "capability": "text_to_video",
                "status": "SUPPORTED", "criticality": "required", "evidence_status": "verified",
                "evidence_refs": ["https://provider.example/docs"]
            }],
            "overall_status": "READY"
        }
        errors = validate("model_compatibility_report", data)
        self.assertTrue(any("overall_status must be UNKNOWN" in error for error in errors))

    def test_required_conditional_with_intent_preserving_adaptation_can_be_ready(self):
        data = {
            "project_id": "p", "report_id": "r10",
            "target_route": {"provider": "P", "model_id": "M", "interface": "consumer_app", "model_version_status": "verified", "model_version": "4.0"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "camera-path", "capability": "camera_control",
                "status": "CONDITIONAL", "criticality": "required", "evidence_status": "verified",
                "evidence_refs": ["https://provider.example/docs"],
                "conditions": "Only one camera move per shot."
            }],
            "adaptations": [{
                "requirement_id": "camera-path", "decision": "simplify",
                "preserves_intent": True, "notes": "Use one dominant tracking move."
            }],
            "overall_status": "READY_WITH_ADAPTATIONS"
        }
        self.assertEqual(validate("model_compatibility_report", data), [])

    def test_verified_modelark_real_human_face_reference_limit_blocks_required_route(self):
        data = {
            "project_id": "p", "report_id": "modelark-seedance-25-face-reference",
            "target_route": {
                "provider": "BytePlus ModelArk", "model_id": "Seedance 2.5",
                "interface": "developer_api", "model_version_status": "verified",
                "model_version": "Seedance-2.5"
            },
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "portrait-reference", "capability": "real_human_face_reference",
                "status": "UNSUPPORTED", "criticality": "required", "evidence_status": "verified",
                "evidence_refs": ["https://docs.byteplus.com/en/docs/modelark/seedance-2-5"]
            }],
            "overall_status": "BLOCKED"
        }
        self.assertEqual(validate("model_compatibility_report", data), [])

    def test_seedance_25_draft_mode_is_a_distinct_verified_capability(self):
        data = {
            "project_id": "p", "report_id": "seedance-25-draft",
            "target_route": {
                "provider": "BytePlus ModelArk", "model_id": "Seedance 2.5",
                "interface": "developer_api", "model_version_status": "verified",
                "model_version": "Seedance-2.5"
            },
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "draft-preview", "capability": "draft_mode",
                "status": "SUPPORTED", "criticality": "required", "evidence_status": "verified",
                "evidence_refs": ["https://docs.byteplus.com/en/docs/modelark/seedance-2-5"]
            }],
            "overall_status": "READY"
        }
        self.assertEqual(validate("model_compatibility_report", data), [])

    def test_kling_40_voice_profile_reference_is_a_distinct_supported_capability(self):
        data = {
            "project_id": "p", "report_id": "kling-40-voice-profile",
            "target_route": {
                "provider": "Kling AI", "model_id": "Kling 4.0",
                "interface": "consumer_app", "model_version_status": "verified",
                "model_version": "Kling-4.0"
            },
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "speaker-voice", "capability": "voice_profile_reference",
                "status": "SUPPORTED", "criticality": "required", "evidence_status": "verified",
                "evidence_refs": ["https://kling.ai/quickstart/kling-4-model-user-guide?lang=en"],
                "limit_value": 3, "limit_unit": "voice profiles per task"
            }],
            "overall_status": "READY"
        }
        self.assertEqual(validate("model_compatibility_report", data), [])

    def test_kling_40_music_and_sound_effect_uploads_are_separate_unsupported_capabilities(self):
        data = {
            "project_id": "p", "report_id": "kling-40-audio-upload-boundary",
            "target_route": {
                "provider": "Kling AI", "model_id": "Kling 4.0",
                "interface": "consumer_app", "model_version_status": "verified",
                "model_version": "Kling-4.0"
            },
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [
                {
                    "requirement_id": "music-track-upload", "capability": "background_music_upload",
                    "status": "UNSUPPORTED", "criticality": "required", "evidence_status": "verified",
                    "evidence_refs": ["https://kling.ai/quickstart/kling-4-model-user-guide?lang=en"]
                },
                {
                    "requirement_id": "sfx-track-upload", "capability": "sound_effect_upload",
                    "status": "UNSUPPORTED", "criticality": "required", "evidence_status": "verified",
                    "evidence_refs": ["https://kling.ai/quickstart/kling-4-model-user-guide?lang=en"]
                }
            ],
            "overall_status": "BLOCKED"
        }
        self.assertEqual(validate("model_compatibility_report", data), [])

    def test_compatibility_report_never_calls_unverified_capability_supported(self):
        data = {
            "project_id": "p", "report_id": "r1",
            "target_route": {"provider": "P", "model_id": "M", "interface": "consumer_app", "model_version_status": "unknown"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "static_repository_audit",
            "requirements": [{
                "requirement_id": "native-audio", "capability": "native_audio", "status": "SUPPORTED",
                "criticality": "required", "evidence_status": "not_verified"
            }],
            "overall_status": "READY"
        }
        errors = validate("model_compatibility_report", data)
        self.assertTrue(any("SUPPORTED requires verified evidence_refs" in error for error in errors))
        self.assertTrue(any("overall_status must be UNKNOWN" in error for error in errors))

    def test_unsupported_capability_requires_verified_evidence(self):
        data = {
            "project_id": "p", "report_id": "r3",
            "target_route": {"provider": "P", "model_id": "M", "interface": "consumer_app", "model_version_status": "unknown"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "user_supplied_evidence",
            "requirements": [{
                "requirement_id": "native-audio", "capability": "native_audio",
                "status": "UNSUPPORTED", "criticality": "required",
                "evidence_status": "not_verified"
            }],
            "overall_status": "UNKNOWN"
        }
        errors = validate("model_compatibility_report", data)
        self.assertTrue(any("UNSUPPORTED requires verified evidence_refs" in error for error in errors))
        self.assertFalse(any("overall_status must be" in error for error in errors))

    def test_verified_unsupported_required_capability_is_a_valid_blocker(self):
        data = {
            "project_id": "p", "report_id": "r8",
            "target_route": {"provider": "P", "model_id": "M", "interface": "consumer_app", "model_version_status": "verified", "model_version": "4.0"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "keyframes", "capability": "first_last_frame",
                "status": "UNSUPPORTED", "criticality": "required", "evidence_status": "verified",
                "evidence_refs": ["https://provider.example/docs/flash-limit"]
            }],
            "overall_status": "BLOCKED"
        }
        self.assertEqual(validate("model_compatibility_report", data), [])

    def test_required_conditional_capability_needs_intent_preserving_adaptation(self):
        data = {
            "project_id": "p", "report_id": "r4",
            "target_route": {"provider": "P", "model_id": "M", "interface": "consumer_app", "model_version_status": "unknown"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "lip-sync", "capability": "lip_sync",
                "status": "CONDITIONAL", "criticality": "required",
                "evidence_status": "verified", "evidence_refs": ["https://provider.example/docs"],
                "conditions": "Only supported for one speaker."
            }],
            "adaptations": [], "overall_status": "READY_WITH_ADAPTATIONS"
        }
        errors = validate("model_compatibility_report", data)
        self.assertTrue(any("requires at least one explicit adaptation" in error for error in errors))
        self.assertTrue(any("needs an intent-preserving adaptation" in error for error in errors))

    def test_unknown_required_capability_cannot_be_hidden_by_unrelated_adaptation(self):
        data = {
            "project_id": "p", "report_id": "r5",
            "target_route": {"provider": "P", "model_id": "M", "interface": "consumer_app", "model_version_status": "unknown"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "lip-sync", "capability": "lip_sync", "status": "UNKNOWN",
                "criticality": "required", "evidence_status": "not_verified"
            }],
            "adaptations": [{
                "requirement_id": "optional-camera", "decision": "post_produce",
                "preserves_intent": True
            }],
            "overall_status": "READY_WITH_ADAPTATIONS"
        }
        errors = validate("model_compatibility_report", data)
        self.assertTrue(any("overall_status must be UNKNOWN" in error for error in errors))

    def test_unknown_route_identity_prevents_unsupported_capability_blocker_claim(self):
        data = {
            "project_id": "p", "report_id": "r6",
            "target_route": {"provider": "P", "model_id": "M", "interface": "consumer_app", "model_version_status": "unknown"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [
                {"requirement_id": "keyframes", "capability": "first_last_frame", "status": "UNSUPPORTED",
                 "criticality": "required", "evidence_status": "verified", "evidence_refs": ["guide#flash"]},
                {"requirement_id": "lip-sync", "capability": "lip_sync", "status": "UNKNOWN",
                 "criticality": "required", "evidence_status": "not_verified"}
            ],
            "overall_status": "UNKNOWN"
        }
        errors = validate("model_compatibility_report", data)
        self.assertEqual(errors, [])

    def test_adaptation_must_reference_a_declared_requirement(self):
        data = {
            "project_id": "p", "report_id": "r7",
            "target_route": {"provider": "P", "model_id": "M", "interface": "consumer_app", "model_version_status": "unknown"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "camera-control", "capability": "camera_control",
                "status": "SUPPORTED", "criticality": "required", "evidence_status": "verified",
                "evidence_refs": ["https://provider.example/docs"]
            }],
            "adaptations": [{
                "requirement_id": "missing-requirement", "decision": "post_produce",
                "preserves_intent": True
            }],
            "overall_status": "READY_WITH_ADAPTATIONS"
        }
        errors = validate("model_compatibility_report", data)
        self.assertTrue(any("undeclared requirement_id" in error for error in errors))

    def test_unknown_required_capability_is_not_ready(self):
        data = {
            "project_id": "p", "report_id": "r2",
            "target_route": {"provider": "P", "model_id": "M", "interface": "unknown", "model_version_status": "unknown"},
            "checked_at": "2026-12-11T00:00:00Z", "verification_scope": "not_checked",
            "requirements": [{
                "requirement_id": "lip-sync", "capability": "lip_sync", "status": "UNKNOWN",
                "criticality": "required", "evidence_status": "not_verified"
            }],
            "overall_status": "UNKNOWN"
        }
        self.assertEqual(validate("model_compatibility_report", data), [])


if __name__ == "__main__":
    unittest.main()
