"""Tests for external module adapter protocol and persisted artifacts."""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.module_executor import (
    execute_module,
    ModuleExecutionError,
    _validate_m07_pass_claim,
    _validate_m06_media_delivery,
    M07_REQUIRED_RELEASE_CHECKS,
)

ROOT = Path(__file__).resolve().parents[2]


def adapter_script(path: Path, *, wrong_project=False, wrong_output=False):
    envelope = {
        "schema_version":"1.0.0","project_id":"wrong-project" if wrong_project else "p1",
        "task_id":"t1","module_id":"M01","status":"PASS","contract_version":"1.0.0",
        "module_version":"1.0.0","input_artifacts":[],
        "artifacts":[{
            "artifact_id":"story001","artifact_type":"story_concept" if not wrong_output else "unknown_output",
            "title":"Test story","version":"1.0.0","source_module_id":"M01",
            "source_task_id":"t1","content_ref":"placeholder"
        }],
        "decisions":[],"warnings":[],"errors":[],
        "validation_results":[{
            "check_id":"adapter-fixture","status":"PASS","method":"TOOL_EXECUTION",
            "summary":"Synthetic adapter fixture returned a structured result.",
            "evidence_refs":["adapter-fixture://result"]
        }]
    }
    response={"envelope":envelope,"artifact_payloads":{"story001":{"title":"Fixture story","beats":["A","B"]}},"adapter_metadata":{"provider_protocol":"synthetic-test","model":"fixture-model"}}
    path.write_text(
        "import json,sys\n"
        "sys.stdin.read()\n"
        "print("+repr(json.dumps(response))+")\n",
        encoding="utf-8"
    )


AUDIO_REVIEW_CATEGORIES = [
    "dialogue_accuracy",
    "speaker_attribution",
    "intelligibility_pronunciation",
    "voice_consistency",
    "foley_effects_realism_timing",
    "ambience_continuity",
    "music_balance",
    "clipping_distortion_noise",
    "stereo_channel_integrity",
    "audio_video_sync_perceived",
]


def m07_pass_claim_fixture():
    video_sha = "a" * 64
    audio_input = {
        "project_id": "p1",
        "video_asset_id": "video001",
        "video_file_name": "final.mp4",
        "video_sha256": video_sha,
        "audio_stream_ordinal": 0,
        "reviewer_ref": "reviewer-fixture",
        "reviewed_at_utc": "2026-12-10T12:00:00+00:00",
        "playback_completed": True,
        "reviewed_duration_seconds": 10.0,
        "playback_method": "full-duration local playback",
        "assessments": {name: {"status": "PASS"} for name in AUDIO_REVIEW_CATEGORIES},
    }
    input_text = json.dumps(audio_input, sort_keys=True)
    input_sha = hashlib.sha256(input_text.encode("utf-8")).hexdigest()
    audio_report = {
        "report_version": "1.0.0",
        "project_id": "p1",
        "video_asset_id": "video001",
        "video_file_name": "final.mp4",
        "video_sha256": video_sha,
        "audio_stream_ordinal": 0,
        "reviewer_ref": "reviewer-fixture",
        "reviewed_at_utc": "2026-12-10T12:00:00+00:00",
        "playback_completed": True,
        "reviewed_duration_seconds": 10.0,
        "playback_method": "full-duration local playback",
        "review_input_sha256": input_sha,
        "assessment_count": 10,
        "category_summary": {
            name: {"PASS": 1, "FAIL": 0, "BLOCKED": 0, "NOT RUN": 0}
            for name in AUDIO_REVIEW_CATEGORIES
        },
        "failed_assessments": [],
        "status": "PASS",
        "acceptance_boundary": "Synthetic test fixture; not a real human listening review.",
    }
    check_ids = [
        "source_media_identity", "frame_plan_provenance", "timeline_asset_provenance",
        "structured_continuity", "frame_evidence_integrity", "visual_review_provenance",
        "frame_shot_coverage", "visual_review", "audio_video_sync", "technical_media_qc",
        "shot_media_acceptance", "render_provenance", "source_render_frame_comparison",
        "temporal_video_quality_review", "audio_listening_review",
    ]
    gate_report = {
        "report_version": "1.0.0",
        "project_id": "p1",
        "video_asset_id": "video001",
        "video_file_name": "final.mp4",
        "video_sha256": video_sha,
        "generated_at_utc": "2026-12-10T12:01:00+00:00",
        "status": "PASS",
        "check_count": len(check_ids),
        "pass_count": len(check_ids),
        "fail_count": 0,
        "blocked_count": 0,
        "review_required_count": 0,
        "not_run_count": 0,
        "checks": [
            {"check_id": name, "status": "PASS", "details": "Synthetic fixture only."}
            for name in check_ids
        ],
        "scope_boundary": "Synthetic test fixture; not a real media release decision.",
    }
    envelope = {
        "module_id": "M07",
        "status": "PASS",
        "artifacts": [
            {"artifact_id": "gate", "artifact_type": "release_gate_report"},
            {"artifact_id": "audio", "artifact_type": "audio_review_report"},
        ],
    }
    request = {"module_id": "M07", "project_id": "p1"}
    payloads = {"gate": gate_report, "audio": audio_report}
    inputs = [{
        "reference": {"artifact_type": "audio_review_input"},
        "content_text": input_text,
        "content_sha256": input_sha,
    }]
    return envelope, payloads, request, inputs


def m06_pass_claim_fixture(repo_root):
    video_path = repo_root / "renders" / "final.mp4"
    video_path.parent.mkdir(parents=True)
    video_bytes = b"synthetic MP4 bytes for path/hash contract test"
    video_path.write_bytes(video_bytes)
    video_hash = hashlib.sha256(video_bytes).hexdigest()
    video = {
        "report_version": "1.0.0",
        "project_id": "p1",
        "video_asset_id": "video001",
        "file_name": "final.mp4",
        "file_path": "renders/final.mp4",
        "media_type": "video/mp4",
        "size_bytes": len(video_bytes),
        "sha256": video_hash,
    }
    export = {
        "report_version": "1.0.0",
        "project_id": "p1",
        "video_asset_id": "video001",
        "edited_video_artifact_id": "video",
        "file_name": "final.mp4",
        "media_type": "video/mp4",
        "size_bytes": len(video_bytes),
        "sha256": video_hash,
        "exported_at_utc": "2026-12-10T12:00:00+00:00",
        "delivery": {
            "container": "mp4",
            "video_codec": "h264",
            "audio_codec": "aac",
            "width": 1920,
            "height": 1080,
            "frame_rate_fps": 30.0,
            "duration_seconds": 10.0,
        },
    }
    envelope = {
        "module_id": "M06",
        "status": "PASS",
        "artifacts": [
            {"artifact_id": "video", "artifact_type": "edited_video"},
            {"artifact_id": "export", "artifact_type": "export_manifest"},
        ],
    }
    request = {"module_id": "M06", "project_id": "p1"}
    return envelope, {"video": video, "export": export}, request


class ModuleExecutorTests(unittest.TestCase):
    def test_m06_pass_requires_hash_verified_rendered_video_and_export_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope, payloads, request = m06_pass_claim_fixture(root)
            _validate_m06_media_delivery(envelope, payloads, request, root)

    def test_m06_pass_rejects_missing_video_or_export_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope, payloads, request = m06_pass_claim_fixture(root)
            envelope["artifacts"] = [item for item in envelope["artifacts"] if item["artifact_type"] != "edited_video"]
            with self.assertRaisesRegex(ModuleExecutionError, "exactly one edited_video"):
                _validate_m06_media_delivery(envelope, payloads, request, root)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope, payloads, request = m06_pass_claim_fixture(root)
            envelope["artifacts"] = [item for item in envelope["artifacts"] if item["artifact_type"] != "export_manifest"]
            with self.assertRaisesRegex(ModuleExecutionError, "exactly one export_manifest"):
                _validate_m06_media_delivery(envelope, payloads, request, root)

    def test_m06_pass_rejects_stale_hash_and_path_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope, payloads, request = m06_pass_claim_fixture(root)
            payloads["video"]["sha256"] = "b" * 64
            payloads["export"]["sha256"] = "b" * 64
            with self.assertRaisesRegex(ModuleExecutionError, "sha256 does not match"):
                _validate_m06_media_delivery(envelope, payloads, request, root)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope, payloads, request = m06_pass_claim_fixture(root)
            payloads["video"]["file_path"] = "../outside.mp4"
            with self.assertRaisesRegex(ModuleExecutionError, "normalized repository-relative path"):
                _validate_m06_media_delivery(envelope, payloads, request, root)

    def test_m06_pass_rejects_export_manifest_identity_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope, payloads, request = m06_pass_claim_fixture(root)
            payloads["export"]["edited_video_artifact_id"] = "other-video"
            with self.assertRaisesRegex(ModuleExecutionError, "does not reference the exact edited_video"):
                _validate_m06_media_delivery(envelope, payloads, request, root)

    def test_m07_pass_requires_complete_schema_valid_release_and_audio_reports(self):
        envelope, payloads, request, inputs = m07_pass_claim_fixture()
        _validate_m07_pass_claim(envelope, payloads, request, inputs)

    def test_m07_pass_rejects_missing_release_gate_report(self):
        envelope, payloads, request, inputs = m07_pass_claim_fixture()
        envelope["artifacts"] = [item for item in envelope["artifacts"] if item["artifact_type"] != "release_gate_report"]
        with self.assertRaisesRegex(ModuleExecutionError, "exactly one release_gate_report"):
            _validate_m07_pass_claim(envelope, payloads, request, inputs)

    def test_m07_pass_rejects_incomplete_or_nonpass_release_checks(self):
        envelope, payloads, request, inputs = m07_pass_claim_fixture()
        payloads["gate"]["checks"] = [
            item for item in payloads["gate"]["checks"] if item["check_id"] != "audio_listening_review"
        ]
        payloads["gate"]["check_count"] -= 1
        payloads["gate"]["pass_count"] -= 1
        with self.assertRaisesRegex(ModuleExecutionError, "check coverage mismatch"):
            _validate_m07_pass_claim(envelope, payloads, request, inputs)

        envelope, payloads, request, inputs = m07_pass_claim_fixture()
        payloads["gate"]["checks"][0]["status"] = "NOT RUN"
        payloads["gate"]["pass_count"] -= 1
        payloads["gate"]["not_run_count"] += 1
        payloads["gate"]["status"] = "NOT RUN"
        with self.assertRaisesRegex(ModuleExecutionError, "status is 'NOT RUN'"):
            _validate_m07_pass_claim(envelope, payloads, request, inputs)

    def test_m07_pass_rejects_audio_hash_or_video_identity_mismatch(self):
        envelope, payloads, request, inputs = m07_pass_claim_fixture()
        payloads["gate"]["video_sha256"] = "b" * 64
        with self.assertRaisesRegex(ModuleExecutionError, "release_gate_report video_sha256"):
            _validate_m07_pass_claim(envelope, payloads, request, inputs)

        envelope, payloads, request, inputs = m07_pass_claim_fixture()
        payloads["audio"]["review_input_sha256"] = "b" * 64
        with self.assertRaisesRegex(ModuleExecutionError, "review_input_sha256"):
            _validate_m07_pass_claim(envelope, payloads, request, inputs)

    def test_m07_pass_rejects_audio_report_with_contradictory_category_counts(self):
        envelope, payloads, request, inputs = m07_pass_claim_fixture()
        payloads["audio"]["category_summary"]["music_balance"]["FAIL"] = 1
        with self.assertRaisesRegex(ModuleExecutionError, "category 'music_balance' is not fully PASS"):
            _validate_m07_pass_claim(envelope, payloads, request, inputs)

    def request(self):
        return {
            "request_version":"1.0.0","project_id":"p1","task_id":"t1","module_id":"M01",
            "module_version":"1.0.0","user_instruction":"Create a concise story concept.",
            "input_artifacts":[]
        }

    def test_adapter_envelope_and_artifact_payload_are_persisted_with_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            adapter_script(adapter)
            output=root/"result"
            record=execute_module(self.request(),["python",str(adapter)],output,repo_root=ROOT)
            envelope=json.loads((output/"module-envelope.json").read_text(encoding="utf-8"))
            artifact_path=output/envelope["artifacts"][0]["content_ref"]
            self.assertTrue(artifact_path.is_file())
            self.assertEqual(record["status"],"PASS")
            self.assertEqual(record["adapter_metadata"]["model"],"fixture-model")
            self.assertEqual(len(envelope["artifacts"][0]["sha256"]),64)
            self.assertEqual(json.loads(artifact_path.read_text(encoding="utf-8"))["title"],"Fixture story")

    def test_adapter_project_mismatch_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            adapter_script(adapter,wrong_project=True)
            with self.assertRaisesRegex(ModuleExecutionError,"project_id"):
                execute_module(self.request(),["python",str(adapter)],root/"result",repo_root=ROOT)

    def test_adapter_undeclared_output_type_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            adapter_script(adapter,wrong_output=True)
            with self.assertRaisesRegex(ModuleExecutionError,"not declared"):
                execute_module(self.request(),["python",str(adapter)],root/"result",repo_root=ROOT)

    def test_existing_output_directory_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            adapter_script(adapter)
            output=root/"result"
            output.mkdir()
            with self.assertRaisesRegex(ValueError,"already exists"):
                execute_module(self.request(),["python",str(adapter)],output,repo_root=ROOT)

    def test_adapter_command_must_be_an_argv_array(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "string array"):
                execute_module(self.request(),"python adapter.py",Path(directory)/"result",repo_root=ROOT)

    def test_input_artifact_path_cannot_escape_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            adapter_script(adapter)
            request=self.request()
            request["input_artifacts"]=[{
                "artifact_id":"bad","artifact_type":"narrative_outline","version":"1.0.0",
                "source_module_id":"M01","source_task_id":"t0","content_ref":"../outside.json"
            }]
            with self.assertRaisesRegex(ValueError,"escapes repository root"):
                execute_module(request,["python",str(adapter)],root/"result",repo_root=ROOT)

    def test_shell_command_is_not_accepted(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            adapter=root/"adapter.py"
            adapter_script(adapter)
            with self.assertRaisesRegex(ValueError,"string array"):
                execute_module(self.request(),[],root/"result",repo_root=ROOT)


if __name__ == "__main__":
    unittest.main()
