"""M04-to-queue compilation tests; fixtures are local and never call providers."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.shot_request_builder import ShotBuildError, compile_m04_artifact
from tools.video_task_queue import create_queue, _read


CONTEXT = {
    "character_identity_and_state": "Same adult woman, short dark hair; begins seated and ends standing.",
    "wardrobe_and_accessories": "Same blue cotton shirt, sleeves rolled once; no jewelry changes.",
    "props_and_ownership": "White ceramic mug begins in her right hand and remains there.",
    "spatial_blocking": "Kitchen counter on frame left; doorway behind subject; movement stays screen-left to screen-right.",
    "camera_and_lens": "Handheld consumer DV, eye-level medium shot, 35mm-equivalent field of view, slight operator sway.",
    "lighting_and_exposure": "Warm ceiling practical from frame right; exposure shifts naturally toward the darker hallway.",
    "audio_and_sync": "Refrigerator hum continuous; ceramic contact at 00:04.2; no generated dialogue.",
    "continuity_constraints": "No cut, no identity drift, no wardrobe change, mug never duplicates or changes hands."
}


def fixture(root: Path, *, status="PASS", module_id="M04", payload=None):
    task_dir = root / "m04-task"
    artifact_dir = task_dir / "artifacts"
    artifact_dir.mkdir(parents=True)
    if payload is None:
        payload = {
            "schema_version": "1.0.0",
            "shots": [{
                "shot_id": "shot-001",
                "platform": "muse",
                "prompt": "A naturalistic continuous home-video shot.",
                "continuity_context": CONTEXT,
                "platform_options": {"aspect_ratio": "16:9"}
            }]
        }
    payload_path = artifact_dir / "shot-requests.json"
    payload_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    digest = hashlib.sha256(payload_path.read_bytes()).hexdigest()
    envelope = {
        "project_id": "project-001",
        "module_id": module_id,
        "status": status,
        "artifacts": [{
            "artifact_id": "shot-requests",
            "artifact_type": "video_generation_requests",
            "content_ref": "artifacts/shot-requests.json",
            "sha256": digest
        }]
    }
    envelope_path = task_dir / "module-envelope.json"
    envelope_path.write_text(json.dumps(envelope), encoding="utf-8")
    return envelope_path, payload_path


class ShotRequestBuilderTests(unittest.TestCase):
    def test_compiles_m04_artifact_and_preserves_all_continuity_fields_into_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope, _ = fixture(root)
            output = root / "requests.json"
            requests = compile_m04_artifact(envelope, output)
            self.assertEqual(len(requests), 1)
            request = requests[0]
            self.assertEqual(request["project_id"], "project-001")
            self.assertEqual(request["continuity_context"], CONTEXT)
            self.assertIn("[CHARACTER IDENTITY AND STATE]", request["prompt"])
            self.assertIn(CONTEXT["props_and_ownership"], request["prompt"])
            queue_path = root / "queue.json"
            queue = create_queue(queue_path, requests)
            self.assertEqual(queue["task_count"], 1)
            queued = _read(queue_path)["tasks"][0]["request"]
            self.assertEqual(queued["continuity_context"], CONTEXT)
            self.assertIn("[AUDIO AND SYNCHRONIZATION]", queued["prompt"])

    def test_rejects_non_pass_or_wrong_module_envelope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope, _ = fixture(root, status="BLOCKED")
            with self.assertRaisesRegex(ShotBuildError, "PASS"):
                compile_m04_artifact(envelope, root / "out.json")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope, _ = fixture(root, module_id="M03")
            with self.assertRaisesRegex(ShotBuildError, "M04"):
                compile_m04_artifact(envelope, root / "out.json")

    def test_rejects_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope, payload = fixture(root)
            payload.write_text(payload.read_text(encoding="utf-8") + " ", encoding="utf-8")
            with self.assertRaisesRegex(ShotBuildError, "SHA-256"):
                compile_m04_artifact(envelope, root / "out.json")

    def test_rejects_missing_continuity_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = {
                "schema_version": "1.0.0",
                "shots": [{
                    "shot_id": "shot-001", "platform": "muse",
                    "prompt": "A shot.", "continuity_context": {
                        "character_identity_and_state": "Same character."
                    }
                }]
            }
            envelope, _ = fixture(root, payload=payload)
            with self.assertRaisesRegex(ShotBuildError, "manifest invalid"):
                compile_m04_artifact(envelope, root / "out.json")

    def test_rejects_duplicate_shot_ids_and_unsafe_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shot = {"shot_id": "shot-001", "platform": "muse", "prompt": "A shot.",
                    "continuity_context": CONTEXT}
            envelope, _ = fixture(root, payload={"schema_version": "1.0.0", "shots": [shot, shot]})
            with self.assertRaisesRegex(ShotBuildError, "duplicate"):
                compile_m04_artifact(envelope, root / "out.json")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shot = {"shot_id": "../escape", "platform": "muse", "prompt": "A shot.",
                    "continuity_context": CONTEXT}
            envelope, _ = fixture(root, payload={"schema_version": "1.0.0", "shots": [shot]})
            with self.assertRaisesRegex(ShotBuildError, "unsafe"):
                compile_m04_artifact(envelope, root / "out.json")

    def test_refuses_to_overwrite_compiled_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            envelope, _ = fixture(root)
            output = root / "out.json"
            output.write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(ShotBuildError, "already exists"):
                compile_m04_artifact(envelope, output)


if __name__ == "__main__":
    unittest.main()
