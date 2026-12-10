#!/usr/bin/env python3
"""Deduplicate AI visual-review candidates and build evidence-linked human review index."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker


class CandidateAggregationError(ValueError):
    pass


def _read_json(path: Path, label: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise CandidateAggregationError(f"{label} must be a regular non-symlink file")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CandidateAggregationError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise CandidateAggregationError(f"{label} root must be an object")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"\\s+", " ", value).strip()


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\\n")
            handle.flush()
            os.fsync(handle.fileno())
        Path(temporary).replace(path)
    finally:
        if Path(temporary).exists():
            Path(temporary).unlink()


def _validate_candidates(packet: dict[str, Any], candidates: dict[str, Any]) -> None:
    schema = packet.get("candidate_response_schema")
    if not isinstance(schema, dict):
        raise CandidateAggregationError("packet has no candidate response schema")
    Draft202012Validator.check_schema(schema)
    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(candidates))
    if errors:
        details = "; ".join(
            f"{'/'.join(map(str, error.absolute_path)) or '/'}: {error.message}"
            for error in errors
        )
        raise CandidateAggregationError(f"candidate response schema validation failed: {details}")


# These are deliberately narrow, language-specific opposing state markers.
# They only create a human-review flag; they never establish a visual contradiction.
OPPOSING_MARKERS = (
    (("present", "absent"), ("visible", "not visible"), ("wearing", "not wearing"),
     ("holding", "not holding"), ("open", "closed"), ("left", "right"),
     ("on", "off"), ("inside", "outside")),
    (("存在", "不存在"), ("出现", "未出现"), ("可见", "不可见"),
     ("穿着", "未穿着"), ("拿着", "没有拿"), ("打开", "关闭"),
     ("左侧", "右侧"), ("里面", "外面"), ("有", "没有")),
)


def _opposition_tokens(text: str) -> set[str]:
    normalized = _normalize(text)
    found: set[str] = set()
    for group in OPPOSING_MARKERS:
        for pair in group:
            for token in pair:
                if token in normalized:
                    found.add(token)
    return found


def _has_opposing_markers(left: str, right: str) -> bool:
    left_tokens = _opposition_tokens(left)
    right_tokens = _opposition_tokens(right)
    for group in OPPOSING_MARKERS:
        for a, b in group:
            if (a in left_tokens and b in right_tokens) or (b in left_tokens and a in right_tokens):
                return True
    return False


def aggregate_candidates(
    packet_path: Path,
    candidates_path: Path,
) -> tuple[dict[str, Any], dict[str, Any]]:
    packet = _read_json(packet_path, "review packet")
    candidates = _read_json(candidates_path, "AI candidate response")
    _validate_candidates(packet, candidates)
    frames = packet.get("frames")
    if not isinstance(frames, list) or not frames:
        raise CandidateAggregationError("packet must contain at least one frame")
    frame_index: dict[str, dict[str, Any]] = {}
    for frame in frames:
        sample_id = frame.get("sample_id")
        if not isinstance(sample_id, str) or not sample_id or sample_id in frame_index:
            raise CandidateAggregationError("packet has missing or duplicate sample_id")
        frame_index[sample_id] = frame

    for item in candidates["findings"] + candidates["unobservable_categories"]:
        if item["sample_id"] not in frame_index:
            raise CandidateAggregationError(f"candidate references unknown sample_id: {item['sample_id']}")

    deduped_findings: list[dict[str, Any]] = []
    deduped_unobservable: list[dict[str, Any]] = []
    duplicate_records: list[dict[str, Any]] = []
    finding_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    unobservable_groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    exact_seen: dict[tuple[str, ...], int] = {}

    for original_index, finding in enumerate(candidates["findings"]):
        key = (
            finding["sample_id"], finding["category"],
            _normalize(finding["observation"]), _normalize(finding["evidence_detail"]),
        )
        if key in exact_seen:
            duplicate_records.append({
                "kind": "EXACT_DUPLICATE_FINDING",
                "source": "findings",
                "original_index": original_index,
                "retained_index": exact_seen[key],
                "sample_id": finding["sample_id"],
                "category": finding["category"],
            })
            continue
        retained_index = len(deduped_findings)
        exact_seen[key] = retained_index
        deduped_findings.append(dict(finding))
        finding_groups[(finding["sample_id"], finding["category"])].append({
            "candidate_index": retained_index,
            "observation": finding["observation"],
            "evidence_detail": finding["evidence_detail"],
        })

    unobservable_seen: dict[tuple[str, str, str], int] = {}
    for original_index, item in enumerate(candidates["unobservable_categories"]):
        key = (item["sample_id"], item["category"], _normalize(item["reason"]))
        if key in unobservable_seen:
            duplicate_records.append({
                "kind": "EXACT_DUPLICATE_UNOBSERVABLE",
                "source": "unobservable_categories",
                "original_index": original_index,
                "retained_index": unobservable_seen[key],
                "sample_id": item["sample_id"],
                "category": item["category"],
            })
            continue
        retained_index = len(deduped_unobservable)
        unobservable_seen[key] = retained_index
        deduped_unobservable.append(dict(item))
        unobservable_groups[(item["sample_id"], item["category"])].append({
            "candidate_index": retained_index,
            "reason": item["reason"],
        })

    potential_conflicts: list[dict[str, Any]] = []
    for (sample_id, category), items in finding_groups.items():
        if len(items) > 1:
            potential_conflicts.append({
                "kind": "MULTIPLE_DISTINCT_FINDINGS_SAME_FRAME_CATEGORY",
                "sample_id": sample_id,
                "shot_id": frame_index[sample_id].get("shot_id"),
                "category": category,
                "candidate_indices": [item["candidate_index"] for item in items],
                "details": "Distinct observations exist for the same frame/category. Review together; this is not an automatic contradiction.",
            })
        if (sample_id, category) in unobservable_groups:
            potential_conflicts.append({
                "kind": "FINDING_AND_UNOBSERVABLE_SAME_FRAME_CATEGORY",
                "sample_id": sample_id,
                "shot_id": frame_index[sample_id].get("shot_id"),
                "category": category,
                "finding_indices": [item["candidate_index"] for item in items],
                "unobservable_indices": [
                    item["candidate_index"] for item in unobservable_groups[(sample_id, category)]
                ],
                "details": "The model both supplied a finding and marked this frame/category unobservable. Human review is required.",
            })

    by_shot_category: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for (sample_id, category), items in finding_groups.items():
        frame = frame_index[sample_id]
        shot_id = frame.get("shot_id")
        if isinstance(shot_id, str) and shot_id:
            for item in items:
                by_shot_category[(shot_id, category)].append({
                    **item,
                    "sample_id": sample_id,
                    "timestamp_seconds": frame.get("timestamp_seconds"),
                })

    for (shot_id, category), items in by_shot_category.items():
        ordered = sorted(
            items,
            key=lambda item: (
                item["timestamp_seconds"] if isinstance(item["timestamp_seconds"], (int, float)) else -1,
                item["sample_id"],
                item["candidate_index"],
            ),
        )
        for left_index, left in enumerate(ordered):
            for right in ordered[left_index + 1:]:
                left_text = left["observation"] + " " + left["evidence_detail"]
                right_text = right["observation"] + " " + right["evidence_detail"]
                if _has_opposing_markers(left_text, right_text):
                    potential_conflicts.append({
                        "kind": "POSSIBLE_CROSS_FRAME_STATE_CONFLICT",
                        "shot_id": shot_id,
                        "category": category,
                        "sample_ids": [left["sample_id"], right["sample_id"]],
                        "candidate_indices": [left["candidate_index"], right["candidate_index"]],
                        "timestamps_seconds": [left["timestamp_seconds"], right["timestamp_seconds"]],
                        "details": "Opposing textual state markers were detected across frames. This heuristic is not semantic proof; inspect both images and the planned action/state transitions.",
                    })

    for index, finding in enumerate(deduped_findings):
        frame = frame_index[finding["sample_id"]]
        finding_groups[(finding["sample_id"], finding["category"])]
        finding["evidence_locator"] = {
            "shot_id": frame.get("shot_id"),
            "timestamp_seconds": frame.get("timestamp_seconds"),
            "purpose": frame.get("purpose"),
            "sample_id": finding["sample_id"],
        }

    aggregate = {
        "findings": deduped_findings,
        "unobservable_categories": deduped_unobservable,
    }
    index = {
        "index_version": "1.0.0",
        "project_id": packet.get("project_id"),
        "video_asset_id": packet.get("video_asset_id"),
        "packet_sha256": _sha256(packet_path),
        "candidate_input_sha256": _sha256(candidates_path),
        "frame_count": len(frame_index),
        "input_finding_count": len(candidates["findings"]),
        "deduplicated_finding_count": len(deduped_findings),
        "input_unobservable_count": len(candidates["unobservable_categories"]),
        "deduplicated_unobservable_count": len(deduped_unobservable),
        "exact_duplicate_count": len(duplicate_records),
        "potential_conflict_count": len(potential_conflicts),
        "duplicates": duplicate_records,
        "potential_conflicts": potential_conflicts,
        "findings": [
            {
                "candidate_index": index,
                "sample_id": finding["sample_id"],
                "shot_id": finding["evidence_locator"]["shot_id"],
                "timestamp_seconds": finding["evidence_locator"]["timestamp_seconds"],
                "purpose": finding["evidence_locator"]["purpose"],
                "category": finding["category"],
                "observation": finding["observation"],
                "evidence_detail": finding["evidence_detail"],
                "confidence": finding["confidence"],
            }
            for index, finding in enumerate(deduped_findings)
        ],
        "unobservable_items": [
            {
                "candidate_index": index,
                "sample_id": item["sample_id"],
                "shot_id": frame_index[item["sample_id"]].get("shot_id"),
                "timestamp_seconds": frame_index[item["sample_id"]].get("timestamp_seconds"),
                "category": item["category"],
                "reason": item["reason"],
            }
            for index, item in enumerate(deduped_unobservable)
        ],
        "semantic_verdict_made": False,
        "release_decision_made": False,
        "human_review_required": True,
    }
    return aggregate, index


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", required=True, type=Path)
    parser.add_argument("--candidates", required=True, type=Path)
    parser.add_argument("--output-candidates", required=True, type=Path)
    parser.add_argument("--output-index", required=True, type=Path)
    args = parser.parse_args()
    try:
        inputs = {args.packet.resolve(), args.candidates.resolve()}
        outputs = [args.output_candidates.resolve(), args.output_index.resolve()]
        if outputs[0] == outputs[1] or any(path in inputs for path in outputs):
            raise CandidateAggregationError("output paths must be distinct from each other and all input files")
        aggregate, index = aggregate_candidates(args.packet, args.candidates)
        _atomic_json(args.output_candidates, aggregate)
        _atomic_json(args.output_index, index)
    except (OSError, ValueError, KeyError, TypeError, CandidateAggregationError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": "CANDIDATES_AGGREGATED",
        "input_findings": index["input_finding_count"],
        "deduplicated_findings": index["deduplicated_finding_count"],
        "exact_duplicates": index["exact_duplicate_count"],
        "potential_conflicts": index["potential_conflict_count"],
        "output_candidates": str(args.output_candidates),
        "output_index": str(args.output_index),
        "human_review_required": True,
        "release_decision_made": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
