#!/usr/bin/env python3
"""Build a copy-ready LibTV Agent Plugin handoff; never submits a generation job."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from tools.video_generation_router import validate_request, VideoRoutingError


class LibTVHandoffError(RuntimeError):
    pass


def _safe_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2).replace("```", "\\u0060\\u0060\\u0060")


def build_handoff(requests: list[dict[str, Any]]) -> str:
    if not isinstance(requests, list) or not requests:
        raise LibTVHandoffError("input must contain a non-empty array of shot requests")
    seen: set[tuple[str, str]] = set()
    for index, request in enumerate(requests, start=1):
        try:
            validate_request(request)
        except (VideoRoutingError, TypeError) as exc:
            raise LibTVHandoffError(f"request #{index} is invalid: {exc}") from exc
        if request.get("platform") != "libtv":
            raise LibTVHandoffError(f"request #{index} targets {request.get('platform')!r}, not libtv")
        key = (request["project_id"], request["shot_id"])
        if key in seen:
            raise LibTVHandoffError(f"duplicate project_id/shot_id: {key[0]}::{key[1]}")
        seen.add(key)

    projects = {request["project_id"] for request in requests}
    if len(projects) != 1:
        raise LibTVHandoffError("all requests in one LibTV handoff must belong to the same project")

    lines = [
        "# LibTV Agent Plugin Video Production Handoff",
        "",
        f"Project: {next(iter(projects))}",
        f"Shot count: {len(requests)}",
        "",
        "## Mandatory plugin and account preflight",
        "",
        "Before doing any generation work, verify all of the following in the active authorized agent runtime:",
        "- The official LibTV Agent Plugin (marketplace package libtv@libtv) is installed and enabled.",
        "- The plugin's own authorization flow reports the intended LibTV account as connected.",
        "- A harmless capability/status operation succeeds; do not infer connectivity from installation alone.",
        "- The plugin exposes a video-generation action for this account and selected model.",
        "- Actual visible controls/limits for duration, aspect ratio, resolution, reference images/video, and audio.",
        "- The output can be retrieved as a playable downloadable video file.",
        "- Estimated credit/cost impact for each shot, and whether explicit approval is required.",
        "",
        "If the plugin is missing, disconnected, unsupported, or ambiguous, stop and report the exact blocker.",
        "Do not use private endpoints, browser-cookie extraction, password collection, or undocumented API emulation.",
        "Do not install additional plugins, change account settings, purchase credits, or submit paid jobs without",
        "the user's explicit authorization. Before any credit-consuming action, show the estimated cost and wait",
        "for explicit approval. Never claim submission or completion without actual plugin/UI evidence.",
        "",
        "Preserve each canonical prompt verbatim. Do not summarize, translate, shorten, or silently rewrite it.",
        "Generate shots in listed order. Do not merge shot IDs. If a reference locator is inaccessible, ask the",
        "user to upload that exact asset; never substitute another image or video.",
        "",
        "## Capability preflight report",
        "",
        "Return the plugin version/status, connected-account confirmation (no private account identifiers),",
        "available video model, supported controls, reference input modes, output/download method, and estimated",
        "credit impact. Mark unknown fields UNKNOWN rather than guessing.",
        "",
    ]

    for number, request in enumerate(requests, start=1):
        digest = hashlib.sha256(
            json.dumps(request, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()
        lines.extend([
            f"## Shot {number}: {request['shot_id']}",
            "",
            f"- Project ID: {request['project_id']}",
            f"- Shot ID: {request['shot_id']}",
            f"- Request SHA-256: {digest}",
            f"- Duration requested: {request.get('duration_seconds', 'not specified')} seconds",
            f"- Aspect ratio requested: {request.get('aspect_ratio', 'not specified')}",
            f"- Resolution requested: {request.get('resolution', 'not specified')}",
            f"- Native audio requested: {request.get('generate_audio', 'not specified')}",
            "",
            "### Canonical prompt (preserve verbatim)",
            "",
            "~~~text",
            request["prompt"].replace("~~~", "~ ~ ~"),
            "~~~",
            "",
            "### Reference assets",
            "",
        ])
        assets = []
        if request.get("first_frame_path"):
            assets.append({"kind": "first_frame", "path": request["first_frame_path"]})
        assets.extend(request.get("reference_assets", []))
        lines.extend([_safe_json(assets) if assets else "No reference assets declared.", ""])
        if assets:
            lines.extend([
                "Confirm every asset is actually accessible in the plugin runtime. If not, stop and ask",
                "the user to upload the exact asset; a local path alone is not proof of access.",
                "",
            ])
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
            lines.extend(["Audio cue IDs: " + ", ".join(request["audio_cue_ids"]), ""])
        lines.extend([
            "### Required completion evidence",
            "",
            "- Actual plugin action/result confirmation and timestamp.",
            "- Actual provider task ID if supplied; otherwise explicitly state none was supplied.",
            "- Final downloadable media file and filename.",
            "- Actual duration, dimensions, frame rate, and audio-stream presence where measurable.",
            "- Model/version and any deviations from canonical prompt or requested settings.",
            "- Per-shot credit impact if shown by the platform.",
            "",
        ])

    lines.extend([
        "## Final handoff report",
        "",
        "Classify each shot as NOT_STARTED, BLOCKED, SUBMITTED, or GENERATED_AND_DOWNLOADED.",
        "Use GENERATED_AND_DOWNLOADED only after the actual media file is retrieved.",
        "Never invent task IDs, costs, metadata, or file paths.",
        "",
        "This document is an instruction package only. It does not install or authorize the plugin,",
        "access LibTV, submit generation, spend credits, or prove that the account supports video generation.",
        "",
    ])
    return "\n".join(lines)


def compile_handoff(input_path: Path, output_path: Path) -> dict[str, Any]:
    if input_path.is_symlink() or not input_path.is_file():
        raise LibTVHandoffError("input must be an existing regular file, not a symlink")
    if output_path.exists() or output_path.is_symlink():
        raise LibTVHandoffError(f"output already exists or is a symlink: {output_path}")
    try:
        data = json.loads(input_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise LibTVHandoffError(f"cannot read request JSON: {type(exc).__name__}") from exc
    requests = [data] if isinstance(data, dict) else data
    markdown = build_handoff(requests)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix="libtv-handoff-", suffix=".tmp", dir=output_path.parent)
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
        "plugin_accessed": False,
        "generation_submitted": False,
        "credits_spent": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", required=True, type=Path, help="one request object or an array of LibTV requests")
    parser.add_argument("--output", required=True, type=Path, help="new Markdown handoff file")
    args = parser.parse_args()
    try:
        result = compile_handoff(args.requests, args.output)
    except (OSError, ValueError, LibTVHandoffError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
