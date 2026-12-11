#!/usr/bin/env python3
"""Cross-artifact M05 validator for dialogue, voice, timed shots, cues, sync refs and mix stems."""
from __future__ import annotations

import argparse
import json
import sys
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


def validate_m05_bundle(
    dialogue_plan: dict[str, Any],
    dialogue_script: dict[str, Any],
    dialogue_script_ref: dict[str, Any],
    voice_identity: dict[str, Any],
    timed_shots: dict[str, Any],
    audio_cues: dict[str, Any] | list[dict[str, Any]],
    sync_references: dict[str, Any] | list[dict[str, Any]],
    mix_spec: dict[str, Any],
    audio_assets: list[dict[str, Any]],
) -> list[str]:
    errors: list[str] = []
    if isinstance(audio_cues, dict):
        if audio_cues.get("project_id") != dialogue_plan.get("project_id"):
            errors.append("audio_cue_sheet project_id must match dialogue_track_plan")
        audio_cues = audio_cues.get("cues", [])
    if isinstance(sync_references, dict):
        if sync_references.get("project_id") != dialogue_plan.get("project_id"):
            errors.append("sync_reference_set project_id must match dialogue_track_plan")
        sync_references = sync_references.get("references", [])
    if not isinstance(audio_cues, list) or any(not isinstance(item, dict) for item in audio_cues):
        return errors + ["audio_cues must be a list or an audio_cue_sheet object with a cues list"]
    if not isinstance(sync_references, list) or any(not isinstance(item, dict) for item in sync_references):
        return errors + ["sync_references must be a list or a sync_reference_set object with a references list"]
    payloads = [
        ("dialogue_track_plan", dialogue_plan),
        ("dialogue_script", dialogue_script),
        ("voice_identity_spec", voice_identity),
        ("timed_shot_instruction", timed_shots),
        ("audio_mix_spec", mix_spec),
    ]
    for name, payload in payloads:
        for error in validate(name, payload):
            errors.append(f"{name}: {error}")
    for index, cue in enumerate(audio_cues):
        for error in validate("audio_cue", cue):
            errors.append(f"audio_cues[{index}]: {error}")
    for index, cue in enumerate(sync_references):
        for error in validate("audio_cue", cue):
            errors.append(f"sync_references[{index}]: {error}")
    if errors:
        return errors

    project_ids = {
        dialogue_plan["project_id"], dialogue_script["project_id"],
        voice_identity["project_id"], timed_shots["project_id"],
        mix_spec["project_id"],
        *[item["project_id"] for item in audio_cues],
        *[item["project_id"] for item in sync_references],
    }
    if len(project_ids) != 1:
        errors.append("all M05 source and output artifacts must share one project_id")

    source_refs = dialogue_plan["source_dialogue_refs"]
    if len(source_refs) != 1:
        errors.append("dialogue_track_plan must identify exactly one approved dialogue_script source")
    else:
        source = source_refs[0]
        if source["artifact_id"] != dialogue_script["script_id"] or source["artifact_type"] != "dialogue_script":
            errors.append("dialogue_track_plan source reference must identify the supplied dialogue_script")
        for key in ("artifact_id", "version", "sha256"):
            if dialogue_script_ref.get(key) != source.get(key):
                errors.append(f"dialogue_script_ref {key} must match dialogue_track_plan source reference")

    beats: dict[str, dict[str, Any]] = {}
    for scene in dialogue_script["scenes"]:
        for beat in scene["beats"]:
            if beat["beat_id"] in beats:
                errors.append(f"duplicate dialogue_script beat_id {beat['beat_id']!r}")
            beats[beat["beat_id"]] = beat

    voices = {voice["voice_id"]: voice for voice in voice_identity["voices"]}
    shot_map = {shot["shot_id"]: shot for shot in timed_shots["shots"]}
    phase_ids = {
        phase["phase_id"]
        for shot in timed_shots["shots"]
        for phase in shot["action_phases"]
    }
    line_map: dict[str, dict[str, Any]] = {}
    line_total = _seconds(
        timed_shots["total_duration"], timed_shots["timebase"],
        timed_shots.get("frame_rate_fps")
    )
    plan_unit = dialogue_plan["timebase"]["unit"]
    plan_fps = dialogue_plan["timebase"].get("frame_rate_fps")
    for track_index, track in enumerate(dialogue_plan["tracks"]):
        voice = voices.get(track["voice_id"])
        if voice is None:
            errors.append(f"tracks[{track_index}] references unknown voice_id {track['voice_id']!r}")
        elif voice["character_id"] != track["speaker_id"]:
            errors.append(f"tracks[{track_index}] speaker_id does not match the voice profile character_id")
        for line_index, line in enumerate(track["lines"]):
            line_id = line["line_id"]
            if line_id in line_map:
                errors.append(f"duplicate dialogue line_id {line_id!r}")
            line_map[line_id] = {**line, "speaker_id": track["speaker_id"]}
            beat = beats.get(line["source_beat_id"])
            if beat is None:
                errors.append(f"dialogue line {line_id} references unknown source beat {line['source_beat_id']!r}")
            else:
                if line["exact_text"] != beat["text"]:
                    errors.append(f"dialogue line {line_id} text differs from approved source beat")
                if track["speaker_id"] != beat["speaker_id"]:
                    errors.append(f"dialogue line {line_id} speaker differs from approved source beat")
                if bool(line["is_nonverbal"]) != bool(beat.get("is_nonverbal", False)):
                    errors.append(f"dialogue line {line_id} nonverbal flag differs from approved source beat")
            start = _seconds(line["start"], plan_unit, plan_fps)
            end = _seconds(line["end"], plan_unit, plan_fps)
            if end > line_total + 1e-6:
                errors.append(f"dialogue line {line_id} exceeds the timed visual sequence duration")
            for shot_id in line.get("shot_ids", []):
                if shot_id not in shot_map:
                    errors.append(f"dialogue line {line_id} references unknown timed shot {shot_id!r}")

    cue_by_id: dict[str, dict[str, Any]] = {}
    covered_dialogue_lines: set[str] = set()
    for index, cue in enumerate(audio_cues):
        cue_id = cue["cue_id"]
        if cue_id in cue_by_id:
            errors.append(f"duplicate audio cue_id {cue_id!r}")
        cue_by_id[cue_id] = cue
        cue_unit = cue["timebase"]["unit"]
        if cue["shot_id"] not in shot_map:
            errors.append(f"audio_cues[{index}] references unknown timed shot {cue['shot_id']!r}")
        start = _seconds(cue["start_time"], cue_unit, cue["timebase"].get("frame_rate_fps"))
        end = _seconds(cue["end_time"], cue_unit, cue["timebase"].get("frame_rate_fps"))
        if end > line_total + 1e-6:
            errors.append(f"audio cue {cue_id} exceeds the timed visual sequence duration")
        if cue["cue_type"] == "dialogue":
            line = line_map.get(cue["source_ref"])
            if line is None:
                errors.append(f"dialogue cue {cue_id} source_ref must identify a dialogue line_id")
            else:
                if cue.get("speaker_id") != line["speaker_id"]:
                    errors.append(f"dialogue cue {cue_id} speaker_id differs from its dialogue track")
                if cue.get("dialogue_text") != line["exact_text"]:
                    errors.append(f"dialogue cue {cue_id} text differs from its approved dialogue line")
                else:
                    covered_dialogue_lines.add(cue["source_ref"])
                line_start = _seconds(line["start"], plan_unit, plan_fps)
                line_end = _seconds(line["end"], plan_unit, plan_fps)
                if abs(start - line_start) > 1e-3 or abs(end - line_end) > 1e-3:
                    errors.append(f"dialogue cue {cue_id} timing does not match its dialogue track line")
    missing_dialogue_cues = sorted(set(line_map) - covered_dialogue_lines)
    if missing_dialogue_cues:
        errors.append("dialogue lines missing corresponding dialogue cues: " + ", ".join(missing_dialogue_cues))

    sync_ids: set[str] = set()
    for index, cue in enumerate(sync_references):
        cue_id = cue["cue_id"]
        if cue_id in sync_ids:
            errors.append(f"duplicate sync reference cue_id {cue_id!r}")
        sync_ids.add(cue_id)
        source_cue = cue_by_id.get(cue_id)
        if source_cue is None:
            errors.append(f"sync reference {cue_id} does not resolve to an audio cue")
        else:
            if cue["shot_id"] != source_cue["shot_id"]:
                errors.append(f"sync reference {cue_id} shot_id differs from its audio cue")
            if cue["cue_type"] != source_cue["cue_type"]:
                errors.append(f"sync reference {cue_id} cue_type differs from its audio cue")
            if cue["source_ref"] != source_cue["source_ref"]:
                errors.append(f"sync reference {cue_id} source_ref differs from its audio cue")
            source_unit = source_cue["timebase"]["unit"]
            reference_unit = cue["timebase"]["unit"]
            source_fps = source_cue["timebase"].get("frame_rate_fps")
            reference_fps = cue["timebase"].get("frame_rate_fps")
            source_start = _seconds(source_cue["start_time"], source_unit, source_fps)
            source_end = _seconds(source_cue["end_time"], source_unit, source_fps)
            reference_start = _seconds(cue["start_time"], reference_unit, reference_fps)
            reference_end = _seconds(cue["end_time"], reference_unit, reference_fps)
            if abs(source_start - reference_start) > 1e-6 or abs(source_end - reference_end) > 1e-6:
                errors.append(f"sync reference {cue_id} timing differs from its audio cue")
        if cue["shot_id"] not in shot_map:
            errors.append(f"sync_references[{index}] references unknown timed shot {cue['shot_id']!r}")
        visual_event_id = cue.get("visual_event_id")
        if not visual_event_id:
            errors.append(f"sync reference {cue_id} requires visual_event_id")
        elif visual_event_id not in phase_ids and visual_event_id not in shot_map:
            errors.append(f"sync reference {cue_id} visual_event_id does not resolve to a timed action phase or shot")
        synchronization = cue.get("synchronization", {})
        if "measured_offset" in synchronization and synchronization.get("verification_status") in {"PASS", "FAIL"}:
            errors.append(f"sync reference {cue_id} cannot claim measured synchronization inside a design-stage M05 bundle")

    assets = {asset["asset_id"]: asset for asset in audio_assets}
    if len(assets) != len(audio_assets):
        errors.append("audio asset IDs must be unique")
    for stem_index, stem in enumerate(mix_spec["stems"]):
        for asset_id in stem["source_asset_ids"]:
            if asset_id not in assets:
                errors.append(f"mix stems[{stem_index}] references unknown audio asset {asset_id!r}")

    return errors


def _read_json(path: Path) -> Any:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON input {path}: {exc}") from exc
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dialogue-plan", required=True, type=Path)
    parser.add_argument("--dialogue-script", required=True, type=Path)
    parser.add_argument("--dialogue-script-ref", required=True, type=Path)
    parser.add_argument("--voice-identity", required=True, type=Path)
    parser.add_argument("--timed-shots", required=True, type=Path)
    parser.add_argument("--audio-cues", required=True, type=Path)
    parser.add_argument("--sync-references", required=True, type=Path)
    parser.add_argument("--mix-spec", required=True, type=Path)
    parser.add_argument("--audio-assets", required=True, type=Path)
    args = parser.parse_args()
    try:
        errors = validate_m05_bundle(
            _read_json(args.dialogue_plan),
            _read_json(args.dialogue_script),
            _read_json(args.dialogue_script_ref),
            _read_json(args.voice_identity),
            _read_json(args.timed_shots),
            _read_json(args.audio_cues),
            _read_json(args.sync_references),
            _read_json(args.mix_spec),
            _read_json(args.audio_assets),
        )
    except ValueError as exc:
        print(json.dumps({"status": "BLOCKED", "errors": [str(exc)]}, indent=2))
        return 2
    if errors:
        print(json.dumps({"status": "FAIL", "errors": errors}, indent=2))
        return 1
    print(json.dumps({
        "status": "PASS",
        "project_id": _read_json(args.dialogue_plan)["project_id"],
        "dialogue_line_count": sum(len(track["lines"]) for track in _read_json(args.dialogue_plan)["tracks"]),
        "audio_cue_count": len(_read_json(args.audio_cues)),
        "scope": "M05 cross-artifact source, voice, timing, cue and mix-reference consistency only; no audio is generated or listened to."
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
