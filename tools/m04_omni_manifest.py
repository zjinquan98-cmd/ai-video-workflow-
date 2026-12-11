"""Build a fail-closed Kling 4.0 Omni request draft from explicit asset mappings."""
from __future__ import annotations

from typing import Any, Mapping
from urllib.parse import urlparse
import re

from tools.validate_artifact import validate as validate_artifact

API_BASE = "https://api-singapore.klingai.com"
IMAGE_TYPES = {"refer_image", "first_frame", "middle_frame", "last_frame"}
VIDEO_TYPES = {"feature_video", "base_video"}
ALLOWED_TYPES = IMAGE_TYPES | VIDEO_TYPES | {"element", "voice"}
MAX_ASSETS = 15


def _https_url(value: Any, label: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{label} requires an HTTPS URL")
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError(f"{label} requires an HTTPS URL")
    return value


def build_kling_omni_manifest(
    compiled_package: Mapping[str, Any],
    compatibility_report: Mapping[str, Any],
    *,
    shot_id: str,
    settings: Mapping[str, Any],
    asset_map: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Create a reviewable Omni payload draft. Does not upload or submit assets."""
    target = compiled_package.get("target", {})
    route = compatibility_report.get("target_route", {})
    for key in ("provider", "model_id", "interface", "model_version", "model_version_status"):
        if target.get(key) != route.get(key):
            raise ValueError("compiled package and compatibility report route must match exactly")
    if target.get("interface") != "developer_api" or "kling" not in str(target.get("provider", "")).lower():
        raise ValueError("Kling Omni API manifest requires a verified Kling developer_api route")
    model = f"{target.get('model_id', '')} {target.get('model_version', '')}".lower()
    if "kling" not in model or "4.0" not in model or "flash" in model:
        raise ValueError("Omni manifest currently supports Kling 4.0 non-Flash only")
    if target.get("model_version_status") != "verified":
        raise ValueError("a verified named Kling 4.0 model version is required")
    compiler = compiled_package.get("compiler", {})
    if compiler.get("status") != "COMPILED" or compiler.get("provider_submission") != "NOT_RUN":
        raise ValueError("input must be a compiled, non-submitted M04 prompt package")
    shots = [s for s in compiled_package.get("shots", []) if s.get("shot_id") == shot_id]
    if len(shots) != 1 or not isinstance(shots[0].get("provider_prompt"), str) or not shots[0]["provider_prompt"].strip():
        raise ValueError("shot_id must identify exactly one shot with a non-empty provider_prompt")
    capability = next((r for r in compatibility_report.get("requirements", []) if r.get("capability") == "reference_to_video"), None)
    if not capability or capability.get("status") != "SUPPORTED" or capability.get("evidence_status") != "verified":
        raise ValueError("reference_to_video must be verified SUPPORTED in the compatibility report")
    if not isinstance(settings, Mapping):
        raise ValueError("settings must be explicit")
    duration, resolution = settings.get("duration"), settings.get("resolution")
    if isinstance(duration, bool) or not isinstance(duration, int) or not 3 <= duration <= 30:
        raise ValueError("duration must be an explicit integer from 3 through 30 seconds")
    if resolution not in {"720p", "1080p", "4k"}:
        raise ValueError("resolution must be 720p, 1080p, or 4k")
    dynamic_range = settings.get("dynamic_range")
    if dynamic_range is not None and dynamic_range not in {"sdr", "hdr"}:
        raise ValueError("dynamic_range must be sdr or hdr")
    if dynamic_range == "hdr" and resolution == "720p":
        raise ValueError("HDR is supported only at 1080p or 4k")
    provider_settings: dict[str, Any] = {"duration": duration, "resolution": resolution}
    if dynamic_range is not None:
        provider_settings["dynamic_range"] = dynamic_range
    audio_mode = settings.get("audio")
    if audio_mode is not None and audio_mode not in {"native", "original"}:
        raise ValueError("audio must be native or original")
    aspect_ratio = settings.get("aspect_ratio")
    if aspect_ratio is not None:
        if aspect_ratio not in {"21:9", "16:9", "9:16", "1:1", "4:3", "3:4"}:
            raise ValueError("Omni aspect_ratio must be 21:9, 16:9, 9:16, 1:1, 4:3, or 3:4")
        provider_settings["aspect_ratio"] = aspect_ratio
    if audio_mode is not None:
        provider_settings["audio"] = audio_mode

    if not isinstance(asset_map, Mapping):
        raise ValueError("asset_map must be keyed by stable internal asset references")
    prompt = shots[0]["provider_prompt"]
    contents: list[dict[str, Any]] = []
    prompt_lines = [prompt, "", "参考素材角色映射（严格按指定用途使用）："]
    seen_ids: set[str] = set()
    image_count = video_count = element_count = voice_count = video_element_count = 0
    video_duration_total = 0.0
    base_video_count = 0
    first_frame_positions: list[int] = []
    last_frame_positions: list[int] = []
    image_positions: list[tuple[str, int]] = []
    asset_evidence: list[dict[str, Any]] = []
    media_asset_count = 0
    all_media_delivery_verified = True

    for asset_ref, item in asset_map.items():
        if not isinstance(asset_ref, str) or not asset_ref.strip() or not isinstance(item, Mapping):
            raise ValueError("each asset mapping requires a stable string asset_ref and an object")
        kind, provider_id = item.get("type"), item.get("provider_reference_id")
        role, purpose = item.get("role"), item.get("purpose")
        if kind not in ALLOWED_TYPES:
            raise ValueError(f"asset {asset_ref!r} has unsupported Kling Omni type {kind!r}")
        if not isinstance(provider_id, str) or not provider_id.strip() or not provider_id.replace("_", "").isalnum():
            raise ValueError(f"asset {asset_ref!r} requires a provider_reference_id using letters, digits, or underscores")
        if provider_id in seen_ids:
            raise ValueError(f"duplicate provider_reference_id {provider_id!r}")
        seen_ids.add(provider_id)
        if not isinstance(role, str) or not role.strip() or not isinstance(purpose, str) or not purpose.strip():
            raise ValueError(f"asset {asset_ref!r} requires explicit role and purpose")
        obj: dict[str, Any] = {"type": kind, "id": provider_id}
        if kind in IMAGE_TYPES or kind in VIDEO_TYPES:
            media_asset_count += 1
            preflight = item.get("preflight_report")
            if preflight is None:
                all_media_delivery_verified = False
                if item.get("delivery_report") is not None:
                    raise ValueError(f"asset {asset_ref!r} cannot attach delivery evidence without local preflight evidence")
            if preflight is not None:
                errors = validate_artifact("kling_asset_preflight", preflight)
                if errors:
                    raise ValueError(f"asset {asset_ref!r} preflight report is invalid: " + "; ".join(errors))
                expected_kind = "image" if kind in IMAGE_TYPES else "video"
                if preflight.get("asset_id") != asset_ref or preflight.get("asset_kind") != expected_kind:
                    raise ValueError(f"asset {asset_ref!r} preflight identity/type does not match this mapping")
                if preflight.get("provider_upload_status") != "NOT_RUN" or preflight.get("provider_accessibility_status") != "NOT_VERIFIED":
                    raise ValueError(f"asset {asset_ref!r} preflight must remain a local-only, non-uploaded report")
                measured = preflight.get("metadata", {})
                if item.get("metadata") != measured:
                    raise ValueError(f"asset {asset_ref!r} metadata must exactly match its local preflight report")
                if item.get("sha256") != preflight.get("sha256"):
                    raise ValueError(f"asset {asset_ref!r} sha256 must match its local preflight report")
                evidence = {
                    "asset_ref": asset_ref,
                    "asset_kind": expected_kind,
                    "sha256": preflight["sha256"],
                    "file_name": preflight["file_name"],
                    "provider_url": item.get("url"),
                    "preflight_version": preflight["preflight_version"],
                    "local_preflight_status": "VERIFIED",
                    "provider_accessibility_status": "NOT_VERIFIED",
                }
                delivery = item.get("delivery_report")
                if delivery is None:
                    all_media_delivery_verified = False
                if delivery is not None:
                    delivery_errors = validate_artifact("kling_asset_delivery", delivery)
                    if delivery_errors:
                        raise ValueError(f"asset {asset_ref!r} delivery report is invalid: " + "; ".join(delivery_errors))
                    if delivery.get("asset_id") != asset_ref or delivery.get("asset_kind") != expected_kind:
                        raise ValueError(f"asset {asset_ref!r} delivery identity/type does not match this mapping")
                    if delivery.get("source_sha256") != preflight.get("sha256") or delivery.get("remote_sha256") != preflight.get("sha256"):
                        raise ValueError(f"asset {asset_ref!r} remote bytes do not match the locally preflighted SHA-256")
                    if delivery.get("remote_url") != item.get("url"):
                        raise ValueError(f"asset {asset_ref!r} delivery URL does not match the Omni request URL")
                    if delivery.get("remote_size_bytes") != measured.get("size_bytes"):
                        raise ValueError(f"asset {asset_ref!r} remote byte length does not match local preflight")
                    if delivery.get("remote_content_type") != preflight.get("mime_type"):
                        raise ValueError(f"asset {asset_ref!r} remote Content-Type does not match local MIME type")
                    evidence["delivery_evidence"] = {
                        "delivery_version": delivery["delivery_version"],
                        "remote_sha256": delivery["remote_sha256"],
                        "remote_size_bytes": delivery["remote_size_bytes"],
                        "remote_content_type": delivery["remote_content_type"],
                        "http_status": delivery["http_status"],
                        "verified_at_utc": delivery["verified_at_utc"],
                        "verification_method": delivery["verification_method"],
                        "provider_acceptance_status": delivery["provider_acceptance_status"],
                    }
                asset_evidence.append(evidence)
        if kind in IMAGE_TYPES:
            image_count += 1
            url = _https_url(item.get("url"), f"image asset {asset_ref}")
            metadata = item.get("metadata")
            if not isinstance(metadata, Mapping):
                raise ValueError(f"image asset {asset_ref!r} requires verified metadata")
            width, height, size = metadata.get("width"), metadata.get("height"), metadata.get("size_bytes")
            if any(isinstance(x, bool) or not isinstance(x, int) for x in (width, height, size)):
                raise ValueError(f"image asset {asset_ref!r} metadata requires integer width, height, size_bytes")
            if width < 300 or height < 300 or size <= 0 or size > 30 * 1024 * 1024:
                raise ValueError(f"image asset {asset_ref!r} violates Kling image dimension or 30MB limits")
            ratio = width / height
            if not 0.4 <= ratio <= 2.5:
                raise ValueError(f"image asset {asset_ref!r} aspect ratio must be between 2:5 and 5:2")
            obj["url"] = url
            image_positions.append((kind, len(contents)))
            if kind == "first_frame":
                first_frame_positions.append(len(contents))
            if kind == "last_frame":
                last_frame_positions.append(len(contents))
        elif kind in VIDEO_TYPES:
            video_count += 1
            url = _https_url(item.get("url"), f"video asset {asset_ref}")
            metadata = item.get("metadata")
            if not isinstance(metadata, Mapping):
                raise ValueError(f"video asset {asset_ref!r} requires verified metadata")
            duration_s, width, height = metadata.get("duration_seconds"), metadata.get("width"), metadata.get("height")
            size, fps = metadata.get("size_bytes"), metadata.get("frame_rate")
            if not isinstance(duration_s, (int, float)) or isinstance(duration_s, bool) or not 3 <= duration_s <= 30:
                raise ValueError(f"video asset {asset_ref!r} duration must be 3–30 seconds")
            if any(isinstance(x, bool) or not isinstance(x, int) for x in (width, height, size)):
                raise ValueError(f"video asset {asset_ref!r} requires integer width, height, size_bytes")
            if width < 700 or height < 700 or width > 4553 or height > 4553 or width * height > 8294400:
                raise ValueError(f"video asset {asset_ref!r} violates Kling video dimension limits")
            if size <= 0 or size > 300 * 1024 * 1024:
                raise ValueError(f"video asset {asset_ref!r} exceeds Kling 300MB limit")
            if not isinstance(fps, (int, float)) or isinstance(fps, bool) or not 24 <= fps <= 60:
                raise ValueError(f"video asset {asset_ref!r} frame rate must be 24–60 fps")
            ratio = width / height
            if not 0.4 <= ratio <= 2.5:
                raise ValueError(f"video asset {asset_ref!r} aspect ratio must be between 2:5 and 5:2")
            video_duration_total += float(duration_s)
            obj["url"] = url
            if kind == "base_video":
                base_video_count += 1
        elif kind == "element":
            element_count += 1
            element_id = item.get("element_id")
            element_kind = item.get("element_kind")
            if not isinstance(element_id, str) or not element_id.strip():
                raise ValueError(f"element asset {asset_ref!r} requires an existing element_id")
            if element_kind not in {"video_character", "multi_image"}:
                raise ValueError(f"element asset {asset_ref!r} requires element_kind video_character or multi_image")
            if element_kind == "video_character":
                video_element_count += 1
                element_duration = item.get("duration_seconds")
                if not isinstance(element_duration, (int, float)) or isinstance(element_duration, bool) or not 3 <= element_duration <= 8:
                    raise ValueError(f"video character Element {asset_ref!r} source duration must be 3–8 seconds")
                video_duration_total += float(element_duration)
            obj["element_id"] = element_id
        elif kind == "voice":
            voice_count += 1
            voice_id = item.get("voice_id")
            if not isinstance(voice_id, str) or not voice_id.strip():
                raise ValueError(f"voice asset {asset_ref!r} requires an existing voice_id")
            obj["voice_id"] = voice_id
        contents.append(obj)
        prompt_lines.append(f"- @{provider_id}（{role}）：{purpose}")

    if len(contents) > MAX_ASSETS:
        raise ValueError("Kling Omni supports at most 15 combined reference assets")
    if image_count > 10:
        raise ValueError("Kling Omni supports at most 10 images")
    if video_count + video_element_count > 5 or video_duration_total > 30:
        raise ValueError("Kling Omni reference videos and video character Elements share a 5-clip, 30-second quota")
    if base_video_count > 1:
        raise ValueError("Kling Omni supports at most one base_video")
    if element_count > 7:
        raise ValueError("Kling Omni supports at most 7 Elements")
    if video_element_count > 3:
        raise ValueError("Kling Omni supports at most 3 video character Elements")
    if voice_count > 3:
        raise ValueError("Kling Omni supports at most 3 voice profiles")
    if audio_mode == "original" and voice_count:
        raise ValueError("audio=original cannot be combined with voice reference assets")
    if audio_mode == "original" and video_count == 0:
        raise ValueError("audio=original requires at least one base_video or feature_video")
    if len(first_frame_positions) > 1 or len(last_frame_positions) > 1:
        raise ValueError("Kling Omni supports at most one first_frame and one last_frame")
    if first_frame_positions and image_positions and image_positions[0][0] != "first_frame":
        raise ValueError("first_frame must be the first image input in contents")
    if last_frame_positions and image_positions and image_positions[-1][0] != "last_frame":
        raise ValueError("last_frame must be the last image input in contents")
    prompt_lines.append("所有参考素材 ID 必须在提示词中以 @ID 形式引用；不得改变每项素材声明的用途。")
    contents.insert(0, {"type": "prompt", "text": "\n".join(prompt_lines)})
    return {
        "manifest_version": "1.0.0",
        "provider": "Kling",
        "model": "Kling 4.0",
        "interface": "developer_api",
        "shot_id": shot_id,
        "generation_mode": "reference_to_video",
        "method": "POST",
        "endpoint_url": API_BASE + "/omni-video/kling-4.0",
        "request_body": {"contents": contents, "settings": provider_settings},
        "asset_evidence": asset_evidence,
        "asset_delivery_status": ("NOT_APPLICABLE" if media_asset_count == 0 else "VERIFIED_CONTENT_MATCH" if all_media_delivery_verified else "NOT_VERIFIED"),
        "submission_status": "NOT_SUBMITTED",
        "authentication_status": "NOT_CONFIGURED",
        "asset_upload_status": "NOT_RUN",
        "media_acceptance_status": "NOT_RUN",
        "evidence_refs": [
            "https://kling.ai/document-api/api/video/4-0",
            "https://kling.ai/document-api/api/usage-guide/kling-4-0",
        ],
        "notes": [
            "Draft only: no asset upload, authentication, API request, task creation, or credit spend occurred.",
            "All URLs and provider Element/voice IDs must already exist and be accessible to the provider.",
            "asset_delivery_status is VERIFIED_CONTENT_MATCH only when every image/video URL has matching local preflight and full remote-byte verification evidence.",
            "Asset metadata is caller-supplied preflight evidence; this builder does not inspect or verify remote media bytes.",
            "Background music and sound effects are prompt instructions, not uploadable Omni audio assets.",
        ],
    }
