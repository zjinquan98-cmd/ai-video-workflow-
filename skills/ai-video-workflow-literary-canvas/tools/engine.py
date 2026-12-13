"""Literary Canvas Phase A audit and local-only Phase B queue.

Stage 1: original continuity hard validation, risk pre-screening, and
dialogue/narration/silent-shot timing.  Stage 2: style Skill registry and
layered mounting, canvas governance, and model routing degradation.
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


VALIDATE = _load_sibling("validate")
TIMING = _load_sibling("timing")
RISK = _load_sibling("risk")
CONTINUITY = _load_sibling("continuity_adapter")
STYLE = _load_sibling("style")
CANVAS = _load_sibling("canvas")
ROUTING = _load_sibling("routing")

# Public compatibility for baseline tests and callers.
dialogue_time = TIMING.dialogue_time
speech_time = TIMING.speech_time
shot_timing = TIMING.shot_timing
scan_shot_risks = RISK.scan_shot
validate_continuity = CONTINUITY.validate_continuity
resolve_style = STYLE.resolve_style
validate_routing = ROUTING.validate_routing
resolve_route = ROUTING.resolve_route
canvas_transition = CANVAS.transition
promote_candidate = CANVAS.promote_candidate


def digest(obj: Any) -> str:
    """Canonical SHA-256 (NFC, key order, 1 vs 1.0, -0.0 all folded)."""
    return VALIDATE.digest(obj)


def merge_style(project, episode):
    return STYLE.merge_style(project, episode)


def audit(source: dict[str, Any], cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    trace_input = VALIDATE.validate_source(source)
    cfg = VALIDATE.validate_config(deepcopy(cfg) if cfg is not None else {})
    source = deepcopy(source)
    timing_cfg = cfg.get("dialogue_timing") or {}
    if not isinstance(timing_cfg, dict):
        raise ValueError("config.dialogue_timing must be an object")
    resolved_rules = RISK.resolve_rules(cfg)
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
        risk_result = RISK.scan_shot(shot, cfg, affected_node_ids=affected,
                                     resolved_rules=resolved_rules)
        style_result = STYLE.resolve_style(cfg, source, shot, timing=timing)
        # Resolved style text (mounted Skills, config profiles) is scanned
        # too, so risk text cannot arrive via a style mount.
        style_scan = RISK.scan_shot(
            {"shot_id": shot_id,
             "style_profile_resolved": style_result["profile"]},
            cfg, affected_node_ids=affected, resolved_rules=resolved_rules)
        if style_scan["hits"]:
            risk_result["hits"] = risk_result["hits"] + style_scan["hits"]
            if style_scan["status_recommendation"] == "flagged_hold":
                risk_result["status_recommendation"] = "flagged_hold"
        status = risk_result["status_recommendation"]
        if status != "flagged_hold" and (
            continuity_global_failure or shot_id in continuity_failed_shots
        ):
            status = "retry_needed"
        # timing["split_suggestion"] stays advisory: max_shot_seconds is a
        # planning threshold, and the human confirmation gate decides.
        node = {
            "shot_id": shot_id,
            "storyboard_order": shot["storyboard_order"],
            "episode_id": source.get("episode_id", "EP-001"),
            "scene_id": shot.get("scene_id", "SC-001"),
            "shot_group_id": shot.get("shot_group_id", "SG-001"),
            "character_anchor_ids": shot.get("character_anchor_ids", []),
            "scene_anchor_id": shot.get("scene_anchor_id", "SCENE-001"),
            "keyframe_anchor_id": shot.get("keyframe_anchor_id", shot_id + "-KF-01"),
            "active_candidate": VALIDATE.redact(deepcopy(shot.get("candidate", {}))),
            "active_version_id": shot.get("active_version_id", "v1"),
            "history_versions": VALIDATE.redact(deepcopy(shot.get("history_versions", []))),
            "anchor_refs": deepcopy(shot.get("anchor_refs", [])),
            "group_path": CANVAS.group_path({
                "episode_id": source.get("episode_id", "EP-001"),
                "scene_id": shot.get("scene_id", "SC-001"),
                "shot_group_id": shot.get("shot_group_id", "SG-001"),
            }),
            "dialogue_timing": timing,
            "style_profile": VALIDATE.redact(style_result["profile"]),
            "style_provenance": style_result["provenance"],
            "style_mounts": style_result["mounts"],
            "style_conflicts": style_result["conflicts"],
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

    routing_config = cfg.get("model_routing") or ROUTING.load_default_routing()
    routing_validation = ROUTING.validate_routing(routing_config)
    canvas = CANVAS.validate_canvas(
        source, nodes,
        focus_group_id=source.get("focus_shot_group_id"),
        focus_node_id=source.get("focus_node_id"),
    )
    plan = {
        "schema_version": VALIDATE.PLAN_SCHEMA_VERSION,
        "namespace": NAMESPACE,
        "environment_variable_prefix": ENV_PREFIX,
        "output_root": OUTPUT_ROOT,
        "plan_number": int(source.get("plan_number", 1)),
        "project_id": cfg.get("project_id") or source.get("project_id"),
        "episode_id": source.get("episode_id", "EP-001"),
        "canvas": canvas,
        "model_routing": {
            "validation": routing_validation,
            "routes": [
                {
                    "capability": route["capability"],
                    "display_name": route["display_name"],
                    "primary_model": route["primary_model"],
                    "fallback": route["fallback"],
                    "provider": route.get("provider"),
                    "provider_model_id": route["provider_model_id"],
                    "verification": route["verification"],
                }
                for route in routing_config.get("routes", [])
            ],
        },
        "continuity_validation": continuity,
        "nodes": nodes,
        "risk_review": {
            "draft_created_before_notice": True,
            "matches": risks,
            "rule_meta": resolved_rules[1],
        },
        "dispatch": {"mode": "local_only", "provider_submission_enabled": False},
        "trace": {
            **trace_input,
            "input_digest": digest(VALIDATE.redact(source)),
            "config_digest": digest(VALIDATE.redact(cfg)),
            "risk_rules_digest": digest([
                {k: v for k, v in rule.items() if k != "_compiled"}
                for rule in resolved_rules[0]]),
            "routing_digest": digest(routing_config),
        },
        # Dispatch re-runs the audit from this payload and compares the
        # hash, so a hand-forged or edited plan cannot certify itself.
        # Secrets are redacted before embedding.
        "reaudit": {
            "source": VALIDATE.redact(source),
            "config": VALIDATE.redact(cfg),
        },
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
    if not isinstance(report, dict) or not isinstance(report.get("plan"), dict):
        raise ValueError("audit report must be an object with a plan")
    VALIDATE.check_json_value(report)
    if not isinstance(plan_hash, str) or len(plan_hash) != 64:
        raise ValueError("plan_hash must be a 64-character SHA-256 hex string")
    if digest(report["plan"]) != report["plan_hash"] or plan_hash != report["plan_hash"]:
        raise ValueError("plan changed or hash mismatch")
    number = report["plan"].get("plan_number")
    if isinstance(number, bool) or not isinstance(number, int):
        raise ValueError("plan_number must be an integer")
    if phrase not in ("确认执行阶段B", f"确认执行方案 {number}"):
        raise PermissionError("exact Phase B confirmation required")
    # Re-audit from the embedded payload: the plan must be exactly what a
    # fresh audit of its own source+config produces.  Forged continuity /
    # canvas / routing PASS claims or edited node states fail here even
    # with a recomputed hash.
    reaudit_payload = report["plan"].get("reaudit")
    if not isinstance(reaudit_payload, dict) \
            or "source" not in reaudit_payload or "config" not in reaudit_payload:
        raise PermissionError(
            "audit plan has no re-audit payload; re-run Phase A audit "
            "(pre-hardening audit files cannot dispatch)")
    fresh = audit(reaudit_payload["source"], reaudit_payload["config"])
    if fresh["plan_hash"] != report["plan_hash"]:
        raise PermissionError(
            "plan does not match a fresh audit of its source/config; "
            "re-run Phase A and confirm the new hash")
    continuity = report["plan"].get("continuity_validation") or {}
    if continuity.get("status") != "PASS":
        raise PermissionError(
            "original continuity hard validation must PASS before dispatch"
        )
    if any(node["status"] == "flagged_hold" for node in report["plan"]["nodes"]):
        raise PermissionError("flagged_hold nodes require rewrite and re-audit")
    if any(node["status"] == "retry_needed" for node in report["plan"]["nodes"]):
        raise PermissionError("retry_needed nodes require correction and re-audit")
    if continuity.get("errors"):
        raise PermissionError("continuity validation carries errors")
    for node in report["plan"].get("nodes") or []:
        if node.get("status") not in STATES:
            raise PermissionError(f"invalid node state: {node.get('status')}")
        blocking_hits = [h for h in node.get("risk_hits") or []
                         if h.get("severity") in ("medium", "high")]
        if blocking_hits:
            raise PermissionError(
                "node carries unresolved medium/high risk hits")
    canvas = report["plan"].get("canvas") or {}
    if canvas.get("issues"):
        raise PermissionError("canvas governance carries issues")
    if canvas.get("status") == "FAIL":
        raise PermissionError("canvas governance validation must PASS before dispatch")
    routing = (report["plan"].get("model_routing") or {}).get("validation") or {}
    if routing.get("errors"):
        raise PermissionError("model routing validation carries errors")
    if routing.get("status") != "PASS":
        raise PermissionError("model routing validation must PASS before dispatch")
    jobs = [
        {
            "shot_id": node["shot_id"],
            "storyboard_order": node["storyboard_order"],
            "status": "approved",
            "node_status_after_dispatch": "approved",
            "character_anchor_ids": node.get("character_anchor_ids", []),
            "scene_anchor_id": node.get("scene_anchor_id"),
            "keyframe_anchor_id": node.get("keyframe_anchor_id"),
            "anchor_refs": node.get("anchor_refs", []),
            "style_skill_ids": [m["skill_id"] for m in node.get("style_mounts", [])],
            "execution": "LOCAL_QUEUE_ONLY",
            "provider_submission": False,
        }
        for node in report["plan"]["nodes"]
    ]
    queue_validation = CANVAS.validate_queue(report["plan"]["nodes"], jobs)
    if queue_validation["status"] != "PASS":
        raise PermissionError("queue/node state consistency check failed")
    return {
        "plan_hash": report["plan_hash"],
        "queue_validation": queue_validation,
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
    if continuity.get("errors"):
        raise PermissionError("continuity validation carries errors")
    for node in report["plan"].get("nodes") or []:
        if node.get("status") not in STATES:
            raise PermissionError(f"invalid node state: {node.get('status')}")
        blocking_hits = [h for h in node.get("risk_hits") or []
                         if h.get("severity") in ("medium", "high")]
        if blocking_hits:
            raise PermissionError(
                "node carries unresolved medium/high risk hits")
    canvas = report["plan"].get("canvas") or {}
    if canvas.get("issues"):
        raise PermissionError("canvas governance carries issues")
    routing = (report["plan"].get("model_routing") or {}).get("validation") or {}
    lines.append("画布治理：" + str(canvas.get("status", "NOT RUN")))
    lines.append("画布焦点组：" + str((canvas.get("view_state") or {}).get("focus_group_id")))
    lines.append("模型路由校验：" + str(routing.get("status", "NOT RUN")))
    for issue in canvas.get("issues", []):
        lines.append(f"- 画布问题 [{issue.get('code')}] {issue.get('message')}")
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
                "- 风格挂载：" + json.dumps(node.get("style_mounts", []), ensure_ascii=False),
                "- 风格来源：" + json.dumps(node.get("style_provenance", []), ensure_ascii=False),
                "- 风格冲突降级：" + json.dumps(node.get("style_conflicts", []), ensure_ascii=False),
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
