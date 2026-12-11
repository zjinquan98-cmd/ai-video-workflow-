#!/usr/bin/env python3
"""Cross-artifact M06 validator for EDL, timeline, continuity, sync and actual exports."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from tools.validate_artifact import validate


def _seconds(value: float, unit: str, frame_rate: float | None = None) -> float:
    if unit == "seconds":
        return float(value)
    if unit == "milliseconds":
        return float(value) / 1000.0
    if unit == "frames" and frame_rate:
        return float(value) / frame_rate
    raise ValueError(f"cannot convert {unit!r} to seconds without a valid frame rate")


def validate_m06_bundle(
    edl: dict[str, Any],
    edit_timeline: dict[str, Any],
    continuity_sequence: dict[str, Any],
    sync_report: dict[str, Any],
    export_manifest: dict[str, Any],
    video_asset: dict[str, Any],
    audio_asset: dict[str, Any],
    asset_root: Path | None = None,
) -> list[str]:
    errors: list[str] = []
    for name, payload in (
        ("edit_decision_list", edl),
        ("edit_timeline", edit_timeline),
        ("continuity_sequence", continuity_sequence),
        ("sync_report", sync_report),
        ("export_manifest", export_manifest),
    ):
        for error in validate(name, payload):
            errors.append(f"{name}: {error}")
    if errors:
        return errors

    project_ids = {
        edl["project_id"], edit_timeline["project_id"],
        continuity_sequence["project_id"], sync_report["project_id"],
        export_manifest["project_id"], video_asset.get("project_id"),
        audio_asset.get("project_id"),
    }
    if len(project_ids) != 1 or None in project_ids:
        errors.append("EDL, timeline, continuity, sync, export and actual assets must share one project_id")

    edl_unit = edl["timebase"]["unit"]
    edl_fps = edl["timebase"].get("frame_rate_fps")
    timeline_unit = edit_timeline["timebase"]["unit"]
    timeline_fps = edit_timeline["timebase"].get("frame_rate_fps")

    source_assets = {item["asset_id"]: item for item in edl["source_asset_refs"]}
    if len(source_assets) != len(edl["source_asset_refs"]):
        errors.append("EDL source asset IDs must be unique")

    decisions = {item["clip_id"]: item for item in edl["decisions"]}
    if len(decisions) != len(edl["decisions"]):
        errors.append("EDL clip IDs must be unique")

    timeline_clips: dict[str, tuple[str, dict[str, Any]]] = {}
    track_types: dict[str, str] = {}
    for track in edit_timeline["tracks"]:
        if track["track_id"] in track_types:
            errors.append(f"duplicate edit timeline track_id {track['track_id']!r}")
        track_types[track["track_id"]] = track["track_type"]
        for clip in track["clips"]:
            if clip["clip_id"] in timeline_clips:
                errors.append(f"duplicate edit timeline clip_id {clip['clip_id']!r}")
            timeline_clips[clip["clip_id"]] = (track["track_id"], clip)

    if set(decisions) != set(timeline_clips):
        missing = sorted(set(decisions) - set(timeline_clips))
        extra = sorted(set(timeline_clips) - set(decisions))
        if missing:
            errors.append("edit timeline is missing EDL clips: " + ", ".join(missing))
        if extra:
            errors.append("edit timeline contains clips absent from EDL: " + ", ".join(extra))

    for clip_id, decision in decisions.items():
        entry = timeline_clips.get(clip_id)
        if not entry:
            continue
        track_id, clip = entry
        if track_id != decision["track_id"]:
            errors.append(f"clip {clip_id} track_id differs between EDL and edit timeline")
        for key in ("source_asset_id", "source_asset_version", "source_in", "source_out", "timeline_start", "timeline_end"):
            if key not in clip:
                continue
            if key in {"source_in", "source_out"}:
                left = _seconds(decision[key], edl_unit, edl_fps)
                right = _seconds(clip[key], timeline_unit, timeline_fps)
                if abs(left - right) > 1e-6:
                    errors.append(f"clip {clip_id} {key} differs between EDL and edit timeline")
            elif key in {"timeline_start", "timeline_end"}:
                left = _seconds(decision[key], edl_unit, edl_fps)
                right = _seconds(clip[key], timeline_unit, timeline_fps)
                if abs(left - right) > 1e-6:
                    errors.append(f"clip {clip_id} {key} differs between EDL and edit timeline")
            elif clip[key] != decision[key]:
                errors.append(f"clip {clip_id} {key} differs between EDL and edit timeline")
        source = source_assets.get(decision["source_asset_id"])
        if source and source["version"] != decision["source_asset_version"]:
            errors.append(f"clip {clip_id} source version does not match EDL source asset reference")

    continuity_order = continuity_sequence["shot_order"]
    video_track_ids = {track_id for track_id, track_type in track_types.items() if track_type == "video"}
    if not video_track_ids:
        errors.append("edit timeline must contain at least one video track")
    edl_shot_order: list[str] = []
    for decision in sorted(edl["decisions"], key=lambda item: item["sequence"]):
        if decision["track_id"] not in video_track_ids:
            continue
        shot_id = decision["shot_id"]
        if not edl_shot_order or edl_shot_order[-1] != shot_id:
            edl_shot_order.append(shot_id)
    if edl_shot_order != continuity_order:
        errors.append("EDL video shot order must match the approved continuity_sequence.shot_order")

    if sync_report["video_asset_id"] != video_asset.get("asset_id"):
        errors.append("sync report video_asset_id does not identify the supplied actual video asset")
    if sync_report["video_sha256"] != video_asset.get("sha256"):
        errors.append("sync report video_sha256 does not match the supplied actual video asset")
    if sync_report["audio_asset_id"] != audio_asset.get("asset_id"):
        errors.append("sync report audio_asset_id does not identify the supplied actual audio asset")
    if sync_report["audio_sha256"] != audio_asset.get("sha256"):
        errors.append("sync report audio_sha256 does not match the supplied actual audio asset")

    actual_output = export_manifest.get("actual_output", {})
    if actual_output:
        if actual_output.get("sha256") != video_asset.get("sha256"):
            errors.append("export manifest actual_output SHA-256 does not match the supplied video asset")
        if actual_output.get("content_ref") != video_asset.get("content_ref"):
            errors.append("export manifest actual_output content_ref does not match the supplied video asset")

    if asset_root is not None:
        root = asset_root.resolve()
        for label, asset in (("video", video_asset), ("audio", audio_asset)):
            content_ref = asset.get("content_ref")
            if not content_ref:
                errors.append(f"{label} asset has no content_ref for byte verification")
                continue
            relative = Path(content_ref)
            if relative.is_absolute() or not relative.parts or ".." in relative.parts:
                errors.append(f"{label} asset has unsafe content_ref {content_ref!r}")
                continue
            path = (root / relative).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                errors.append(f"{label} asset content_ref does not resolve inside asset root")
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest.lower() != asset.get("sha256", "").lower():
                errors.append(f"{label} asset SHA-256 does not match actual bytes")

    return errors


def _read(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"JSON input {path} must contain an object")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("edl", "edit-timeline", "continuity-sequence", "sync-report", "export-manifest", "video-asset", "audio-asset"):
        parser.add_argument(f"--{name}", required=True, type=Path)
    parser.add_argument("--asset-root", type=Path)
    args = parser.parse_args()
    try:
        errors = validate_m06_bundle(
            _read(args.edl), _read(args.edit_timeline), _read(args.continuity_sequence),
            _read(args.sync_report), _read(args.export_manifest),
            _read(args.video_asset), _read(args.audio_asset), args.asset_root
        )
    except ValueError as exc:
        print(json.dumps({"status": "BLOCKED", "errors": [str(exc)]}, indent=2))
        return 2
    if errors:
        print(json.dumps({"status": "FAIL", "errors": errors}, indent=2))
        return 1
    print(json.dumps({
        "status": "PASS",
        "project_id": _read(args.edl)["project_id"],
        "edl_id": _read(args.edl)["edl_id"],
        "timeline_id": _read(args.edit_timeline)["timeline_id"],
        "sync_report_id": _read(args.sync_report)["report_id"],
        "export_manifest_id": _read(args.export_manifest)["manifest_id"],
        "scope": "M06 cross-artifact traceability and optional media hash verification; no edit rendering or visual/audio inspection is performed."
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
