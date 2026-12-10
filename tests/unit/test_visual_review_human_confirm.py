"""Tests for explicit human confirmation of AI-assisted visual-review findings."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from tools.visual_review_human_confirm import (
    build_decision_template, compile_human_review, HumanConfirmationError, sha256_file, write_review_input
)
from tools.visual_review_validator import CATEGORIES, validate_visual_review


class VisualReviewHumanConfirmTests(unittest.TestCase):
    def make_fixture(self, root: Path):
        image = root / "frame01.jpg"
        image.write_bytes(b"human-confirmation-frame")
        digest = hashlib.sha256(image.read_bytes()).hexdigest()
        manifest = {
            "manifest_version": "1.0.0", "project_id": "p1", "video_asset_id": "v1",
            "video_file_name": "render.mp4", "video_sha256": "b" * 64,
            "generated_at_utc": "2026-12-10T00:00:00+00:00",
            "media": {
                "tool_versions": {"ffmpeg": "test", "ffprobe": "test"},
                "container_format": "mp4", "duration_seconds": 2.0,
                "codec": "h264", "width": 160, "height": 120,
                "frame_rate": "25/1", "time_base": "1/1"
            },
            "sample_count": 1,
            "samples": [{
                "sample_id": "s01", "shot_id": "shot01", "timestamp_seconds": 1.0,
                "purpose": "visual_event", "image_file": image.name, "sha256": digest,
                "file_size_bytes": image.stat().st_size, "width": 160, "height": 120
            }],
            "review_boundary": "test fixture"
        }
        manifest_path = root / "manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        candidate_schema = {
            "type": "object", "additionalProperties": False,
            "required": ["findings", "unobservable_categories"],
            "properties": {
                "findings": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["sample_id", "category", "observation", "evidence_detail", "confidence", "human_confirmation_required"],
                    "properties": {
                        "sample_id": {"type": "string"},
                        "category": {"enum": list(CATEGORIES)},
                        "observation": {"type": "string", "minLength": 1},
                        "evidence_detail": {"type": "string", "minLength": 1},
                        "confidence": {"enum": ["low", "medium", "high"]},
                        "human_confirmation_required": {"const": True}
                    }
                }},
                "unobservable_categories": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["sample_id", "category", "reason"],
                    "properties": {
                        "sample_id": {"type": "string"},
                        "category": {"enum": list(CATEGORIES)},
                        "reason": {"type": "string", "minLength": 1}
                    }
                }}
            }
        }
        packet = {
            "packet_version": "1.0.0", "project_id": "p1", "video_asset_id": "v1",
            "frame_manifest_sha256": sha256_file(manifest_path),
            "frame_count": 1,
            "frames": [{
                "sample_id": "s01", "shot_id": "shot01", "image_file": image.name,
                "image_path": str(image.resolve()), "sha256": digest,
                "file_size_bytes": image.stat().st_size, "width": 160, "height": 120
            }],
            "candidate_response_schema": candidate_schema
        }
        packet_path = root / "packet.json"
        packet_path.write_text(json.dumps(packet), encoding="utf-8")
        candidates = {
            "findings": [{
                "sample_id": "s01", "category": "wardrobe",
                "observation": "Possible jacket color mismatch.",
                "evidence_detail": "Visible jacket appears darker than reference.",
                "confidence": "medium", "human_confirmation_required": True
            }],
            "unobservable_categories": [{
                "sample_id": "s01", "category": "eyeline", "reason": "Eyes are occluded."
            }]
        }
        candidates_path = root / "candidates.json"
        candidates_path.write_text(json.dumps(candidates), encoding="utf-8")
        categories = {category: {"status": "PASS", "notes": ""} for category in CATEGORIES}
        categories["wardrobe"] = {"status": "FAIL", "notes": "Human confirmed visible color mismatch."}
        categories["eyeline"] = {"status": "BLOCKED", "notes": "Eyes are occluded in this frame."}
        decisions = {
            "project_id": "p1", "video_asset_id": "v1",
            "packet_sha256": sha256_file(packet_path),
            "reviewer_ref": "reviewer-01", "reviewed_at_utc": "2026-12-10T00:00:00+00:00",
            "candidate_findings": [{
                "finding_index": 0, "disposition": "CONFIRMED",
                "reviewer_notes": "Compared against approved wardrobe reference."
            }],
            "unobservable_acknowledgements": [{
                "unobservable_index": 0, "disposition": "ACKNOWLEDGED",
                "reviewer_notes": "Cannot determine eyeline from this frame."
            }],
            "assessments": [{"sample_id": "s01", "sha256": digest, "categories": categories}]
        }
        decisions_path = root / "decisions.json"
        decisions_path.write_text(json.dumps(decisions), encoding="utf-8")
        return manifest_path, packet_path, candidates_path, decisions_path, image, decisions

    def test_template_requires_explicit_decisions_for_every_category(self):
        with tempfile.TemporaryDirectory() as directory:
            _, packet, candidates, _, _, _ = self.make_fixture(Path(directory))
            template = build_decision_template(packet, candidates)
        self.assertEqual(len(template["assessments"]), 1)
        self.assertEqual(set(template["assessments"][0]["categories"]), set(CATEGORIES))
        self.assertEqual(template["candidate_findings"][0]["disposition"], "REQUIRES_HUMAN_DECISION")
        self.assertEqual(template["assessments"][0]["categories"]["wardrobe"]["status"], "REQUIRES_HUMAN_ASSESSMENT")

    def test_explicit_human_decisions_compile_to_existing_review_input_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest, packet, candidates, decisions, _, _ = self.make_fixture(Path(directory))
            result = compile_human_review(packet, candidates, decisions, manifest)
        self.assertEqual(result["reviewer_ref"], "reviewer-01")
        self.assertEqual(result["assessments"][0]["categories"]["wardrobe"]["status"], "FAIL")
        self.assertEqual(result["assessments"][0]["categories"]["eyeline"]["status"], "BLOCKED")

    def test_compiled_input_runs_through_existing_visual_review_validator(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest, packet, candidates, decisions, _, _ = self.make_fixture(Path(directory))
            payload = compile_human_review(packet, candidates, decisions, manifest)
            review_input = Path(directory) / "visual-review-input.json"
            write_review_input(payload, review_input)
            report = validate_visual_review(manifest, review_input)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["failed_assessments"][0]["category"], "wardrobe")

    def test_every_candidate_must_have_human_disposition(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest, packet, candidates, decisions, _, payload = self.make_fixture(Path(directory))
            payload["candidate_findings"] = []
            decisions.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(HumanConfirmationError, "every AI candidate finding"):
                compile_human_review(packet, candidates, decisions, manifest)

    def test_confirmed_candidate_cannot_be_silently_marked_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest, packet, candidates, decisions, _, payload = self.make_fixture(Path(directory))
            payload["assessments"][0]["categories"]["wardrobe"] = {"status": "PASS", "notes": ""}
            decisions.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(HumanConfirmationError, "CONFIRMED discrepancy requires FAIL"):
                compile_human_review(packet, candidates, decisions, manifest)

    def test_needs_recheck_requires_blocked_or_not_run(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest, packet, candidates, decisions, _, payload = self.make_fixture(Path(directory))
            payload["candidate_findings"][0]["disposition"] = "NEEDS_RECHECK"
            payload["assessments"][0]["categories"]["wardrobe"] = {"status": "PASS", "notes": ""}
            decisions.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(HumanConfirmationError, "NEEDS_RECHECK requires"):
                compile_human_review(packet, candidates, decisions, manifest)

    def test_frame_tampering_after_packet_compilation_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest, packet, candidates, decisions, image, _ = self.make_fixture(Path(directory))
            image.write_bytes(b"tampered")
            with self.assertRaisesRegex(HumanConfirmationError, "frame file size changed|frame bytes changed"):
                compile_human_review(packet, candidates, decisions, manifest)

    def test_stale_packet_hash_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest, packet, candidates, decisions, _, payload = self.make_fixture(Path(directory))
            payload["packet_sha256"] = "0" * 64
            decisions.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(HumanConfirmationError, "different review packet|packet SHA-256"):
                compile_human_review(packet, candidates, decisions, manifest)


if __name__ == "__main__":
    unittest.main()
