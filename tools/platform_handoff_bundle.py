#!/usr/bin/env python3
"""Split normalized shot requests into platform-specific handoff artifacts without submitting jobs."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from tools.video_generation_router import validate_request, VideoRoutingError
from tools.muse_handoff import build_handoff as build_muse_handoff
from tools.libtv_handoff import build_handoff as build_libtv_handoff
from tools.kling_handoff import build_handoff as build_kling_handoff

DIRECT_PLATFORMS = {"jimeng_visual", "volcengine_ark", "kling_api"}
SUPPORTED_PLATFORMS = DIRECT_PLATFORMS | {"muse", "libtv", "kling"}

_CAPABILITY_CONTRACT_PATH = Path(__file__).resolve().parents[1] / "contracts" / "provider-capabilities.json"
with _CAPABILITY_CONTRACT_PATH.open(encoding="utf-8") as _contract_file:
    PROVIDER_CAPABILITIES = json.load(_contract_file)["routes"]

_REQUEST_CAPABILITY_FIELDS = {
    "duration_seconds": "duration",
    "aspect_ratio": "aspect_ratio",
    "resolution": "resolution",
    "generate_audio": "native_audio",
    "first_frame_path": "first_frame",
    "seed": "seed",
    "dynamic_range": "dynamic_range",
}


class PlatformBundleError(RuntimeError):
    pass


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()



def _validate_platform_compatibility(request: dict[str, Any], index: int) -> None:
    """Fail before packaging when the current direct adapter cannot honor a request."""
    platform = request["platform"]
    capability_spec = PROVIDER_CAPABILITIES.get(platform)
    if capability_spec is None:
        raise PlatformBundleError(f"no provider capability contract is registered for platform: {platform}")

    controls = capability_spec["controls"]
    if capability_spec["mode"] == "guarded_api":
        if request.get("continuity_context"):
            raise PlatformBundleError(
                f"request #{index} ({request['shot_id']}) targets {platform}, whose direct adapter does not compile structured continuity_context into the provider prompt"
            )
        if request.get("audio_cue_ids"):
            raise PlatformBundleError(
                f"request #{index} ({request['shot_id']}) targets {platform}, whose direct adapter does not resolve audio_cue_ids into provider audio assets"
            )
    asset_capabilities = {
        "first_frame": "first_frame",
        "reference_image": "reference_images",
        "reference_video": "reference_video",
        "audio": "native_audio",
    }
    for asset in request.get("reference_assets", []):
        capability = asset_capabilities.get(asset.get("kind"))
        if capability and controls.get(capability) == "unsupported":
            raise PlatformBundleError(
                f"request #{index} ({request['shot_id']}) targets {platform}, "
                f"which does not currently expose reference asset kind: {asset.get('kind')}"
            )

    for field, capability in _REQUEST_CAPABILITY_FIELDS.items():
        if field in request and controls.get(capability) == "unsupported":
            raise PlatformBundleError(
                f"request #{index} ({request['shot_id']}) targets {platform}, "
                f"which does not currently expose: {field} (capability contract: {capability}=unsupported)"
            )

    if capability_spec["mode"] == "guarded_api":
        unknown = [
            capability for capability, status in controls.items()
            if status == "unknown" and capability in {
                "duration", "aspect_ratio", "resolution", "native_audio",
                "first_frame", "reference_images", "reference_video"
            }
        ]
        if unknown:
            raise PlatformBundleError(
                f"request #{index} ({request['shot_id']}) targets {platform}, "
                "whose capability contract requires live preflight for: " + ", ".join(sorted(unknown))
            )

    if platform == "jimeng_visual":
        unsupported = {"duration_seconds", "resolution", "generate_audio"} & set(request)
        if unsupported:
            raise PlatformBundleError(
                f"request #{index} ({request['shot_id']}) targets jimeng_visual, "
                "which does not currently expose: " + ", ".join(sorted(unsupported))
            )
        jimeng_assets = request.get("reference_assets", [])
        unsupported_assets = [asset for asset in jimeng_assets if asset.get("kind") != "first_frame"]
        if unsupported_assets:
            raise PlatformBundleError(
                f"request #{index} ({request['shot_id']}) targets jimeng_visual, "
                "which supports only first_frame reference assets"
            )
        if len(jimeng_assets) > 1:
            raise PlatformBundleError("jimeng_visual accepts only one first-frame image")
        if jimeng_assets and request.get("first_frame_path"):
            raise PlatformBundleError("provide Jimeng first frame through first_frame_path or reference_assets, not both")
        if len(request["prompt"]) > 800:
            raise PlatformBundleError(
                f"request #{index} ({request['shot_id']}) prompt exceeds the "
                "current Jimeng Visual adapter limit of 800 characters"
            )
    elif platform == "volcengine_ark":
        if request.get("first_frame_path") or request.get("reference_assets"):
            raise PlatformBundleError(
                f"request #{index} ({request['shot_id']}) targets volcengine_ark, "
                "whose current adapter accepts text prompts only; reference asset upload is not implemented"
            )
    elif platform == "kling_api":
        kling_assets = request.get("reference_assets", [])
        unsupported_assets = [asset for asset in kling_assets if asset.get("kind") != "first_frame"]
        if unsupported_assets:
            raise PlatformBundleError(
                f"request #{index} ({request['shot_id']}) targets kling_api, "
                "whose current adapter supports only first_frame reference assets; Kling Omni reference assets are not implemented"
            )
        if len(kling_assets) > 1:
            raise PlatformBundleError("kling_api accepts only one first-frame image")
        if kling_assets and request.get("first_frame_path"):
            raise PlatformBundleError("provide Kling first frame through first_frame_path or reference_assets, not both")
        if "seed" in request:
            raise PlatformBundleError("kling_api does not currently expose a seed parameter")
        duration=request.get("duration_seconds")
        if duration is not None and not 3 <= duration <= 30:
            raise PlatformBundleError("kling_api duration must be from 3 to 30 seconds")
        if request.get("resolution") == "480p":
            raise PlatformBundleError("kling_api supports 720p, 1080p, and 4k only")
        if request.get("dynamic_range") == "hdr" and request.get("resolution") not in {"1080p", "4k"}:
            raise PlatformBundleError("Kling HDR requires 1080p or 4k resolution")
        if request.get("first_frame_path") and request.get("aspect_ratio"):
            raise PlatformBundleError("Kling image-to-video derives aspect ratio from the first frame")

def build_bundle(requests: list[dict[str, Any]]) -> dict[str, str]:
    if not isinstance(requests, list) or not requests:
        raise PlatformBundleError("input must contain a non-empty array of shot requests")
    grouped: dict[str, list[dict[str, Any]]] = {name: [] for name in sorted(SUPPORTED_PLATFORMS)}
    seen: set[tuple[str, str]] = set()
    for index, request in enumerate(requests, start=1):
        try:
            validate_request(request)
        except (VideoRoutingError, TypeError) as exc:
            raise PlatformBundleError(f"request #{index} is invalid: {exc}") from exc
        platform = request["platform"]
        if platform not in SUPPORTED_PLATFORMS:
            raise PlatformBundleError(f"unsupported platform in request #{index}: {platform}")
        _validate_platform_compatibility(request, index)
        key = (request["project_id"], request["shot_id"])
        if key in seen:
            raise PlatformBundleError(f"duplicate project_id/shot_id: {key[0]}::{key[1]}")
        seen.add(key)
        grouped[platform].append(request)

    project_ids = {request["project_id"] for request in requests}
    if len(project_ids) != 1:
        raise PlatformBundleError("all requests in one platform bundle must belong to the same project")

    outputs: dict[str, str] = {}
    if grouped["muse"]:
        outputs["muse-handoff.md"] = build_muse_handoff(grouped["muse"])
    if grouped["libtv"]:
        outputs["libtv-handoff.md"] = build_libtv_handoff(grouped["libtv"])
    if grouped["kling"]:
        outputs["kling-handoff.md"] = build_kling_handoff(grouped["kling"])
    direct = grouped["jimeng_visual"] + grouped["volcengine_ark"] + grouped["kling_api"]
    if direct:
        outputs["direct-provider-requests.json"] = json.dumps(
            direct, ensure_ascii=False, indent=2
        ) + "\n"

    contract_bytes = _CAPABILITY_CONTRACT_PATH.read_bytes()
    contract_hash = hashlib.sha256(contract_bytes).hexdigest()
    adaptation_notes = {}
    for platform, items in grouped.items():
        if not items:
            continue
        spec = PROVIDER_CAPABILITIES[platform]
        unknown = sorted(
            name for name, status in spec["controls"].items()
            if status in {"unknown", "manual_ui_dependent"}
        )
        if unknown:
            adaptation_notes[platform] = {
                "mode": spec["mode"],
                "preflight_required": True,
                "unknown_or_ui_dependent_capabilities": unknown,
                "note": "Verify these controls in the live provider UI before generation; no unsupported fields were silently removed."
            }

    manifest = {
        "schema_version": "1.0.0",
        "provider_capability_contract": {
            "schema_version": "1.0.0",
            "sha256": contract_hash,
            "evidence_scope": "repository_static_audit"
        },
        "adaptation_notes": adaptation_notes,
        "project_id": next(iter(project_ids)),
        "request_count": len(requests),
        "platform_counts": {name: len(items) for name, items in grouped.items() if items},
        "request_sha256": [
            {
                "platform": request["platform"],
                "shot_id": request["shot_id"],
                "sha256": _digest(request),
                "canonical_prompt_sha256": hashlib.sha256(request["prompt"].encode("utf-8")).hexdigest(),
            }
            for request in requests
        ],
        "outputs": {
            name: {
                "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
                "byte_size": len(content.encode("utf-8")),
            }
            for name, content in outputs.items()
        },
        "provider_submission_performed": False,
        "credits_spent": False,
    }
    outputs["handoff-manifest.json"] = json.dumps(
        manifest, ensure_ascii=False, indent=2
    ) + "\n"
    return outputs


def compile_bundle(input_path: Path, output_dir: Path) -> dict[str, Any]:
    if input_path.is_symlink() or not input_path.is_file():
        raise PlatformBundleError("input must be an existing regular file, not a symlink")
    if output_dir.exists() or output_dir.is_symlink():
        raise PlatformBundleError(f"output directory already exists or is a symlink: {output_dir}")
    try:
        data = json.loads(input_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PlatformBundleError(f"cannot read request JSON: {type(exc).__name__}") from exc
    requests = [data] if isinstance(data, dict) else data
    outputs = build_bundle(requests)
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=output_dir.name + ".staging-", dir=output_dir.parent))
    try:
        for name, content in outputs.items():
            (staging / name).write_text(content, encoding="utf-8")
        staging.replace(output_dir)
    finally:
        if staging.exists():
            import shutil
            shutil.rmtree(staging)
    manifest = json.loads((output_dir / "handoff-manifest.json").read_text(encoding="utf-8"))
    return {
        "status": "PASS",
        "project_id": manifest["project_id"],
        "request_count": manifest["request_count"],
        "platform_counts": manifest["platform_counts"],
        "output_dir": str(output_dir),
        "outputs": sorted(outputs),
        "provider_submission_performed": False,
        "credits_spent": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", required=True, type=Path, help="array of normalized per-shot requests")
    parser.add_argument("--output-dir", required=True, type=Path, help="new output directory; must not exist")
    args = parser.parse_args()
    try:
        result = compile_bundle(args.requests, args.output_dir)
    except (OSError, ValueError, PlatformBundleError) as exc:
        print(json.dumps({"status": "ERROR", "message": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
