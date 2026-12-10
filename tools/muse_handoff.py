#!/usr/bin/env python3
"""Build a copy-ready Meta Muse agent handoff from normalized shot requests.

This creates instructions only. It does not access Muse, submit generation jobs,
upload local assets, or spend credits.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from tools.video_generation_router import validate_request, VideoRoutingError


class MuseHandoffError(RuntimeError):
    pass


def _fenced_block(content: str, language: str = "") -> str:
    """Choose a Markdown fence absent from content so canonical text stays byte-for-byte intact."""
    candidates = []
    for marker in (chr(96), "~"):
        runs = re.findall(re.escape(marker) + r"+", content)
        longest = max((len(run) for run in runs), default=0)
        candidates.append((max(3, longest + 1), marker))
    width, marker = min(candidates)
    fence = marker * width
    return f"{fence}{language}\n{content}\n{fence}"

def _safe_json(value: Any) -> str:
    # Prevent prompt/request text from terminating the surrounding Markdown fence.
    return json.dumps(value, ensure_ascii=False, indent=2).replace("```", "\\u0060\\u0060\\u0060")


def build_handoff(requests: list[dict[str, Any]]) -> str:
    if not isinstance(requests, list) or not requests:
        raise MuseHandoffError("input must contain a non-empty array of shot requests")
    seen: set[tuple[str, str]] = set()
    for index, request in enumerate(requests, start=1):
        try:
            validate_request(request)
        except (VideoRoutingError, TypeError) as exc:
            raise MuseHandoffError(f"request #{index} is invalid: {exc}") from exc
        if request.get("platform") != "muse":
            raise MuseHandoffError(f"request #{index} targets {request.get('platform')!r}, not Muse")
        key = (request["project_id"], request["shot_id"])
        if key in seen:
            raise MuseHandoffError(f"duplicate project_id/shot_id: {key[0]}::{key[1]}")
        seen.add(key)

    project_ids = {request["project_id"] for request in requests}
    if len(project_ids) != 1:
        raise MuseHandoffError("all requests in one Muse handoff must belong to the same project")
    project_id = next(iter(project_ids))

    lines = [
        "# Meta Muse Video Production Handoff",
        "",
        f"Project: {project_id}",
        f"Shot count: {len(requests)}",
        "",
        "## Instructions for Muse",
        "",
        "You are being given a production handoff prepared by an external video workflow.",
        "First inspect the capabilities actually available in this account and active VM.",
        "Determine whether video generation is available here. If this is a Confidential VM,",
        "do not attempt generation because Meta currently lists image/video generation as unavailable there.",
        "Do not assume the same restriction applies to a standard Secure VM.",
        "Account-level live evidence supplied by the user on 2026-12-10: a 10-second video generation succeeded while the weekly free allowance showed 100% used.",
        "The starting 999M Additional Tokens balance came from inviting friends, not a token purchase.",
        "The Additional Tokens display changed from 999M before to 997M after; the user reports no purchase, recharge, subscription, or cash payment.",
        "This verifies token-funded generation for that account and test only. Because the UI rounds to millions, exact debit and per-video price remain UNKNOWN.",
        "Do not infer a fixed token rate or assume that another duration/model has the same cost. Current balance and future availability must be checked live.",
        "Do not deny account-level video capability merely because no public video-generation API is listed.",
        "If video generation is unavailable now, report the exact current UI limitation and stop without spending credits.",
        "If it is available, report the model/feature and the controls actually visible before proceeding.",
        "Do not run a generation just to test access. Do not claim submission or completion until the UI confirms it.",
        "",
        "Inspect quota pools separately and report: weekly free video allowance used/remaining and exact reset date, time, and timezone;",
        "Additional Tokens balance; whether the current UI confirms video generation is available and displays any estimated token impact;",
        "and the exact estimated cost of each requested task. Treat the previous 999M-to-997M display change as rounded account-specific evidence, not a price quote.",
        "If the weekly allowance is exhausted and current video-generation availability or token impact is unknown, stop as BLOCKED_FOR_QUOTA.",
        "",
        "Before any action that may consume credits or incur payment, show the estimated cost/credit impact",
        "and ask the user for explicit approval. Do not make purchases, change account settings, or alter VM type.",
        "Never request or expose passwords, one-time codes, cookies, API keys, or session tokens.",
        "",
        "Preserve every canonical prompt verbatim. Do not summarize, shorten, translate, or silently rewrite it.",
        "Use the supplied reference assets only for their stated purpose. A local path is a locator, not proof",
        "that the file is accessible inside Muse; if an asset is unavailable, ask the user to upload it.",
        "Generate shots in the listed order. Do not merge separate shot IDs unless explicitly instructed.",
        "After each shot, report the actual result, any warnings, and the downloadable file location.",
        "",
        "## Capability preflight report",
        "",
        "Before generation, report:",
        "- Active environment: standard Secure VM or Confidential VM (or unknown).",
        "- Account-level live evidence (2026-12-10): 10-second generation succeeded with weekly free allowance at 100%; starting 999M Additional Tokens came from inviting friends; display changed 999M to 997M; user reports no purchase or cash payment.",
        "- Video generation visible and usable now: yes/no, with fresh UI evidence; historical success is not proof of current availability.",
        "- Weekly free video allowance: used/remaining, reset date/time/timezone.",
        "- Current Additional Tokens balance and any current UI estimate of token impact; exact prior debit remains UNKNOWN because the UI rounded to millions.",
        "- Available model/feature name and visible duration, aspect-ratio, resolution, and audio controls.",
        "- Whether output can be downloaded as a playable video file.",
        "- Exact estimated credit/cost impact for the requested task; if unavailable, say unknown and do not submit.",
        "",
    ]

    for number, request in enumerate(requests, start=1):
        digest = hashlib.sha256(
            json.dumps(request, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        prompt_digest = hashlib.sha256(request["prompt"].encode("utf-8")).hexdigest()
        lines.extend([
            f"## Shot {number}: {request['shot_id']}",
            "",
            f"- Project ID: {request['project_id']}",
            f"- Shot ID: {request['shot_id']}",
            f"- Request SHA-256: {digest}",
            f"- Canonical prompt UTF-8 SHA-256: {prompt_digest}",
            f"- Duration requested: {request.get('duration_seconds', 'not specified')} seconds",
            f"- Aspect ratio requested: {request.get('aspect_ratio', 'not specified')}",
            f"- Resolution requested: {request.get('resolution', 'use available default; report it')}",
            f"- Native audio requested: {request.get('generate_audio', 'not specified')}",
            "",
            "### Canonical prompt (preserve verbatim)",
            "",
            _fenced_block(request["prompt"], "text"),
            "",
            "### Reference assets",
            "",
        ])
        assets = []
        if request.get("first_frame_path"):
            assets.append({"kind": "first_frame", "path": request["first_frame_path"]})
        assets.extend(request.get("reference_assets", []))
        if assets:
            lines.append(_safe_json(assets))
            lines.extend([
                "",
                "Confirm each asset is accessible. If not, ask the user to upload it; do not substitute another image.",
                "",
            ])
        else:
            lines.extend(["No reference assets declared.", ""])
        if request.get("continuity_context"):
            lines.extend([
                "### Structured continuity and audio context",
                "",
                "~~~json",
                _safe_json(request["continuity_context"]),
                "~~~",
                "",
            ])
        if request.get("audio_cue_ids"):
            lines.extend([
                "Audio cue IDs: " + ", ".join(request["audio_cue_ids"]),
                "",
            ])
        lines.extend([
            "### Completion evidence required",
            "",
            "- Actual UI submission confirmation or explicit reason no submission occurred.",
            "- Actual task identifier if the UI provides one; otherwise state that none was shown.",
            "- Final downloadable media file and its filename.",
            "- Actual output duration, dimensions, frame rate, and audio stream presence if available.",
            "- Any deviation from the canonical prompt or requested settings.",
            "",
        ])

    lines.extend([
        "## Final handoff report",
        "",
        "For every shot, classify the outcome as one of: NOT STARTED, BLOCKED, SUBMITTED,",
        "GENERATED_AND_DOWNLOADED. Do not use GENERATED_AND_DOWNLOADED unless the actual media file",
        "has been downloaded. Do not invent task IDs, metadata, or file paths.",
        "",
        "This document is an agent handoff only. It is not an API submission, a generation receipt,",
        "or proof that Muse Video is enabled for this account.",
        "",
    ])
    return "\n".join(lines)


def compile_handoff(input_path: Path, output_path: Path) -> dict[str, Any]:
    if input_path.is_symlink() or not input_path.is_file():
        raise MuseHandoffError("input must be an existing regular file, not a symlink")
    if output_path.exists() or output_path.is_symlink():
        raise MuseHandoffError(f"output already exists or is a symlink: {output_path}")
    try:
        data = json.loads(input_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MuseHandoffError(f"cannot read request JSON: {type(exc).__name__}") from exc
    requests = [data] if isinstance(data, dict) else data
    markdown = build_handoff(requests)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix="muse-handoff-", suffix=".tmp", dir=output_path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(markdown)
        Path(temporary_name).replace(output_path)
    finally:
        Path(temporary_name).unlink(missing_ok=True)
    return {
        "status": "PASS",
        "project_id": requests[0]["project_id"],
        "shot_count": len(requests),
        "handoff_file": str(output_path),
        "muse_accessed": False,
        "generation_submitted": False,
        "credits_spent": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", required=True, type=Path, help="one request object or an array of Muse requests")
    parser.add_argument("--output", required=True, type=Path, help="new Markdown handoff file")
    args = parser.parse_args()
    try:
        result = compile_handoff(args.requests, args.output)
    except (OSError, ValueError, MuseHandoffError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
