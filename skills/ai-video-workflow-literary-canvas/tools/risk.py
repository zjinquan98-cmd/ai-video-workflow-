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
# Every string in a shot is scanned, whatever the field is called, so a
# prompt cannot hide in an unknown/renamed field.  SCAN_FIELDS is kept as
# documentation of the originally named fields.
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
_SKIP_SCAN_KEYS = {"storyboard_order"}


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
    if not str(rule["pattern"]).strip():
        raise ValueError(f"risk rule {rule['rule_id']} has an empty pattern")
    normalised = deepcopy(rule)
    normalised["source"] = source
    if normalised["match_type"] == "regex":
        normalised["_compiled"] = _validate_regex(str(normalised["pattern"]))
    return normalised


def resolve_rules(cfg: dict[str, Any] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    cfg = cfg or {}
    risk_cfg = cfg.get("risk") or {}
    rules: list[dict[str, Any]] = []
    if not risk_cfg.get("use_default_rules", True):
        raise ValueError(
            "risk.use_default_rules=false is not allowed: default sensitive/"
            "prohibited/visual-breakdown rules must stay enabled (fail closed)")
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
    protected_disabled = sorted(
        rule["rule_id"] for rule in rules
        if rule["rule_id"] in disabled and rule["source"] == "default"
        and rule["severity"] in ("high", "medium"))
    if protected_disabled:
        raise ValueError(
            "default medium/high-severity risk rules cannot be disabled: "
            + ", ".join(protected_disabled))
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


def _normalised_with_map(text: str, *, strip_separators: bool):
    """NFKC + casefold, dropping format chars (zero-width etc.).

    With strip_separators, whitespace/punctuation/symbols are also dropped
    so "未 成·年 裸露" cannot evade a phrase rule.  Returns the normalised
    string plus, for each normalised character, its index in the original.
    """
    chars: list[str] = []
    index_map: list[int] = []
    for i, ch in enumerate(text):
        for folded in unicodedata.normalize("NFKC", ch).casefold():
            category = unicodedata.category(folded)
            if category == "Cf":  # zero-width joiner/space, BOM, soft hyphen...
                continue
            if strip_separators and category[0] in ("Z", "P", "S"):
                continue
            chars.append(folded)
            index_map.append(i)
    return "".join(chars), index_map


def _matches(rule: dict[str, Any], text: str) -> list[tuple[int, int, str]]:
    """Return (start, end, matched_text) spans in the *original* text."""
    pattern = str(rule["pattern"])
    if rule["match_type"] == "regex":
        # Try both the lightly-normalised text and a separator-stripped
        # form, so "血 浆 喷 溅" cannot evade a regex rule either.
        spans: list[tuple[int, int, str]] = []
        seen: set[tuple[int, int]] = set()
        for strip in (False, True):
            norm, index_map = _normalised_with_map(text, strip_separators=strip)
            for match in rule["_compiled"].finditer(norm):
                if match.start() == match.end():
                    continue
                start = index_map[match.start()]
                end = index_map[match.end() - 1] + 1
                if (start, end) in seen:
                    continue
                seen.add((start, end))
                spans.append((start, end, text[start:end]))
        return spans
    norm, index_map = _normalised_with_map(text, strip_separators=True)
    needle, _ = _normalised_with_map(pattern, strip_separators=True)
    if not needle:
        return []
    spans = []
    pos = 0
    while True:
        found = norm.find(needle, pos)
        if found < 0:
            break
        end_norm = found + len(needle)
        if rule["match_type"] == "exact":
            before = norm[found - 1] if found > 0 else ""
            after = norm[end_norm] if end_norm < len(norm) else ""
            latin_edge = needle[0].isascii() and needle[0].isalnum()
            if latin_edge and (before.isalnum() and before.isascii()
                               or after.isalnum() and after.isascii()):
                pos = found + 1
                continue
        start = index_map[found]
        end = index_map[end_norm - 1] + 1
        spans.append((start, end, text[start:end]))
        pos = end_norm
    return spans


def _allowlist_decision(
    allowlist: list[dict[str, Any]],
    *,
    rule: dict[str, Any],
    node_id: str,
    field_path: str,
    matched_text: str,
) -> tuple[bool, str | None]:
    for entry in allowlist:
        if not isinstance(entry, dict) or entry.get("rule_id") != rule["rule_id"]:
            continue
        # Allowlist entries must be scoped to one node, one field, and the
        # exact matched text; a global entry would silently release every
        # future occurrence of the rule.
        if not entry.get("node_id") or not entry.get("field_path") \
                or not (entry.get("matched_text") or entry.get("term")):
            return False, ("allowlist entry must specify node_id, field_path "
                           "and matched_text (global allowlist is not allowed)")
        if entry.get("node_id") != node_id:
            continue
        if entry.get("field_path") != field_path:
            continue
        expected = entry.get("matched_text") or entry.get("term")
        norm_expected, _ = _normalised_with_map(str(expected), strip_separators=True)
        norm_matched, _ = _normalised_with_map(matched_text, strip_separators=True)
        if norm_expected != norm_matched:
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
    resolved_rules: tuple[list[dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    cfg = cfg or {}
    rules, meta = resolved_rules if resolved_rules is not None else resolve_rules(cfg)
    allowlist = list((cfg.get("risk") or {}).get("allowlist") or [])
    node_id = str(shot.get("shot_id") or "unknown-shot")
    hits: list[dict[str, Any]] = []
    suppressed: list[dict[str, Any]] = []

    for field in sorted(shot, key=str):
        if field in _SKIP_SCAN_KEYS:
            continue
        for field_path, text in _iter_strings(shot[field], field):
            field_hits: list[dict[str, Any]] = []
            for rule in rules:
                for match_start, match_end, matched in _matches(rule, text):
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
            applied_spans: list[tuple[int, int]] = []
            for hit in sorted(field_hits, key=lambda item: item["match_start"], reverse=True):
                span = (hit["match_start"], hit["match_end"])
                if any(span[0] < end and span[1] > start
                       for start, end in applied_spans):
                    continue  # overlapping hit: one replacement per span
                applied_spans.append(span)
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
