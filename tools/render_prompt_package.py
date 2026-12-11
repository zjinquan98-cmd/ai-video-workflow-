#!/usr/bin/env python3
"""Render an accepted M04 prompt package into per-shot, copy-ready text files.

This is a deterministic delivery/export step. It does not rewrite prompts,
call a provider, upload assets, or claim generated-media acceptance.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Mapping

from tools.m04_bundle_validator import validate_m04_bundle


def validate_renderable_package(package: Mapping[str, Any]) -> list[str]:
    """Check that an M04 package is safe and traceable to render for handoff."""
    errors: list[str] = []
    target = package.get("target")
    if not isinstance(target, Mapping):
        return ["prompt package target must be an object"]

    if target.get("model_version_status") != "verified":
        errors.append("target model version must be verified before prompt export")
    if not isinstance(target.get("model_version"), str) or not target["model_version"].strip():
        errors.append("target model_version must be a non-empty verified value")
    if target.get("interface") in (None, "", "unknown"):
        errors.append("target interface must be identified before prompt export")
    if not isinstance(target.get("adapter_version"), str) or not target["adapter_version"].strip():
        errors.append("target adapter_version is required for reproducible prompt export")

    shots = package.get("shots")
    if not isinstance(shots, list) or not shots:
        return errors + ["prompt package must contain at least one shot"]

    sequences = []
    seen_ids: set[str] = set()
    for index, shot in enumerate(shots):
        if not isinstance(shot, Mapping):
            errors.append(f"shots[{index}] must be an object")
            continue
        shot_id = shot.get("shot_id")
        if not isinstance(shot_id, str) or not shot_id.strip():
            errors.append(f"shots[{index}].shot_id must be a non-empty string")
        elif shot_id in seen_ids:
            errors.append(f"duplicate shot_id {shot_id!r}")
        else:
            seen_ids.add(shot_id)

        sequence = shot.get("sequence")
        if isinstance(sequence, bool) or not isinstance(sequence, int):
            errors.append(f"shots[{index}].sequence must be an integer")
        else:
            sequences.append(sequence)

        prompt = shot.get("provider_prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            errors.append(f"shot {shot_id or index} is missing an approved provider_prompt")
        else:
            count = shot.get("provider_prompt_character_count")
            if isinstance(count, bool) or not isinstance(count, int):
                errors.append(f"shot {shot_id} must record provider_prompt_character_count")
            elif count != len(prompt):
                errors.append(
                    f"shot {shot_id} provider_prompt_character_count mismatch: "
                    f"declared {count}, actual {len(prompt)} Unicode code points"
                )

        canonical = shot.get("canonical_prompt")
        canonical_count = shot.get("prompt_character_count")
        if isinstance(canonical, str) and canonical_count is not None and canonical_count != len(canonical):
            errors.append(
                f"shot {shot_id} prompt_character_count mismatch: "
                f"declared {canonical_count}, actual {len(canonical)} Unicode code points"
            )

    if sequences and sequences != list(range(1, len(shots) + 1)):
        errors.append("shot sequence values must be contiguous and ordered from 1")
    return errors


def _safe_filename(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip(".-_")
    return slug[:80] or "shot"


def render_prompt_files(
    package: Mapping[str, Any],
    output_dir: Path,
) -> dict[str, Any]:
    """Write per-shot prompt text and a hash-bound manifest."""
    errors = validate_renderable_package(package)
    if errors:
        raise ValueError("; ".join(errors))

    output_dir.mkdir(parents=True, exist_ok=True)
    target = package["target"]
    rendered = []
    used_names: set[str] = set()

    for index, shot in enumerate(package["shots"], start=1):
        shot_id = shot["shot_id"]
        base = f"{index:02d}-{_safe_filename(shot_id)}"
        filename = f"{base}.txt"
        if filename in used_names:
            filename = f"{index:02d}-shot.txt"
        used_names.add(filename)

        prompt = shot["provider_prompt"].rstrip() + "\n"
        payload = prompt.encode("utf-8")
        (output_dir / filename).write_bytes(payload)
        rendered.append({
            "shot_id": shot_id,
            "sequence": shot["sequence"],
            "file": filename,
            "sha256": hashlib.sha256(payload).hexdigest(),
            "character_count": len(shot["provider_prompt"]),
            "reference_asset_ids": shot.get("reference_asset_ids", []),
        })

    manifest = {
        "status": "RENDERED",
        "project_id": package["project_id"],
        "package_id": package["package_id"],
        "package_version": package["version"],
        "target": {
            "provider": target["provider"],
            "model_id": target["model_id"],
            "interface": target["interface"],
            "model_version": target["model_version"],
            "model_version_status": target["model_version_status"],
            "adapter_version": target["adapter_version"],
        },
        "generation_mode": package["generation_mode"],
        "shot_count": len(rendered),
        "shots": rendered,
        "render_policy": (
            "provider_prompt copied verbatim; no prompt rewrite, provider call, "
            "asset upload, or rendered-media validation"
        ),
    }
    manifest_bytes = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    (output_dir / "render-manifest.json").write_bytes(manifest_bytes)
    return manifest


def _read_object(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON input {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"JSON input {path} must contain an object")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt-package", required=True, type=Path)
    parser.add_argument("--timed-instructions", required=True, type=Path)
    parser.add_argument("--generation-constraints", required=True, type=Path)
    parser.add_argument("--compatibility-report", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()

    try:
        package = _read_object(args.prompt_package)
        timed = _read_object(args.timed_instructions)
        constraints = _read_object(args.generation_constraints)
        compatibility = _read_object(args.compatibility_report)
    except ValueError as exc:
        print(json.dumps({"status": "BLOCKED", "errors": [str(exc)]}, ensure_ascii=False, indent=2))
        return 2

    bundle_errors = validate_m04_bundle(package, timed, constraints, compatibility)
    render_errors = validate_renderable_package(package)
    errors = [f"M04 bundle: {item}" for item in bundle_errors]
    errors.extend(f"render: {item}" for item in render_errors)
    if errors:
        print(json.dumps({"status": "BLOCKED", "errors": errors}, ensure_ascii=False, indent=2))
        return 1

    try:
        manifest = render_prompt_files(package, args.output_dir)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "BLOCKED", "errors": [str(exc)]}, ensure_ascii=False, indent=2))
        return 2

    print(json.dumps({
        "status": "PASS",
        "output_dir": str(args.output_dir),
        "shot_count": manifest["shot_count"],
        "manifest": str(args.output_dir / "render-manifest.json"),
        "scope": manifest["render_policy"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
