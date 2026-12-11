"""Cross-artifact M05→M06 audio handoff validation.

This checks references and timeline contracts across independently validated
artifacts. It does not inspect media bytes or perform A/V measurements.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ARTIFACTS = (
    "dialogue_track_plan",
    "audio_cue_sheet",
    "sync_reference_set",
    "audio_mix_spec",
    "edit_decision_list",
    "edit_timeline",
    "sync_report",
)


def _seconds(value: float, timebase: dict[str, Any]) -> float:
    unit = timebase["unit"]
    if unit == "seconds":
        return float(value)
    if unit == "milliseconds":
        return float(value) / 1000
    if unit == "frames":
        return float(value) / float(timebase["frame_rate_fps"])
    raise ValueError(f"unsupported timebase unit: {unit!r}")


def validate_handoff(bundle: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    missing = [name for name in ARTIFACTS if not isinstance(bundle.get(name), dict)]
    if missing:
        return [f"missing required artifact object(s): {', '.join(missing)}"]

    artifacts = {name: bundle[name] for name in ARTIFACTS}
    project_ids = {name: item.get("project_id") for name, item in artifacts.items()}
    known_projects = {value for value in project_ids.values() if value is not None}
    if len(known_projects) > 1:
        errors.append("project_id must match across all M05/M06 handoff artifacts")

    dialogue = artifacts["dialogue_track_plan"]
    cues = artifacts["audio_cue_sheet"].get("cues", [])
    markers = artifacts["sync_reference_set"].get("references", artifacts["sync_reference_set"].get("markers", []))
    mix = artifacts["audio_mix_spec"]
    edl = artifacts["edit_decision_list"]
    timeline = artifacts["edit_timeline"]
    sync = artifacts["sync_report"]

    # Timebases are explicit. Different units are allowed only when values can
    # be converted unambiguously to seconds.
    for name in ("dialogue_track_plan", "edit_decision_list", "edit_timeline", "sync_report"):
        timebase = artifacts[name].get("timebase")
        if not isinstance(timebase, dict) or "unit" not in timebase:
            errors.append(f"{name}.timebase must declare a unit")
        elif timebase.get("unit") == "frames" and not timebase.get("frame_rate_fps"):
            errors.append(f"{name}.timebase.frame_rate_fps is required for frame timebase")
    cue_timebases = {json.dumps(cue.get("timebase", {}), sort_keys=True) for cue in cues}
    if len(cue_timebases) > 1:
        errors.append("all audio cue timebases must be identical within one cue sheet")

    # Dialogue source lines must remain represented in dialogue cues.
    line_ids = set()
    for track in dialogue.get("tracks", []):
        for line in track.get("lines", []):
            line_ids.add(line.get("line_id"))
    cue_ids = [cue.get("cue_id") for cue in cues]
    if len(cue_ids) != len(set(cue_ids)):
        errors.append("audio_cue_sheet contains duplicate cue_id values")
    cue_id_set = set(cue_ids)
    cue_source_lines = set()
    for index, cue in enumerate(cues):
        source_line_id = cue.get("source_line_id") or cue.get("source_ref")
        if cue.get("cue_type") == "dialogue":
            if not source_line_id:
                errors.append(f"audio_cue_sheet.cues[{index}] dialogue cue requires source_line_id")
            elif source_line_id not in line_ids:
                errors.append(f"audio_cue_sheet.cues[{index}] references unknown source_line_id {source_line_id!r}")
            cue_source_lines.add(source_line_id)
    for line_id in sorted(line_ids - cue_source_lines):
        errors.append(f"dialogue_track_plan line {line_id!r} has no dialogue cue in audio_cue_sheet")

    # All cues attached to the edit timeline must resolve to M05 cue IDs.
    timeline_cue_refs: set[str] = set()
    timeline_sync_refs: set[str] = set()
    for track_index, track in enumerate(timeline.get("tracks", [])):
        for clip_index, clip in enumerate(track.get("clips", [])):
            for cue_ref in clip.get("audio_cue_refs", []):
                timeline_cue_refs.add(cue_ref)
                if cue_ref not in cue_id_set:
                    errors.append(f"edit_timeline.tracks[{track_index}].clips[{clip_index}] references unknown audio cue {cue_ref!r}")
            timeline_sync_refs.update(clip.get("sync_event_refs", []))

    # The EDL's source assets must cover every audio asset used by the mix.
    declared_audio_assets = {
        item.get("asset_id")
        for item in edl.get("source_asset_refs", [])
        if item.get("asset_type") in {"audio_asset", "audio_mix"}
    }
    mix_source_assets = {
        asset_id
        for stem in mix.get("stems", [])
        for asset_id in stem.get("source_asset_ids", [])
    }
    for asset_id in sorted(mix_source_assets - declared_audio_assets):
        errors.append(f"audio_mix_spec references source asset {asset_id!r} absent from EDL source_asset_refs")

    # Timeline clips must refer to an EDL-declared source and retain version.
    declared_sources = {
        (item.get("asset_id"), item.get("version"))
        for item in edl.get("source_asset_refs", [])
    }
    for track_index, track in enumerate(timeline.get("tracks", [])):
        for clip_index, clip in enumerate(track.get("clips", [])):
            pair = (clip.get("source_asset_id"), clip.get("source_asset_version"))
            if pair not in declared_sources:
                errors.append(f"edit_timeline.tracks[{track_index}].clips[{clip_index}] source asset/version is not declared by EDL")

    # Sync markers are the reviewed visual/audio event contract. The final sync
    # report must report the same event and cue identities, not invented IDs.
    def marker_event_id(item: dict[str, Any]) -> str | None:
        return item.get("event_id") or item.get("visual_event_id")

    for index, marker in enumerate(markers):
        if marker.get("cue_id") not in cue_id_set:
            errors.append(f"sync_reference_set.references[{index}] references unknown audio cue {marker.get('cue_id')!r}")
        if not marker_event_id(marker):
            errors.append(f"sync_reference_set.references[{index}] requires event_id or visual_event_id")
    marker_pairs = {(marker_event_id(item), item.get("cue_id")) for item in markers}
    if len(marker_pairs) != len(markers):
        errors.append("sync_reference_set contains duplicate event_id/cue_id pairs")
    report_pairs = {(item.get("event_id"), item.get("cue_id")) for item in sync.get("results", [])}
    for pair in sorted(report_pairs - marker_pairs):
        errors.append(f"sync_report contains event/cue pair not declared by sync_reference_set: {pair!r}")
    for pair in sorted(marker_pairs - report_pairs):
        errors.append(f"sync_report is missing sync_reference_set event/cue pair: {pair!r}")
    marker_event_ids = {event_id for event_id, _ in marker_pairs}
    for event_id in sorted(timeline_sync_refs - marker_event_ids):
        errors.append(f"edit_timeline references unknown sync event {event_id!r}")
    for event_id in sorted(marker_event_ids - timeline_sync_refs):
        errors.append(f"edit_timeline is missing M05 sync event reference {event_id!r}")
    marker_cue_ids = {cue_id for _, cue_id in marker_pairs if cue_id}
    for cue_id in sorted(marker_cue_ids):
        if cue_id not in timeline_cue_refs:
            errors.append(f"edit_timeline is missing M05 audio cue reference {cue_id!r}")

    # Verify project and temporal scope without pretending to measure media sync.
    if dialogue.get("duration") is not None:
        duration = float(dialogue["duration"])
        dialogue_tb = dialogue.get("timebase", {"unit": "seconds"})
        for track_index, track in enumerate(dialogue.get("tracks", [])):
            for line_index, line in enumerate(track.get("lines", [])):
                try:
                    end_seconds = _seconds(line["end"], dialogue_tb)
                    duration_seconds = _seconds(duration, dialogue_tb)
                    if end_seconds > duration_seconds + 1e-9:
                        errors.append(f"dialogue_track_plan.tracks[{track_index}].lines[{line_index}] exceeds plan duration")
                except (KeyError, TypeError, ValueError, ZeroDivisionError):
                    errors.append(f"dialogue_track_plan.tracks[{track_index}].lines[{line_index}] has an invalid timebase/value")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path, help="JSON object containing all seven M05/M06 artifacts")
    args = parser.parse_args()
    try:
        bundle = json.loads(args.input.read_text(encoding="utf-8"))
        if not isinstance(bundle, dict):
            raise ValueError("handoff bundle root must be a JSON object")
        errors = validate_handoff(bundle)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if errors:
        print(f"FAIL: M05→M06 handoff ({len(errors)} issue(s))")
        for error in errors:
            print(f"- {error}")
        return 1
    print("PASS: M05→M06 artifact references and integration contracts are consistent")
    print("NOTE: This does not inspect media bytes or perform audiovisual synchronization measurements.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
