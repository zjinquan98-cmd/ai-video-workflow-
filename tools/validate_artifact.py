#!/usr/bin/env python3
"""Validate workflow artifacts against JSON Schema and cross-field rules.

This tool validates supplied JSON artifacts. It does not inspect generated media
or claim that a media synchronization measurement has actually been performed.
"""
from __future__ import annotations

import argparse
import json
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = {
    "module_envelope": ROOT / "contracts/module-envelope.schema.json",
    "shot_spec": ROOT / "contracts/shot-spec.schema.json",
    "character_continuity": ROOT / "contracts/character-continuity.schema.json",
    "cross_shot_continuity_sequence": ROOT / "contracts/continuity-sequence.schema.json",
    "shot_audio_context": ROOT / "contracts/shot-audio-context.schema.json",
    "shot_spatial_sequence": ROOT / "contracts/shot-spatial-sequence.schema.json",
    "video_generation_requests": ROOT / "contracts/video-generation-manifest.schema.json",
    "audio_cue": ROOT / "contracts/audio-cue.schema.json",
    "edit_timeline": ROOT / "contracts/edit-timeline.schema.json",
    "sync_marker_set": ROOT / "contracts/sync-marker-set.schema.json",
    "media_sync_report": ROOT / "contracts/media-sync-report.schema.json",
    "frame_sample_plan": ROOT / "contracts/frame-sample-plan.schema.json",
    "media_frame_evidence": ROOT / "contracts/media-frame-evidence.schema.json",
    "media_technical_qc_report": ROOT / "contracts/media-technical-qc-report.schema.json",
    "media_acceptance_pipeline_report": ROOT / "contracts/media-acceptance-pipeline-report.schema.json",
    "visual_review_report": ROOT / "contracts/visual-review-report.schema.json",
    "visual_review_draft": ROOT / "contracts/visual-review-draft.schema.json",
    "release_gate_report": ROOT / "contracts/release-gate-report.schema.json",
    "shot_media_acceptance": ROOT / "contracts/shot-media-acceptance.schema.json",
    "media_archive_manifest": ROOT / "contracts/media-archive-manifest.schema.json",
    "manual_media_import_manifest": ROOT / "contracts/manual-media-import-manifest.schema.json",
    "render_provenance_receipt": ROOT / "contracts/render-provenance-receipt.schema.json",
    "source_render_frame_comparison": ROOT / "contracts/source-render-frame-comparison.schema.json",
    "temporal_review_manifest": ROOT / "contracts/temporal-review-manifest.schema.json",
    "temporal_review_input": ROOT / "contracts/temporal-review-input.schema.json",
    "temporal_review_report": ROOT / "contracts/temporal-review-report.schema.json",
    "audio_review_input": ROOT / "contracts/audio-review-input.schema.json",
    "audio_review_report": ROOT / "contracts/audio-review-report.schema.json",
    "edited_video": ROOT / "contracts/edited-video.schema.json",
    "export_manifest": ROOT / "contracts/export-manifest.schema.json",    "release_gate_execution_manifest": ROOT / "contracts/release-gate-execution-manifest.schema.json",
    "module_execution_request": ROOT / "contracts/module-execution-request.schema.json",
    "workflow_run_plan": ROOT / "contracts/workflow-run-plan.schema.json",
    "workflow_run_report": ROOT / "contracts/workflow-run-report.schema.json",
}


def _pointer(path: Any) -> str:
    parts = [str(part).replace("~", "~0").replace("/", "~1") for part in path]
    return "/" + "/".join(parts) if parts else "/"


def semantic_errors(schema_name: str, data: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    if schema_name == "module_envelope":
        if data.get("status") == "PASS":
            results = data.get("validation_results", [])
            if not results:
                errors.append("PASS envelope must contain at least one validation_result")
            for index, result in enumerate(results):
                if result.get("status") != "PASS":
                    errors.append(
                        f"validation_results[{index}] is {result.get('status')!r}; "
                        "a PASS envelope requires every listed result to be PASS"
                    )
                if not result.get("evidence_refs"):
                    errors.append(
                        f"validation_results[{index}] has no evidence_refs; "
                        "PASS requires traceable evidence"
                    )
            if data.get("errors"):
                errors.append("PASS envelope must not contain unresolved errors")

        artifact_ids = [
            item.get("artifact_id")
            for item in data.get("artifacts", [])
            if isinstance(item, dict)
        ]
        if len(artifact_ids) != len(set(artifact_ids)):
            errors.append("artifacts contains duplicate artifact_id values")

    elif schema_name == "audio_cue":
        start, end = data.get("start_time"), data.get("end_time")
        if isinstance(start, (int, float)) and isinstance(end, (int, float)) and end <= start:
            errors.append("end_time must be greater than start_time")
        sync = data.get("synchronization")
        if isinstance(sync, dict):
            measured = sync.get("measured_offset")
            expected = sync.get("expected_offset")
            tolerance = sync.get("tolerance")
            if sync.get("verification_status") == "PASS" and measured is None:
                errors.append("synchronization PASS requires measured_offset")
            if measured is not None and expected is not None and isinstance(tolerance, (int, float)):
                if abs(measured - expected) > tolerance:
                    errors.append(
                        "measured_offset exceeds tolerance from expected_offset "
                        f"({measured} vs {expected}, tolerance {tolerance})"
                    )

    elif schema_name == "workflow_run_report":
        tasks = data.get("tasks", [])
        statuses = [item.get("status") for item in tasks if isinstance(item, dict)]
        if data.get("task_count") != len(tasks):
            errors.append("task_count must equal the number of task records")
        expected_counts = {
            "pass_count": statuses.count("PASS"),
            "fail_count": statuses.count("FAIL"),
            "blocked_count": statuses.count("BLOCKED"),
            "not_run_count": statuses.count("NOT RUN"),
        }
        for key, expected in expected_counts.items():
            if data.get(key) != expected:
                errors.append(f"{key} must match task statuses")
        if statuses:
            if "FAIL" in statuses:
                expected_status = "FAIL"
            elif "BLOCKED" in statuses:
                expected_status = "BLOCKED"
            elif "NOT RUN" in statuses:
                expected_status = "NOT RUN"
            else:
                expected_status = "PASS"
            if data.get("status") != expected_status:
                errors.append(f"overall workflow status must be {expected_status}")

    elif schema_name == "release_gate_report":
        checks = data.get("checks", [])
        statuses = [item.get("status") for item in checks if isinstance(item, dict)]
        if data.get("check_count") != len(checks):
            errors.append("check_count must equal the number of release checks")
        expected_counts = {
            "pass_count": statuses.count("PASS"),
            "fail_count": statuses.count("FAIL"),
            "blocked_count": statuses.count("BLOCKED"),
            "review_required_count": statuses.count("REVIEW_REQUIRED"),
            "not_run_count": statuses.count("NOT RUN"),
        }
        for key, expected in expected_counts.items():
            if data.get(key) != expected:
                errors.append(f"{key} must match the release check statuses")
        if statuses:
            if "FAIL" in statuses:
                expected_status = "FAIL"
            elif "BLOCKED" in statuses:
                expected_status = "BLOCKED"
            elif "NOT RUN" in statuses:
                expected_status = "NOT RUN"
            elif "REVIEW_REQUIRED" in statuses:
                expected_status = "REVIEW_REQUIRED"
            else:
                expected_status = "PASS"
            if data.get("status") != expected_status:
                errors.append(f"overall release status must be {expected_status}")

    elif schema_name == "visual_review_report":
        if data.get("assessment_count") != data.get("sample_count"):
            errors.append("assessment_count must equal sample_count; every evidence frame requires one review")
        summary = data.get("category_summary", {})
        category_totals = []
        for category, counts in summary.items():
            total = sum(counts.get(status, 0) for status in ("PASS", "FAIL", "BLOCKED", "NOT RUN"))
            category_totals.append(total)
            if total != data.get("sample_count"):
                errors.append(f"category_summary.{category} must account for every reviewed frame")
        failed_count = sum(counts.get("FAIL", 0) for counts in summary.values())
        blocked_count = sum(counts.get("BLOCKED", 0) for counts in summary.values())
        not_run_count = sum(counts.get("NOT RUN", 0) for counts in summary.values())
        if data.get("status") == "PASS" and (failed_count or blocked_count or not_run_count):
            errors.append("visual_review_report PASS requires every category on every frame to PASS")
        if data.get("status") == "FAIL" and not failed_count:
            errors.append("visual_review_report FAIL requires at least one failed category")
        if data.get("status") == "BLOCKED" and (failed_count or not blocked_count):
            errors.append("visual_review_report BLOCKED requires blocked categories and no FAIL")
        if data.get("status") == "NOT RUN" and (failed_count or blocked_count or not not_run_count):
            errors.append("visual_review_report NOT RUN requires unrun categories and no FAIL/BLOCKED")

    elif schema_name == "media_technical_qc_report":
        findings = data.get("findings", {})
        detected_count = sum(
            len(findings.get(key, []))
            for key in ("black_segments", "freeze_segments", "silence_segments")
        )
        if data.get("finding_count") != detected_count:
            errors.append("finding_count must equal black + freeze + silence segment counts")
        if data.get("status") == "PASS" and detected_count:
            errors.append("media technical QC PASS requires zero detected black/freeze/silence segments")
        if data.get("status") == "REVIEW_REQUIRED" and not detected_count:
            errors.append("REVIEW_REQUIRED requires at least one detected segment")

    elif schema_name == "media_sync_report":
        results = data.get("results", [])
        statuses = [item.get("status") for item in results if isinstance(item, dict)]
        pass_count = statuses.count("PASS")
        fail_count = statuses.count("FAIL")
        if data.get("event_count") != len(results):
            errors.append("event_count must equal the number of results")
        if data.get("pass_count") != pass_count or data.get("fail_count") != fail_count:
            errors.append("pass_count/fail_count must match event result statuses")
        if pass_count + fail_count != len(results):
            errors.append("every media sync result must have PASS or FAIL status")
        if data.get("status") == "PASS" and (fail_count or pass_count != len(results)):
            errors.append("overall media_sync_report PASS requires every event to PASS")
        for index, item in enumerate(results):
            if not isinstance(item, dict):
                continue
            detection = item.get("detection", {})
            if item.get("status") == "PASS":
                if not detection.get("detected"):
                    errors.append(f"results[{index}] PASS requires a detected audio event")
                if item.get("measured_offset_seconds") is None:
                    errors.append(f"results[{index}] PASS requires measured_offset_seconds")
                if item.get("deviation_from_expected_ms") is None:
                    errors.append(f"results[{index}] PASS requires deviation_from_expected_ms")
                elif abs(item["deviation_from_expected_ms"]) > item.get("tolerance_ms", -1):
                    errors.append(f"results[{index}] PASS exceeds its declared tolerance")

    elif schema_name == "edit_timeline":
        tracks = data.get("tracks", [])
        track_ids: set[str] = set()
        clip_ids: set[str] = set()
        for track_index, track in enumerate(tracks):
            track_id = track.get("track_id")
            if track_id in track_ids:
                errors.append(f"tracks[{track_index}] duplicates track_id {track_id!r}")
            track_ids.add(track_id)
            for clip_index, clip in enumerate(track.get("clips", [])):
                prefix = f"tracks[{track_index}].clips[{clip_index}]"
                clip_id = clip.get("clip_id")
                if clip_id in clip_ids:
                    errors.append(f"{prefix} duplicates clip_id {clip_id!r}")
                clip_ids.add(clip_id)
                source_in, source_out = clip.get("source_in"), clip.get("source_out")
                timeline_start, timeline_end = clip.get("timeline_start"), clip.get("timeline_end")
                if (isinstance(source_in, (int, float))
                        and isinstance(source_out, (int, float))
                        and source_out <= source_in):
                    errors.append(f"{prefix}: source_out must be greater than source_in")
                if (isinstance(timeline_start, (int, float))
                        and isinstance(timeline_end, (int, float))
                        and timeline_end <= timeline_start):
                    errors.append(f"{prefix}: timeline_end must be greater than timeline_start")

    return errors


@lru_cache(maxsize=None)
def _schema_validator(schema_name: str) -> Draft202012Validator:
    if schema_name not in SCHEMAS:
        raise ValueError(f"unknown schema {schema_name!r}")
    schema = json.loads(SCHEMAS[schema_name].read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validate(schema_name: str, data: Any) -> list[str]:
    if schema_name not in SCHEMAS:
        return [f"unknown schema {schema_name!r}; choose from: {', '.join(sorted(SCHEMAS))}"]
    if not isinstance(data, dict):
        return ["artifact root must be a JSON object"]

    validator = _schema_validator(schema_name)
    errors = [
        f"schema{_pointer(error.absolute_path)}: {error.message}"
        for error in sorted(validator.iter_errors(data), key=lambda item: list(map(str, item.absolute_path)))
    ]
    if not errors:
        errors.extend(f"semantic: {message}" for message in semantic_errors(schema_name, data))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", required=True, choices=sorted(SCHEMAS))
    parser.add_argument("--input", required=True, type=Path, help="Path to a JSON artifact")
    args = parser.parse_args()

    try:
        data = json.loads(args.input.read_text(encoding="utf-8"))
        errors = validate(args.schema, data)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if errors:
        print(f"FAIL: {args.input} ({len(errors)} issue(s))")
        for error in errors:
            print(f"- {error}")
        return 1

    print(f"PASS: {args.input} conforms to {args.schema} schema and semantic checks")
    print("NOTE: This validates JSON data only; it does not verify media generation or A/V sync.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
