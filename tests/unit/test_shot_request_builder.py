"""M04/M05-to-queue compilation tests; fixtures are local and never call providers."""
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


def write_artifact(root, module_id, artifact_type, filename, payload):
    task_dir = root / module_id.lower() / "task"
    artifact_dir = task_dir / "artifacts"
    artifact_dir.mkdir(parents=True)
    payload_path = artifact_dir / filename
    payload_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    envelope = {
        "project_id": "project-001",
        "module_id": module_id,
        "status": "PASS",
        "artifacts": [{
            "artifact_id": filename.replace(".json", ""),
            "artifact_type": artifact_type,
            "content_ref": f"artifacts/{filename}",
            "sha256": hashlib.sha256(payload_path.read_bytes()).hexdigest()
        }]
    }
    envelope_path = task_dir / "module-envelope.json"
    envelope_path.write_text(json.dumps(envelope), encoding="utf-8")
    return envelope_path, payload_path


def fixtures(root, *, m04_status="PASS", m05_status="PASS", audio_shot_id="shot-001", audio_shots=None, payload=None):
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
    m04, m04_payload = write_artifact(root, "M04", "video_generation_requests", "shot-requests.json", payload)
    m05_payload = {
        "schema_version": "1.0.0",
        "project_id": "project-001",
        "shots": audio_shots if audio_shots is not None else [{
            "shot_id": audio_shot_id,
            "audio_and_sync": "Continuous refrigerator room tone; ceramic mug contact aligned to hand contact at 00:04.2.",
            "cue_ids": ["cue-roomtone-01", "cue-ceramic-02"],
            "mix_notes": "Keep ambience natural and low; no music."
        }]
    }
    m05, _ = write_artifact(root, "M05", "shot_audio_context", "shot-audio-context.json", m05_payload)
    for path, status in ((m04, m04_status), (m05, m05_status)):
        data = json.loads(path.read_text(encoding="utf-8"))
        data["status"] = status
        path.write_text(json.dumps(data), encoding="utf-8")
        payload_path = path.parent / data["artifacts"][0]["content_ref"]
        data["artifacts"][0]["sha256"] = hashlib.sha256(payload_path.read_bytes()).hexdigest()
        path.write_text(json.dumps(data), encoding="utf-8")
    return m04, m05, m04_payload


class ShotRequestBuilderTests(unittest.TestCase):
    def test_compiles_m04_visual_and_m05_audio_context_into_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m04, m05, _ = fixtures(root)
            output = root / "requests.json"
            requests = compile_m04_artifact(m04, m05, output)
            self.assertEqual(len(requests), 1)
            request = requests[0]
            self.assertEqual(request["project_id"], "project-001")
            self.assertEqual(request["continuity_context"]["character_identity_and_state"], CONTEXT["character_identity_and_state"])
            self.assertIn("M05 APPROVED SHOT AUDIO PLAN", request["continuity_context"]["audio_and_sync"])
            self.assertEqual(request["audio_cue_ids"], ["cue-roomtone-01", "cue-ceramic-02"])
            self.assertIn("[CHARACTER IDENTITY AND STATE]", request["prompt"])
            self.assertIn("ceramic mug contact aligned", request["prompt"])
            queue_path = root / "queue.json"
            queue = create_queue(queue_path, requests)
            self.assertEqual(queue["task_count"], 1)
            queued = _read(queue_path)["tasks"][0]["request"]
            self.assertEqual(queued["continuity_context"], request["continuity_context"])
            self.assertEqual(queued["audio_cue_ids"], request["audio_cue_ids"])

    def test_rejects_non_pass_or_wrong_module_envelopes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m04, m05, _ = fixtures(root, m04_status="BLOCKED")
            with self.assertRaisesRegex(ShotBuildError, "M04 envelope must have PASS"):
                compile_m04_artifact(m04, m05, root / "out.json")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m04, m05, _ = fixtures(root, m05_status="NOT RUN")
            with self.assertRaisesRegex(ShotBuildError, "M05 envelope must have PASS"):
                compile_m04_artifact(m04, m05, root / "out.json")

    def test_rejects_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m04, m05, payload_path = fixtures(root)
            payload_path.write_text(payload_path.read_text(encoding="utf-8") + " ", encoding="utf-8")
            with self.assertRaisesRegex(ShotBuildError, "M04 artifact SHA-256"):
                compile_m04_artifact(m04, m05, root / "out.json")

    def test_preserves_m04_canonical_prompt_verbatim_before_appended_context(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            canonical_prompt = "  First line stays exact.\nSecond line stays exact.  \n"
            shot = {
                "shot_id": "shot-001",
                "platform": "muse",
                "prompt": canonical_prompt,
                "continuity_context": CONTEXT,
            }
            m04, _, _ = fixtures(root, payload={"schema_version": "1.0.0", "shots": [shot]})
            _, m05, _ = fixtures(root / "audio")
            output = root / "compiled.json"
            requests = compile_m04_artifact(m04, m05, output)
            self.assertTrue(requests[0]["prompt"].startswith(canonical_prompt))
            self.assertIn("[SHOT-SPECIFIC CONTINUITY CONTRACT]", requests[0]["prompt"])

    def test_rejects_missing_visual_continuity_fields(self):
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
            m04, m05, _ = fixtures(root, payload=payload)
            with self.assertRaisesRegex(ShotBuildError, "M04 video-generation manifest invalid"):
                compile_m04_artifact(m04, m05, root / "out.json")

    def test_rejects_invalid_m05_audio_context_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m04, m05, _ = fixtures(root)
            envelope = json.loads(m05.read_text(encoding="utf-8"))
            payload_path = m05.parent / envelope["artifacts"][0]["content_ref"]
            payload = json.loads(payload_path.read_text(encoding="utf-8"))
            payload["shots"][0].pop("audio_and_sync")
            payload_path.write_text(json.dumps(payload), encoding="utf-8")
            envelope["artifacts"][0]["sha256"] = hashlib.sha256(payload_path.read_bytes()).hexdigest()
            m05.write_text(json.dumps(envelope), encoding="utf-8")
            with self.assertRaisesRegex(ShotBuildError, "M05 shot audio context invalid"):
                compile_m04_artifact(m04, m05, root / "out.json")

    def test_rejects_m05_artifact_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m04, m05, _ = fixtures(root)
            envelope = json.loads(m05.read_text(encoding="utf-8"))
            payload_path = m05.parent / envelope["artifacts"][0]["content_ref"]
            payload_path.write_text(payload_path.read_text(encoding="utf-8") + " ", encoding="utf-8")
            with self.assertRaisesRegex(ShotBuildError, "M05 artifact SHA-256"):
                compile_m04_artifact(m04, m05, root / "out.json")

    def test_rejects_m04_m05_project_id_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m04, m05, _ = fixtures(root)
            envelope = json.loads(m05.read_text(encoding="utf-8"))
            payload_path = m05.parent / envelope["artifacts"][0]["content_ref"]
            payload = json.loads(payload_path.read_text(encoding="utf-8"))
            payload["project_id"] = "different-project"
            payload_path.write_text(json.dumps(payload), encoding="utf-8")
            envelope["artifacts"][0]["sha256"] = hashlib.sha256(payload_path.read_bytes()).hexdigest()
            m05.write_text(json.dumps(envelope), encoding="utf-8")
            with self.assertRaisesRegex(ShotBuildError, "project_id values must match exactly"):
                compile_m04_artifact(m04, m05, root / "out.json")

    def test_rejects_audio_shot_set_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m04, m05, _ = fixtures(root, audio_shot_id="shot-999")
            with self.assertRaisesRegex(ShotBuildError, "shot IDs must match"):
                compile_m04_artifact(m04, m05, root / "out.json")


    def test_rejects_audio_shots_in_a_different_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shot_one = {"shot_id": "shot-001", "platform": "muse", "prompt": "Shot one.",
                        "continuity_context": CONTEXT}
            shot_two = {"shot_id": "shot-002", "platform": "muse", "prompt": "Shot two.",
                        "continuity_context": CONTEXT}
            audio_one = {"shot_id": "shot-001", "audio_and_sync": "Audio one.", "cue_ids": []}
            audio_two = {"shot_id": "shot-002", "audio_and_sync": "Audio two.", "cue_ids": []}
            m04, m05, _ = fixtures(
                root,
                payload={"schema_version": "1.0.0", "shots": [shot_one, shot_two]},
                audio_shots=[audio_two, audio_one],
            )
            with self.assertRaisesRegex(ShotBuildError, "preserve order"):
                compile_m04_artifact(m04, m05, root / "out.json")

    def test_rejects_duplicate_shot_ids_and_unsafe_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shot = {"shot_id": "shot-001", "platform": "muse", "prompt": "A shot.",
                    "continuity_context": CONTEXT}
            m04, m05, _ = fixtures(root, payload={"schema_version": "1.0.0", "shots": [shot, shot]})
            with self.assertRaisesRegex(ShotBuildError, "duplicate"):
                compile_m04_artifact(m04, m05, root / "out.json")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shot = {"shot_id": "../escape", "platform": "muse", "prompt": "A shot.",
                    "continuity_context": CONTEXT}
            m04, m05, _ = fixtures(root, audio_shot_id="../escape", payload={"schema_version": "1.0.0", "shots": [shot]})
            with self.assertRaisesRegex(ShotBuildError, "unsafe"):
                compile_m04_artifact(m04, m05, root / "out.json")

    def test_refuses_to_overwrite_compiled_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            m04, m05, _ = fixtures(root)
            output = root / "out.json"
            output.write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(ShotBuildError, "already exists"):
                compile_m04_artifact(m04, m05, output)


if __name__ == "__main__":
    unittest.main()
