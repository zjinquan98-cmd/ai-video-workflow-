"""Cross-artifact acceptance tests for the structured M04 bundle."""
from __future__ import annotations

import unittest

from tools.m04_bundle_validator import validate_m04_bundle


class M04BundleValidatorTests(unittest.TestCase):
    def setUp(self):
        self.route = {
            "provider": "Provider A", "model_id": "model-1",
            "interface": "consumer_app", "model_version": "v2",
            "model_version_status": "verified",
        }
        self.package = {
            "project_id": "project-1", "package_id": "package-1", "version": "1.0.0",
            "language": "zh-CN", "generation_mode": "text_to_video",
            "universal_intent": {
                "narrative_intent": "A person enters a kitchen.",
                "visual_style": "Naturalistic", "scene_intent": "Preserve kitchen geography.",
                "must_preserve": ["Blue mug remains on table"], "must_change": ["Room becomes dark"]
            },
            "target": dict(self.route),
            "shots": [{
                "shot_id": "shot-1", "sequence": 1,
                "canonical_prompt": "Hello", "provider_prompt": "Hello",
                "prompt_character_count": 5, "provider_prompt_character_count": 5,
                "adapter_notes": "No transformation."
            }],
            "source_artifact_refs": [
                {"artifact_id": f"source-{i}", "artifact_type": kind, "version": "1.0.0", "sha256": "a" * 64}
                for i, kind in enumerate(sorted({
                    "character_bible", "character_continuity_sheet", "prop_state_ledger",
                    "character_continuity_sequence", "shot_list", "camera_plan",
                    "lighting_plan", "spatial_continuity_map", "shot_spatial_sequence"
                }))
            ],
            "compatibility_report_ref": "compat-1"
        }
        self.timed = {
            "project_id": "project-1", "sequence_id": "sequence-1",
            "timebase": "seconds", "total_duration": 5,
            "shots": [{
                "shot_id": "shot-1", "sequence": 1, "start": 0, "end": 5,
                "narrative_purpose": "Establish the kitchen.",
                "starting_state": "The kitchen is lit.", "ending_state": "The kitchen is dark.",
                "action_phases": [{
                    "phase_id": "phase-1", "start": 0, "end": 5,
                    "action": "The person enters.", "actor_ids": ["character-1"],
                    "resulting_state": "The person stands by the switch."
                }],
                "camera_timing": {
                    "movement": "Static tripod", "start": 0, "end": 5,
                    "start_framing": "Wide", "end_framing": "Wide"
                }
            }]
        }
        self.constraints = {
            "project_id": "project-1", "constraint_set_id": "constraints-1",
            "version": "1.0.0", "target_route": dict(self.route), "shot_ids": ["shot-1"],
            "constraints": [{
                "constraint_id": "identity-1", "category": "identity", "severity": "hard",
                "requirement": "Preserve the approved character identity.",
                "applies_to_shot_ids": ["shot-1"],
                "enforcement": "Use the approved character reference.",
                "failure_behavior": "block_submission"
            }]
        }
        self.compatibility = {
            "project_id": "project-1", "report_id": "compat-1",
            "target_route": dict(self.route), "checked_at": "2026-12-11T00:00:00Z",
            "verification_scope": "official_documentation",
            "requirements": [{
                "requirement_id": "mode-text", "capability": "text_to_video",
                "status": "SUPPORTED", "criticality": "required",
                "evidence_status": "verified", "evidence_refs": ["https://provider.example/docs/video"]
            }],
            "adaptations": [], "overall_status": "READY"
        }

    def run_bundle(self):
        return validate_m04_bundle(self.package, self.timed, self.constraints, self.compatibility)

    def test_valid_m04_bundle_passes(self):
        self.assertEqual(self.run_bundle(), [])

    def test_bundle_rejects_shot_order_mismatch(self):
        self.timed["shots"][0]["shot_id"] = "other-shot"
        self.assertTrue(any("identical shot IDs" in error for error in self.run_bundle()))

    def test_bundle_rejects_route_mismatch(self):
        self.constraints["target_route"]["interface"] = "developer_api"
        self.assertTrue(any("generation constraints target route mismatch" in error for error in self.run_bundle()))

    def test_bundle_rejects_missing_required_upstream_artifact_reference(self):
        self.package["source_artifact_refs"].pop()
        self.assertTrue(any("missing required M02/M03 source" in error for error in self.run_bundle()))

    def test_bundle_rejects_unverified_generation_mode_capability(self):
        self.compatibility["requirements"][0]["status"] = "UNKNOWN"
        self.compatibility["requirements"][0]["evidence_status"] = "not_verified"
        self.compatibility["overall_status"] = "UNKNOWN"
        self.assertTrue(any("requires verified SUPPORTED capability" in error for error in self.run_bundle()))

    def _configure_mixed_bundle(self):
        self.package["generation_mode"] = "mixed"
        self.package["shots"][0]["generation_mode"] = "text_to_video"
        second_prompt = dict(self.package["shots"][0])
        second_prompt.update({
            "shot_id": "shot-2", "sequence": 2,
            "canonical_prompt": "A visual reference animates.",
            "provider_prompt": "Animate the supplied image.",
            "prompt_character_count": len("A visual reference animates."),
            "provider_prompt_character_count": len("Animate the supplied image."),
            "generation_mode": "image_to_video",
        })
        self.package["shots"].append(second_prompt)

        second_timed = dict(self.timed["shots"][0])
        second_timed.update({
            "shot_id": "shot-2", "sequence": 2, "start": 5, "end": 10,
            "starting_state": "The kitchen is dark.",
            "ending_state": "The person reaches the table.",
        })
        second_timed["action_phases"] = [dict(
            second_timed["action_phases"][0],
            phase_id="phase-2", start=5, end=10,
            action="The person reaches the table.",
            resulting_state="The person stands by the table.",
        )]
        second_timed["camera_timing"] = dict(
            second_timed["camera_timing"], start=5, end=10
        )
        self.timed["shots"].append(second_timed)
        self.timed["total_duration"] = 10

        self.constraints["shot_ids"].append("shot-2")
        self.constraints["constraints"][0]["applies_to_shot_ids"].append("shot-2")
        self.compatibility["requirements"].append({
            "requirement_id": "mode-image", "capability": "image_to_video",
            "status": "SUPPORTED", "criticality": "required",
            "evidence_status": "verified",
            "evidence_refs": ["https://provider.example/docs/image-to-video"],
        })

    def test_mixed_bundle_requires_and_accepts_each_per_shot_mode(self):
        self._configure_mixed_bundle()
        self.assertEqual(self.run_bundle(), [])

    def test_mixed_bundle_blocks_when_one_shot_mode_is_not_verified_supported(self):
        self._configure_mixed_bundle()
        image_capability = next(
            item for item in self.compatibility["requirements"]
            if item["capability"] == "image_to_video"
        )
        image_capability["status"] = "UNKNOWN"
        image_capability["evidence_status"] = "not_verified"
        self.compatibility["overall_status"] = "UNKNOWN"
        errors = self.run_bundle()
        self.assertTrue(any(
            "image_to_video" in error and "verified SUPPORTED" in error
            for error in errors
        ))

    def test_non_mixed_bundle_rejects_conflicting_shot_mode(self):
        self.package["shots"][0]["generation_mode"] = "image_to_video"
        self.assertTrue(any(
            "must match package generation_mode" in error
            for error in self.run_bundle()
        ))

    def test_bundle_rejects_provider_prompt_over_verified_character_limit(self):
        self.compatibility["requirements"].append({
            "requirement_id": "prompt-limit", "capability": "prompt_length_limit",
            "status": "SUPPORTED", "criticality": "required",
            "evidence_status": "verified", "evidence_refs": ["https://provider.example/docs/limits"],
            "limit_value": 4, "limit_unit": "characters"
        })
        self.assertTrue(any("exceeds verified provider prompt limit" in error for error in self.run_bundle()))

    def test_bundle_rejects_project_id_mismatch(self):
        self.timed["project_id"] = "different-project"
        self.assertTrue(any("same project_id" in error for error in self.run_bundle()))


if __name__ == "__main__":
    unittest.main()
