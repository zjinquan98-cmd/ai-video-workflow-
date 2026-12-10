"""Tests for the unified platform handoff bundle; no provider calls or credit use."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.platform_handoff_bundle import PlatformBundleError, build_bundle, compile_bundle


class PlatformHandoffBundleTests(unittest.TestCase):
    def request(self, platform, shot_id):
        return {
            "schema_version": "1.0.0",
            "project_id": "project-1",
            "shot_id": shot_id,
            "platform": platform,
            "prompt": f"Canonical prompt for {shot_id}. Preserve verbatim.",
            "aspect_ratio": "16:9",
            "duration_seconds": 10,
            "generate_audio": True,
        }

    def test_splits_muse_libtv_and_direct_requests(self):
        jimeng = self.request("jimeng_visual", "shot-03")
        jimeng.pop("duration_seconds")
        jimeng.pop("generate_audio")
        requests = [
            self.request("muse", "shot-01"),
            self.request("libtv", "shot-02"),
            jimeng,
            self.request("volcengine_ark", "shot-04"),
        ]
        outputs = build_bundle(requests)
        self.assertIn("muse-handoff.md", outputs)
        self.assertIn("libtv-handoff.md", outputs)
        self.assertIn("direct-provider-requests.json", outputs)
        self.assertIn("handoff-manifest.json", outputs)
        manifest = json.loads(outputs["handoff-manifest.json"])
        self.assertEqual(manifest["request_count"], 4)
        first_request = requests[0]
        self.assertEqual(manifest["request_sha256"][0]["canonical_prompt_sha256"], hashlib.sha256(first_request["prompt"].encode("utf-8")).hexdigest())
        self.assertNotEqual(manifest["request_sha256"][0]["sha256"], manifest["request_sha256"][0]["canonical_prompt_sha256"])
        self.assertEqual(manifest["platform_counts"], {
            "jimeng_visual": 1, "libtv": 1, "muse": 1, "volcengine_ark": 1
        })
        self.assertFalse(manifest["provider_submission_performed"])
        self.assertFalse(manifest["credits_spent"])
        direct = json.loads(outputs["direct-provider-requests.json"])
        self.assertEqual([item["shot_id"] for item in direct], ["shot-03", "shot-04"])

    def test_splits_kling_app_handoff_and_kling_api_direct_request(self):
        app=self.request("kling","shot-app")
        api=self.request("kling_api","shot-api")
        outputs=build_bundle([app,api])
        self.assertIn("kling-handoff.md",outputs)
        self.assertIn("direct-provider-requests.json",outputs)
        self.assertIn("Canonical prompt for shot-app. Preserve verbatim.",outputs["kling-handoff.md"])
        direct=json.loads(outputs["direct-provider-requests.json"])
        self.assertEqual([item["platform"] for item in direct],["kling_api"])
        manifest=json.loads(outputs["handoff-manifest.json"])
        self.assertEqual(manifest["platform_counts"],{"kling":1,"kling_api":1})

    def test_kling_api_preflight_rejects_unsupported_duration_and_omni_assets(self):
        request=self.request("kling_api","shot-api")
        request["duration_seconds"]=2
        with self.assertRaisesRegex(PlatformBundleError,"3 to 30"):
            build_bundle([request])
        request=self.request("kling_api","shot-api")
        request["reference_assets"]=[{"kind":"reference_image","path":"refs/a.png"}]
        with self.assertRaisesRegex(PlatformBundleError,"reference asset kind: reference_image"):
            build_bundle([request])

    def test_preserves_canonical_prompts_in_platform_handoffs(self):
        outputs = build_bundle([
            self.request("muse", "shot-01"),
            self.request("libtv", "shot-02"),
        ])
        self.assertIn("Canonical prompt for shot-01. Preserve verbatim.", outputs["muse-handoff.md"])
        self.assertIn("Canonical prompt for shot-02. Preserve verbatim.", outputs["libtv-handoff.md"])


    def test_rejects_unsupported_jimeng_options_during_bundle_preflight(self):
        request = self.request("jimeng_visual", "shot-jimeng")
        with self.assertRaisesRegex(PlatformBundleError, "does not currently expose.*duration_seconds"):
            build_bundle([request])

    def test_rejects_jimeng_reference_assets_during_bundle_preflight(self):
        request = self.request("jimeng_visual", "shot-jimeng")
        request.pop("duration_seconds")
        request.pop("generate_audio")
        request["reference_assets"] = [{"kind": "reference_image", "path": "refs/actor.png"}]
        with self.assertRaisesRegex(PlatformBundleError, "reference asset kind: reference_image"):
            build_bundle([request])

    def test_bundle_accepts_jimeng_first_frame_reference_asset(self):
        request = self.request("jimeng_visual", "shot-jimeng")
        request.pop("duration_seconds")
        request.pop("generate_audio")
        request["reference_assets"] = [{"kind": "first_frame", "path": "refs/first.png"}]
        outputs = build_bundle([request])
        direct = json.loads(outputs["direct-provider-requests.json"])
        self.assertEqual(direct[0]["reference_assets"][0]["kind"], "first_frame")

    def test_rejects_overlong_jimeng_prompt_during_bundle_preflight(self):
        request = self.request("jimeng_visual", "shot-jimeng")
        request.pop("duration_seconds")
        request.pop("generate_audio")
        request["prompt"] = "x" * 801
        with self.assertRaisesRegex(PlatformBundleError, "800 characters"):
            build_bundle([request])

    def test_rejects_ark_reference_assets_during_bundle_preflight(self):
        request = self.request("volcengine_ark", "shot-ark")
        request["first_frame_path"] = "refs/first.png"
        with self.assertRaisesRegex(PlatformBundleError, "first_frame_path"):
            build_bundle([request])

    def test_rejects_duplicate_shots_and_mixed_projects(self):
        request = self.request("muse", "shot-01")
        with self.assertRaisesRegex(PlatformBundleError, "duplicate"):
            build_bundle([request, request])
        other = self.request("libtv", "shot-02")
        other["project_id"] = "project-2"
        with self.assertRaisesRegex(PlatformBundleError, "same project"):
            build_bundle([request, other])

    def test_compiles_bundle_atomically_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "requests.json"
            output = root / "handoff"
            source.write_text(json.dumps([
                self.request("muse", "shot-01"),
                self.request("libtv", "shot-02"),
            ]), encoding="utf-8")
            result = compile_bundle(source, output)
            self.assertEqual(result["status"], "PASS")
            self.assertFalse(result["provider_submission_performed"])
            self.assertFalse(result["credits_spent"])
            self.assertTrue((output / "muse-handoff.md").is_file())
            self.assertTrue((output / "libtv-handoff.md").is_file())
            self.assertTrue((output / "handoff-manifest.json").is_file())
            with self.assertRaisesRegex(PlatformBundleError, "already exists"):
                compile_bundle(source, output)

    def test_rejects_symlink_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.json"
            source.write_text("[]", encoding="utf-8")
            linked = root / "linked.json"
            linked.symlink_to(source)
            with self.assertRaisesRegex(PlatformBundleError, "regular file"):
                compile_bundle(linked, root / "bundle")


    def test_capability_contract_rejects_ark_first_frame_and_kling_reference_video(self):
        ark = self.request("volcengine_ark", "shot-ark")
        ark.pop("generate_audio")
        with self.assertRaisesRegex(PlatformBundleError, "first_frame_path"):
            build_bundle([ark | {"first_frame_path": "refs/first.png"}])

        kling = self.request("kling_api", "shot-kling")
        kling.pop("aspect_ratio")
        kling["reference_assets"] = [{"kind": "reference_video", "path": "refs/style.mp4"}]
        with self.assertRaisesRegex(PlatformBundleError, "reference asset kind: reference_video"):
            build_bundle([kling])

    def test_bundle_accepts_kling_first_frame_reference_asset(self):
        request = self.request("kling_api", "shot-kling")
        request.pop("aspect_ratio")
        request["reference_assets"] = [{"kind": "first_frame", "path": "refs/first.png"}]
        outputs = build_bundle([request])
        direct = json.loads(outputs["direct-provider-requests.json"])
        self.assertEqual(direct[0]["reference_assets"][0]["kind"], "first_frame")

    def test_capability_contract_accepts_kling_first_frame_without_explicit_ratio(self):
        request = self.request("kling_api", "shot-kling")
        request.pop("aspect_ratio")
        request["first_frame_path"] = "refs/first.png"
        outputs = build_bundle([request])
        direct = json.loads(outputs["direct-provider-requests.json"])
        self.assertEqual(direct[0]["first_frame_path"], "refs/first.png")

    def test_manual_routes_keep_prompt_and_mark_unknown_capabilities_for_preflight(self):
        requests = [
            self.request("muse", "shot-muse"),
            self.request("libtv", "shot-libtv"),
            self.request("kling", "shot-kling-app"),
        ]
        outputs = build_bundle(requests)
        for platform, prompt in [
            ("muse", "Canonical prompt for shot-muse. Preserve verbatim."),
            ("libtv", "Canonical prompt for shot-libtv. Preserve verbatim."),
            ("kling", "Canonical prompt for shot-kling-app. Preserve verbatim."),
        ]:
            filename = {"muse": "muse-handoff.md", "libtv": "libtv-handoff.md", "kling": "kling-handoff.md"}[platform]
            self.assertIn(prompt, outputs[filename])

        manifest = json.loads(outputs["handoff-manifest.json"])
        for platform in ("muse", "libtv", "kling"):
            self.assertTrue(manifest["adaptation_notes"][platform]["preflight_required"])
            self.assertTrue(manifest["adaptation_notes"][platform]["unknown_or_ui_dependent_capabilities"])
        self.assertEqual(manifest["provider_capability_contract"]["schema_version"], "1.0.0")
        self.assertEqual(len(manifest["provider_capability_contract"]["sha256"]), 64)

    def test_all_manual_handoffs_preserve_continuity_audio_and_reference_locators(self):
        continuity = {
            "character_identity_and_state": "same actor, same pose state",
            "wardrobe_and_accessories": "blue coat, brass watch",
            "props_and_ownership": "same red suitcase in actor's right hand",
            "spatial_blocking": "actor moves left to right across doorway",
            "camera_and_lens": "handheld 35mm equivalent, continuous follow",
            "lighting_and_exposure": "warm practical key, exposure remains stable",
            "audio_and_sync": "continuous room tone, footsteps synchronized",
            "continuity_constraints": "no jump cut, no prop teleportation"
        }
        requests = []
        for platform, shot in (("muse", "muse-rich"), ("libtv", "libtv-rich"), ("kling", "kling-rich")):
            request = self.request(platform, shot)
            request["continuity_context"] = continuity
            request["audio_cue_ids"] = ["room-tone-01", "footsteps-02"]
            request["reference_assets"] = [
                {"kind": "reference_image", "path": "refs/actor.png"},
                {"kind": "reference_video", "path": "refs/movement.mp4"}
            ]
            requests.append(request)

        outputs = build_bundle(requests)
        for platform, filename in (
            ("muse", "muse-handoff.md"),
            ("libtv", "libtv-handoff.md"),
            ("kling", "kling-handoff.md")
        ):
            artifact = outputs[filename]
            self.assertIn("same actor, same pose state", artifact)
            self.assertIn("room-tone-01, footsteps-02", artifact)
            self.assertIn("refs/actor.png", artifact)
            self.assertIn("refs/movement.mp4", artifact)
            self.assertIn("no jump cut, no prop teleportation", artifact)

        manifest = json.loads(outputs["handoff-manifest.json"])
        for platform in ("muse", "libtv", "kling"):
            self.assertIn("seed", manifest["adaptation_notes"][platform]["unknown_or_ui_dependent_capabilities"])
            self.assertIn("dynamic_range", manifest["adaptation_notes"][platform]["unknown_or_ui_dependent_capabilities"])

    def test_direct_provider_bundle_rejects_uncompiled_continuity_and_audio_cues(self):
        for platform in ("jimeng_visual", "volcengine_ark", "kling_api"):
            request = self.request(platform, f"shot-{platform}")
            if platform == "jimeng_visual":
                request.pop("duration_seconds")
                request.pop("generate_audio")
            request["continuity_context"] = {"character_identity_and_state":"same adult character, unchanged identity and state","wardrobe_and_accessories":"same blue coat","props_and_ownership":"same bag remains with character","spatial_blocking":"character stays frame left","camera_and_lens":"handheld eye-level 35mm equivalent","lighting_and_exposure":"constant soft daylight and exposure","audio_and_sync":"continuous ambience, no dialogue sync requirement","continuity_constraints":"no cuts or teleportation"}
            with self.subTest(platform=platform), self.assertRaisesRegex(PlatformBundleError, "does not compile structured continuity_context"):
                build_bundle([request])

            request.pop("continuity_context")
            request["audio_cue_ids"] = ["ambience-01"]
            with self.subTest(platform=platform + "-audio"), self.assertRaisesRegex(PlatformBundleError, "does not resolve audio_cue_ids"):
                build_bundle([request])

    def test_capability_contract_fails_closed_for_unsupported_controls(self):
        request = self.request("jimeng_visual", "shot-jimeng")
        request.pop("duration_seconds")
        request.pop("generate_audio")
        request["resolution"] = "1080p"
        with self.assertRaisesRegex(PlatformBundleError, "resolution"):
            build_bundle([request])

    def test_machine_readable_provider_capability_contract_matches_routes(self):
        root = Path(__file__).resolve().parents[2]
        contract = json.loads((root / "contracts" / "provider-capabilities.json").read_text(encoding="utf-8"))
        request_schema = json.loads((root / "contracts" / "video-generation-request.schema.json").read_text(encoding="utf-8"))
        routes = contract["routes"]
        self.assertEqual(set(routes), set(request_schema["properties"]["platform"]["enum"]))
        self.assertTrue(contract["policy"]["canonical_prompt_immutable"])
        self.assertEqual(contract["policy"]["unsupported_fields"], "reject")
        self.assertFalse(contract["policy"]["live_submission_default"])
        for route, spec in routes.items():
            self.assertIn(spec["mode"], {"manual_handoff", "guarded_api"})
            self.assertEqual(spec["prompt"]["preservation"], "verbatim")
            for capability, status in spec["controls"].items():
                self.assertIn(status, {"supported", "unsupported", "unknown", "manual_ui_dependent"})
            if spec["mode"] == "manual_handoff":
                self.assertTrue(all(value in {"unknown", "manual_ui_dependent"} for value in spec["controls"].values()))
        jimeng = routes["jimeng_visual"]
        self.assertEqual(jimeng["prompt"]["maximum_characters"], 800)
        self.assertEqual(jimeng["controls"]["duration"], "unsupported")
        self.assertEqual(routes["volcengine_ark"]["controls"]["reference_images"], "unsupported")
        self.assertEqual(routes["kling_api"]["controls"]["first_frame"], "supported")
        self.assertEqual(routes["kling_api"]["controls"]["reference_video"], "unsupported")

if __name__ == "__main__":
    unittest.main()
