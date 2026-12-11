"""Prepare a hash-bound post-download acceptance bundle for a completed Kling video."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.media_frame_sampler import FrameSamplerError, sample_frames
from tools.media_hash import sha256_file
from tools.media_qc_analyzer import MediaQCError, analyze
from tools.validate_artifact import validate


class VideoAcceptanceError(RuntimeError):
    pass


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VideoAcceptanceError(f"cannot read {label}: {exc}") from exc
    if not isinstance(value, dict):
        raise VideoAcceptanceError(f"{label} root must be an object")
    return value


def prepare_acceptance_bundle(
    task_result_path: Path,
    download_report_path: Path,
    video_path: Path,
    frame_plan_path: Path,
    output_dir: Path,
    *,
    project_id: str,
    video_asset_id: str,
) -> dict[str, Any]:
    task_result = _read_json(task_result_path, "Kling task result")
    download_report = _read_json(download_report_path, "Kling download report")
    frame_plan = _read_json(frame_plan_path, "frame sample plan")
    for schema_name, payload, label in (
        ("kling_task_result", task_result, "Kling task result"),
        ("kling_video_download", download_report, "Kling download report"),
        ("frame_sample_plan", frame_plan, "frame sample plan"),
    ):
        errors = validate(schema_name, payload)
        if errors:
            raise VideoAcceptanceError(f"{label} contract invalid: " + "; ".join(errors))

    if task_result.get("task_status") != "succeeded" or task_result.get("generation_status") != "GENERATED":
        raise VideoAcceptanceError("Kling task is not provider-reported succeeded")
    if download_report.get("download_status") != "DOWNLOADED_AND_PROBED":
        raise VideoAcceptanceError("Kling video download evidence is not verified")
    matching_outputs = [
        item for item in task_result["video_outputs"]
        if item["provider_video_id"] == download_report["provider_video_id"]
        and item["url"] == download_report["source_url"]
    ]
    if len(matching_outputs) != 1:
        raise VideoAcceptanceError("download evidence does not bind to exactly one task video output")
    provider_duration = None
    try:
        provider_duration = float(matching_outputs[0]["duration_seconds"])
    except (TypeError, ValueError):
        pass

    resolved_video = video_path.expanduser().resolve()
    if not resolved_video.is_file():
        raise VideoAcceptanceError(f"video file does not exist: {resolved_video}")
    if download_report["local_file_name"] != resolved_video.name:
        raise VideoAcceptanceError("download evidence filename does not match supplied video")
    if Path(download_report["local_path"]).expanduser().resolve() != resolved_video:
        raise VideoAcceptanceError("download evidence local_path does not match supplied video")
    actual_hash = sha256_file(resolved_video)
    if actual_hash != download_report["sha256"]:
        raise VideoAcceptanceError("download evidence SHA-256 does not match current video bytes")
    if resolved_video.stat().st_size != download_report["size_bytes"]:
        raise VideoAcceptanceError("download evidence size_bytes does not match current video bytes")
    if frame_plan.get("project_id") != project_id or frame_plan.get("video_asset_id") != video_asset_id:
        raise VideoAcceptanceError("frame sample plan project/video asset IDs do not match requested acceptance bundle")

    destination = output_dir.expanduser().resolve()
    if destination == resolved_video or destination in resolved_video.parents:
        raise VideoAcceptanceError("acceptance output directory must not contain or overwrite the source video")
    if destination.exists() and any(destination.iterdir()):
        raise VideoAcceptanceError(f"output directory is not empty: {destination}")
    destination.mkdir(parents=True, exist_ok=True)

    qc = analyze(
        resolved_video, project_id, video_asset_id,
        black_min_seconds=0.5, freeze_min_seconds=1.0,
        silence_min_seconds=0.5, silence_threshold_db=-50.0,
    )
    qc_errors = validate("media_technical_qc_report", qc)
    if qc_errors:
        raise VideoAcceptanceError("technical QC report contract invalid: " + "; ".join(qc_errors))
    if qc["video_sha256"] != actual_hash:
        raise VideoAcceptanceError("technical QC analyzed a different video byte sequence")
    qc_path = destination / "technical-qc-report.json"
    qc_path.write_text(json.dumps(qc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    frames_dir = destination / "frame-evidence"
    frame_manifest = sample_frames(resolved_video, frame_plan, frames_dir)
    if frame_manifest["video_sha256"] != actual_hash:
        raise VideoAcceptanceError("frame sampler analyzed a different video byte sequence")
    manifest_path = frames_dir / "frame-evidence-manifest.json"

    technical_status = qc["status"]
    downloaded_duration = download_report.get("duration_seconds")
    ffprobe_duration = qc["media"].get("duration_seconds")
    provider_duration_match_status = "NOT_AVAILABLE"
    download_report_duration_status = "NOT_AVAILABLE"
    if provider_duration is not None and isinstance(ffprobe_duration, (int, float)) and not isinstance(ffprobe_duration, bool):
        provider_duration_match_status = "MATCH" if abs(provider_duration - float(ffprobe_duration)) <= 0.25 else "MISMATCH"
    if isinstance(downloaded_duration, (int, float)) and not isinstance(downloaded_duration, bool) and isinstance(ffprobe_duration, (int, float)) and not isinstance(ffprobe_duration, bool):
        download_report_duration_status = "MATCH" if abs(float(downloaded_duration) - float(ffprobe_duration)) <= 0.25 else "MISMATCH"
    duration_states = (provider_duration_match_status, download_report_duration_status)
    duration_match_status = "MISMATCH" if "MISMATCH" in duration_states else "MATCH" if all(value == "MATCH" for value in duration_states) else "NOT_AVAILABLE"
    bundle = {
        "bundle_version": "1.0.0",
        "provider": "Kling",
        "task_id": task_result["task_id"],
        "provider_video_id": download_report["provider_video_id"],
        "project_id": project_id,
        "video_asset_id": video_asset_id,
        "video_file_name": resolved_video.name,
        "video_sha256": actual_hash,
        "video_size_bytes": resolved_video.stat().st_size,
        "prepared_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "AWAITING_VISUAL_REVIEW" if technical_status == "PASS" and duration_match_status == "MATCH" else "TECHNICAL_REVIEW_REQUIRED",
        "technical_qc_status": technical_status,
        "provider_duration_seconds": provider_duration,
        "downloaded_duration_seconds": downloaded_duration,
        "ffprobe_duration_seconds": ffprobe_duration,
        "duration_match_status": duration_match_status,
        "provider_duration_match_status": provider_duration_match_status,
        "download_report_duration_status": download_report_duration_status,
        "visual_review_status": "NOT_RUN",
        "release_gate_status": "NOT_RUN",
        "frame_sample_count": frame_manifest["sample_count"],
        "evidence": {
            "task_result_sha256": sha256_file(task_result_path),
            "download_report_sha256": sha256_file(download_report_path),
            "technical_qc_report_sha256": sha256_file(qc_path),
            "frame_manifest_sha256": sha256_file(manifest_path),
        },
        "artifact_paths": {
            "technical_qc_report": qc_path.name,
            "frame_manifest": str(Path("frame-evidence") / manifest_path.name),
        },
        "next_action": "A human reviewer must inspect the extracted frames and author a visual-review input covering every sample ID and exact frame SHA-256. Then run tools.visual_review_validator and tools.release_gate. This bundle is not a release approval.",
        "acceptance_boundary": "This bundle binds provider task/output identity, downloaded video bytes, FFmpeg technical QC, and extracted frame evidence. It does not perform visual recognition, human continuity review, audio/video sync review, or final release approval.",
    }
    errors = validate("kling_video_acceptance_bundle", bundle)
    if errors:
        raise VideoAcceptanceError("acceptance bundle contract invalid: " + "; ".join(errors))
    bundle_path = destination / "acceptance-bundle.json"
    bundle_path.write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return bundle


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-result", required=True, type=Path)
    parser.add_argument("--download-report", required=True, type=Path)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--frame-plan", required=True, type=Path)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--video-asset-id", required=True)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    try:
        bundle = prepare_acceptance_bundle(
            args.task_result, args.download_report, args.video, args.frame_plan,
            args.output_dir, project_id=args.project_id, video_asset_id=args.video_asset_id,
        )
    except (OSError, ValueError, KeyError, TypeError, VideoAcceptanceError, FrameSamplerError, MediaQCError) as exc:
        print(json.dumps({"status": "BLOCKED", "message": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps({
        "status": bundle["status"], "technical_qc": bundle["technical_qc_status"],
        "visual_review": bundle["visual_review_status"], "release_gate": bundle["release_gate_status"],
        "frame_sample_count": bundle["frame_sample_count"],
        "output": str(args.output_dir / "acceptance-bundle.json"),
    }, ensure_ascii=False, indent=2))
    return 0 if bundle["status"] == "AWAITING_VISUAL_REVIEW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
