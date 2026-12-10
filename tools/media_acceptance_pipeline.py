#!/usr/bin/env python3
"""Build a local, no-provider-call media acceptance package from a rendered video."""
from __future__ import annotations

import argparse
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.continuity_engine import ContinuityEngine
from tools.frame_sample_plan_builder import build_frame_sample_plan, write_plan
from tools.media_frame_sampler import sample_frames
from tools.media_qc_analyzer import analyze as analyze_media
from tools.validate_artifact import validate as validate_artifact
from tools.vision_review_batch import run_batch_review
from tools.visual_review_assistant_pack import build_packet, write_packet
from tools.visual_review_html import build_review_html, write_review_html
from tools.timeline_asset_provenance import verify_timeline_assets, TimelineAssetProvenanceError
from tools.source_render_frame_compare import (
    build_source_render_comparison, SourceRenderComparisonError,
)
from tools.temporal_review import build_temporal_evidence, TemporalReviewError


class MediaAcceptancePipelineError(RuntimeError):
    pass


def _read_object(path: Path, label: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise MediaAcceptancePipelineError(f"{label} must be a regular non-symlink file: {path}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MediaAcceptancePipelineError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise MediaAcceptancePipelineError(f"{label} root must be a JSON object")
    return value


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent,
        prefix=path.name + ".", suffix=".tmp", delete=False,
    ) as handle:
        temporary = Path(handle.name)
        json.dump(payload, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
    temporary.replace(path)


def run_acceptance_pipeline(
    video_path: Path,
    timeline_path: Path,
    continuity_path: Path,
    output_dir: Path,
    video_asset_id: str,
    asset_archive_root: Path | None = None,
) -> dict[str, Any]:
    """Create technical QC, sampled frames, and a prepared offline visual-review workspace.

    This function deliberately does not call a vision provider, submit images, spend credits,
    or make a release decision. Provider submission remains a separate explicit operation.
    """
    for label, path in (("video", video_path), ("edit timeline", timeline_path),
                        ("continuity sequence", continuity_path)):
        if path.is_symlink() or not path.is_file():
            raise MediaAcceptancePipelineError(f"{label} must be a regular non-symlink file: {path}")
    if not isinstance(video_asset_id, str) or not video_asset_id.strip():
        raise MediaAcceptancePipelineError("video_asset_id must be a non-empty string")
    if output_dir.exists() or output_dir.is_symlink():
        raise MediaAcceptancePipelineError(f"output directory already exists: {output_dir}")

    timeline = _read_object(timeline_path, "edit timeline")
    continuity = _read_object(continuity_path, "continuity sequence")
    timeline_errors = validate_artifact("edit_timeline", timeline)
    if timeline_errors:
        raise MediaAcceptancePipelineError("edit timeline contract invalid: " + "; ".join(timeline_errors))
    continuity_errors = ContinuityEngine().validate_sequence(continuity)
    if continuity_errors:
        raise MediaAcceptancePipelineError("continuity sequence invalid: " + "; ".join(continuity_errors))
    project_id = timeline["project_id"]
    if continuity["project_id"] != project_id:
        raise MediaAcceptancePipelineError("project_id mismatch between edit timeline and continuity sequence")
    provenance_report = {
        "report_version": "1.0.0", "project_id": project_id,
        "timeline_id": timeline["timeline_id"], "timeline_version": timeline["timeline_version"],
        "status": "NOT RUN", "clip_count": 0, "verified_clip_count": 0, "clips": [],
        "scope": "No source asset archive root supplied; source asset references were not verified.",
    }
    if asset_archive_root is not None:
        try:
            provenance_report = verify_timeline_assets(timeline, asset_archive_root)
        except (OSError, ValueError, KeyError, TypeError, TimelineAssetProvenanceError) as exc:
            raise MediaAcceptancePipelineError(f"timeline source asset provenance blocked: {exc}") from exc

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir()
    try:
        plan_path = output_dir / "frame-sample-plan.json"
        qc_path = output_dir / "media-technical-qc-report.json"
        provenance_path = output_dir / "timeline-asset-provenance-report.json"
        _write_json(provenance_path, provenance_report)
        frames_dir = output_dir / "frame-evidence"
        packet_path = frames_dir / "visual-review-assistant-packet.json"
        vision_workspace = output_dir / "vision-review-workspace"
        comparison_status = "NOT RUN"
        comparison_manifest_path = None
        comparison_html_path = None
        temporal_status = "NOT RUN"
        temporal_manifest_path = None
        temporal_html_path = None
        if asset_archive_root is not None:
            try:
                comparison_dir = output_dir / "source-render-comparison"
                comparison_manifest = build_source_render_comparison(
                    video_path, timeline_path, asset_archive_root, comparison_dir
                )
                comparison_status = "READY_FOR_HUMAN_REVIEW"
                comparison_manifest_path = comparison_dir / "source-render-frame-comparison.json"
                comparison_html_path = comparison_dir / "source-render-frame-comparison.html"
            except (OSError, ValueError, KeyError, TypeError,
                    SourceRenderComparisonError, TimelineAssetProvenanceError) as exc:
                raise MediaAcceptancePipelineError(
                    f"source/render paired frame comparison blocked: {exc}"
                ) from exc
            try:
                temporal_dir = output_dir / "temporal-review"
                temporal_manifest = build_temporal_evidence(
                    video_path, timeline_path, asset_archive_root, temporal_dir
                )
                temporal_status = "READY_FOR_HUMAN_REVIEW"
                temporal_manifest_path = temporal_dir / "temporal-review-manifest.json"
                temporal_html_path = temporal_dir / "temporal-review.html"
            except (OSError, ValueError, KeyError, TypeError,
                    TemporalReviewError, TimelineAssetProvenanceError) as exc:
                raise MediaAcceptancePipelineError(
                    f"temporal motion review evidence blocked: {exc}"
                ) from exc

        plan = build_frame_sample_plan(timeline, video_asset_id)
        write_plan(plan, plan_path)

        qc_report = analyze_media(
            video_path, project_id, video_asset_id,
            black_min_seconds=0.5, freeze_min_seconds=1.0,
            silence_min_seconds=0.5, silence_threshold_db=-50.0,
        )
        qc_errors = validate_artifact("media_technical_qc_report", qc_report)
        if qc_errors:
            raise MediaAcceptancePipelineError("technical QC report invalid: " + "; ".join(qc_errors))
        _write_json(qc_path, qc_report)

        frame_manifest = sample_frames(video_path, plan, frames_dir)
        manifest_path = frames_dir / "frame-evidence-manifest.json"

        packet = build_packet(manifest_path, continuity_path)
        write_packet(packet, packet_path)

        # Provide a fully offline manual-review worksheet without inventing AI findings.
        manual_candidates_path = output_dir / "manual-review-candidates.json"
        manual_candidates = {"findings": [], "unobservable_categories": []}
        from jsonschema import Draft202012Validator
        Draft202012Validator(packet["candidate_response_schema"]).validate(manual_candidates)
        _write_json(manual_candidates_path, manual_candidates)
        human_review_html_path = output_dir / "human-review-workspace.html"
        human_review_html = build_review_html(packet_path, manual_candidates_path, manifest_path)
        write_review_html(human_review_html, human_review_html_path)

        batch_manifest = run_batch_review(
            packet_path, vision_workspace,
            submit=False,
            frame_manifest_path=manifest_path,
        )

        report = {
            "report_version": "1.0.0",
            "project_id": project_id,
            "video_asset_id": video_asset_id,
            "video_file_name": video_path.name,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "status": "READY_FOR_HUMAN_REVIEW",
            "stages": {
                "edit_timeline_validation": "PASS",
                "continuity_sequence_validation": "PASS",
                "timeline_asset_provenance": provenance_report["status"],
                "source_render_frame_comparison": comparison_status,
                "temporal_motion_review": temporal_status,
                "technical_media_qc": qc_report["status"],
                "frame_evidence_extraction": "PASS",
                "visual_review_packet": "READY",
                "vision_provider_submission": "NOT RUN",
                "human_visual_review": "NOT RUN",
                "release_decision": "NOT MADE",
            },
            "technical_qc_finding_count": qc_report["finding_count"],
            "frame_count": frame_manifest["sample_count"],
            "vision_batch_count": batch_manifest["batch_count"],
            "provider_submission_performed": bool(batch_manifest["provider_submission_performed"]),
            "credits_or_cost_may_have_been_incurred": bool(batch_manifest.get("credits_or_cost_may_have_been_incurred", False)),
            "release_decision_made": False,
            "artifacts": {
                "technical_qc_report": qc_path.name,
                "timeline_asset_provenance": provenance_path.name,
                "frame_sample_plan": plan_path.name,
                "frame_evidence_manifest": str(manifest_path.relative_to(output_dir)),
                "visual_review_packet": str(packet_path.relative_to(output_dir)),
                "manual_review_candidates": manual_candidates_path.name,
                "offline_human_review_workspace": human_review_html_path.name,
                "vision_review_workspace": vision_workspace.name,
                **({
                    "source_render_frame_comparison_manifest": str(comparison_manifest_path.relative_to(output_dir)),
                    "source_render_frame_comparison_html": str(comparison_html_path.relative_to(output_dir)),
                } if comparison_manifest_path is not None and comparison_html_path is not None else {}),
                **({
                    "temporal_review_manifest": str(temporal_manifest_path.relative_to(output_dir)),
                    "temporal_review_html": str(temporal_html_path.relative_to(output_dir)),
                } if temporal_manifest_path is not None and temporal_html_path is not None else {}),
            },
            "acceptance_boundary": (
                "READY_FOR_HUMAN_REVIEW is a preparation status, not an overall quality PASS. "
                "AI vision candidates require explicit human confirmation. No provider request "
                "was submitted and no release decision was made. "
                "Paired source/render frames and dense temporal/cut-boundary frames, when present, "
                "are evidence for human review only."
            ),
        }
        errors = validate_artifact("media_acceptance_pipeline_report", report)
        if errors:
            raise MediaAcceptancePipelineError("pipeline report invalid: " + "; ".join(errors))
        _write_json(output_dir / "media-acceptance-pipeline-report.json", report)
        return report
    except Exception:
        # Preserve evidence from a failed run for diagnosis; never silently delete user data.
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--timeline", required=True, type=Path)
    parser.add_argument("--continuity-sequence", required=True, type=Path)
    parser.add_argument("--video-asset-id", required=True)
    parser.add_argument("--asset-archive-root", type=Path, help="archive root for hash/version verification of M06 video clip sources")
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = run_acceptance_pipeline(
            args.video, args.timeline, args.continuity_sequence,
            args.output_dir, args.video_asset_id, args.asset_archive_root,
        )
    except (OSError, ValueError, KeyError, TypeError, MediaAcceptancePipelineError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": report["status"],
        "frame_count": report["frame_count"],
        "technical_qc_status": report["stages"]["technical_media_qc"],
        "provider_submission_performed": report["provider_submission_performed"],
        "report": str(args.output_dir / "media-acceptance-pipeline-report.json"),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
