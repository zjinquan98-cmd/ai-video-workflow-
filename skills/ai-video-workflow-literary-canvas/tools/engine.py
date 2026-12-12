"""Literary Canvas Phase A audit and local-only Phase B queue.

Stage 1 scope: original continuity hard validation, risk pre-screening, and
dialogue/narration/silent-shot timing.  Style mounting and canvas governance
remain at the baseline data-contract level in this stage.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from copy import deepcopy
from pathlib import Path
from typing import Any

SKILL_DIR = Path(__file__).resolve().parents[1]
STATES = {"pending_confirm", "flagged_hold", "approved", "retry_needed"}
PROTECTED = {
    "axis",
    "axis_line",
    "camera",
    "camera_position",
    "camera_path",
    "lens",
    "screen_direction",
    "eyeline",
    "blocking",
    "prop",
    "prop_state",
    "prop_owner",
    "prop_location",
    "character_id",
    "shot_order",
}
NAMESPACE = "ai_video_workflow_literary_canvas"
ENV_PREFIX = "AVW_LC_"
OUTPUT_ROOT = "runs/literary-canvas/"


def _load_sibling(name: str):
    path = SKILL_DIR / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"literary_canvas_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {name} from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


TIMING = _load_sibling("timing")
RISK = _load_sibling("risk")
CONTINUITY = _load_sibling("continuity_adapter")

# Public compatibility for baseline tests and callers.
dialogue_time = TIMING.dialogue_time
speech_time = TIMING.speech_time
shot_timing = TIMING.shot_timing
scan_shot_risks = RISK.scan_shot
validate_continuity = CONTINUITY.validate_continuity


def digest(obj: Any) -> str:
    raw = json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def merge_style(project, episode):
    bad = PROTECTED.intersection(episode or {})
    if bad:
        raise ValueError(
            "style cannot override continuity fields: " + ", ".join(sorted(bad))
        )
    return {**(project or {}), **(episode or {})}


def audit(source: dict[str, Any], cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = cfg or {}
    style = merge_style(cfg.get("style_profile"), source.get("episode_style", {}))
    timing_cfg = cfg.get("dialogue_timing", {})
    shots = sorted(source.get("shots", []), key=lambda item: item["storyboard_order"])
    orders = [shot["storyboard_order"] for shot in shots]
    if len(orders) != len(set(orders)):
        raise ValueError("duplicate storyboard_order")
    shot_ids = [str(shot["shot_id"]) for shot in shots]
    if len(shot_ids) != len(set(shot_ids)):
        raise ValueError("duplicate shot_id")

    continuity = CONTINUITY.validate_continuity(
        source,
        expected_shot_order=shot_ids,
        expected_project_id=cfg.get("project_id") or source.get("project_id"),
    )
    continuity_failed_shots = {
        error.get("shot_id") for error in continuity["errors"] if error.get("shot_id")
    }
    continuity_global_failure = continuity["status"] != "PASS" and (
        not continuity_failed_shots
        or any(not error.get("shot_id") for error in continuity["errors"])
    )

    nodes: list[dict[str, Any]] = []
    risks: list[dict[str, Any]] = []
    for index, shot in enumerate(shots):
        shot_id = str(shot["shot_id"])
        timing = TIMING.shot_timing(shot, timing_cfg)
        affected = [
            str(item["shot_id"])
            for item in shots[index:]
            if item.get("scene_id", "SC-001") == shot.get("scene_id", "SC-001")
            or item.get("shot_group_id", "SG-001") == shot.get("shot_group_id", "SG-001")
        ] or [shot_id]
        risk_result = RISK.scan_shot(shot, cfg, affected_node_ids=affected)
        status = risk_result["status_recommendation"]
        if status != "flagged_hold" and (
            continuity_global_failure or shot_id in continuity_failed_shots
        ):
            status = "retry_needed"
        node = {
            "shot_id": shot_id,
            "storyboard_order": shot["storyboard_order"],
            "episode_id": source.get("episode_id", "EP-001"),
            "scene_id": shot.get("scene_id", "SC-001"),
            "shot_group_id": shot.get("shot_group_id", "SG-001"),
            "character_anchor_ids": shot.get("character_anchor_ids", []),
            "scene_anchor_id": shot.get("scene_anchor_id", "SCENE-001"),
            "keyframe_anchor_id": shot.get("keyframe_anchor_id", shot_id + "-KF-01"),
            "active_candidate": deepcopy(shot.get("candidate", {})),
            "history_versions": deepcopy(shot.get("history_versions", [])),
            "dialogue_timing": timing,
            "style_profile": deepcopy(style),
            "risk_hits": risk_result["hits"],
            "suppressed_allowlist_hits": risk_result["suppressed_allowlist_hits"],
            "continuity_status": (
                "PASS"
                if continuity["status"] == "PASS"
                else "FAIL"
            ),
            "status": status,
        }
        nodes.append(node)
        if risk_result["hits"]:
            first = risk_result["hits"][0]
            risks.append(
                {
                    "shot_id": shot_id,
                    "node_id": shot_id,
                    "hits": risk_result["hits"],
                    "rewrite_draft": first["rewrite_draft"],
                    "rewrite_drafts": [
                        {
                            "rule_id": hit["rule_id"],
                            "field_path": hit["field_path"],
                            "original_text": hit["original_text"],
                            "rewrite_draft": hit["rewrite_draft"],
                        }
                        for hit in risk_result["hits"]
                    ],
                    "affected_node": shot_id,
                    "affected_node_ids": affected,
                    "timing_or_style_impact": (
                        first["timing_impact"] + " " + first["style_impact"]
                    ),
                    "alternative": first["alternative_direction"],
                    "draft_created_before_notice": True,
                }
            )

    plan = {
        "schema_version": "1.1",
        "namespace": NAMESPACE,
        "environment_variable_prefix": ENV_PREFIX,
        "output_root": OUTPUT_ROOT,
        "plan_number": int(source.get("plan_number", 1)),
        "project_id": cfg.get("project_id") or source.get("project_id"),
        "episode_id": source.get("episode_id", "EP-001"),
        "canvas": {
            "group_by": ["episode_id", "scene_id", "shot_group_id"],
            "active_candidate_field": "active_candidate",
            "history_field": "history_versions",
            "sort_by": "storyboard_order",
            "allowed_states": sorted(STATES),
        },
        "continuity_validation": continuity,
        "nodes": nodes,
        "risk_review": {
            "draft_created_before_notice": True,
            "matches": risks,
            "rule_meta": (
                RISK.resolve_rules(cfg)[1] if shots else {"rule_count": 0}
            ),
        },
        "dispatch": {"mode": "local_only", "provider_submission_enabled": False},
    }
    return {
        "phase": "A",
        "plan_hash": digest(plan),
        "plan": plan,
        "dispatch_performed": False,
        "continuity_validation": continuity,
        "risk_notice": risks,
    }


def dispatch(report: dict[str, Any], phrase: str, plan_hash: str) -> dict[str, Any]:
    if digest(report["plan"]) != report["plan_hash"] or plan_hash != report["plan_hash"]:
        raise ValueError("plan changed or hash mismatch")
    number = report["plan"]["plan_number"]
    if phrase not in ("确认执行阶段B", f"确认执行方案 {number}"):
        raise PermissionError("exact Phase B confirmation required")
    continuity = report["plan"].get("continuity_validation") or {}
    if continuity.get("status") != "PASS":
        raise PermissionError(
            "original continuity hard validation must PASS before dispatch"
        )
    if any(node["status"] == "flagged_hold" for node in report["plan"]["nodes"]):
        raise PermissionError("flagged_hold nodes require rewrite and re-audit")
    if any(node["status"] == "retry_needed" for node in report["plan"]["nodes"]):
        raise PermissionError("retry_needed nodes require correction and re-audit")
    jobs = [
        {
            "shot_id": node["shot_id"],
            "storyboard_order": node["storyboard_order"],
            "status": "approved",
            "execution": "LOCAL_QUEUE_ONLY",
            "provider_submission": False,
        }
        for node in report["plan"]["nodes"]
    ]
    return {
        "plan_hash": report["plan_hash"],
        "jobs": jobs,
        "provider_submission_enabled": False,
    }


def markdown(report: dict[str, Any]) -> str:
    continuity = report["plan"].get("continuity_validation") or {}
    lines = [
        "# Literary Canvas 阶段 A 审计",
        "方案 SHA-256：" + report["plan_hash"],
        "阶段 A：仅审计，无派发",
        "原版硬校验：" + str(continuity.get("status", "NOT RUN")),
        "原版校验覆盖：" + json.dumps(continuity.get("coverage", {}), ensure_ascii=False),
    ]
    if continuity.get("errors"):
        lines.append("## 原版硬校验错误")
        for error in continuity["errors"]:
            lines.append(
                "- [{code}] shot={shot} field={field}：{message}；证据：{evidence}".format(
                    code=error.get("code"),
                    shot=error.get("shot_id"),
                    field=error.get("field_path"),
                    message=error.get("message"),
                    evidence=error.get("evidence"),
                )
            )
    for node in report["plan"]["nodes"]:
        timing = node["dialogue_timing"]
        lines.extend(
            [
                f"## {node['storyboard_order']}. {node['shot_id']} — {node['status']}",
                f"- 预估字符数：{timing['estimated_character_count']}",
                "- 停顿点：" + json.dumps(timing["pause_points"], ensure_ascii=False),
                f"- 建议朗读时长：{timing['recommended_read_seconds']} 秒",
                f"- 对白朗读时长：{timing['dialogue']['recommended_read_seconds']} 秒",
                f"- 旁白朗读时长：{timing['narration']['recommended_read_seconds']} 秒",
                f"- 分镜总时长：{timing['total_shot_seconds']} 秒",
                f"- 起幅/落幅：{timing['head_handle_seconds']} / {timing['tail_handle_seconds']} 秒",
                "- 情绪反应/环境留白："
                f"{timing['reaction_seconds']} / {timing['environmental_silence_seconds']} 秒",
                "- 无台词动作估算："
                + json.dumps(timing["silent_shot"], ensure_ascii=False),
                "- 拆镜建议："
                + json.dumps(timing["split_suggestion"], ensure_ascii=False),
            ]
        )
        if timing.get("warnings"):
            lines.append("- 时长警告：" + "；".join(timing["warnings"]))
    lines.append("## 风险提醒（改写草稿先于提醒）")
    for risk in report["risk_notice"]:
        for hit in risk["hits"]:
            lines.extend(
                [
                    f"- 节点 {risk['shot_id']} 字段 {hit['field_path']} "
                    f"规则 {hit['rule_id']} [{hit['category']}/{hit['severity']}] "
                    f"命中：{hit['matched_text']}",
                    f"  - 改写草稿：{hit['rewrite_draft']}",
                    f"  - 受影响节点：{', '.join(hit['affected_node_ids'])}",
                    f"  - 时长影响：{hit['timing_impact']}",
                    f"  - 风格影响：{hit['style_impact']}",
                    f"  - 替代方向：{hit['alternative_direction']}",
                ]
            )
    return "\n".join(lines) + "\n"
