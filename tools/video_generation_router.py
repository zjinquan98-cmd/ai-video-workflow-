#!/usr/bin/env python3
"""Route a normalized video-generation request to a supported adapter or manual handoff."""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "contracts" / "video-generation-request.schema.json"


class VideoRoutingError(RuntimeError):
    pass


def validate_request(request: dict[str, Any]) -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = list(Draft202012Validator(schema).iter_errors(request))
    if errors:
        raise VideoRoutingError("; ".join(
            f"{'/'.join(map(str, e.absolute_path)) or '/'}: {e.message}" for e in errors
        ))


def _safe_local_path(value: str, repo_root: Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        raise VideoRoutingError("reference paths must be repository-relative")
    resolved = (repo_root / path).resolve()
    if repo_root.resolve() not in resolved.parents or not resolved.is_file():
        raise VideoRoutingError(f"reference file is missing or escapes repository root: {value}")
    return resolved


def dispatch_request(
    request: dict[str, Any],
    output_path: Path,
    repo_root: Path = ROOT,
    *,
    allow_live_submit: bool = False,
) -> dict[str, Any]:
    validate_request(request)
    if output_path.exists():
        raise VideoRoutingError(f"output file already exists: {output_path}")
    platform = request["platform"]
    result: dict[str, Any]
    if platform == "jimeng_visual":
        from adapters.jimeng_visual import submit_video
        unsupported = {"duration_seconds", "resolution", "generate_audio"} & set(request)
        if unsupported:
            raise VideoRoutingError(
                "direct Jimeng adapter does not currently expose: " + ", ".join(sorted(unsupported))
            )
        if request.get("reference_assets"):
            raise VideoRoutingError("direct Jimeng adapter currently accepts only first_frame_path")
        if not allow_live_submit:
            raise VideoRoutingError("live provider submission is disabled; pass allow_live_submit=True only after confirming model access and cost")
        image_path = None
        if request.get("first_frame_path"):
            image_path = _safe_local_path(request["first_frame_path"], repo_root)
        result = submit_video(
            request["prompt"],
            aspect_ratio=request.get("aspect_ratio", "16:9"),
            seed=request.get("seed", -1),
            image_path=image_path,
            allow_live_submit=True,
        )
    elif platform == "volcengine_ark":
        from adapters.volcengine_video import submit_video
        if not allow_live_submit:
            raise VideoRoutingError("live provider submission is disabled; pass allow_live_submit=True only after confirming model access and cost")
        if request.get("first_frame_path") or request.get("reference_assets"):
            raise VideoRoutingError(
                "Ark adapter currently accepts text prompts only; reference asset upload is not implemented"
            )
        options = {}
        if "aspect_ratio" in request:
            options["ratio"] = request["aspect_ratio"]
        if "duration_seconds" in request:
            options["duration"] = request["duration_seconds"]
        if "resolution" in request:
            options["resolution"] = request["resolution"]
        if "generate_audio" in request:
            options["generate_audio"] = request["generate_audio"]
        if "seed" in request:
            options["seed"] = request["seed"]
        result = submit_video(request["prompt"], options or None, allow_live_submit=True)
    elif platform == "kling_api":
        from adapters.kling_video import submit_video
        if not allow_live_submit:
            raise VideoRoutingError("live provider submission is disabled; pass allow_live_submit=True only after confirming model access and cost")
        if request.get("reference_assets"):
            raise VideoRoutingError("Kling Omni reference assets are not yet implemented; only an optional first_frame_path is supported")
        if "seed" in request:
            raise VideoRoutingError("Kling 4.0 adapter does not currently expose a seed parameter")
        options = {}
        for source, target in (("aspect_ratio","aspect_ratio"),("duration_seconds","duration"),
                               ("resolution","resolution"),("generate_audio","generate_audio"),
                               ("dynamic_range","dynamic_range")):
            if source in request:
                options[target] = request[source]
        image_path = _safe_local_path(request["first_frame_path"], repo_root) if request.get("first_frame_path") else None
        result = submit_video(request["prompt"], options or None, first_frame_path=image_path,
                              allow_live_submit=True)
    else:
        # These routes package work for an external agent/runtime; they do not submit
        # a provider task and must never be reported as a completed generation.
        if platform == "muse":
            handoff_mode = "META_PERSONAL_AGENT"
            instructions = (
                "Give this task package to your Meta Muse personal agent at muse.ai. "
                "Ask Muse to use only its already-authorized browser/app workflow to create "
                "the requested video and to report any required approvals or UI limitations. "
                "Do not share passwords, cookies, session tokens, or one-time codes. "
                "After generation, record the actual downloadable media location and metadata. "
                "This handoff does not submit a provider API task or prove generation completion."
            )
        elif platform == "kling":
            handoff_mode = "KLING_WEB_APP"
            instructions = (
                "Use the user's already-authorized Kling website or app session to prepare and, "
                "only after the user confirms the live price/credit impact, submit this video request. "
                "Do not assume developer API access or use an API key. Before generation, report "
                "the selected model, duration, resolution, audio setting, and current displayed cost. "
                "Never purchase credits, top up, subscribe, or accept a paid action without separate "
                "explicit user approval. Upload local reference assets through the UI only when the "
                "user has supplied them. After generation, download the actual result and report its "
                "filename, task identifier if shown, and visible settings. This is a manual UI handoff; "
                "it does not submit an API task or prove generation completion."
            )
        else:
            handoff_mode = "LIBTV_AGENT_PLUGIN"
            instructions = (
                "Use the authorized LibTV agent plugin/runtime to submit this canonical prompt "
                "and the referenced assets. If the plugin is unavailable or unauthenticated, "
                "stop and report that limitation. Record the actual resulting media location "
                "and task metadata. This handoff does not prove submission or completion."
            )
        result = {
            "platform": platform,
            "provider_task_id": None,
            "status": "MANUAL_HANDOFF",
            "handoff_mode": handoff_mode,
            "canonical_prompt": request["prompt"],
            "request": request,
            "instructions": instructions,
        }

    record = {
        "schema_version": "1.0.0",
        "project_id": request["project_id"],
        "shot_id": request["shot_id"],
        "platform": platform,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "request_sha256": __import__("hashlib").sha256(
            json.dumps(request, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest(),
        "result": result,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix="video-task-", suffix=".tmp", dir=output_path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        Path(temp_name).replace(output_path)
    finally:
        if Path(temp_name).exists():
            Path(temp_name).unlink()
    return record


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--allow-live-submit", action="store_true", help="explicitly authorize a potentially billable provider submission")
    args = parser.parse_args()
    try:
        request = json.loads(args.request.read_text(encoding="utf-8"))
        record = dispatch_request(request, args.output, allow_live_submit=args.allow_live_submit)
    except (OSError, json.JSONDecodeError, VideoRoutingError, ValueError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(record, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
