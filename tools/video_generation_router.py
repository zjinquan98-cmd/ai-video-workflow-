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

CAPABILITY_CONTRACT_PATH = ROOT / "contracts" / "provider-capabilities.json"
CAPABILITY_CONTRACT = json.loads(CAPABILITY_CONTRACT_PATH.read_text(encoding="utf-8"))
PROVIDER_CAPABILITIES = CAPABILITY_CONTRACT["routes"]

_REQUEST_CAPABILITY_FIELDS = {
    "duration_seconds": "duration",
    "aspect_ratio": "aspect_ratio",
    "resolution": "resolution",
    "generate_audio": "native_audio",
    "first_frame_path": "first_frame",
    "seed": "seed",
    "dynamic_range": "dynamic_range",
}
_ASSET_CAPABILITIES = {
    "first_frame": "first_frame",
    "reference_image": "reference_images",
    "reference_video": "reference_video",
    "audio": "native_audio",
}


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


def validate_provider_capabilities(request: dict[str, Any]) -> None:
    platform = request.get("platform")
    spec = PROVIDER_CAPABILITIES.get(platform)
    if spec is None:
        raise VideoRoutingError(f"no provider capability contract is registered for platform: {platform}")
    controls = spec["controls"]
    for field, capability in _REQUEST_CAPABILITY_FIELDS.items():
        if field in request and capability not in controls:
            raise VideoRoutingError(f"{platform} has no declared capability for {field}; refusing silent omission")
        if field in request and controls.get(capability) == "unsupported":
            raise VideoRoutingError(f"{platform} does not currently expose {field} (capability contract: {capability}=unsupported)")
    for asset in request.get("reference_assets", []):
        capability = _ASSET_CAPABILITIES.get(asset.get("kind"))
        if capability is None:
            raise VideoRoutingError(f"unknown reference asset kind: {asset.get('kind')}")
        if capability not in controls or controls.get(capability) == "unsupported":
            raise VideoRoutingError(f"{platform} does not currently support reference asset kind: {asset.get('kind')}")
    if platform == "kling_api":
        has_first_frame = bool(request.get("first_frame_path")) or any(
            asset.get("kind") == "first_frame"
            for asset in request.get("reference_assets", [])
        )
        if has_first_frame and "aspect_ratio" in request:
            raise VideoRoutingError(
                "Kling image-to-video derives aspect ratio from the first frame; "
                "remove aspect_ratio when supplying a first-frame image"
            )
    if spec["mode"] == "guarded_api":
        unknown = sorted(
            name for name, status in controls.items()
            if status == "unknown" and name in {
                "duration", "aspect_ratio", "resolution", "native_audio",
                "first_frame", "reference_images", "reference_video"
            }
        )
        if unknown:
            raise VideoRoutingError(
                f"{platform} requires live capability preflight for: " + ", ".join(unknown)
            )


def _safe_local_path(value: str, repo_root: Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        raise VideoRoutingError("reference paths must be repository-relative")
    candidate = repo_root / path
    if candidate.is_symlink():
        raise VideoRoutingError(f"reference file must not be a symbolic link: {value}")
    resolved = candidate.resolve()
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
    validate_provider_capabilities(request)
    if output_path.exists():
        raise VideoRoutingError(f"output file already exists: {output_path}")
    platform = request["platform"]
    if platform in {"jimeng_visual", "volcengine_ark", "kling_api"}:
        if request.get("continuity_context"):
            raise VideoRoutingError(
                f"{platform} direct adapter does not compile structured continuity_context into the provider prompt; encode it explicitly in prompt or use a manual handoff route"
            )
        if request.get("audio_cue_ids"):
            raise VideoRoutingError(
                f"{platform} direct adapter does not resolve audio_cue_ids into provider audio assets; encode audio requirements in prompt or use a manual handoff route"
            )
    result: dict[str, Any]
    if platform == "jimeng_visual":
        from adapters.jimeng_visual import submit_video
        unsupported = {"duration_seconds", "resolution", "generate_audio"} & set(request)
        if unsupported:
            raise VideoRoutingError(
                "direct Jimeng adapter does not currently expose: " + ", ".join(sorted(unsupported))
            )
        jimeng_assets = request.get("reference_assets", [])
        unsupported_jimeng_assets = [asset for asset in jimeng_assets if asset.get("kind") != "first_frame"]
        if unsupported_jimeng_assets:
            raise VideoRoutingError("direct Jimeng adapter accepts only one first_frame reference asset")
        if len(jimeng_assets) > 1:
            raise VideoRoutingError("direct Jimeng adapter accepts only one first-frame image")
        if request.get("first_frame_path") and jimeng_assets:
            raise VideoRoutingError("provide Jimeng first frame using either first_frame_path or one first_frame reference asset, not both")
        if not allow_live_submit:
            raise VideoRoutingError("live provider submission is disabled; pass allow_live_submit=True only after confirming model access and cost")
        image_path = None
        first_frame_asset = jimeng_assets[0] if jimeng_assets else None
        image_locator = request.get("first_frame_path") or (first_frame_asset or {}).get("path")
        if image_locator:
            image_path = _safe_local_path(image_locator, repo_root)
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
        kling_assets = request.get("reference_assets", [])
        unsupported_kling_assets = [asset for asset in kling_assets if asset.get("kind") != "first_frame"]
        if unsupported_kling_assets:
            raise VideoRoutingError("Kling Omni reference assets are not yet implemented; only first_frame is supported")
        if len([asset for asset in kling_assets if asset.get("kind") == "first_frame"]) > 1:
            raise VideoRoutingError("Kling accepts only one first-frame image")
        if "seed" in request:
            raise VideoRoutingError("Kling 4.0 adapter does not currently expose a seed parameter")
        options = {}
        for source, target in (("aspect_ratio","aspect_ratio"),("duration_seconds","duration"),
                               ("resolution","resolution"),("generate_audio","generate_audio"),
                               ("dynamic_range","dynamic_range")):
            if source in request:
                options[target] = request[source]
        first_frame_asset = next((asset for asset in kling_assets if asset.get("kind") == "first_frame"), None)
        if request.get("first_frame_path") and first_frame_asset:
            raise VideoRoutingError("provide the Kling first frame using either first_frame_path or one first_frame reference asset, not both")
        first_frame_locator = request.get("first_frame_path") or (first_frame_asset or {}).get("path")
        image_path = _safe_local_path(first_frame_locator, repo_root) if first_frame_locator else None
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
        "canonical_request": request,
        "provider_capability_contract": {
            "schema_version": CAPABILITY_CONTRACT["schema_version"],
            "sha256": __import__("hashlib").sha256(CAPABILITY_CONTRACT_PATH.read_bytes()).hexdigest(),
        },
        "project_id": request["project_id"],
        "shot_id": request["shot_id"],
        "platform": platform,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "request_sha256": __import__("hashlib").sha256(
            json.dumps(request, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest(),
        "canonical_prompt_sha256": __import__("hashlib").sha256(
            request["prompt"].encode("utf-8")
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
