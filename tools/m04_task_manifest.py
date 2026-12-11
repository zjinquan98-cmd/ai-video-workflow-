#!/usr/bin/env python3
"""Build a non-submitting Kling 4.0 API task manifest from validated M04 outputs."""
from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import urlparse

API_BASE = "https://api-singapore.klingai.com"
DURATION_RANGE = range(3, 31)
RESOLUTIONS = {"720p", "1080p", "4k"}
DYNAMIC_RANGES = {"sdr", "hdr"}
ASPECT_RATIOS = {"21:9", "16:9", "9:16", "1:1", "4:3", "3:4", "adaptive"}


def build_kling_task_manifest(
    compiled_package: Mapping[str, Any],
    compatibility_report: Mapping[str, Any],
    *,
    shot_id: str,
    settings: Mapping[str, Any],
    first_frame_url: str | None = None,
) -> dict[str, Any]:
    """Build a reviewable request draft; never authenticates or submits it."""
    target = compiled_package.get("target", {})
    route = compatibility_report.get("target_route", {})
    if target.get("interface") != "developer_api":
        raise ValueError("Kling API task manifest requires developer_api; consumer UI tasks are not API payloads")
    if any(target.get(k) != route.get(k) for k in ("provider", "model_id", "interface", "model_version", "model_version_status")):
        raise ValueError("compiled package and compatibility report route must match exactly")
    if "kling" not in str(target.get("provider", "")).lower():
        raise ValueError("only the verified Kling provider route is supported")
    model = f"{target.get('model_id', '')} {target.get('model_version', '')}".lower()
    if "kling" not in model or "4.0" not in model or "flash" in model:
        raise ValueError("task manifest currently supports Kling 4.0 non-Flash only")
    if target.get("model_version_status") != "verified":
        raise ValueError("a verified named Kling 4.0 model version is required")
    if compiled_package.get("compiler", {}).get("status") != "COMPILED":
        raise ValueError("input package must be produced by the validated M04 prompt compiler")
    if compiled_package.get("compiler", {}).get("provider_submission") != "NOT_RUN":
        raise ValueError("unexpected compiler submission state")

    shots = [s for s in compiled_package.get("shots", []) if s.get("shot_id") == shot_id]
    if len(shots) != 1:
        raise ValueError(f"shot_id {shot_id!r} must identify exactly one compiled shot")
    shot = shots[0]
    mode = shot.get("generation_mode", compiled_package.get("generation_mode"))
    if mode not in {"text_to_video", "image_to_video"}:
        raise ValueError(f"mode {mode!r} is not yet supported by this task manifest builder")
    required_capability = mode
    evidence = [
        item for item in compatibility_report.get("requirements", [])
        if item.get("capability") == required_capability
    ]
    if not any(item.get("status") == "SUPPORTED" and item.get("evidence_status") == "verified" for item in evidence):
        raise ValueError(f"{required_capability} must be verified SUPPORTED in the compatibility report")

    if not isinstance(settings, Mapping):
        raise ValueError("settings must be an explicit object")
    duration = settings.get("duration")
    resolution = settings.get("resolution")
    if isinstance(duration, bool) or not isinstance(duration, int) or duration not in DURATION_RANGE:
        raise ValueError("duration must be an explicit integer from 3 through 30 seconds")
    if resolution not in RESOLUTIONS:
        raise ValueError("resolution must be explicitly selected from 720p, 1080p, or 4k")
    dynamic_range = settings.get("dynamic_range")
    if dynamic_range is not None and dynamic_range not in DYNAMIC_RANGES:
        raise ValueError("dynamic_range must be sdr or hdr")
    if dynamic_range == "hdr" and resolution == "720p":
        raise ValueError("Kling 4.0 HDR is supported only at 1080p or 4k")

    provider_settings: dict[str, Any] = {"duration": duration, "resolution": resolution}
    if dynamic_range is not None:
        provider_settings["dynamic_range"] = dynamic_range

    if mode == "text_to_video":
        if first_frame_url is not None:
            raise ValueError("text_to_video does not accept first_frame_url")
        aspect_ratio = settings.get("aspect_ratio")
        if aspect_ratio is not None:
            if aspect_ratio not in ASPECT_RATIOS - {"adaptive"}:
                raise ValueError("text_to_video aspect_ratio must be one of 21:9, 16:9, 9:16, 1:1, 4:3, 3:4")
            provider_settings["aspect_ratio"] = aspect_ratio
        endpoint = "/text-to-video/kling-4.0"
        body = {"prompt": shot.get("provider_prompt", ""), "settings": provider_settings}
    else:
        if not isinstance(first_frame_url, str) or urlparse(first_frame_url).scheme != "https" or not urlparse(first_frame_url).netloc:
            raise ValueError("image_to_video requires an explicit HTTPS first_frame_url")
        if "aspect_ratio" in settings:
            raise ValueError("Kling 4.0 image_to_video does not accept settings.aspect_ratio; output follows the first image")
        endpoint = "/image-to-video/kling-4.0"
        body = {
            "contents": [
                {"type": "prompt", "text": shot.get("provider_prompt", "")},
                {"type": "first_frame", "url": first_frame_url},
            ],
            "settings": provider_settings,
        }

    if not shot.get("provider_prompt", "").strip():
        raise ValueError("compiled provider_prompt is empty")
    return {
        "manifest_version": "1.0.0",
        "provider": "Kling",
        "model": "Kling 4.0",
        "interface": "developer_api",
        "shot_id": shot_id,
        "generation_mode": mode,
        "method": "POST",
        "endpoint_url": API_BASE + endpoint,
        "request_body": body,
        "submission_status": "NOT_SUBMITTED",
        "authentication_status": "NOT_CONFIGURED",
        "media_acceptance_status": "NOT_RUN",
        "evidence_refs": [
            "https://kling.ai/document-api/api/video/4-0/text-to-video",
            "https://kling.ai/document-api/api/usage-guide/kling-4-0",
        ],
        "notes": [
            "Draft only. No API key, network request, credit spend, or provider task creation occurred.",
            "Image input must already be hosted at a provider-accessible HTTPS URL; upload is not implemented.",
            "This manifest covers one shot and does not imply rendered-media acceptance.",
        ],
    }
