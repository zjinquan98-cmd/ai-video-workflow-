"""Infinite-canvas governance: grouping, versions, anchors, states, order."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

STATES = ("pending_confirm", "flagged_hold", "approved", "retry_needed")

# Legal transitions.  Guards are enforced in transition().
TRANSITIONS = {
    "pending_confirm": {"approved", "flagged_hold", "retry_needed"},
    "flagged_hold": {"pending_confirm", "retry_needed"},
    "approved": {"pending_confirm", "retry_needed"},
    "retry_needed": {"pending_confirm", "flagged_hold"},
}


def transition(node: dict[str, Any], to_state: str,
               evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    evidence = evidence or {}
    current = node.get("status", "pending_confirm")
    if current not in STATES:
        raise ValueError(f"unknown node state: {current}")
    if to_state not in STATES:
        raise ValueError(f"unknown target state: {to_state}")
    if to_state == current:
        return deepcopy(node)
    if to_state not in TRANSITIONS[current]:
        raise ValueError(f"illegal state transition: {current} -> {to_state}")
    if current == "flagged_hold" and to_state == "pending_confirm":
        if not (evidence.get("rewrite_completed") is True
                and evidence.get("reaudit_passed") is True):
            raise ValueError(
                "flagged_hold may only leave after rewrite and re-audit"
            )
    if current == "approved" and evidence.get("modified") is not True:
        raise ValueError("approved node may only change state after modification")
    updated = deepcopy(node)
    updated["status"] = to_state
    if current == "approved":
        updated["confirmation_hash"] = None
        updated["confirmation_invalidated"] = True
    history = list(updated.get("state_history") or [])
    history.append({"from": current, "to": to_state,
                    "evidence": {k: v is True for k, v in evidence.items()}})
    updated["state_history"] = history
    return updated


def promote_candidate(node: dict[str, Any], new_candidate: Any,
                      version_id: str) -> dict[str, Any]:
    """Move active candidate to history; never overwrite/lose old versions."""
    if not isinstance(version_id, str) or not version_id.strip() \
            or len(version_id) > 128:
        raise ValueError("candidate version_id must be a non-empty string")
    updated = deepcopy(node)
    history = list(updated.get("history_versions") or [])
    old_id = updated.get("active_version_id") or "v1"
    if any(entry.get("version_id") == version_id for entry in history) \
            or version_id == old_id:
        raise ValueError(f"duplicate candidate version_id: {version_id}")
    history.append({
        "version_id": old_id,
        "candidate": deepcopy(updated.get("active_candidate", {})),
        "status": updated.get("status", "pending_confirm"),
    })
    updated["history_versions"] = history
    updated["active_candidate"] = deepcopy(new_candidate)
    updated["active_version_id"] = version_id
    if updated.get("status") == "approved":
        updated = transition(updated, "pending_confirm", {"modified": True})
    return updated


_MODIFY_FORBIDDEN = {"status", "shot_id", "storyboard_order",
                     "confirmation_hash", "state_history"}


def modify_node(node: dict[str, Any], changes: dict[str, Any],
                *, invalid: bool = False) -> dict[str, Any]:
    if not isinstance(changes, dict):
        raise ValueError("node changes must be an object")
    forbidden = sorted(set(changes) & _MODIFY_FORBIDDEN)
    if forbidden:
        raise ValueError(
            "modify_node cannot change guarded fields directly: "
            + ", ".join(forbidden)
            + " (use transition() with evidence for state changes)")
    updated = deepcopy(node)
    updated.update(deepcopy(changes))
    if node.get("status") == "approved":
        updated = transition(
            updated,
            "retry_needed" if invalid else "pending_confirm",
            {"modified": True},
        )
    return updated


def group_path(node: dict[str, Any]) -> list[str]:
    return [
        str(node.get("episode_id", "EP-001")),
        str(node.get("scene_id", "SC-001")),
        str(node.get("shot_group_id", "SG-001")),
    ]


def build_group_tree(nodes: list[dict[str, Any]]) -> dict[str, Any]:
    tree: dict[str, Any] = {}
    for node in sorted(nodes, key=lambda n: n["storyboard_order"]):
        episode, scene, group = group_path(node)
        groups = tree.setdefault(episode, {}).setdefault(scene, {})
        bucket = groups.setdefault(group, {"node_ids": [], "orders": []})
        bucket["node_ids"].append(str(node["shot_id"]))
        bucket["orders"].append(node["storyboard_order"])
    return tree


def default_view_state(nodes, focus_group_id=None, focus_node_id=None):
    """Only the focus shot group starts expanded; focus is preserved."""
    ordered = sorted(nodes, key=lambda n: n["storyboard_order"])
    if focus_node_id:
        focus = next((n for n in ordered if str(n["shot_id"]) == str(focus_node_id)), None)
        if focus is None:
            raise ValueError(f"unknown focus node: {focus_node_id}")
        focus_group_id = str(focus.get("shot_group_id", "SG-001"))
    if not focus_group_id and ordered:
        focus_group_id = str(ordered[0].get("shot_group_id", "SG-001"))
    if focus_group_id and ordered and focus_group_id not in {
            str(n.get("shot_group_id", "SG-001")) for n in ordered}:
        raise ValueError(f"unknown focus shot group: {focus_group_id}")
    expanded, collapsed = [], []
    seen = []
    for node in ordered:
        group = str(node.get("shot_group_id", "SG-001"))
        if group not in seen:
            seen.append(group)
            (expanded if group == focus_group_id else collapsed).append(group)
    return {
        "focus_group_id": focus_group_id,
        "focus_node_id": focus_node_id,
        "expanded_groups": expanded,
        "collapsed_groups": collapsed,
        "collapsed_approved_node_ids": [],
    }


def collapse_approved(nodes, view):
    """One-click collapse of approved nodes, keeping expansion and focus."""
    updated = deepcopy(view)
    updated["collapsed_approved_node_ids"] = [
        str(n["shot_id"]) for n in nodes if n.get("status") == "approved"
    ]
    return updated


def _anchor_definitions(source, nodes):
    definitions: dict[str, dict[str, Any]] = {}
    issues: list[dict[str, Any]] = []

    def define(anchor_id, anchor_type, episode_id, shared=False, depends_on=None):
        if not anchor_id:
            return
        anchor_id = str(anchor_id)
        existing = definitions.get(anchor_id)
        record = {
            "anchor_id": anchor_id, "type": anchor_type,
            "episode_id": episode_id, "shared": bool(shared),
            "depends_on": list(depends_on or []),
        }
        if existing:
            if existing["type"] != anchor_type:
                issues.append({
                    "code": "ANCHOR_TYPE_CONFLICT", "anchor_id": anchor_id,
                    "message": f"anchor used as {existing['type']} and {anchor_type}",
                })
            existing["shared"] = existing["shared"] or record["shared"]
            for dep in record["depends_on"]:
                if dep not in existing["depends_on"]:
                    existing["depends_on"].append(dep)
            return
        definitions[anchor_id] = record

    for anchor in (source or {}).get("anchors") or []:
        if not isinstance(anchor, dict):
            issues.append({"code": "ANCHOR_INVALID",
                           "message": "anchor definition must be an object"})
            continue
        depends = anchor.get("depends_on") or []
        if not isinstance(depends, list) or any(
                not isinstance(d, str) or not d for d in depends):
            issues.append({"code": "ANCHOR_INVALID",
                           "anchor_id": str(anchor.get("anchor_id")),
                           "message": "anchor depends_on must be a list of ids"})
            depends = []
        define(anchor.get("anchor_id"), anchor.get("type", "asset"),
               anchor.get("episode_id"), anchor.get("shared"), depends)
    for node in nodes:
        episode = str(node.get("episode_id", "EP-001"))
        for anchor_id in node.get("character_anchor_ids") or []:
            define(anchor_id, "character", episode, shared=True)
        define(node.get("scene_anchor_id"), "scene", episode, shared=True)
        define(node.get("keyframe_anchor_id"), "keyframe", episode)
    return definitions, issues


def validate_anchors(source, nodes):
    definitions, issues = _anchor_definitions(source, nodes)
    for node in nodes:
        episode = str(node.get("episode_id", "EP-001"))
        for ref in node.get("anchor_refs") or []:
            if not isinstance(ref, dict) or not ref.get("anchor_id"):
                issues.append({
                    "code": "ANCHOR_INVALID_REFERENCE",
                    "node_id": str(node["shot_id"]),
                    "message": "anchor reference must be an object with anchor_id",
                })
                continue
            anchor_id = str(ref.get("anchor_id", ""))
            target = definitions.get(anchor_id)
            if target is None:
                issues.append({
                    "code": "ANCHOR_ORPHAN_REFERENCE",
                    "node_id": str(node["shot_id"]), "anchor_id": anchor_id,
                    "message": "referenced anchor is not defined",
                })
                continue
            if target["episode_id"] and target["episode_id"] != episode \
                    and not target["shared"]:
                issues.append({
                    "code": "ANCHOR_CROSS_EPISODE",
                    "node_id": str(node["shot_id"]), "anchor_id": anchor_id,
                    "message": "cross-episode anchor reference is not shared",
                })
    # Cycle detection over depends_on.
    visiting, done = set(), set()

    def visit(anchor_id, trail, depth=0):
        if anchor_id in done:
            return
        if anchor_id in visiting:
            issues.append({
                "code": "ANCHOR_CYCLE", "anchor_id": anchor_id,
                "message": "anchor dependency cycle: " + " -> ".join(trail + [anchor_id]),
            })
            return
        if depth > 1000:
            issues.append({"code": "ANCHOR_CHAIN_TOO_DEEP",
                           "anchor_id": anchor_id,
                           "message": "anchor dependency chain too deep"})
            return
        visiting.add(anchor_id)
        for dep in definitions.get(anchor_id, {}).get("depends_on", []):
            if dep not in definitions:
                issues.append({
                    "code": "ANCHOR_ORPHAN_REFERENCE", "anchor_id": dep,
                    "message": f"anchor {anchor_id} depends on undefined anchor",
                })
            else:
                visit(dep, trail + [anchor_id], depth + 1)
        visiting.discard(anchor_id)
        done.add(anchor_id)

    for anchor_id in list(definitions):
        visit(anchor_id, [])
    return {
        "status": "FAIL" if issues else "PASS",
        "definitions": [definitions[k] for k in sorted(definitions)],
        "issues": issues,
    }


def validate_order(nodes):
    issues = []
    ordered = sorted(nodes, key=lambda n: n["storyboard_order"])
    orders = [n["storyboard_order"] for n in ordered]
    if len(orders) != len(set(orders)):
        issues.append({"code": "ORDER_DUPLICATE", "message": "duplicate storyboard_order"})
    if orders:
        order_set = set(orders)
        span = max(orders) - min(orders) + 1
        if span > max(10000, len(orders) * 4):
            issues.append({
                "code": "ORDER_GAP", "missing_count": span - len(order_set),
                "message": f"storyboard_order span {span} is implausibly "
                           f"large for {len(orders)} nodes",
            })
            missing = []
        else:
            missing = [o for o in range(min(orders), max(orders) + 1)
                       if o not in order_set]
        if missing:
            issues.append({
                "code": "ORDER_GAP", "missing": missing,
                "message": f"storyboard_order gaps: {missing}",
            })
    # A shot group must be contiguous; interleaving is a cross-group conflict.
    seen_groups, previous = set(), None
    for node in ordered:
        group = str(node.get("shot_group_id", "SG-001"))
        if group != previous:
            if group in seen_groups:
                issues.append({
                    "code": "ORDER_CROSS_GROUP_CONFLICT",
                    "shot_group_id": group,
                    "node_id": str(node["shot_id"]),
                    "message": "shot group nodes are not contiguous in storyboard order",
                })
            seen_groups.add(group)
            previous = group
    return {"status": "FAIL" if issues else "PASS", "issues": issues}


def validate_canvas(source, nodes, focus_group_id=None, focus_node_id=None):
    anchors = validate_anchors(source, nodes)
    order = validate_order(nodes)
    state_issues = [
        {"code": "STATE_INVALID", "node_id": str(n["shot_id"]),
         "message": f"invalid node state: {n.get('status')}"}
        for n in nodes if n.get("status") not in STATES
    ]
    issues = anchors["issues"] + order["issues"] + state_issues
    view = default_view_state(nodes, focus_group_id, focus_node_id)
    return {
        "status": "FAIL" if issues else "PASS",
        "group_by": ["episode_id", "scene_id", "shot_group_id"],
        "group_tree": build_group_tree(nodes),
        "view_state": view,
        "active_candidate_field": "active_candidate",
        "history_field": "history_versions",
        "sort_by": "storyboard_order",
        "allowed_states": sorted(STATES),
        "transitions": {k: sorted(v) for k, v in TRANSITIONS.items()},
        "anchors": anchors,
        "order_validation": order,
        "issues": issues,
    }


def validate_queue(nodes, jobs):
    """Phase B queue must mirror nodes: same ids, order, dispatchable states."""
    issues = []
    node_ids = [str(n["shot_id"]) for n in sorted(nodes, key=lambda n: n["storyboard_order"])]
    job_ids = [str(j["shot_id"]) for j in jobs]
    if node_ids != job_ids:
        issues.append({
            "code": "QUEUE_NODE_MISMATCH",
            "message": f"queue {job_ids} does not match nodes {node_ids}",
        })
    if len(job_ids) != len(set(job_ids)):
        issues.append({"code": "QUEUE_DUPLICATE_JOB",
                       "message": "duplicate job shot_id in queue"})
    by_id = {str(n["shot_id"]): n for n in nodes}
    for job in jobs:
        if job.get("provider_submission") is not False:
            issues.append({
                "code": "QUEUE_PROVIDER_SUBMISSION",
                "node_id": str(job.get("shot_id")),
                "message": "local queue jobs must keep provider_submission=false",
            })
        if job.get("execution") != "LOCAL_QUEUE_ONLY":
            issues.append({
                "code": "QUEUE_EXECUTION_MODE",
                "node_id": str(job.get("shot_id")),
                "message": "local queue jobs must be LOCAL_QUEUE_ONLY",
            })
        node = by_id.get(str(job["shot_id"]))
        if node is None:
            continue
        if job.get("status") not in STATES:
            issues.append({
                "code": "QUEUE_STATE_INVALID", "node_id": str(job["shot_id"]),
                "message": f"invalid queue status: {job.get('status')}",
            })
        if node.get("status") in ("flagged_hold", "retry_needed") \
                and job.get("status") == "approved":
            issues.append({
                "code": "QUEUE_STATE_INCONSISTENT", "node_id": str(job["shot_id"]),
                "message": f"{node['status']} node cannot have an approved job",
            })
        if job.get("storyboard_order") != node.get("storyboard_order"):
            issues.append({
                "code": "QUEUE_ORDER_MISMATCH", "node_id": str(job["shot_id"]),
                "message": "queue storyboard_order differs from node",
            })
    return {"status": "FAIL" if issues else "PASS", "issues": issues}
