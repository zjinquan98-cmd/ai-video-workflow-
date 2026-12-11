"""Cross-artifact acceptance tests for the structured M04 bundle."""
from __future__ import annotations

import unittest
import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from tools.render_prompt_package import main as render_prompt_package_main

from tools.m04_bundle_validator import validate_m04_bundle
from tools.m04_prompt_compiler import compile_m04_prompts
from tools.m04_task_manifest import build_kling_task_manifest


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

    def _run_prompt_renderer(self, root, output_dir):
        self.package["target"]["adapter_version"] = "1.0.0"
        inputs = {
            "prompt-package.json": self.package,
            "timed-instructions.json": self.timed,
            "generation-constraints.json": self.constraints,
            "compatibility-report.json": self.compatibility,
        }
        paths = {}
        for filename, payload in inputs.items():
            path = root / filename
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            paths[filename] = path
        argv = [
            "render_prompt_package",
            "--prompt-package", str(paths["prompt-package.json"]),
            "--timed-instructions", str(paths["timed-instructions.json"]),
            "--generation-constraints", str(paths["generation-constraints.json"]),
            "--compatibility-report", str(paths["compatibility-report.json"]),
            "--output-dir", str(output_dir),
        ]
        output = io.StringIO()
        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(output):
            exit_code = render_prompt_package_main()
        return exit_code, json.loads(output.getvalue())

    def test_prompt_renderer_cli_exports_only_after_full_m04_bundle_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output_dir = root / "export"
            exit_code, report = self._run_prompt_renderer(root, output_dir)
            self.assertEqual(exit_code, 0)
            self.assertEqual(report["status"], "PASS")
            self.assertEqual((output_dir / "01-shot-1.txt").read_text(encoding="utf-8"), "Hello\n")
            manifest = json.loads((output_dir / "render-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["shots"][0]["shot_id"], "shot-1")

    def test_prompt_renderer_cli_blocks_unknown_route_without_writing_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output_dir = root / "export"
            self.package["target"]["model_version_status"] = "unknown"
            self.compatibility["target_route"]["model_version_status"] = "unknown"
            exit_code, report = self._run_prompt_renderer(root, output_dir)
            self.assertEqual(exit_code, 1)
            self.assertEqual(report["status"], "BLOCKED")
            self.assertFalse(output_dir.exists())

    def _set_compiler_route(self, provider, model_id, model_version):
        for route in (
            self.package["target"],
            self.constraints["target_route"],
            self.compatibility["target_route"],
        ):
            route["provider"] = provider
            route["model_id"] = model_id
            route["model_version"] = model_version
            route["model_version_status"] = "verified"

    def test_kling_compiler_formats_validated_timeline_and_preserves_canonical_prompt(self):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        result = compile_m04_prompts(
            self.package, self.timed, self.constraints, self.compatibility
        )
        prompt = result["shots"][0]["provider_prompt"]
        self.assertIn("主体、场景与核心事件", prompt)
        self.assertIn("Hello", prompt)
        self.assertIn("0–5 秒", prompt)
        self.assertIn("摄影机", prompt)
        self.assertEqual(result["shots"][0]["canonical_prompt"], "Hello")
        self.assertEqual(result["compiler"]["provider_submission"], "NOT_RUN")

    def test_seedance_compiler_uses_distinct_timeline_and_continuity_layout(self):
        self._set_compiler_route("BytePlus ModelArk", "seedance-2-5", "Seedance 2.5")
        self.package["target"]["interface"] = "developer_api"
        self.constraints["target_route"]["interface"] = "developer_api"
        self.compatibility["target_route"]["interface"] = "developer_api"
        result = compile_m04_prompts(
            self.package, self.timed, self.constraints, self.compatibility
        )
        prompt = result["shots"][0]["provider_prompt"]
        self.assertIn("创作摘要", prompt)
        self.assertIn("动作推进", prompt)
        self.assertIn("连续性与状态", prompt)
        self.assertNotIn("主体、场景与核心事件", prompt)

    def test_compiler_does_not_inherit_kling_4_profile_for_flash(self):
        self._set_compiler_route("Kling", "kling-4.0-flash", "Kling 4.0 Flash")
        with self.assertRaisesRegex(ValueError, "no evidence-scoped prompt profile"):
            compile_m04_prompts(
                self.package, self.timed, self.constraints, self.compatibility
            )

    def test_compiler_blocks_unverified_seedance_web_host(self):
        self._set_compiler_route("Unknown Host", "seedance-2-5", "Seedance 2.5")
        self.package["target"]["interface"] = "web_app"
        self.constraints["target_route"]["interface"] = "web_app"
        self.compatibility["target_route"]["interface"] = "web_app"
        with self.assertRaisesRegex(ValueError, "Dreamina/ByteDance host"):
            compile_m04_prompts(
                self.package, self.timed, self.constraints, self.compatibility
            )

    def test_compiler_preserves_explicitly_mapped_audio_events(self):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        self.timed["shots"][0]["audio_event_refs"] = ["audio-dialogue-1"]
        audio_map = {
            "audio-dialogue-1": {
                "kind": "dialogue",
                "timing": "2.0–3.5 秒",
                "description": "A quiet spoken line, synchronized to the character's mouth movement.",
                "speaker_id": "character-1",
                "dialogue_text": "我回来了。",
                "spatial_position": "画面左侧近景",
                "mix_notes": "对白清晰，环境声压低。",
            }
        }
        result = compile_m04_prompts(
            self.package, self.timed, self.constraints, self.compatibility,
            audio_event_map=audio_map,
        )
        prompt = result["shots"][0]["provider_prompt"]
        self.assertIn("声音设计与同步", prompt)
        self.assertIn("我回来了。", prompt)
        self.assertIn("画面左侧近景", prompt)
        self.assertIn("对白清晰", prompt)

    def test_compiler_blocks_audio_event_reference_without_explicit_mapping(self):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        self.timed["shots"][0]["audio_event_refs"] = ["audio-event-missing"]
        with self.assertRaisesRegex(ValueError, "no explicit audio_event_map"):
            compile_m04_prompts(
                self.package, self.timed, self.constraints, self.compatibility
            )

    def _build_kling_api_fixture(self, mode="text_to_video"):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        for route in (self.package["target"], self.constraints["target_route"], self.compatibility["target_route"]):
            route["interface"] = "developer_api"
        self.package["shots"][0]["generation_mode"] = mode
        self.package["generation_mode"] = mode
        self.compatibility["requirements"] = [{
            "requirement_id": "mode", "capability": mode,
            "status": "SUPPORTED", "criticality": "required",
            "evidence_status": "verified",
            "evidence_refs": ["https://kling.ai/document-api/api/usage-guide/kling-4-0"]
        }]
        compiled = compile_m04_prompts(self.package, self.timed, self.constraints, self.compatibility)
        return compiled

    def test_kling_text_task_manifest_uses_explicit_settings_and_never_submits(self):
        compiled = self._build_kling_api_fixture()
        manifest = build_kling_task_manifest(
            compiled, self.compatibility, shot_id="shot-1",
            settings={"duration": 8, "resolution": "1080p", "aspect_ratio": "9:16", "dynamic_range": "sdr"},
        )
        self.assertEqual(manifest["endpoint_url"], "https://api-singapore.klingai.com/text-to-video/kling-4.0")
        self.assertEqual(manifest["request_body"]["settings"]["duration"], 8)
        self.assertEqual(manifest["request_body"]["settings"]["aspect_ratio"], "9:16")
        self.assertEqual(manifest["submission_status"], "NOT_SUBMITTED")
        self.assertEqual(manifest["authentication_status"], "NOT_CONFIGURED")

    def test_kling_image_task_manifest_omits_unsupported_aspect_ratio(self):
        compiled = self._build_kling_api_fixture("image_to_video")
        manifest = build_kling_task_manifest(
            compiled, self.compatibility, shot_id="shot-1",
            settings={"duration": 5, "resolution": "1080p"},
            first_frame_url="https://assets.example/first-frame.png",
        )
        self.assertEqual(manifest["endpoint_url"], "https://api-singapore.klingai.com/image-to-video/kling-4.0")
        self.assertNotIn("aspect_ratio", manifest["request_body"]["settings"])
        self.assertEqual(manifest["request_body"]["contents"][1]["type"], "first_frame")

    def test_kling_task_manifest_blocks_image_aspect_ratio_parameter(self):
        compiled = self._build_kling_api_fixture("image_to_video")
        with self.assertRaisesRegex(ValueError, "does not accept settings.aspect_ratio"):
            build_kling_task_manifest(
                compiled, self.compatibility, shot_id="shot-1",
                settings={"duration": 5, "resolution": "1080p", "aspect_ratio": "16:9"},
                first_frame_url="https://assets.example/first-frame.png",
            )

    def test_kling_task_manifest_blocks_hdr_at_720p(self):
        compiled = self._build_kling_api_fixture()
        with self.assertRaisesRegex(ValueError, "HDR is supported only"):
            build_kling_task_manifest(
                compiled, self.compatibility, shot_id="shot-1",
                settings={"duration": 5, "resolution": "720p", "dynamic_range": "hdr"},
            )

    def test_kling_task_manifest_blocks_unverified_capability(self):
        compiled = self._build_kling_api_fixture()
        self.compatibility["requirements"][0]["evidence_status"] = "not_verified"
        with self.assertRaisesRegex(ValueError, "verified SUPPORTED"):
            build_kling_task_manifest(
                compiled, self.compatibility, shot_id="shot-1",
                settings={"duration": 5, "resolution": "1080p"},
            )

    def test_kling_omni_manifest_maps_explicit_assets_and_roles(self):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        for route in (self.package["target"], self.constraints["target_route"], self.compatibility["target_route"]):
            route["interface"] = "developer_api"
        self.compatibility["requirements"].append({
            "requirement_id": "omni", "capability": "reference_to_video",
            "status": "SUPPORTED", "criticality": "required",
            "evidence_status": "verified",
            "evidence_refs": ["https://kling.ai/document-api/api/video/4-0"]
        })
        compiled = compile_m04_prompts(self.package, self.timed, self.constraints, self.compatibility)
        from tools.m04_omni_manifest import build_kling_omni_manifest
        manifest = build_kling_omni_manifest(
            compiled, self.compatibility, shot_id="shot-1",
            settings={"duration": 8, "resolution": "1080p", "aspect_ratio": "16:9"},
            asset_map={
                "character-ref-01": {
                    "type": "refer_image", "provider_reference_id": "character_1",
                    "url": "https://assets.example/character.png",
                    "role": "character identity", "purpose": "Preserve face, hair, clothing and identity.",
                    "metadata": {"width": 1024, "height": 1024, "size_bytes": 1200000}
                },
                "action-ref-01": {
                    "type": "feature_video", "provider_reference_id": "action_1",
                    "url": "https://assets.example/action.mp4",
                    "role": "action rhythm", "purpose": "Follow movement rhythm only; do not copy background.",
                    "metadata": {"width": 1280, "height": 720, "size_bytes": 20000000, "duration_seconds": 5, "frame_rate": 30}
                }
            }
        )
        self.assertEqual(manifest["endpoint_url"], "https://api-singapore.klingai.com/omni-video/kling-4.0")
        self.assertEqual(manifest["request_body"]["contents"][1]["id"], "character_1")
        self.assertIn("@character_1", manifest["request_body"]["contents"][0]["text"])
        self.assertIn("action rhythm", manifest["request_body"]["contents"][0]["text"])
        self.assertEqual(manifest["asset_upload_status"], "NOT_RUN")
        self.assertEqual(manifest["submission_status"], "NOT_SUBMITTED")

    def test_kling_omni_manifest_requires_first_frame_first_image_and_last_frame_last_image(self):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        for route in (self.package["target"], self.constraints["target_route"], self.compatibility["target_route"]):
            route["interface"] = "developer_api"
        self.compatibility["requirements"].append({
            "requirement_id": "omni", "capability": "reference_to_video",
            "status": "SUPPORTED", "criticality": "required",
            "evidence_status": "verified",
            "evidence_refs": ["https://kling.ai/document-api/api/video/4-0"]
        })
        compiled = compile_m04_prompts(self.package, self.timed, self.constraints, self.compatibility)
        from tools.m04_omni_manifest import build_kling_omni_manifest
        with self.assertRaisesRegex(ValueError, "first_frame must be the first image"):
            build_kling_omni_manifest(
                compiled, self.compatibility, shot_id="shot-1",
                settings={"duration": 8, "resolution": "1080p"},
                asset_map={
                    "reference": {"type": "refer_image", "provider_reference_id": "ref_1", "url": "https://assets.example/ref.png", "role": "style", "purpose": "Style only.", "metadata": {"width": 800, "height": 800, "size_bytes": 1000}},
                    "first": {"type": "first_frame", "provider_reference_id": "first_1", "url": "https://assets.example/first.png", "role": "first frame", "purpose": "Opening composition.", "metadata": {"width": 800, "height": 800, "size_bytes": 1000}}
                }
            )

    def test_kling_omni_manifest_binds_local_preflight_hash_to_provider_url(self):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        for route in (self.package["target"], self.constraints["target_route"], self.compatibility["target_route"]):
            route["interface"] = "developer_api"
        self.compatibility["requirements"].append({
            "requirement_id": "omni", "capability": "reference_to_video",
            "status": "SUPPORTED", "criticality": "required",
            "evidence_status": "verified",
            "evidence_refs": ["https://kling.ai/document-api/api/video/4-0"]
        })
        compiled = compile_m04_prompts(self.package, self.timed, self.constraints, self.compatibility)
        from tools.m04_omni_manifest import build_kling_omni_manifest
        from datetime import datetime, timezone
        metadata = {"width": 1024, "height": 1024, "size_bytes": 1200, "container_format": "jpeg_pipe", "codec": "mjpeg"}
        preflight = {
            "preflight_version": "1.0.0", "asset_id": "character-ref-01", "asset_kind": "image",
            "file_name": "character.jpg", "file_extension": ".jpg", "mime_type": "image/jpeg",
            "sha256": "a" * 64, "metadata": metadata,
            "inspected_at_utc": datetime.now(timezone.utc).isoformat(),
            "provider_upload_status": "NOT_RUN", "provider_accessibility_status": "NOT_VERIFIED",
            "review_boundary": "Local file inspection only."
        }
        manifest = build_kling_omni_manifest(
            compiled, self.compatibility, shot_id="shot-1",
            settings={"duration": 8, "resolution": "1080p"},
            asset_map={"character-ref-01": {
                "type": "refer_image", "provider_reference_id": "character_1",
                "url": "https://assets.example/character.jpg", "role": "identity",
                "purpose": "Preserve identity.", "metadata": metadata,
                "sha256": "a" * 64, "preflight_report": preflight
            }}
        )
        self.assertEqual(manifest["asset_evidence"][0]["sha256"], "a" * 64)
        self.assertEqual(manifest["asset_evidence"][0]["provider_accessibility_status"], "NOT_VERIFIED")
        from tools.validate_artifact import validate
        self.assertEqual(validate("kling_omni_manifest", manifest), [])

    def test_kling_omni_manifest_blocks_delivery_report_for_different_url(self):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        for route in (self.package["target"], self.constraints["target_route"], self.compatibility["target_route"]):
            route["interface"] = "developer_api"
        self.compatibility["requirements"].append({
            "requirement_id": "omni", "capability": "reference_to_video",
            "status": "SUPPORTED", "criticality": "required",
            "evidence_status": "verified",
            "evidence_refs": ["https://kling.ai/document-api/api/video/4-0"]
        })
        compiled = compile_m04_prompts(self.package, self.timed, self.constraints, self.compatibility)
        from tools.m04_omni_manifest import build_kling_omni_manifest
        from datetime import datetime, timezone
        metadata = {"width": 1024, "height": 1024, "size_bytes": 1200, "container_format": "jpeg_pipe", "codec": "mjpeg"}
        digest = "a" * 64
        preflight = {
            "preflight_version": "1.0.0", "asset_id": "character-ref-01", "asset_kind": "image",
            "file_name": "character.jpg", "file_extension": ".jpg", "mime_type": "image/jpeg",
            "sha256": digest, "metadata": metadata,
            "inspected_at_utc": datetime.now(timezone.utc).isoformat(),
            "provider_upload_status": "NOT_RUN", "provider_accessibility_status": "NOT_VERIFIED",
            "review_boundary": "Local file inspection only."
        }
        delivery = {
            "delivery_version": "1.0.0", "asset_id": "character-ref-01", "asset_kind": "image",
            "source_sha256": digest, "remote_url": "https://assets.example/old.jpg", "remote_sha256": digest,
            "remote_size_bytes": 1200, "remote_content_type": "image/jpeg", "http_status": 200,
            "verified_at_utc": datetime.now(timezone.utc).isoformat(),
            "verification_method": "HTTPS_GET_SHA256_PINNED_PUBLIC_DNS",
            "provider_acceptance_status": "NOT_VERIFIED", "review_boundary": "Downloaded bytes match local source."
        }
        with self.assertRaisesRegex(ValueError, "delivery URL does not match"):
            build_kling_omni_manifest(
                compiled, self.compatibility, shot_id="shot-1",
                settings={"duration": 8, "resolution": "1080p"},
                asset_map={"character-ref-01": {
                    "type": "refer_image", "provider_reference_id": "character_1",
                    "url": "https://assets.example/current.jpg", "role": "identity",
                    "purpose": "Preserve identity.", "metadata": metadata,
                    "sha256": digest, "preflight_report": preflight, "delivery_report": delivery
                }}
            )

    def test_kling_omni_manifest_binds_remote_delivery_report_to_exact_url_and_hash(self):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        for route in (self.package["target"], self.constraints["target_route"], self.compatibility["target_route"]):
            route["interface"] = "developer_api"
        self.compatibility["requirements"].append({
            "requirement_id": "omni", "capability": "reference_to_video",
            "status": "SUPPORTED", "criticality": "required",
            "evidence_status": "verified",
            "evidence_refs": ["https://kling.ai/document-api/api/video/4-0"]
        })
        compiled = compile_m04_prompts(self.package, self.timed, self.constraints, self.compatibility)
        from tools.m04_omni_manifest import build_kling_omni_manifest
        from datetime import datetime, timezone
        metadata = {"width": 1024, "height": 1024, "size_bytes": 1200, "container_format": "jpeg_pipe", "codec": "mjpeg"}
        url = "https://assets.example/character.jpg"
        digest = "a" * 64
        preflight = {
            "preflight_version": "1.0.0", "asset_id": "character-ref-01", "asset_kind": "image",
            "file_name": "character.jpg", "file_extension": ".jpg", "mime_type": "image/jpeg",
            "sha256": digest, "metadata": metadata,
            "inspected_at_utc": datetime.now(timezone.utc).isoformat(),
            "provider_upload_status": "NOT_RUN", "provider_accessibility_status": "NOT_VERIFIED",
            "review_boundary": "Local file inspection only."
        }
        delivery = {
            "delivery_version": "1.0.0", "asset_id": "character-ref-01", "asset_kind": "image",
            "source_sha256": digest, "remote_url": url, "remote_sha256": digest,
            "remote_size_bytes": 1200, "remote_content_type": "image/jpeg", "http_status": 200,
            "verified_at_utc": datetime.now(timezone.utc).isoformat(),
            "verification_method": "HTTPS_GET_SHA256_PINNED_PUBLIC_DNS",
            "provider_acceptance_status": "NOT_VERIFIED",
            "review_boundary": "Downloaded bytes match local source."
        }
        manifest = build_kling_omni_manifest(
            compiled, self.compatibility, shot_id="shot-1",
            settings={"duration": 8, "resolution": "1080p"},
            asset_map={"character-ref-01": {
                "type": "refer_image", "provider_reference_id": "character_1", "url": url,
                "role": "identity", "purpose": "Preserve identity.", "metadata": metadata,
                "sha256": digest, "preflight_report": preflight, "delivery_report": delivery
            }}
        )
        evidence = manifest["asset_evidence"][0]["delivery_evidence"]
        self.assertEqual(evidence["remote_sha256"], digest)
        self.assertEqual(evidence["provider_acceptance_status"], "NOT_VERIFIED")
        from tools.validate_artifact import validate
        self.assertEqual(validate("kling_omni_manifest", manifest), [])

    def test_kling_omni_manifest_reports_unverified_media_delivery_without_receipt(self):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        for route in (self.package["target"], self.constraints["target_route"], self.compatibility["target_route"]):
            route["interface"] = "developer_api"
        self.compatibility["requirements"].append({
            "requirement_id": "omni", "capability": "reference_to_video",
            "status": "SUPPORTED", "criticality": "required",
            "evidence_status": "verified",
            "evidence_refs": ["https://kling.ai/document-api/api/video/4-0"]
        })
        compiled = compile_m04_prompts(self.package, self.timed, self.constraints, self.compatibility)
        from tools.m04_omni_manifest import build_kling_omni_manifest
        manifest = build_kling_omni_manifest(
            compiled, self.compatibility, shot_id="shot-1",
            settings={"duration": 8, "resolution": "1080p"},
            asset_map={"character-ref-01": {
                "type": "refer_image", "provider_reference_id": "character_1",
                "url": "https://assets.example/character.jpg", "role": "identity",
                "purpose": "Preserve identity.",
                "metadata": {"width": 1024, "height": 1024, "size_bytes": 1200}
            }}
        )
        self.assertEqual(manifest["asset_delivery_status"], "NOT_VERIFIED")
        self.assertEqual(manifest["asset_upload_status"], "NOT_RUN")

    def test_kling_omni_manifest_blocks_metadata_drift_from_preflight(self):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        for route in (self.package["target"], self.constraints["target_route"], self.compatibility["target_route"]):
            route["interface"] = "developer_api"
        self.compatibility["requirements"].append({
            "requirement_id": "omni", "capability": "reference_to_video",
            "status": "SUPPORTED", "criticality": "required",
            "evidence_status": "verified",
            "evidence_refs": ["https://kling.ai/document-api/api/video/4-0"]
        })
        compiled = compile_m04_prompts(self.package, self.timed, self.constraints, self.compatibility)
        from tools.m04_omni_manifest import build_kling_omni_manifest
        from datetime import datetime, timezone
        measured = {"width": 1024, "height": 1024, "size_bytes": 1200, "container_format": "jpeg_pipe", "codec": "mjpeg"}
        preflight = {
            "preflight_version": "1.0.0", "asset_id": "character-ref-01", "asset_kind": "image",
            "file_name": "character.jpg", "file_extension": ".jpg", "mime_type": "image/jpeg",
            "sha256": "a" * 64, "metadata": measured,
            "inspected_at_utc": datetime.now(timezone.utc).isoformat(),
            "provider_upload_status": "NOT_RUN", "provider_accessibility_status": "NOT_VERIFIED",
            "review_boundary": "Local file inspection only."
        }
        with self.assertRaisesRegex(ValueError, "metadata must exactly match"):
            build_kling_omni_manifest(
                compiled, self.compatibility, shot_id="shot-1",
                settings={"duration": 8, "resolution": "1080p"},
                asset_map={"character-ref-01": {
                    "type": "refer_image", "provider_reference_id": "character_1",
                    "url": "https://assets.example/character.jpg", "role": "identity",
                    "purpose": "Preserve identity.", "metadata": dict(measured, width=900),
                    "sha256": "a" * 64, "preflight_report": preflight
                }}
            )

    def test_kling_omni_manifest_blocks_missing_asset_role_purpose(self):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        for route in (self.package["target"], self.constraints["target_route"], self.compatibility["target_route"]):
            route["interface"] = "developer_api"
        self.compatibility["requirements"].append({
            "requirement_id": "omni", "capability": "reference_to_video",
            "status": "SUPPORTED", "criticality": "required",
            "evidence_status": "verified",
            "evidence_refs": ["https://kling.ai/document-api/api/video/4-0"]
        })
        compiled = compile_m04_prompts(self.package, self.timed, self.constraints, self.compatibility)
        from tools.m04_omni_manifest import build_kling_omni_manifest
        with self.assertRaisesRegex(ValueError, "explicit role and purpose"):
            build_kling_omni_manifest(
                compiled, self.compatibility, shot_id="shot-1",
                settings={"duration": 8, "resolution": "1080p"},
                asset_map={"asset-1": {"type": "refer_image", "provider_reference_id": "img_1", "url": "https://assets.example/a.png", "metadata": {"width": 800, "height": 800, "size_bytes": 1000}}}
            )

    def test_compiler_blocks_unrecognized_provider_route(self):
        with self.assertRaisesRegex(ValueError, "no evidence-scoped prompt profile"):
            compile_m04_prompts(
                self.package, self.timed, self.constraints, self.compatibility
            )

    def test_compiler_blocks_unmapped_reference_asset(self):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        self.package["shots"][0]["reference_asset_ids"] = ["ref-1"]
        with self.assertRaisesRegex(ValueError, "no explicit asset_role_map"):
            compile_m04_prompts(
                self.package, self.timed, self.constraints, self.compatibility
            )

    def test_compiler_requires_explicit_reference_token_and_role(self):
        self._set_compiler_route("Kling", "kling-4.0", "Kling 4.0")
        self.package["shots"][0]["reference_asset_ids"] = ["ref-1"]
        role_map = {
            "ref-1": {
                "provider_reference_token": "@Image1",
                "role": "character identity",
                "use": "face and wardrobe",
                "exclude": "source location",
            }
        }
        result = compile_m04_prompts(
            self.package, self.timed, self.constraints, self.compatibility, role_map
        )
        prompt = result["shots"][0]["provider_prompt"]
        self.assertIn("@Image1", prompt)
        self.assertIn("character identity", prompt)
        self.assertIn("source location", prompt)

    def test_bundle_rejects_project_id_mismatch(self):
        self.timed["project_id"] = "different-project"
        self.assertTrue(any("same project_id" in error for error in self.run_bundle()))


if __name__ == "__main__":
    unittest.main()
