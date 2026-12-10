"""Tests for normalized video request routing; no live provider calls."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.video_generation_router import VideoRoutingError, dispatch_request, validate_request


class VideoGenerationRouterTests(unittest.TestCase):
    def request(self, platform):
        return {
            "schema_version": "1.0.0",
            "project_id": "project-1",
            "shot_id": "shot-01",
            "platform": platform,
            "prompt": "A continuous handheld cinematic shot.",
        }

    def test_kling_web_app_returns_manual_handoff_without_api_submission(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"kling-handoff.json"
            record=dispatch_request(self.request("kling"),out)
        self.assertEqual(record["result"]["status"],"MANUAL_HANDOFF")
        self.assertEqual(record["result"]["handoff_mode"],"KLING_WEB_APP")
        self.assertIsNone(record["result"]["provider_task_id"])
        self.assertIn("displayed cost",record["result"]["instructions"])
        self.assertIn("Do not assume developer API access",record["result"]["instructions"])

    def test_muse_returns_explicit_manual_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "muse-task.json"
            record = dispatch_request(self.request("muse"), out)
            self.assertEqual(record["result"]["status"], "MANUAL_HANDOFF")
            self.assertIsNone(record["result"]["provider_task_id"])
            self.assertEqual(record["result"]["handoff_mode"], "META_PERSONAL_AGENT")
            self.assertIn("Meta Muse personal agent", record["result"]["instructions"])
            self.assertIn("passwords", record["result"]["instructions"])
            self.assertTrue(out.is_file())
            self.assertEqual(json.loads(out.read_text())["result"]["status"], "MANUAL_HANDOFF")

    def test_libtv_returns_explicit_manual_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = dispatch_request(self.request("libtv"), Path(tmp) / "libtv.json")
        self.assertEqual(record["result"]["status"], "MANUAL_HANDOFF")
        self.assertEqual(record["result"]["handoff_mode"], "LIBTV_AGENT_PLUGIN")
        self.assertIn("authorized LibTV agent plugin", record["result"]["instructions"])

    def test_reference_asset_paths_reject_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "real.png"
            target.write_bytes(b"image")
            link = root / "linked.png"
            link.symlink_to(target)
            request = self.request("jimeng_visual")
            request["first_frame_path"] = "linked.png"
            with self.assertRaisesRegex(VideoRoutingError, "must not be a symbolic link"):
                dispatch_request(request, root / "blocked.json", repo_root=root, allow_live_submit=True)

    def test_jimeng_routes_to_direct_visual_adapter(self):
        expected = {"platform": "jimeng-volcengine-visual", "provider_task_id": "j-1", "status": "SUBMITTED"}
        with tempfile.TemporaryDirectory() as tmp, patch(
            "adapters.jimeng_visual.submit_video", return_value=expected
        ) as submit:
            request = self.request("jimeng_visual")
            request["aspect_ratio"] = "9:16"
            record = dispatch_request(request, Path(tmp) / "jimeng.json", allow_live_submit=True)
        self.assertEqual(record["result"], expected)
        self.assertEqual(submit.call_args.args[0], request["prompt"])
        self.assertEqual(submit.call_args.kwargs["aspect_ratio"], "9:16")
        self.assertTrue(submit.call_args.kwargs["allow_live_submit"])

    def test_jimeng_accepts_first_frame_reference_asset_and_maps_it_to_adapter(self):
        expected = {"platform": "jimeng-volcengine-visual", "provider_task_id": "j-asset", "status": "SUBMITTED"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "first.png").write_bytes(b"image-bytes")
            request = self.request("jimeng_visual")
            request["reference_assets"] = [{"kind": "first_frame", "path": "first.png"}]
            with patch("adapters.jimeng_visual.submit_video", return_value=expected) as submit:
                dispatch_request(request, root / "jimeng-asset.json", repo_root=root, allow_live_submit=True)
        self.assertEqual(submit.call_args.kwargs["image_path"], root / "first.png")

    def test_direct_routes_reject_uncompiled_continuity_and_audio_cue_ids(self):
        for platform in ("jimeng_visual", "volcengine_ark", "kling_api"):
            with self.subTest(platform=platform), tempfile.TemporaryDirectory() as tmp:
                request = self.request(platform)
                request["continuity_context"] = {"character_identity_and_state":"same adult character, unchanged identity and state","wardrobe_and_accessories":"same blue coat","props_and_ownership":"same bag remains with character","spatial_blocking":"character stays frame left","camera_and_lens":"handheld eye-level 35mm equivalent","lighting_and_exposure":"constant soft daylight and exposure","audio_and_sync":"continuous ambience, no dialogue sync requirement","continuity_constraints":"no cuts or teleportation"}
                with self.assertRaisesRegex(VideoRoutingError, "does not compile structured continuity_context"):
                    dispatch_request(request, Path(tmp) / "continuity.json", allow_live_submit=True)
            with self.subTest(platform=platform + "-audio"), tempfile.TemporaryDirectory() as tmp:
                request = self.request(platform)
                request["audio_cue_ids"] = ["ambience-01"]
                with self.assertRaisesRegex(VideoRoutingError, "does not resolve audio_cue_ids"):
                    dispatch_request(request, Path(tmp) / "audio.json", allow_live_submit=True)

    def test_direct_provider_routes_require_explicit_live_submit_opt_in(self):
        for platform in ("jimeng_visual", "volcengine_ark", "kling_api"):
            with self.subTest(platform=platform), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(VideoRoutingError, "live provider submission is disabled"):
                    dispatch_request(self.request(platform), Path(tmp) / "blocked.json")

    def test_jimeng_rejects_unsupported_options_instead_of_dropping_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            request = self.request("jimeng_visual")
            request["duration_seconds"] = 10
            with self.assertRaisesRegex(VideoRoutingError, "does not currently expose"):
                dispatch_request(request, Path(tmp) / "unsupported.json", allow_live_submit=True)

    def test_kling_rejects_aspect_ratio_when_first_frame_is_supplied(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "first.png").write_bytes(b"image-bytes")
            request = self.request("kling_api")
            request.update({"aspect_ratio": "16:9", "first_frame_path": "first.png"})
            with self.assertRaisesRegex(VideoRoutingError, "derives aspect ratio from the first frame"):
                dispatch_request(request, root / "kling.json", repo_root=root, allow_live_submit=True)

    def test_kling_rejects_aspect_ratio_with_first_frame_reference_asset(self):
        with tempfile.TemporaryDirectory() as tmp:
            request = self.request("kling_api")
            request.update({
                "aspect_ratio": "16:9",
                "reference_assets": [{"kind": "first_frame", "path": "refs/first.png"}],
            })
            with self.assertRaisesRegex(VideoRoutingError, "derives aspect ratio from the first frame"):
                dispatch_request(request, Path(tmp) / "kling.json", allow_live_submit=True)

    def test_kling_routes_to_official_adapter_with_options_and_first_frame(self):
        expected = {"platform": "kling", "provider_task_id": "k-1", "status": "SUBMITTED"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "first.png").write_bytes(b"image-bytes")
            request = self.request("kling_api")
            request.update({"duration_seconds": 10, "resolution": "1080p",
                            "generate_audio": True, "dynamic_range": "sdr",
                            "first_frame_path": "first.png"})
            with patch("adapters.kling_video.submit_video", return_value=expected) as submit:
                record = dispatch_request(request, root / "kling.json", repo_root=root, allow_live_submit=True)
        self.assertEqual(record["result"], expected)
        self.assertEqual(submit.call_args.args[1], {"duration": 10, "resolution": "1080p",
                         "generate_audio": True, "dynamic_range": "sdr"})
        self.assertEqual(submit.call_args.kwargs["first_frame_path"], root / "first.png")
        self.assertTrue(submit.call_args.kwargs["allow_live_submit"])

    def test_kling_accepts_first_frame_reference_asset_and_maps_it_to_adapter(self):
        expected = {"platform": "kling", "provider_task_id": "k-asset", "status": "SUBMITTED"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "first.png").write_bytes(b"image-bytes")
            request = self.request("kling_api")
            request["reference_assets"] = [{"kind": "first_frame", "path": "first.png"}]
            with patch("adapters.kling_video.submit_video", return_value=expected) as submit:
                dispatch_request(request, root / "kling-asset.json", repo_root=root, allow_live_submit=True)
        self.assertEqual(submit.call_args.kwargs["first_frame_path"], root / "first.png")

    def test_kling_blocks_unimplemented_omni_reference_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            request = self.request("kling_api")
            request["reference_assets"] = [{"kind":"reference_image","path":"ref.png"}]
            with self.assertRaisesRegex(VideoRoutingError, "reference asset kind: reference_image"):
                dispatch_request(request, Path(tmp) / "blocked.json", allow_live_submit=True)

    def test_ark_routes_with_platform_specific_option_mapping(self):
        expected = {"platform": "volcengine-ark", "provider_task_id": "a-1", "status": "SUBMITTED"}
        with tempfile.TemporaryDirectory() as tmp, patch(
            "adapters.volcengine_video.submit_video", return_value=expected
        ) as submit:
            request = self.request("volcengine_ark")
            request.update({"duration_seconds": 5, "aspect_ratio": "16:9", "generate_audio": True})
            record = dispatch_request(request, Path(tmp) / "ark.json", allow_live_submit=True)
        self.assertEqual(record["result"], expected)
        self.assertEqual(submit.call_args.args[1], {"ratio": "16:9", "duration": 5, "generate_audio": True})

    def test_router_rejects_undeclared_provider_controls_before_dispatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            request = self.request("volcengine_ark")
            request["dynamic_range"] = "hdr"
            with self.assertRaisesRegex(VideoRoutingError, "does not currently expose dynamic_range"):
                dispatch_request(request, Path(tmp) / "undeclared.json", allow_live_submit=True)

    def test_manual_route_accepts_unknown_seed_and_dynamic_range_for_preflight(self):
        with tempfile.TemporaryDirectory() as tmp:
            request = self.request("muse")
            request["seed"] = 12345
            request["dynamic_range"] = "sdr"
            record = dispatch_request(request, Path(tmp) / "muse-unknown-controls.json")
        self.assertEqual(record["canonical_request"]["seed"], 12345)
        self.assertEqual(record["canonical_request"]["dynamic_range"], "sdr")
        self.assertEqual(record["result"]["status"], "MANUAL_HANDOFF")

    def test_router_record_preserves_canonical_request_and_contract_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            request = self.request("muse")
            request["prompt"] = "  A continuous handheld cinematic shot.\\nKeep exact spacing.  "
            request["audio_cue_ids"] = ["ambience-01"]
            request["continuity_context"] = {
                "character_identity_and_state": "same person",
                "wardrobe_and_accessories": "same jacket",
                "props_and_ownership": "same bag",
                "spatial_blocking": "left to right",
                "camera_and_lens": "handheld wide",
                "lighting_and_exposure": "warm practical light",
                "audio_and_sync": "room tone continuous",
                "continuity_constraints": "no jump cuts"
            }
            record = dispatch_request(request, Path(tmp) / "muse.json")
        self.assertEqual(record["canonical_request"], request)
        expected_prompt_hash = hashlib.sha256(request["prompt"].encode("utf-8")).hexdigest()
        expected_request_hash = hashlib.sha256(
            json.dumps(request, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        self.assertEqual(record["canonical_prompt_sha256"], expected_prompt_hash)
        self.assertEqual(record["request_sha256"], expected_request_hash)
        self.assertNotEqual(record["canonical_prompt_sha256"], record["request_sha256"])
        self.assertEqual(record["provider_capability_contract"]["schema_version"], "1.0.0")
        self.assertEqual(len(record["provider_capability_contract"]["sha256"]), 64)

    def test_ark_reference_input_is_blocked_until_upload_is_implemented(self):
        with tempfile.TemporaryDirectory() as tmp:
            request = self.request("volcengine_ark")
            request["first_frame_path"] = "examples/frame.png"
            with self.assertRaisesRegex(VideoRoutingError, "does not currently expose first_frame_path"):
                dispatch_request(request, Path(tmp) / "blocked.json", allow_live_submit=True)

    def test_rejects_invalid_platform_and_output_overwrite(self):
        request = self.request("unknown")
        with self.assertRaises(VideoRoutingError):
            validate_request(request)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "existing.json"
            out.write_text("{}")
            with self.assertRaisesRegex(VideoRoutingError, "already exists"):
                dispatch_request(self.request("muse"), out)

    def test_rejects_path_traversal_for_jimeng_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            request = self.request("jimeng_visual")
            request["first_frame_path"] = "../outside.png"
            with self.assertRaisesRegex(VideoRoutingError, "escapes repository root"):
                dispatch_request(request, Path(tmp) / "bad.json", allow_live_submit=True)


if __name__ == "__main__":
    unittest.main()
