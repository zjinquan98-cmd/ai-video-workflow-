"""Tests for evidence-linked candidate deduplication and conservative conflict flags."""
import json
import tempfile
import unittest
from pathlib import Path

from tools.visual_review_candidate_aggregate import aggregate_candidates


CATEGORIES = [
    "character_identity", "wardrobe", "prop_continuity", "screen_direction",
    "eyeline", "spatial_continuity", "lighting_continuity", "camera_continuity",
]


def packet_schema():
    finding = {
        "type": "object",
        "additionalProperties": False,
        "required": ["sample_id", "category", "observation", "evidence_detail", "confidence", "human_confirmation_required"],
        "properties": {
            "sample_id": {"type": "string"},
            "category": {"enum": CATEGORIES},
            "observation": {"type": "string", "minLength": 1},
            "evidence_detail": {"type": "string", "minLength": 1},
            "confidence": {"enum": ["low", "medium", "high"]},
            "human_confirmation_required": {"const": True},
        },
    }
    unobservable = {
        "type": "object",
        "additionalProperties": False,
        "required": ["sample_id", "category", "reason"],
        "properties": {
            "sample_id": {"type": "string"},
            "category": {"enum": CATEGORIES},
            "reason": {"type": "string", "minLength": 1},
        },
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["findings", "unobservable_categories"],
        "properties": {
            "findings": {"type": "array", "items": finding},
            "unobservable_categories": {"type": "array", "items": unobservable},
        },
    }


class CandidateAggregationTests(unittest.TestCase):
    def write_inputs(self, root: Path, findings, unobservable, frames=None):
        packet = {
            "project_id": "p1",
            "video_asset_id": "v1",
            "candidate_response_schema": packet_schema(),
            "frames": frames or [
                {"sample_id": "s1", "shot_id": "shot1", "timestamp_seconds": 1.0, "purpose": "start", "image_file": "frame01.jpg"},
                {"sample_id": "s2", "shot_id": "shot1", "timestamp_seconds": 2.0, "purpose": "end"},
            ],
        }
        candidates = {"findings": findings, "unobservable_categories": unobservable}
        packet_path = root / "packet.json"
        candidates_path = root / "candidates.json"
        packet_path.write_text(json.dumps(packet, ensure_ascii=False), encoding="utf-8")
        candidates_path.write_text(json.dumps(candidates, ensure_ascii=False), encoding="utf-8")
        return packet_path, candidates_path

    @staticmethod
    def finding(sample_id, observation, evidence, category="wardrobe"):
        return {
            "sample_id": sample_id,
            "category": category,
            "observation": observation,
            "evidence_detail": evidence,
            "confidence": "high",
            "human_confirmation_required": True,
        }

    def test_exact_duplicates_removed_and_evidence_index_retains_time_location(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            finding = self.finding("s1", "red jacket", "red sleeve visible")
            packet, candidates = self.write_inputs(root, [finding, dict(finding)], [])
            aggregate, index = aggregate_candidates(packet, candidates)
            self.assertEqual(len(aggregate["findings"]), 1)
            self.assertEqual(index["exact_duplicate_count"], 1)
            self.assertEqual(index["findings"][0]["shot_id"], "shot1")
            self.assertEqual(index["findings"][0]["timestamp_seconds"], 1.0)
            self.assertEqual(index["findings"][0]["image_file"], "frame01.jpg")
            self.assertNotIn("evidence_locator", aggregate["findings"][0])
            self.assertTrue(index["human_review_required"])

    def test_same_frame_distinct_findings_are_flagged_not_discarded(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            findings = [
                self.finding("s1", "red jacket", "red sleeve"),
                self.finding("s1", "dark jacket", "dark fabric"),
            ]
            packet, candidates = self.write_inputs(root, findings, [])
            aggregate, index = aggregate_candidates(packet, candidates)
            self.assertEqual(len(aggregate["findings"]), 2)
            self.assertEqual(index["potential_conflicts"][0]["kind"], "MULTIPLE_DISTINCT_FINDINGS_SAME_FRAME_CATEGORY")

    def test_finding_and_unobservable_for_same_frame_category_flagged(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            finding = self.finding("s1", "red jacket", "red sleeve")
            unobservable = {"sample_id": "s1", "category": "wardrobe", "reason": "jacket partly occluded"}
            packet, candidates = self.write_inputs(root, [finding], [unobservable])
            _, index = aggregate_candidates(packet, candidates)
            self.assertTrue(any(item["kind"] == "FINDING_AND_UNOBSERVABLE_SAME_FRAME_CATEGORY" for item in index["potential_conflicts"]))

    def test_opposing_state_markers_across_frames_flag_possible_conflict(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            findings = [
                self.finding("s1", "door is open", "door opening visible", "prop_continuity"),
                self.finding("s2", "door is closed", "closed door visible", "prop_continuity"),
            ]
            packet, candidates = self.write_inputs(root, findings, [])
            _, index = aggregate_candidates(packet, candidates)
            self.assertTrue(any(item["kind"] == "POSSIBLE_CROSS_FRAME_STATE_CONFLICT" for item in index["potential_conflicts"]))

    def test_negative_phrase_does_not_match_its_positive_substring(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            findings = [
                self.finding("s1", "the character is visible", "face visible"),
                self.finding("s2", "the character is not visible", "face not visible"),
            ]
            packet, candidates = self.write_inputs(root, findings, [])
            _, index = aggregate_candidates(packet, candidates)
            self.assertTrue(any(item["kind"] == "POSSIBLE_CROSS_FRAME_STATE_CONFLICT" for item in index["potential_conflicts"]))

    def test_out_of_packet_sample_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            finding = self.finding("unknown", "red jacket", "red sleeve")
            packet, candidates = self.write_inputs(root, [finding], [])
            with self.assertRaisesRegex(ValueError, "unknown sample_id"):
                aggregate_candidates(packet, candidates)


if __name__ == "__main__":
    unittest.main()
