#!/usr/bin/env python3
"""Compile validated M04 shot plans into route-specific, copy-ready prompts.

This compiler formats existing approved creative intent. It does not infer
reference-asset roles, invent provider tokens/settings, call provider APIs,
or guarantee model behavior.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping

from tools.m04_bundle_validator import validate_m04_bundle

ADAPTER_VERSION = "1.0.0"
SUPPORTED_MODES = {
    "text_to_video", "image_to_video", "reference_to_video",
    "video_edit", "video_extension", "first_last_frame",
}


def _route_profile(target: Mapping[str, Any]) -> tuple[str, str]:
    provider = str(target.get("provider", "")).strip().lower()
    model_id = str(target.get("model_id", "")).strip().lower()
    model_version = str(target.get("model_version", "")).strip().lower()
    interface = target.get("interface")

    if (
        "kling" in provider
        and "flash" not in model_id
        and "flash" not in model_version
        and ("kling-4.0" in model_id or "kling 4.0" in model_version)
    ):
        if interface not in {"consumer_app", "developer_api"}:
            raise ValueError("Kling 4.0 compiler requires consumer_app or developer_api interface")
        return "kling_4_0", "Kling 4.0"

    is_seedance = "seedance" in model_id or "seedance 2.5" in model_version
    if is_seedance:
        if interface == "developer_api" and not any(x in provider for x in ("byteplus", "modelark")):
            raise ValueError("Seedance developer_api profile is verified here only for BytePlus ModelArk")
        if interface in {"consumer_app", "web_app"} and not any(x in provider for x in ("dreamina", "bytedance")):
            raise ValueError("Seedance app/web profile requires an identified Dreamina/ByteDance host")
        if interface not in {"consumer_app", "developer_api", "web_app"}:
            raise ValueError("Seedance compiler requires an identified consumer or API interface")
        return "seedance_2_5", "Seedance 2.5"

    raise ValueError(
        f"no evidence-scoped prompt profile for provider={target.get('provider')!r}, "
        f"model_id={target.get('model_id')!r}, interface={interface!r}"
    )


def _asset_lines(
    shot: Mapping[str, Any],
    profile: str,
    asset_role_map: Mapping[str, Mapping[str, Any]] | None,
) -> list[str]:
    asset_ids = shot.get("reference_asset_ids", [])
    if not asset_ids:
        return []
    if not isinstance(asset_role_map, Mapping):
        raise ValueError(f"shot {shot['shot_id']} has reference assets but no explicit asset_role_map")

    lines = ["参考素材映射："]
    for asset_id in asset_ids:
        entry = asset_role_map.get(asset_id)
        if not isinstance(entry, Mapping):
            raise ValueError(f"reference asset {asset_id!r} has no explicit role mapping")
        token = entry.get("provider_reference_token")
        role = entry.get("role")
        use = entry.get("use")
        exclude = entry.get("exclude", "")
        if not all(isinstance(v, str) and v.strip() for v in (token, role, use)):
            raise ValueError(
                f"reference asset {asset_id!r} requires provider_reference_token, role, and use"
            )
        if profile == "kling_4_0":
            lines.append(f"- {token}：仅参考{role}；用途：{use}。")
        else:
            lines.append(f"- {token}：素材角色为{role}；仅继承{use}。")
        if isinstance(exclude, str) and exclude.strip():
            lines.append(f"  不继承：{exclude}。")
    return lines


def _common_constraints(
    universal: Mapping[str, Any],
    shot_constraints: list[Mapping[str, Any]],
) -> list[str]:
    lines = []
    preserve = universal.get("must_preserve", [])
    change = universal.get("must_change", [])
    if preserve:
        lines.append("全局必须保持：" + "；".join(preserve))
    if change:
        lines.append("本段必须发生的变化：" + "；".join(change))
    for item in shot_constraints:
        requirement = item.get("requirement")
        enforcement = item.get("enforcement")
        if requirement:
            lines.append("硬约束：" + requirement + (f" 执行方式：{enforcement}" if enforcement else ""))
    return lines


def _format_kling(
    package: Mapping[str, Any],
    shot: Mapping[str, Any],
    timed: Mapping[str, Any],
    universal: Mapping[str, Any],
    constraints: list[Mapping[str, Any]],
    asset_role_map: Mapping[str, Mapping[str, Any]] | None,
    audio_event_map: Mapping[str, Mapping[str, Any]] | None,
) -> str:
    lines = []
    lines.extend(_asset_lines(shot, "kling_4_0", asset_role_map))
    lines.append("主体、场景与核心事件：")
    lines.append(universal["narrative_intent"])
    lines.append(universal["scene_intent"])
    lines.append("镜头画面与动作：")
    lines.append(shot["canonical_prompt"])
    lines.append(
        f"时间段：{timed['start']}–{timed['end']} 秒。"
        f"本镜头叙事目的：{timed['narrative_purpose']}"
    )
    phases = timed.get("action_phases", [])
    if phases:
        lines.append("动作时间线：")
        for phase in phases:
            lines.append(
                f"{phase['start']}–{phase['end']} 秒：{phase['action']} "
                f"结果状态：{phase['resulting_state']}"
            )
    camera = timed.get("camera_timing", {})
    if camera:
        lines.append(
            "摄影机："
            f"{camera.get('movement', '')}；"
            f"起始构图：{camera.get('start_framing', '')}；"
            f"结束构图：{camera.get('end_framing', '')}。"
        )
    lines.extend(_common_constraints(universal, constraints))
    lines.append("画面风格：" + universal["visual_style"])
    lines.append("起始状态：" + timed["starting_state"])
    lines.append("结束状态：" + timed["ending_state"])
    lines.extend(_audio_lines(timed, audio_event_map))
    return "\n".join(line for line in lines if line.strip())


def _format_seedance(
    package: Mapping[str, Any],
    shot: Mapping[str, Any],
    timed: Mapping[str, Any],
    universal: Mapping[str, Any],
    constraints: list[Mapping[str, Any]],
    asset_role_map: Mapping[str, Mapping[str, Any]] | None,
    audio_event_map: Mapping[str, Mapping[str, Any]] | None,
) -> str:
    lines = []
    lines.extend(_asset_lines(shot, "seedance_2_5", asset_role_map))
    lines.append("创作摘要：")
    lines.append(
        f"{universal['narrative_intent']}；场景：{universal['scene_intent']}；"
        f"视觉风格：{universal['visual_style']}"
    )
    lines.append(f"镜头 {shot['sequence']}｜{timed['start']}–{timed['end']} 秒")
    lines.append("画面与动作：")
    lines.append(shot["canonical_prompt"])
    lines.append("动作推进：")
    for phase in timed.get("action_phases", []):
        lines.append(
            f"{phase['start']}–{phase['end']} 秒，{phase['action']}；"
            f"动作结果：{phase['resulting_state']}"
        )
    camera = timed.get("camera_timing", {})
    if camera:
        lines.append(
            "摄影安排："
            f"{camera.get('movement', '')}；"
            f"从{camera.get('start_framing', '')}过渡到{camera.get('end_framing', '')}。"
        )
    lines.append("连续性与状态：")
    lines.append("起始状态：" + timed["starting_state"])
    lines.append("结束状态：" + timed["ending_state"])
    lines.extend(_common_constraints(universal, constraints))
    lines.extend(_audio_lines(timed, audio_event_map))
    return "\n".join(line for line in lines if line.strip())



def _audio_lines(
    timed: Mapping[str, Any],
    audio_event_map: Mapping[str, Mapping[str, Any]] | None,
) -> list[str]:
    event_ids = timed.get("audio_event_refs", [])
    if not event_ids:
        return []
    if not isinstance(audio_event_map, Mapping):
        raise ValueError(f"shot {timed['shot_id']} has audio_event_refs but no explicit audio_event_map")
    lines = ["声音设计与同步："]
    for event_id in event_ids:
        event = audio_event_map.get(event_id)
        if not isinstance(event, Mapping):
            raise ValueError(f"audio event {event_id!r} has no explicit audio_event_map entry")
        kind = event.get("kind")
        timing = event.get("timing")
        description = event.get("description")
        if not all(isinstance(value, str) and value.strip() for value in (kind, timing, description)):
            raise ValueError(f"audio event {event_id!r} requires kind, timing, and description")
        lines.append(f"- {kind}｜{timing}：{description}")
        for key, label in (
            ("speaker_id", "说话者"),
            ("dialogue_text", "台词"),
            ("spatial_position", "声像位置"),
            ("mix_notes", "混音要求"),
        ):
            value = event.get(key)
            if isinstance(value, str) and value.strip():
                lines.append(f"  {label}：{value}")
    return lines


def compile_m04_prompts(
    package: dict[str, Any],
    timed_instructions: dict[str, Any],
    generation_constraints: dict[str, Any],
    compatibility_report: dict[str, Any],
    asset_role_map: Mapping[str, Mapping[str, Any]] | None = None,
    audio_event_map: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate all M04 artifacts and compile per-shot provider prompt text."""
    errors = validate_m04_bundle(
        package, timed_instructions, generation_constraints, compatibility_report
    )
    if errors:
        raise ValueError("M04 bundle validation failed: " + "; ".join(errors))
    target = package["target"]
    if target.get("model_version_status") != "verified" or not target.get("model_version"):
        raise ValueError("prompt compilation requires a verified, named model version")
    profile, profile_name = _route_profile(target)

    timed_by_id = {shot["shot_id"]: shot for shot in timed_instructions["shots"]}
    constraint_by_id: dict[str, list[Mapping[str, Any]]] = {
        shot["shot_id"]: [] for shot in package["shots"]
    }
    for item in generation_constraints["constraints"]:
        for shot_id in item["applies_to_shot_ids"]:
            constraint_by_id[shot_id].append(item)

    universal = package["universal_intent"]
    compiled = []
    for shot in package["shots"]:
        mode = shot.get("generation_mode", package["generation_mode"])
        if mode == "mixed":
            raise ValueError(f"shot {shot['shot_id']} has unresolved mixed generation mode")
        if mode not in SUPPORTED_MODES:
            raise ValueError(f"shot {shot['shot_id']} has unsupported generation mode {mode!r}")
        timed = timed_by_id[shot["shot_id"]]
        formatter = _format_kling if profile == "kling_4_0" else _format_seedance
        prompt = formatter(
            package, shot, timed, universal, constraint_by_id[shot["shot_id"]], asset_role_map, audio_event_map
        )
        compiled.append({
            **shot,
            "provider_prompt": prompt,
            "provider_prompt_character_count": len(prompt),
            "adapter_notes": (
                f"Deterministic {profile_name} {mode} prompt layout v{ADAPTER_VERSION}; "
                "canonical_prompt and validated M04 fields retained; no provider API call."
            ),
        })

    output = dict(package)
    output["target"] = dict(target, adapter_version=ADAPTER_VERSION)
    output["shots"] = compiled
    output["compiler"] = {
        "profile": profile,
        "version": ADAPTER_VERSION,
        "status": "COMPILED",
        "provider_submission": "NOT_RUN",
        "media_acceptance": "NOT_RUN",
    }
    return output


def _read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"JSON input {path} must contain an object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt-package", required=True, type=Path)
    parser.add_argument("--timed-instructions", required=True, type=Path)
    parser.add_argument("--generation-constraints", required=True, type=Path)
    parser.add_argument("--compatibility-report", required=True, type=Path)
    parser.add_argument("--asset-role-map", type=Path)
    parser.add_argument("--audio-event-map", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        package = _read_json(args.prompt_package)
        timed = _read_json(args.timed_instructions)
        constraints = _read_json(args.generation_constraints)
        compatibility = _read_json(args.compatibility_report)
        role_map = _read_json(args.asset_role_map) if args.asset_role_map else None
        audio_map = _read_json(args.audio_event_map) if args.audio_event_map else None
        result = compile_m04_prompts(package, timed, constraints, compatibility, role_map, audio_map)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError) as exc:
        print(json.dumps({"status": "BLOCKED", "errors": [str(exc)]}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({
        "status": "COMPILED",
        "output": str(args.output),
        "profile": result["compiler"]["profile"],
        "shot_count": len(result["shots"]),
        "provider_submission": "NOT_RUN",
        "media_acceptance": "NOT_RUN",
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
