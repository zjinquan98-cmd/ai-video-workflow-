"""Build a copy-ready Kling consumer-app handoff without submitting generation."""
from __future__ import annotations
import hashlib
import json
import re
from typing import Any
from tools.video_generation_router import validate_request, VideoRoutingError


class KlingHandoffError(RuntimeError):
    pass


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)


def _fenced_block(content: str, language: str = "") -> str:
    """Choose a Markdown fence that cannot be closed by content; preserve content verbatim."""
    candidates = []
    for marker in ("`", "~"):
        runs = re.findall(re.escape(marker) + r"+", content)
        longest = max((len(run) for run in runs), default=0)
        candidates.append((max(3, longest + 1), marker))
    width, marker = min(candidates)
    fence = marker * width
    return f"{fence}{language}\n{content}\n{fence}"


def build_handoff(requests: list[dict[str, Any]]) -> str:
    if not isinstance(requests, list) or not requests:
        raise KlingHandoffError("input must contain a non-empty array of shot requests")
    seen: set[tuple[str, str]] = set()
    for index, request in enumerate(requests, start=1):
        try:
            validate_request(request)
        except (VideoRoutingError, TypeError) as exc:
            raise KlingHandoffError(f"request #{index} is invalid: {exc}") from exc
        if request.get("platform") != "kling":
            raise KlingHandoffError(f"request #{index} targets {request.get('platform')!r}, not kling")
        key = (request["project_id"], request["shot_id"])
        if key in seen:
            raise KlingHandoffError(f"duplicate project_id/shot_id: {key[0]}::{key[1]}")
        seen.add(key)
    project_ids = {request["project_id"] for request in requests}
    if len(project_ids) != 1:
        raise KlingHandoffError("all requests in one Kling handoff must belong to the same project")
    project_id = next(iter(project_ids))
    lines = [
        "# Kling Video Production Handoff", "",
        f"Project: {project_id}", f"Shot count: {len(requests)}", "",
        "## Operator instructions", "",
        "Use the user's already-authorized Kling website or app session. This is a consumer-app handoff, not a developer API call.",
        "Before generating, report the exact model and controls currently visible: duration, aspect ratio, resolution, native audio, references, and displayed credit/cost impact.",
        "Do not infer that an API resource package or API key is available. Do not purchase credits, top up, subscribe, or accept a paid action without separate explicit user approval.",
        "If the UI does not show the expected model or settings, stop and report the discrepancy rather than silently substituting a model or changing the prompt.",
        "Preserve each canonical prompt verbatim. Generate separate shot IDs in the listed order; do not merge shots unless explicitly requested.",
        "Local paths below are locators, not proof that Kling can access them. Upload the exact user-supplied references through the UI; if unavailable, stop and ask for the asset.",
        "After each generation, download the actual output and report its filename, task ID if shown, selected model/settings, visible credit impact, and any deviations.",
        "Never request passwords, cookies, one-time codes, or session tokens.", "",
        "## Capability and cost preflight", "",
        "- Confirm whether the account currently exposes Kling 4.0, Kling 4.0 Flash, or another model.",
        "- Confirm the exact available duration, aspect ratio, resolution, and audio controls for the selected model.",
        "- Confirm the current displayed credit/cost impact before submission; if unknown, do not submit.",
        "- Confirm reference images/videos are accessible in the UI and identify their intended roles.",
        "- Confirm the result can be downloaded as a playable video file.", ""
    ]
    for number, request in enumerate(requests, start=1):
        digest = hashlib.sha256(json.dumps(request, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        prompt_digest = hashlib.sha256(request["prompt"].encode("utf-8")).hexdigest()
        lines.extend([
            f"## Shot {number}: {request['shot_id']}", "",
            f"- Shot ID: {request['shot_id']}", f"- Request SHA-256: {digest}",
            f"- Canonical prompt UTF-8 SHA-256: {prompt_digest}",
            f"- Requested duration: {request.get('duration_seconds', 'not specified')} seconds",
            f"- Requested aspect ratio: {request.get('aspect_ratio', 'not specified')}",
            f"- Requested resolution: {request.get('resolution', 'use available default; report it')}",
            f"- Native audio requested: {request.get('generate_audio', 'not specified')}", "",
            "### Canonical prompt — preserve verbatim", "",
            _fenced_block(request["prompt"], "text"), "",
            "### Reference assets", ""
        ])
        assets = []
        if request.get("first_frame_path"):
            assets.append({"kind": "first_frame", "path": request["first_frame_path"]})
        assets.extend(request.get("reference_assets", []))
        lines.extend([_json(assets) if assets else "No reference assets declared.", ""])
        if request.get("continuity_context"):
            lines.extend(["### Continuity and audio context", "",
                          _fenced_block(_json(request["continuity_context"]), "json"), ""])
        if request.get("audio_cue_ids"):
            lines.extend(["Audio cue IDs: " + ", ".join(request["audio_cue_ids"]), ""])
        lines.extend(["### Completion evidence", "",
                      "- Actual downloaded video filename and location.",
                      "- Actual duration, dimensions, frame rate, and audio-stream presence if measured.",
                      "- UI-selected model/settings and displayed credit impact.",
                      "- Any prompt/settings deviations or generation warnings.", ""])
    lines.extend(["## Final handoff report", "",
                  "Report generated, blocked, and failed shots separately. Do not claim API submission or completion from a prepared handoff.", ""])
    return "\n".join(lines)
