import hashlib
import json
import math
import re
import unicodedata
from copy import deepcopy

STATES = {"pending_confirm", "flagged_hold", "approved", "retry_needed"}
PROTECTED = {
    "axis", "axis_line", "camera", "camera_position", "camera_path", "lens",
    "screen_direction", "eyeline", "blocking", "prop", "prop_state",
    "prop_owner", "prop_location", "character_id", "shot_order",
}
TIMING_KEYS = (
    "comma_pause_seconds", "breath_pause_seconds", "sentence_pause_seconds",
    "emotional_pause_seconds", "head_handle_seconds", "tail_handle_seconds",
    "reaction_seconds", "environmental_silence_seconds",
)



ROUTE_CAPABILITIES = {
    "character_anchors", "scene_mood", "shot_breakdown",
    "prompt_style", "keyframes", "video",
}


def validate_model_routing(config):
    """Validate the declarative routing contract without claiming provider availability."""
    def exact_keys(value, required, optional, label):
        if not isinstance(value, dict):
            raise ValueError(f"{label} must be an object")
        missing = required - set(value)
        unknown = set(value) - required - optional
        if missing or unknown:
            details = []
            if missing:
                details.append("missing " + ", ".join(sorted(missing)))
            if unknown:
                details.append("unknown " + ", ".join(sorted(unknown)))
            raise ValueError(f"{label} has invalid keys: {'; '.join(details)}")

    exact_keys(
        config,
        {"namespace", "provider_verification", "routes", "evolution"},
        set(),
        "model routing config",
    )
    if config["namespace"] != "literary_canvas":
        raise ValueError("model routing namespace must be literary_canvas")

    verification = config["provider_verification"]
    exact_keys(
        verification,
        {"provider_model_ids", "account_permissions", "prices", "live_connection"},
        set(),
        "provider_verification",
    )
    for key in ("provider_model_ids", "account_permissions", "prices"):
        if verification[key] != "UNVERIFIED":
            raise ValueError(f"{key} must remain UNVERIFIED")
    if verification["live_connection"] is not False:
        raise ValueError("live provider connection must remain disabled")

    routes = config["routes"]
    if not isinstance(routes, list):
        raise ValueError("routes must be a list")
    capabilities = [
        route.get("capability") for route in routes if isinstance(route, dict)
    ]
    if (
        len(capabilities) != len(routes)
        or any(not isinstance(value, str) or not value.strip() for value in capabilities)
        or len(capabilities) != len(set(capabilities))
    ):
        raise ValueError("routes must contain unique non-empty string capabilities")
    if set(capabilities) != ROUTE_CAPABILITIES:
        raise ValueError("routes must define exactly the six required capabilities")

    for index, route in enumerate(routes):
        label = f"routes[{index}]"
        exact_keys(
            route,
            {
                "capability", "display_name", "primary_model", "variants",
                "fallback", "input", "output", "defaults", "provider_model_id",
                "verification",
            },
            {"optional_upgrade"},
            label,
        )
        for key in ("display_name", "primary_model"):
            if not isinstance(route[key], str) or not route[key].strip():
                raise ValueError(f"{label}.{key} must be a non-empty string")
        for key in ("variants", "input", "output"):
            values = route[key]
            if not isinstance(values, list) or not values or any(
                not isinstance(value, str) or not value.strip() for value in values
            ):
                raise ValueError(f"{label}.{key} must be a non-empty string list")
            if len(values) != len(set(values)):
                raise ValueError(f"{label}.{key} must not contain duplicate values")

        capability = route["capability"]
        defaults = route["defaults"]
        default_keys = {"mode"}
        if capability == "keyframes":
            default_keys.add("n")
        elif capability == "video":
            default_keys.add("duration_seconds")
        exact_keys(defaults, default_keys, set(), f"{label}.defaults")
        mode = defaults["mode"]
        if not isinstance(mode, str) or mode not in {"planning_only", "disabled"}:
            raise ValueError(f"{label}.defaults.mode must be planning_only or disabled")
        expected_mode = (
            "disabled" if capability in {"keyframes", "video"} else "planning_only"
        )
        if defaults["mode"] != expected_mode:
            raise ValueError(
                f"{label}.defaults.mode for {capability} must be {expected_mode}"
            )
        if capability == "keyframes":
            count = defaults["n"]
            if isinstance(count, bool) or not isinstance(count, int) or count < 1:
                raise ValueError(f"{label}.defaults.n must be a positive integer")
        if capability == "video":
            _finite_nonnegative(
                defaults["duration_seconds"],
                f"{label}.defaults.duration_seconds",
                allow_zero=False,
            )

        if route["provider_model_id"] is not None:
            raise ValueError(f"{label}.provider_model_id must remain unset")
        if route["verification"] != "UNVERIFIED":
            raise ValueError(f"{label}.verification must remain UNVERIFIED")
        if "optional_upgrade" in route and (
            not isinstance(route["optional_upgrade"], str)
            or not route["optional_upgrade"].strip()
        ):
            raise ValueError(f"{label}.optional_upgrade must be a non-empty string")
        if "optional_upgrade" in route and capability != "keyframes":
            raise ValueError(f"{label}.optional_upgrade is only supported for keyframes")

        fallback = route["fallback"]
        if fallback is not None:
            exact_keys(fallback, {"model", "mode"}, set(), f"{label}.fallback")
            if (
                not isinstance(fallback["model"], str)
                or not fallback["model"].strip()
                or fallback["mode"] != "degrade"
            ):
                raise ValueError(f"{label}.fallback must be null or a degrade model")
        if capability != "video" and fallback is not None:
            raise ValueError(f"{label}.fallback is only supported for video")

    video = next(route for route in routes if route["capability"] == "video")
    if video["primary_model"] != "Seedance 2.5" or video["fallback"] != {
        "model": "Seedance 2.0", "mode": "degrade"
    }:
        raise ValueError("video route must preserve the configured Seedance primary/fallback")

    evolution = config["evolution"]
    exact_keys(
        evolution,
        {"stage_1", "stage_2", "stage_3", "stage_4", "adapter"},
        set(),
        "evolution",
    )
    expected_stages = {
        "stage_1": "configuration_only",
        "stage_2": "human_reviewed_handoff",
        "stage_3": "provider_adapter_interface",
        "stage_4": "automated_call_after_verification",
    }
    for stage, expected in expected_stages.items():
        if evolution[stage] != expected:
            raise ValueError(f"evolution.{stage} must remain {expected}")

    adapter = evolution["adapter"]
    exact_keys(adapter, {"submit_enabled", "contract"}, set(), "evolution.adapter")
    if adapter["submit_enabled"] is not False:
        raise ValueError("provider adapter submission must remain disabled")
    if not isinstance(adapter["contract"], str) or not adapter["contract"].strip():
        raise ValueError("provider adapter contract description is required")
    return True

def digest(obj):
    raw = json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        allow_nan=False,
    ).encode()
    return hashlib.sha256(raw).hexdigest()


def _normalize_protected_key(value):
    # NFKC folds compatibility forms; removing format controls catches
    # zero-width insertion; punctuation/whitespace become field separators.
    raw = unicodedata.normalize("NFKC", str(value))
    raw = "".join(char for char in raw if unicodedata.category(char) != "Cf")
    raw = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", raw)
    normalized = re.sub(r"[^\w]+", "_", raw, flags=re.UNICODE)
    normalized = re.sub(r"_+", "_", normalized).strip("_").casefold()
    compact = normalized.replace("_", "")
    protected_compact = {key.replace("_", "") for key in PROTECTED}
    return normalized in PROTECTED or compact in protected_compact


def _protected_keys(value, path=""):
    found = []
    if isinstance(value, dict):
        for key, child in value.items():
            current = f"{path}.{key}" if path else str(key)
            if _normalize_protected_key(key):
                found.append(current)
            found.extend(_protected_keys(child, current))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(_protected_keys(child, f"{path}[{index}]"))
    return found


def merge_style(project, episode):
    if project is not None and not isinstance(project, dict):
        raise ValueError("project style_profile must be an object")
    if episode is not None and not isinstance(episode, dict):
        raise ValueError("episode_style must be an object")
    bad = (
        _protected_keys(project or {}, "project_style")
        + _protected_keys(episode or {}, "episode_style")
    )
    if bad:
        raise ValueError(
            "style cannot override continuity fields: " + ", ".join(sorted(bad))
        )
    return {**(project or {}), **(episode or {})}


def _finite_nonnegative(value, name, *, allow_zero=True):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    if not math.isfinite(value) or value < 0 or (not allow_zero and value == 0):
        qualifier = "positive" if not allow_zero else "finite and non-negative"
        raise ValueError(f"{name} must be {qualifier}")
    return float(value)


def _validate_config(cfg):
    if not isinstance(cfg, dict):
        raise ValueError("config must be an object")
    timing = cfg.get("dialogue_timing", {})
    if not isinstance(timing, dict):
        raise ValueError("dialogue_timing must be an object")
    cpm = timing.get("characters_per_minute", 240)
    _finite_nonnegative(cpm, "characters_per_minute", allow_zero=False)
    for key in TIMING_KEYS:
        if key in timing:
            _finite_nonnegative(timing[key], key)
    risk_terms = cfg.get("risk_terms", {})
    if not isinstance(risk_terms, dict):
        raise ValueError("risk_terms must be an object")
    for category, terms in risk_terms.items():
        if not isinstance(category, str) or not isinstance(terms, list):
            raise ValueError("each risk_terms category must contain a list")
        if any(
            not isinstance(term, str) or not _normalize_risk_text(term).strip()
            for term in terms
        ):
            raise ValueError(
                f"risk_terms[{category!r}] must contain non-empty normalized strings"
            )


def _validate_source(source):
    if not isinstance(source, dict):
        raise ValueError("storyboard input must be an object")
    shots = source.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("shots must be a non-empty list")
    plan_number = source.get("plan_number", 1)
    if isinstance(plan_number, bool) or not isinstance(plan_number, int) or plan_number < 1:
        raise ValueError("plan_number must be a positive integer")
    for key in ("episode_id",):
        if key in source and (not isinstance(source[key], str) or not source[key].strip()):
            raise ValueError(f"{key} must be a non-empty string")
    seen_ids, seen_orders = set(), set()
    for index, shot in enumerate(shots):
        label = f"shots[{index}]"
        if not isinstance(shot, dict):
            raise ValueError(f"{label} must be an object")
        shot_id = shot.get("shot_id")
        if not isinstance(shot_id, str) or not shot_id.strip():
            raise ValueError(f"{label}.shot_id must be a non-empty string")
        if shot_id in seen_ids:
            raise ValueError(f"duplicate shot_id: {shot_id}")
        seen_ids.add(shot_id)
        order = shot.get("storyboard_order")
        if isinstance(order, bool) or not isinstance(order, int) or order < 1:
            raise ValueError(f"{label}.storyboard_order must be a positive integer")
        if order in seen_orders:
            raise ValueError(f"duplicate storyboard_order: {order}")
        seen_orders.add(order)
        if not isinstance(shot.get("dialogue", ""), str):
            raise ValueError(f"{label}.dialogue must be a string")
        if not isinstance(shot.get("visual_prompt", ""), str):
            raise ValueError(f"{label}.visual_prompt must be a string")
        candidate = shot.get("candidate", {})
        if not isinstance(candidate, dict):
            raise ValueError(f"{label}.candidate must be an object")
        history = shot.get("history_versions", [])
        if not isinstance(history, list):
            raise ValueError(f"{label}.history_versions must be a list")
        version_ids = set()
        candidate_version = candidate.get("version_id")
        if candidate_version is not None:
            if not isinstance(candidate_version, str) or not candidate_version.strip():
                raise ValueError(f"{label}.candidate.version_id must be a non-empty string")
            version_ids.add(candidate_version)
        for version_index, version in enumerate(history):
            version_label = f"{label}.history_versions[{version_index}]"
            if not isinstance(version, dict):
                raise ValueError(f"{version_label} must be an object")
            version_id = version.get("version_id")
            if version_id is not None:
                if not isinstance(version_id, str) or not version_id.strip():
                    raise ValueError(f"{version_label}.version_id must be a non-empty string")
                if version_id in version_ids:
                    raise ValueError(f"duplicate canvas version_id: {version_id}")
                version_ids.add(version_id)
            parent_id = version.get("parent_version_id")
            if parent_id is not None:
                if not isinstance(parent_id, str) or not parent_id.strip():
                    raise ValueError(f"{version_label}.parent_version_id must be a non-empty string")
                prior_ids = {
                    item.get("version_id") for item in history[:version_index]
                    if isinstance(item, dict) and isinstance(item.get("version_id"), str)
                }
                if parent_id not in prior_ids:
                    raise ValueError(
                        f"{version_label}.parent_version_id must reference an earlier history version"
                    )
        candidate_parent = candidate.get("parent_version_id")
        if candidate_parent is not None:
            if (
                not isinstance(candidate_parent, str)
                or not candidate_parent.strip()
                or candidate_version is None
            ):
                raise ValueError(
                    f"{label}.candidate.parent_version_id requires a non-empty candidate version_id"
                )
            history_ids = {
                item.get("version_id") for item in history
                if isinstance(item, dict) and isinstance(item.get("version_id"), str)
            }
            if candidate_parent not in history_ids:
                raise ValueError(
                    f"{label}.candidate.parent_version_id must reference a history version"
                )
        for key in ("character_anchor_ids",):
            values = shot.get(key, [])
            if not isinstance(values, list) or any(
                not isinstance(item, str) or not item.strip() for item in values
            ):
                raise ValueError(f"{label}.{key} must be a list of non-empty strings")
        for key in ("scene_id", "shot_group_id", "scene_anchor_id", "keyframe_anchor_id"):
            if key in shot and (not isinstance(shot[key], str) or not shot[key].strip()):
                raise ValueError(f"{label}.{key} must be a non-empty string")
        for key in ("head_handle_seconds", "tail_handle_seconds", "reaction_seconds",
                    "environmental_silence_seconds"):
            if key in shot:
                _finite_nonnegative(shot[key], f"{label}.{key}")


def dialogue_time(text, cfg):
    if not isinstance(text, str):
        raise ValueError("dialogue must be a string")
    if not isinstance(cfg, dict):
        raise ValueError("dialogue timing config must be an object")
    count = len("".join(text.split()))
    rate = _finite_nonnegative(
        cfg.get("characters_per_minute", 240),
        "characters_per_minute",
        allow_zero=False,
    )
    pauses = []
    tokens = (
        ("，", "comma_pause_seconds"), (",", "comma_pause_seconds"),
        ("、", "breath_pause_seconds"), ("。", "sentence_pause_seconds"),
        (".", "sentence_pause_seconds"), ("！", "sentence_pause_seconds"),
        ("？", "sentence_pause_seconds"), ("……", "emotional_pause_seconds"),
        ("—", "emotional_pause_seconds"),
    )
    for token, key in tokens:
        pause = _finite_nonnegative(cfg.get(key, 0), key)
        pauses.extend(
            {"after_character": match.end(), "token": token, "seconds": pause}
            for match in re.finditer(re.escape(token), text)
        )
    base = count / rate * 60
    extra = sum(point["seconds"] for point in pauses)
    return {
        "estimated_character_count": count,
        "pause_points": sorted(pauses, key=lambda point: point["after_character"]),
        "recommended_read_seconds": round(base + extra, 2),
        "pause_seconds": round(extra, 2),
    }


def _normalize_risk_text(value):
    """Normalize compatibility forms and invisible format controls before literal matching."""
    normalized = unicodedata.normalize("NFKC", str(value))
    normalized = "".join(
        char for char in normalized
        if unicodedata.category(char) != "Cf"
    )
    return normalized.casefold()


def audit(source, cfg, routing=None):
    _validate_source(source)
    _validate_config(cfg)
    if routing is not None:
        validate_model_routing(routing)
    style = merge_style(cfg.get("style_profile"), source.get("episode_style", {}))
    timing = cfg.get("dialogue_timing", {})
    shots = sorted(source["shots"], key=lambda item: item["storyboard_order"])
    nodes, risks = [], []
    for shot in shots:
        dialogue = dialogue_time(shot.get("dialogue", ""), timing)
        handles = {
            key: _finite_nonnegative(
                shot.get(key, timing.get(key, 0)),
                f"{shot['shot_id']}.{key}",
            )
            for key in (
                "head_handle_seconds", "tail_handle_seconds",
                "reaction_seconds", "environmental_silence_seconds",
            )
        }
        total = round(dialogue["recommended_read_seconds"] + sum(handles.values()), 2)
        node = {
            "shot_id": shot["shot_id"],
            "storyboard_order": shot["storyboard_order"],
            "episode_id": source.get("episode_id", "EP-001"),
            "scene_id": shot.get("scene_id", "SC-001"),
            "shot_group_id": shot.get("shot_group_id", "SG-001"),
            "character_anchor_ids": shot.get("character_anchor_ids", []),
            "scene_anchor_id": shot.get("scene_anchor_id", "SCENE-001"),
            "keyframe_anchor_id": shot.get("keyframe_anchor_id", shot["shot_id"] + "-KF-01"),
            "active_candidate": deepcopy(shot.get("candidate", {})),
            "history_versions": deepcopy(shot.get("history_versions", [])),
            "dialogue_timing": {
                **dialogue, **handles, "total_shot_seconds": total,
            },
            "style_profile": deepcopy(style),
            "status": "pending_confirm",
        }
        searchable = _normalize_risk_text(" ".join(
            str(shot.get(key, ""))
            for key in ("dialogue", "visual_prompt", "candidate")
        ))
        hits = []
        for category, terms in cfg.get("risk_terms", {}).items():
            for term in terms:
                if _normalize_risk_text(term) in searchable:
                    hits.append({"category": category, "term": term})
        if hits:
            node["status"] = "flagged_hold"
            risks.append({
                "shot_id": shot["shot_id"],
                "hits": hits,
                "rewrite_draft": (
                    "改用非露骨、非伤害细节、可拍摄的动作与环境反应表达，"
                    "保持人物动机和连续性。"
                ),
                "affected_node": shot["shot_id"],
                "timing_or_style_impact": (
                    "重新估算朗读与反应留白；不得改变镜头硬约束。"
                ),
                "alternative": "使用画外音、物件特写、环境声或角色反应镜头。",
            })
        nodes.append(node)
    plan = {
        "schema_version": "1.0",
        "plan_number": source.get("plan_number", 1),
        "project_id": cfg.get("project_id"),
        "episode_id": source.get("episode_id", "EP-001"),
        "canvas": {
            "group_by": ["episode_id", "scene_id", "shot_group_id"],
            "active_candidate_field": "active_candidate",
            "history_field": "history_versions",
            "sort_by": "storyboard_order",
            "allowed_states": sorted(STATES),
        },
        "nodes": nodes,
        "risk_review": {"draft_created_before_notice": True, "matches": risks},
        "dispatch": {"mode": "local_only", "provider_submission_enabled": False},
    }
    return {
        "phase": "A",
        "plan_hash": digest(plan),
        "plan": plan,
        "dispatch_performed": False,
        "risk_notice": risks,
        # Preserve the exact audit inputs so Phase B can independently
        # recompute the report instead of trusting a caller-supplied plan.
        "model_routing_hash": digest(routing) if routing is not None else None,
        "audit_inputs": {
            "source": deepcopy(source),
            "config": deepcopy(cfg),
            "routing": deepcopy(routing),
        },
    }


def dispatch(report, phrase, plan_hash, *, current_routing=None):
    if (
        not isinstance(report, dict)
        or report.get("phase") != "A"
        or report.get("dispatch_performed") is not False
        or not isinstance(report.get("plan"), dict)
        or not isinstance(report.get("audit_inputs"), dict)
        or set(report["audit_inputs"]) != {"source", "config", "routing"}
    ):
        raise ValueError("invalid Phase A audit report or missing audit inputs")
    # A hash only proves that a plan has not changed since hashing; it does
    # not prove that the plan was produced by the audit rules. Re-run Phase A
    # from the embedded inputs and require an exact canonical report match.
    routing_snapshot = report["audit_inputs"]["routing"]
    if routing_snapshot is not None:
        validate_model_routing(routing_snapshot)
        if current_routing is None:
            raise ValueError("current model routing config is required for Phase B")
        validate_model_routing(current_routing)
        if digest(current_routing) != digest(routing_snapshot):
            raise ValueError("model routing config changed after Phase A; rerun audit")
    elif current_routing is not None:
        raise ValueError("unexpected current model routing config for an unbound audit")
    if report.get("model_routing_hash") != (
        digest(routing_snapshot) if routing_snapshot is not None else None
    ):
        raise ValueError("model routing hash does not match the embedded snapshot")
    verified = audit(
        report["audit_inputs"]["source"],
        report["audit_inputs"]["config"],
        routing_snapshot,
    )
    if digest(verified) != digest(report):
        raise ValueError("audit report does not match recomputed Phase A result")
    plan = report["plan"]
    if (
        not isinstance(plan.get("dispatch"), dict)
        or plan["dispatch"].get("mode") != "local_only"
        or plan["dispatch"].get("provider_submission_enabled") is not False
    ):
        raise ValueError("audit plan is not restricted to local-only dispatch")
    if digest(plan) != report.get("plan_hash") or plan_hash != report.get("plan_hash"):
        raise ValueError("plan changed or hash mismatch")
    nodes = plan.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("audit plan must contain a non-empty nodes list")
    seen_ids, seen_orders = set(), set()
    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            raise ValueError(f"nodes[{index}] must be an object")
        shot_id, order = node.get("shot_id"), node.get("storyboard_order")
        if not isinstance(shot_id, str) or not shot_id.strip() or shot_id in seen_ids:
            raise ValueError(f"nodes[{index}].shot_id must be unique and non-empty")
        if isinstance(order, bool) or not isinstance(order, int) or order < 1 or order in seen_orders:
            raise ValueError(f"nodes[{index}].storyboard_order must be unique and positive")
        if node.get("status") not in STATES:
            raise ValueError(f"nodes[{index}].status is invalid")
        seen_ids.add(shot_id)
        seen_orders.add(order)
    number = plan.get("plan_number")
    if phrase not in ("确认执行阶段B", f"确认执行方案 {number}"):
        raise PermissionError("exact Phase B confirmation required")
    if any(node["status"] == "flagged_hold" for node in nodes):
        raise PermissionError("flagged_hold nodes require rewrite and re-audit")
    jobs = [
        {
            "shot_id": node["shot_id"],
            "storyboard_order": node["storyboard_order"],
            "status": "pending_confirm",
            "execution": "LOCAL_QUEUE_ONLY",
            "provider_submission": False,
        }
        for node in report["plan"].get("nodes", [])
    ]
    return {
        "plan_hash": report["plan_hash"],
        "audit_report_hash": digest(report),
        "model_routing_hash": report["model_routing_hash"],
        "jobs": jobs,
        "provider_submission_enabled": False,
    }


def markdown(report):
    lines = [
        "# Literary Canvas 阶段 A 审计",
        "方案 SHA-256：" + report["plan_hash"],
        "阶段 A：仅审计，无派发",
    ]
    for node in report["plan"]["nodes"]:
        timing = node["dialogue_timing"]
        lines.extend([
            "## " + str(node["storyboard_order"]) + ". " + node["shot_id"] + " — " + node["status"],
            "- 预估字符数：" + str(timing["estimated_character_count"]),
            "- 停顿点：" + json.dumps(timing["pause_points"], ensure_ascii=False),
            "- 建议朗读时长：" + str(timing["recommended_read_seconds"]) + " 秒",
            "- 分镜总时长：" + str(timing["total_shot_seconds"]) + " 秒",
            "- 起幅/落幅：" + str(timing["head_handle_seconds"]) + " / " + str(timing["tail_handle_seconds"]) + " 秒",
            "- 情绪反应/环境留白：" + str(timing["reaction_seconds"]) + " / " + str(timing["environmental_silence_seconds"]) + " 秒",
        ])
    lines.append("## 风险提醒（改写草稿先于提醒）")
    for risk in report["risk_notice"]:
        lines.extend([
            "- 节点 " + risk["shot_id"] + "：" + str(risk["hits"]),
            "  - 改写：" + risk["rewrite_draft"],
            "  - 影响：" + risk["timing_or_style_impact"],
            "  - 替代：" + risk["alternative"],
        ])
    return "\n".join(lines) + "\n"
