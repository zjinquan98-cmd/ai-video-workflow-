"""Risk pre-screening with node-specific rewrite drafts.

The scanner is deterministic and local.  It does not claim to predict a
provider's final moderation decision; it flags configured expressions before
any downstream dispatch and creates a concrete rewrite first.
"""
from __future__ import annotations

import json
import re
import unicodedata
from copy import deepcopy
from pathlib import Path
from typing import Any, Iterable

SKILL_DIR = Path(__file__).resolve().parents[1]
DEFAULT_RULES_PATH = SKILL_DIR / "config" / "risk-rules.default.json"
CATEGORIES = {"sensitive", "prohibited_generation", "visual_breakdown"}
SEVERITIES = {"low", "medium", "high"}
MATCH_TYPES = {"exact", "phrase", "regex"}
SCAN_FIELDS = (
    "dialogue",
    "narration",
    "storyboard_text",
    "visual_prompt",
    "negative_prompt",
    "style",
    "style_profile",
    "keyframe",
    "keyframe_description",
    "candidate",
)


def load_default_rules() -> list[dict[str, Any]]:
    payload = json.loads(DEFAULT_RULES_PATH.read_text(encoding="utf-8"))
    return deepcopy(payload["rules"])


def _validate_regex(pattern: str) -> re.Pattern[str]:
    if len(pattern) > 200:
        raise ValueError("risk regex exceeds 200 characters")
    if re.search(r"\\[1-9]|\(\?P=|\(\?<?[=!]", pattern):
        raise ValueError("risk regex backreferences and lookarounds are not allowed")
    # Reject the common nested-quantifier shape that causes catastrophic
    # backtracking, e.g. (a+)+ or (.*)*.  Project rules can use bounded
    # repetition such as .{0,8} instead.
    if re.search(r"\([^)]*(?:\+|\*|\{\d+,\d*\})[^)]*\)\s*(?:\+|\*|\{\d+,\d*\})", pattern):
        raise ValueError("risk regex nested quantifiers are not allowed")
    return re.compile(pattern, re.IGNORECASE)


def _normalise_match_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    value = "".join(
        char for char in value if unicodedata.category(char) != "Cf"
    )
    return value.casefold()


def _normalise_with_spans(value: str) -> tuple[str, list[tuple[int, int]]]:
    """Normalize literal-match text while retaining offsets into the source."""
    units: list[tuple[str, int, int]] = []
    index = 0
    while index < len(value):
        char = value[index]
        if unicodedata.category(char) == "Cf":
            index += 1
            continue
        start = index
        cluster = [char]
        index += 1
        while index < len(value):
            next_char = value[index]
            category = unicodedata.category(next_char)
            current_hangul = 0x1100 <= ord(cluster[-1]) <= 0x11FF
            next_hangul = 0x1100 <= ord(next_char) <= 0x11FF
            if category == "Cf":
                index += 1
                continue
            if unicodedata.combining(next_char) or (current_hangul and next_hangul):
                cluster.append(next_char)
                index += 1
                continue
            break
        units.append(("".join(cluster), start, index))
    normalized_parts = []
    spans: list[tuple[int, int]] = []
    for cluster, start, end in units:
        normalized = _normalise_match_text(cluster)
        normalized_parts.append(normalized)
        spans.extend([(start, end)] * len(normalized))
    return "".join(normalized_parts), spans


def _normalise_rule(rule: dict[str, Any], *, source: str) -> dict[str, Any]:
    required = {
        "rule_id",
        "category",
        "severity",
        "match_type",
        "pattern",
        "description",
        "rewrite_strategy",
        "replacement",
        "alternative_direction",
        "requires_human_confirmation",
    }
    missing = sorted(required - set(rule))
    if missing:
        raise ValueError(f"risk rule from {source} missing fields: {', '.join(missing)}")
    if rule["category"] not in CATEGORIES:
        raise ValueError(f"risk rule {rule['rule_id']} has unknown category {rule['category']!r}")
    if rule["severity"] not in SEVERITIES:
        raise ValueError(f"risk rule {rule['rule_id']} has unknown severity {rule['severity']!r}")
    if rule["match_type"] not in MATCH_TYPES:
        raise ValueError(f"risk rule {rule['rule_id']} has unknown match_type {rule['match_type']!r}")
    if (
        not str(rule["pattern"]).strip()
        or (
            rule["match_type"] != "regex"
            and not _normalise_match_text(str(rule["pattern"])).strip()
        )
    ):
        raise ValueError(f"risk rule {rule['rule_id']} has an empty normalized pattern")
    normalised = deepcopy(rule)
    normalised["source"] = source
    if normalised["match_type"] == "regex":
        normalised["_compiled"] = _validate_regex(str(normalised["pattern"]))
    return normalised


def resolve_rules(cfg: dict[str, Any] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    cfg = cfg or {}
    risk_cfg = cfg.get("risk") or {}
    rules: list[dict[str, Any]] = []
    if risk_cfg.get("use_default_rules", True):
        rules.extend(_normalise_rule(rule, source="default") for rule in load_default_rules())

    # Baseline compatibility: {"risk_terms": {"sensitive": ["term"]}}.
    for category, terms in (cfg.get("risk_terms") or {}).items():
        for index, term in enumerate(terms or [], 1):
            if not str(term).strip():
                continue
            rules.append(
                _normalise_rule(
                    {
                        "rule_id": f"LC-RISK-LEGACY-{category}-{index}",
                        "category": category,
                        "severity": "high",
                        "match_type": "phrase",
                        "pattern": str(term),
                        "description": "Project legacy risk term.",
                        "rewrite_strategy": "Replace the flagged expression with a concrete, shootable action or environment reaction.",
                        "replacement": "改为具体、可拍摄的动作与环境反应",
                        "alternative_direction": "画外音、物件特写、环境声或角色反应镜头",
                        "requires_human_confirmation": True,
                    },
                    source="legacy_risk_terms",
                )
            )

    for rule in risk_cfg.get("additional_rules") or []:
        rules.append(_normalise_rule(rule, source="project"))

    disabled = set(risk_cfg.get("disabled_rule_ids") or [])
    unknown_disabled = sorted(disabled - {rule["rule_id"] for rule in rules})
    rules = [rule for rule in rules if rule["rule_id"] not in disabled]
    ids = [rule["rule_id"] for rule in rules]
    duplicates = sorted({rule_id for rule_id in ids if ids.count(rule_id) > 1})
    if duplicates:
        raise ValueError("duplicate risk rule_id values: " + ", ".join(duplicates))
    meta = {
        "rule_count": len(rules),
        "disabled_rule_ids": sorted(disabled),
        "unknown_disabled_rule_ids": unknown_disabled,
        "categories": {
            category: sum(1 for rule in rules if rule["category"] == category)
            for category in sorted(CATEGORIES)
        },
    }
    return rules, meta


def _iter_strings(value: Any, path: str) -> Iterable[tuple[str, str]]:
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key in sorted(value, key=str):
            yield from _iter_strings(value[key], f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _iter_strings(item, f"{path}[{index}]")


def _matches(rule: dict[str, Any], text: str) -> list[tuple[str, int, int]]:
    pattern = str(rule["pattern"])
    if rule["match_type"] == "regex":
        return [
            (match.group(0), match.start(), match.end())
            for match in rule["_compiled"].finditer(text)
        ]
    normalized_text, spans = _normalise_with_spans(text)
    normalized_pattern = _normalise_match_text(pattern)
    expression = (
        rf"(?<!\w){re.escape(normalized_pattern)}(?!\w)"
        if rule["match_type"] == "exact"
        else re.escape(normalized_pattern)
    )
    results = []
    for match in re.finditer(expression, normalized_text):
        if not spans or match.start() >= len(spans) or match.end() < 1:
            continue
        source_start = spans[match.start()][0]
        source_end = spans[match.end() - 1][1]
        results.append((text[source_start:source_end], source_start, source_end))
    return results


def _allowlist_decision(
    allowlist: list[dict[str, Any]],
    *,
    rule: dict[str, Any],
    node_id: str,
    field_path: str,
    matched_text: str,
) -> tuple[bool, str | None]:
    for entry in allowlist:
        if entry.get("rule_id") != rule["rule_id"]:
            continue
        if entry.get("node_id") not in (None, node_id):
            continue
        if entry.get("field_path") not in (None, field_path):
            continue
        expected = entry.get("matched_text") or entry.get("term")
        if expected is not None and _normalise_match_text(str(expected)) != _normalise_match_text(matched_text):
            continue
        reason = str(entry.get("reason") or "").strip()
        if not reason:
            return False, "allowlist entry has no reason"
        if rule["severity"] == "high":
            return False, "high-severity risk cannot be allowlisted"
        return True, reason
    return False, None


def scan_shot(
    shot: dict[str, Any],
    cfg: dict[str, Any] | None = None,
    *,
    affected_node_ids: list[str] | None = None,
) -> dict[str, Any]:
    cfg = cfg or {}
    rules, meta = resolve_rules(cfg)
    allowlist = list((cfg.get("risk") or {}).get("allowlist") or [])
    node_id = str(shot.get("shot_id") or "unknown-shot")
    hits: list[dict[str, Any]] = []
    suppressed: list[dict[str, Any]] = []

    for field in SCAN_FIELDS:
        if field not in shot:
            continue
        for field_path, text in _iter_strings(shot[field], field):
            field_hits: list[dict[str, Any]] = []
            for rule in rules:
                for matched, match_start, match_end in _matches(rule, text):
                    allowed, reason = _allowlist_decision(
                        allowlist,
                        rule=rule,
                        node_id=node_id,
                        field_path=field_path,
                        matched_text=matched,
                    )
                    record = {
                        "rule_id": rule["rule_id"],
                        "category": rule["category"],
                        "severity": rule["severity"],
                        "match_type": rule["match_type"],
                        "pattern": rule["pattern"],
                        "description": rule["description"],
                        "node_id": node_id,
                        "field_path": field_path,
                        "matched_text": matched,
                        "match_start": match_start,
                        "match_end": match_end,
                        "original_text": text,
                        "rewrite_strategy": rule["rewrite_strategy"],
                        "replacement": rule["replacement"],
                        "alternative_direction": rule["alternative_direction"],
                        "requires_human_confirmation": bool(rule["requires_human_confirmation"]),
                        "rule_source": rule["source"],
                    }
                    if allowed:
                        suppressed.append({**record, "allowlist_reason": reason})
                    else:
                        if reason:
                            record["allowlist_rejected_reason"] = reason
                        field_hits.append(record)
            if not field_hits:
                continue
            rewritten = text
            for hit in sorted(field_hits, key=lambda item: item["match_start"], reverse=True):
                rewritten = (
                    rewritten[: hit["match_start"]]
                    + str(hit["replacement"])
                    + rewritten[hit["match_end"] :]
                )
            for hit in field_hits:
                hit["rewrite_draft"] = rewritten
                hit["affected_node_ids"] = affected_node_ids or [node_id]
                hit["timing_impact"] = (
                    "改写后重新估算对白/旁白、停顿和反应留白；不得压缩必要朗读时间。"
                    if field in {"dialogue", "narration"}
                    else "不直接改变台词时长；仍需复核动作、反应和环境留白。"
                )
                hit["style_impact"] = (
                    "保留人物动机、动作因果、轴线、机位、道具状态和镜头顺序；"
                    "只替换触发风险的表达。"
                )
                hits.append(hit)

    hits.sort(key=lambda item: (item["field_path"], item["match_start"], item["rule_id"]))
    hold = any(hit["severity"] in {"medium", "high"} for hit in hits)
    return {
        "node_id": node_id,
        "status_recommendation": "flagged_hold" if hold else "pending_confirm",
        "hits": hits,
        "suppressed_allowlist_hits": suppressed,
        "rule_meta": meta,
        "draft_created_before_notice": True,
    }
