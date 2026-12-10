#!/usr/bin/env python3
"""Compare archived shot media metadata with explicit generation-request constraints.

This is a metadata acceptance check, not a visual/story/continuity review.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


class ShotAcceptanceError(RuntimeError):
    pass


MIN_HEIGHT = {"480p": 480, "720p": 720, "1080p": 1080, "4k": 2160}


def evaluate_shot_media(request: dict[str, Any], archive: dict[str, Any]) -> dict[str, Any]:
    media = archive.get("media")
    if not isinstance(media, dict):
        raise ShotAcceptanceError("archive result is missing probed media metadata")
    video = media.get("video")
    if not isinstance(video, dict):
        raise ShotAcceptanceError("archive result is missing video stream metadata")
    width, height = video.get("width"), video.get("height")
    audio = media.get("audio")
    checks: list[dict[str, Any]] = []

    def add(name: str, status: str, expected: Any, observed: Any, detail: str) -> None:
        checks.append({"name": name, "status": status, "expected": expected,
                       "observed": observed, "detail": detail})

    expected_ratio = request.get("aspect_ratio")
    if expected_ratio:
        try:
            target_w, target_h = (float(part) for part in expected_ratio.split(":"))
            observed_ratio = float(width) / float(height)
            target_ratio = target_w / target_h
            delta = abs(observed_ratio - target_ratio) / target_ratio
            ratio_status = "PASS" if delta <= 0.02 else "REVIEW_REQUIRED"
            add("aspect_ratio", ratio_status, expected_ratio,
                f"{width}:{height}", f"relative ratio deviation={delta:.4f}; tolerance=2%")
        except (AttributeError, TypeError, ValueError, ZeroDivisionError):
            add("aspect_ratio", "REVIEW_REQUIRED", expected_ratio, None,
                "aspect ratio could not be evaluated from probed dimensions")

    expected_resolution = request.get("resolution")
    if expected_resolution:
        minimum_height = MIN_HEIGHT[expected_resolution]
        observed_short_side = min(width, height) if isinstance(width, int) and isinstance(height, int) else None
        resolution_status = (
            "PASS" if observed_short_side is not None and observed_short_side >= minimum_height
            else "REVIEW_REQUIRED"
        )
        add("resolution", resolution_status, expected_resolution,
            f"{width}x{height}" if width and height else None,
            f"minimum frame short-side requirement={minimum_height}px")

    if request.get("generate_audio") is True:
        audio_status = "PASS" if isinstance(audio, dict) else "REVIEW_REQUIRED"
        add("audio_stream", audio_status, "present",
            "present" if isinstance(audio, dict) else "missing",
            "A requested native audio stream must be present in the downloaded media.")

    expected_duration = request.get("duration_seconds")
    observed_duration = media.get("duration_seconds")
    if expected_duration is not None:
        difference = None
        if isinstance(observed_duration, (int, float)):
            difference = round(float(observed_duration) - expected_duration, 3)
        add("duration_observation", "INFO", expected_duration, observed_duration,
            f"observed_minus_requested_seconds={difference}; duration variance is reported, not auto-rejected")

    review = any(item["status"] == "REVIEW_REQUIRED" for item in checks)
    return {
        "report_version": "1.0.0",
        "project_id": request["project_id"],
        "shot_id": request["shot_id"],
        "platform": request["platform"],
        "archive_sha256": archive.get("sha256"),
        "archive_video_path": archive.get("video_path"),
        "status": "REVIEW_REQUIRED" if review else "PASS",
        "scope": "metadata-only; does not establish visual quality, prompt adherence, identity, narrative, or continuity",
        "checks": checks,
    }


def write_acceptance_report(report: dict[str, Any], destination: Path) -> Path:
    if destination.exists() or destination.is_symlink():
        raise ShotAcceptanceError(f"acceptance report already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="shot-acceptance-", suffix=".tmp", dir=destination.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        Path(name).replace(destination)
    finally:
        if Path(name).exists():
            Path(name).unlink()
    return destination
