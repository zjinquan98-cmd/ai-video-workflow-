"""Tests for fail-closed model route reference asset preflight."""
from __future__ import annotations

import unittest

from tools.model_route_preflight import validate_reference_assets


class ModelRoutePreflightTests(unittest.TestCase):
    def setUp(self):
        self.report = {
            "project_id": "p",
            "report_id": "kling-40",
            "target_route": {
                "provider": "Kling AI", "model_id": "Kling 4.0",
                "interface": "consumer_app", "model_version_status": "verified",
                "model_version": "Kling-4.0"
            },
            "checked_at": "2026-12-11T08:00:00Z",
            "verification_scope": "official_documentation",
            "adaptations": [],
            "overall_status": "READY",
            "requirements": [
                {"requirement_id": "image_to_video-req", "capability": "image_to_video", "status": "SUPPORTED",
                 "criticality": "required", "evidence_status": "verified", "evidence_refs": ["official-guide"]},
                {"requirement_id": "reference_to_video-req", "capability": "reference_to_video", "status": "SUPPORTED",
                 "criticality": "required", "evidence_status": "verified", "evidence_refs": ["official-guide"]},
                {"requirement_id": "reference_asset_roles-req", "capability": "reference_asset_roles", "status": "SUPPORTED",
                 "criticality": "required", "evidence_status": "verified", "evidence_refs": ["official-guide"]},
                {"requirement_id": "video_edit-req", "capability": "video_edit", "status": "SUPPORTED",
                 "criticality": "required", "evidence_status": "verified", "evidence_refs": ["official-guide"]},
                {"requirement_id": "reference_asset_count_limit-req", "capability": "reference_asset_count_limit", "status": "SUPPORTED",
                 "evidence_status": "verified", "evidence_refs": ["official-guide"], "criticality": "required",
                 "limit_value": 15, "limit_unit": "assets per task"},
                {"requirement_id": "video_reference_count_limit-req", "capability": "video_reference_count_limit", "status": "SUPPORTED",
                 "evidence_status": "verified", "evidence_refs": ["official-guide"], "criticality": "required",
                 "limit_value": 5, "limit_unit": "video clips per task"},
                {"requirement_id": "video_reference_duration_limit-req", "capability": "video_reference_duration_limit", "status": "SUPPORTED",
                 "evidence_status": "verified", "evidence_refs": ["official-guide"], "criticality": "required",
                 "limit_value": 30, "limit_unit": "seconds per task"},
                {"requirement_id": "voice_profile_reference-req", "capability": "voice_profile_reference", "status": "SUPPORTED",
                 "evidence_status": "verified", "evidence_refs": ["official-guide"], "criticality": "required",
                 "limit_value": 3, "limit_unit": "voice profiles per task"},
                {"requirement_id": "background_music_upload-req", "capability": "background_music_upload", "status": "UNSUPPORTED",
                 "evidence_status": "verified", "evidence_refs": ["official-guide"], "criticality": "optional"},
                {"requirement_id": "sound_effect_upload-req", "capability": "sound_effect_upload", "status": "UNSUPPORTED",
                 "evidence_status": "verified", "evidence_refs": ["official-guide"], "criticality": "optional"}
            ]
        }

    def test_cli_accepts_valid_manifest_and_schema_valid_report(self):
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            report = dict(self.report)
            report["target_route"] = dict(
                self.report["target_route"], model_version="Kling 4.0"
            )
            report_path = root / "report.json"
            manifest_path = root / "manifest.json"
            report_path.write_text(json.dumps(report), encoding="utf-8")
            manifest_path.write_text(json.dumps({
                "assets": [{"asset_id": "img-1", "asset_type": "image"}]
            }), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "tools.model_route_preflight",
                 "--compatibility-report", str(report_path),
                 "--asset-manifest", str(manifest_path)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('"status": "PASS"', result.stdout)

    def test_cli_blocks_invalid_compatibility_schema(self):
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            report_path = root / "report.json"
            manifest_path = root / "manifest.json"
            report_path.write_text(json.dumps({"overall_status": "READY"}), encoding="utf-8")
            manifest_path.write_text(json.dumps({"assets": []}), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-m", "tools.model_route_preflight",
                 "--compatibility-report", str(report_path),
                 "--asset-manifest", str(manifest_path)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn('"status": "BLOCKED"', result.stdout)
            self.assertIn("compatibility report", result.stdout)

    def test_valid_reference_pack_passes(self):
        assets = [
            {"asset_id": "img-1", "asset_type": "image"},
            {"asset_id": "vid-1", "asset_type": "video", "duration_seconds": 12},
            {"asset_id": "voice-1", "asset_type": "voice_profile"},
            {"asset_id": "element-1", "asset_type": "element"}
        ]
        self.assertEqual(validate_reference_assets(self.report, assets), [])

    def test_image_reference_requires_verified_image_capability(self):
        report = dict(self.report, requirements=[
            dict(item, status="UNSUPPORTED") if item["capability"] == "image_to_video" else item
            for item in self.report["requirements"]
        ])
        errors = validate_reference_assets(
            report, [{"asset_id": "img-1", "asset_type": "image"}]
        )
        self.assertTrue(any("image_to_video" in e and "verified SUPPORTED" in e for e in errors))

    def test_video_edit_clip_requires_verified_edit_capability(self):
        report = dict(self.report, requirements=[
            dict(item, status="UNKNOWN") if item["capability"] == "video_edit" else item
            for item in self.report["requirements"]
        ])
        errors = validate_reference_assets(
            report, [{"asset_id": "edit-1", "asset_type": "video_edit_clip", "duration_seconds": 8}]
        )
        self.assertTrue(any("video_edit" in e and "verified SUPPORTED" in e for e in errors))

    def test_background_music_upload_is_blocked(self):
        errors = validate_reference_assets(
            self.report, [{"asset_id": "music-1", "asset_type": "background_music"}]
        )
        self.assertTrue(any("background_music_upload" in e and "verified SUPPORTED" in e for e in errors))

    def test_sound_effect_upload_is_blocked(self):
        errors = validate_reference_assets(
            self.report, [{"asset_id": "sfx-1", "asset_type": "sound_effect"}]
        )
        self.assertTrue(any("sound_effect_upload" in e and "verified SUPPORTED" in e for e in errors))

    def test_voice_profile_quota_is_enforced(self):
        assets = [{"asset_id": f"voice-{i}", "asset_type": "voice_profile"} for i in range(4)]
        self.assertTrue(any("voice profile count 4 exceeds route limit 3" in e
                            for e in validate_reference_assets(self.report, assets)))

    def test_combined_reference_quota_is_enforced(self):
        assets = [{"asset_id": f"image-{i}", "asset_type": "image"} for i in range(16)]
        self.assertTrue(any("combined reference asset count 16 exceeds route limit 15" in e
                            for e in validate_reference_assets(self.report, assets)))

    def test_video_quota_combines_reference_elements_and_edit_clips(self):
        assets = [
            {"asset_id": "v1", "asset_type": "video", "duration_seconds": 3},
            {"asset_id": "v2", "asset_type": "video_element", "duration_seconds": 3},
            {"asset_id": "v3", "asset_type": "video_edit_clip", "duration_seconds": 3},
            {"asset_id": "v4", "asset_type": "video", "duration_seconds": 3},
            {"asset_id": "v5", "asset_type": "video_element", "duration_seconds": 3},
            {"asset_id": "v6", "asset_type": "video_edit_clip", "duration_seconds": 3}
        ]
        self.assertTrue(any("combined video asset count 6 exceeds route limit 5" in e
                            for e in validate_reference_assets(self.report, assets)))

    def test_combined_video_duration_is_enforced(self):
        assets = [
            {"asset_id": "v1", "asset_type": "video", "duration_seconds": 20},
            {"asset_id": "v2", "asset_type": "video_element", "duration_seconds": 11}
        ]
        self.assertTrue(any("combined video duration 31s exceeds route limit 30s" in e
                            for e in validate_reference_assets(self.report, assets)))

    def test_unverified_route_fails_closed(self):
        report = dict(self.report)
        report["target_route"] = dict(self.report["target_route"], model_version_status="unknown")
        errors = validate_reference_assets(report, [{"asset_id": "img-1", "asset_type": "image"}])
        self.assertTrue(any("target route identity must be verified" in e for e in errors))

    def test_unknown_compatibility_report_fails_closed(self):
        report = dict(self.report, overall_status="UNKNOWN")
        errors = validate_reference_assets(report, [{"asset_id": "img-1", "asset_type": "image"}])
        self.assertTrue(any("must be READY" in e for e in errors))

    def test_duplicate_asset_ids_are_rejected(self):
        assets = [
            {"asset_id": "same", "asset_type": "image"},
            {"asset_id": "same", "asset_type": "image"}
        ]
        self.assertTrue(any("duplicates asset_id 'same'" in e
                            for e in validate_reference_assets(self.report, assets)))

    def test_malformed_asset_type_is_reported_without_crashing(self):
        errors = validate_reference_assets(
            self.report, [{"asset_id": "bad", "asset_type": ["video"]}]
        )
        self.assertTrue(any("unsupported or unknown" in e for e in errors))

    def test_malformed_overall_status_is_reported_without_crashing(self):
        report = dict(self.report, overall_status=["READY"])
        errors = validate_reference_assets(report, [{"asset_id": "img-1", "asset_type": "image"}])
        self.assertTrue(any("must be READY" in e for e in errors))

    def test_missing_quota_evidence_fails_closed(self):
        report = dict(self.report, requirements=[
            item for item in self.report["requirements"]
            if item["capability"] != "reference_asset_count_limit"
        ])
        errors = validate_reference_assets(report, [{"asset_id": "img-1", "asset_type": "image"}])
        self.assertTrue(any("reference_asset_count_limit" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
