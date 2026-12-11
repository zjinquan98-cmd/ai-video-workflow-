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
    continuity_sequence_artifact_id: str | None = None,
    audio_cue_sheet: dict[str, Any] | None = None,
    sync_reference_set: dict[str, Any] | None = None,
    audio_mix_spec: dict[str, Any] | None = None,
    source_audio_asset: dict[str, Any] | None = None,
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
    optional_audio = (
        ("audio_cue_sheet", audio_cue_sheet),
        ("sync_reference_set", sync_reference_set),
        ("audio_mix_spec", audio_mix_spec),
    )
    for schema_name, payload in optional_audio:
        if payload is not None:
            errors.extend(f"{schema_name}: {error}" for error in validate(schema_name, payload))
    if errors:
        return errors

    if any(value is not None for _, value in optional_audio) and (
        any(value is None for _, value in optional_audio) or source_audio_asset is None
    ):
        errors.append("M06 audio cross-check requires audio_cue_sheet, sync_reference_set, audio_mix_spec and source_audio_asset together")
        return errors

    project_ids = {
        edl["project_id"], edit_timeline["project_id"],
        continuity_sequence["project_id"], sync_report["project_id"],
        export_manifest["project_id"], video_asset.get("project_id"),
        audio_asset.get("project_id"),
    }
    if source_audio_asset is not None:
        project_ids.add(source_audio_asset.get("project_id"))
    if audio_cue_sheet is not None:
        project_ids.add(audio_cue_sheet["project_id"])
        project_ids.add(sync_reference_set["project_id"])
        project_ids.add(audio_mix_spec["project_id"])
    if len(project_ids) != 1 or None in project_ids:
        errors.append("EDL, timeline, continuity, sync, export and actual assets must share one project_id")

    edl_unit = edl["timebase"]["unit"]
    edl_fps = edl["timebase"].get("frame_rate_fps")
    timeline_unit = edit_timeline["timebase"]["unit"]
    timeline_fps = edit_timeline["timebase"].get("frame_rate_fps")

    source_assets = {item["asset_id"]: item for item in edl["source_asset_refs"]}
    if len(source_assets) != len(edl["source_asset_refs"]):
        errors.append("EDL source asset IDs must be unique")

    decision_sequences = [item["sequence"] for item in edl["decisions"]]
    if len(decision_sequences) != len(set(decision_sequences)):
        errors.append("EDL decision sequence values must be unique")
    if sorted(decision_sequences) != list(range(1, len(decision_sequences) + 1)):
        errors.append("EDL decision sequence values must be contiguous from 1")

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
        if source is None:
            errors.append(f"clip {clip_id} references unknown EDL source asset {decision['source_asset_id']!r}")
        elif source["version"] != decision["source_asset_version"]:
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

    if source_audio_asset is not None:
        upstream_audio = source_audio_asset
        upstream_ref = source_assets.get(upstream_audio.get("asset_id"))
        if upstream_ref is None:
            errors.append("EDL source_asset_refs omits the M05 source audio asset")
        elif (upstream_ref["version"], upstream_ref["sha256"]) != (
            upstream_audio.get("version"), upstream_audio.get("sha256")
        ):
            errors.append("EDL source audio asset version or SHA-256 differs from M05 audio asset")
        mix_source_ids = {
            asset_id for stem in audio_mix_spec["stems"]
            for asset_id in stem["source_asset_ids"]
        }
        if upstream_audio.get("asset_id") not in mix_source_ids:
            errors.append("M05 audio_mix_spec does not route the supplied source audio asset into any mix stem")
        cue_id_list = [cue["cue_id"] for cue in audio_cue_sheet["cues"]]
        cue_ids = set(cue_id_list)
        if len(cue_id_list) != len(cue_ids):
            errors.append("M05 audio cue sheet contains duplicate cue_id values")
        reference_ids = [item["cue_id"] for item in sync_reference_set["references"]]
        reference_by_cue = {item["cue_id"]: item for item in sync_reference_set["references"]}
        if len(reference_ids) != len(reference_by_cue):
            errors.append("M05 synchronization reference set contains duplicate cue_id values")
        if cue_ids != set(reference_by_cue):
            errors.append("M05 audio cue sheet and synchronization reference set must cover the same cue IDs")
        report_by_cue: dict[str, dict[str, Any]] = {}
        for result in sync_report["results"]:
            cue_id = result.get("cue_id")
            if not cue_id:
                errors.append(f"sync result {result['event_id']} must identify its source cue_id")
                continue
            if cue_id in report_by_cue:
                errors.append(f"duplicate sync report cue_id {cue_id!r}")
            report_by_cue[cue_id] = result

        # A measured audio cue must resolve to exactly one non-video timeline
        # clip, and its measured onset must lie inside that clip's final-edit range.
        audio_cue_to_clips: dict[str, list[dict[str, Any]]] = {}
        timeline_cue_refs: set[str] = set()
        for track in edit_timeline["tracks"]:
            if track["track_type"] == "video":
                continue
            for clip in track["clips"]:
                for cue_ref in set(clip.get("audio_cue_refs", [])):
                    timeline_cue_refs.add(cue_ref)
                    audio_cue_to_clips.setdefault(cue_ref, []).append(clip)
        for cue_id in sorted(set(reference_by_cue) - timeline_cue_refs):
            errors.append(f"M06 edit timeline is missing audio_cue_ref for M05 cue {cue_id!r}")
        for cue_id in sorted(timeline_cue_refs - set(reference_by_cue)):
            errors.append(f"M06 edit timeline audio_cue_ref {cue_id!r} is absent from M05 synchronization references")

        if set(report_by_cue) != set(reference_by_cue):
            missing = sorted(set(reference_by_cue) - set(report_by_cue))
            extra = sorted(set(report_by_cue) - set(reference_by_cue))
            if missing:
                errors.append("M06 sync report omits M05 synchronization cues: " + ", ".join(missing))
            if extra:
                errors.append("M06 sync report contains cues absent from M05 synchronization references: " + ", ".join(extra))
        for cue_id, reference in reference_by_cue.items():
            result = report_by_cue.get(cue_id)
            if result is not None:
                matching_audio_clips = audio_cue_to_clips.get(cue_id, [])
                if len(matching_audio_clips) != 1:
                    errors.append(
                        f"M06 audio cue {cue_id!r} must resolve to exactly one non-video timeline clip; "
                        f"found {len(matching_audio_clips)}"
                    )
                elif result.get("audio_event_time") is not None:
                    audio_time_seconds = _seconds(
                        result["audio_event_time"],
                        sync_report["timebase"]["unit"],
                        sync_report["timebase"].get("frame_rate_fps"),
                    )
                    audio_clip = matching_audio_clips[0]
                    clip_start = _seconds(audio_clip["timeline_start"], timeline_unit, timeline_fps)
                    clip_end = _seconds(audio_clip["timeline_end"], timeline_unit, timeline_fps)
                    if not (clip_start - 1e-9 <= audio_time_seconds < clip_end - 1e-9):
                        errors.append(
                            f"M06 audio cue {cue_id!r} audio_event_time {audio_time_seconds:.6f}s "
                            f"falls outside its timeline clip interval [{clip_start:.6f}s, {clip_end:.6f}s)"
                        )
            if result is None:
                continue
            expected = reference["synchronization"]
            if result["event_id"] != reference["visual_event_id"]:
                errors.append(f"sync result for cue {cue_id} event_id differs from M05 visual_event_id")
            for field in ("expected_relationship", "expected_offset", "tolerance"):
                expected_value = expected.get(field, 0 if field == "expected_offset" else None)
                if result[field] != expected_value:
                    errors.append(f"sync result for cue {cue_id} {field} differs from M05 synchronization reference")
            expected_unit = expected.get("measurement_unit", reference["timebase"]["unit"])
            if result["measurement_unit"] != expected_unit:
                errors.append(f"sync result for cue {cue_id} measurement_unit differs from M05 synchronization reference")

    actual_output = export_manifest.get("actual_output", {})
    if actual_output:
        if actual_output.get("sha256") != video_asset.get("sha256"):
            errors.append("export manifest actual_output SHA-256 does not match the supplied video asset")
        if actual_output.get("content_ref") != video_asset.get("content_ref"):
            errors.append("export manifest actual_output content_ref does not match the supplied video asset")

    if continuity_sequence_artifact_id is not None and edl["continuity_sequence_ref"] != continuity_sequence_artifact_id:
        errors.append("EDL continuity_sequence_ref does not identify the supplied approved continuity sequence")

    for decision in edl["decisions"]:
        if decision["source_out"] <= decision["source_in"]:
            errors.append(f"clip {decision['clip_id']} source_out must be greater than source_in")
        if decision["timeline_end"] <= decision["timeline_start"]:
            errors.append(f"clip {decision['clip_id']} timeline_end must be greater than timeline_start")

    expected_duration_seconds = _seconds(edl["total_duration"], edl_unit, edl_fps)
    timeline_end_seconds = max(
        (_seconds(clip["timeline_end"], timeline_unit, timeline_fps)
         for _, clip in timeline_clips.values()),
        default=0.0,
    )
    if abs(timeline_end_seconds - expected_duration_seconds) > 1e-6:
        errors.append("edit timeline maximum end time must match EDL total_duration")


    # Every measured visual event must resolve to exactly one video clip in the
    # final M04 timeline, and its reviewed timestamp must fall inside that clip.
    sync_timebase = sync_report["timebase"]
    sync_unit = sync_timebase["unit"]
    sync_fps = sync_timebase.get("frame_rate_fps")
    event_to_video_clips: dict[str, list[dict[str, Any]]] = {}
    timeline_event_ids: set[str] = set()
    for track in edit_timeline["tracks"]:
        if track["track_type"] != "video":
            continue
        for clip in track["clips"]:
            for event_id in set(clip.get("sync_event_refs", [])):
                timeline_event_ids.add(event_id)
                event_to_video_clips.setdefault(event_id, []).append(clip)

    report_event_ids: set[str] = set()
    for result in sync_report["results"]:
        event_id = result["event_id"]
        if event_id in report_event_ids:
            errors.append(f"sync report contains duplicate event_id {event_id!r}")
        report_event_ids.add(event_id)
        matching_clips = event_to_video_clips.get(event_id, [])
        if len(matching_clips) != 1:
            errors.append(
                f"sync event {event_id!r} must resolve to exactly one M04 video timeline clip; "
                f"found {len(matching_clips)}"
            )
            continue
        visual_time = result.get("visual_event_time")
        if visual_time is None:
            continue
        visual_seconds = _seconds(visual_time, sync_unit, sync_fps)
        clip = matching_clips[0]
        clip_start = _seconds(clip["timeline_start"], timeline_unit, timeline_fps)
        clip_end = _seconds(clip["timeline_end"], timeline_unit, timeline_fps)
        if not (clip_start - 1e-9 <= visual_seconds < clip_end - 1e-9):
            errors.append(
                f"sync event {event_id!r} visual_event_time {visual_seconds:.6f}s "
                f"falls outside its M04 video clip interval [{clip_start:.6f}s, {clip_end:.6f}s)"
            )
    for event_id in sorted(timeline_event_ids - report_event_ids):
        errors.append(f"M04 timeline sync_event_ref {event_id!r} has no M06 sync report result")

    if sync_report["overall_status"] == "PASS":
        for result in sync_report["results"]:
            if result["verification_status"] != "PASS":
                errors.append(
                    f"sync report cannot be PASS while event {result['event_id']} is {result['verification_status']}"
                )
            measured = result.get("measured_offset")
            if measured is None:
                errors.append(f"sync event {result['event_id']} cannot pass without measured_offset")
            else:
                report_frame_rate = sync_timebase.get("frame_rate_fps")
                measurement_unit = result.get("measurement_unit", sync_unit)
                try:
                    expected_seconds = _seconds(
                        result["expected_offset"], measurement_unit, report_frame_rate
                    )
                    tolerance_seconds = _seconds(
                        result["tolerance"], measurement_unit, report_frame_rate
                    )
                except ValueError as exc:
                    errors.append(
                        f"sync event {result['event_id']} has an invalid measurement unit: {exc}"
                    )
                else:
                    if abs(measured - expected_seconds) > tolerance_seconds + 1e-9:
                        errors.append(
                            f"sync event {result['event_id']} measured offset exceeds its declared "
                            f"{measurement_unit} tolerance after conversion to seconds"
                        )

    if export_manifest["export_status"] == "PASS":
        if not actual_output:
            errors.append("export manifest cannot be PASS without actual_output metadata")
        if not export_manifest["validation_evidence_refs"]:
            errors.append("export manifest cannot be PASS without validation_evidence_refs")
        if actual_output:
            profile = export_manifest["requested_profile"]
            comparisons = {
                "container": actual_output.get("container"),
                "video_codec": actual_output.get("video_codec"),
                "audio_codec": actual_output.get("audio_codec"),
                "frame_rate_fps": actual_output.get("frame_rate_fps"),
                "audio_sample_rate_hz": actual_output.get("audio_sample_rate_hz"),
                "channel_layout": actual_output.get("channel_layout"),
            }
            for key, actual in comparisons.items():
                if profile.get(key) != actual:
                    errors.append(f"export actual_output {key} does not match requested_profile")
            expected_resolution = profile.get("resolution")
            actual_resolution = f"{actual_output.get('width')}x{actual_output.get('height')}"
            if expected_resolution != actual_resolution:
                errors.append("export actual_output resolution does not match requested_profile")
            frame_rate = actual_output.get("frame_rate_fps") or 0
            duration_tolerance = 1.0 / frame_rate if frame_rate > 0 else 1e-3
            if abs(actual_output.get("duration_seconds", 0) - expected_duration_seconds) > duration_tolerance:
                errors.append("export actual_output duration differs from EDL total_duration by more than one frame")

    manifest_sources = {
        item["asset_id"]: (item["version"], item["sha256"])
        for item in export_manifest["source_asset_refs"]
    }
    for asset_id, source in source_assets.items():
        if asset_id not in manifest_sources:
            errors.append(f"export manifest omits EDL source asset {asset_id!r}")
        elif manifest_sources[asset_id] != (source["version"], source["sha256"]):
            errors.append(f"export manifest source asset {asset_id!r} version or SHA-256 differs from EDL")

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
