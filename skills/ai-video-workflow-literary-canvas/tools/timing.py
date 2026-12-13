"""Dialogue, narration, and silent-shot timing for Literary Canvas.

Counting contract
-----------------
* CJK, kana, and Hangul characters each count as one spoken unit.
* A contiguous Latin-letter or digit token counts as
  ``max(1, ceil(token_length / 4))`` spoken units.  This is an explicit
  planning approximation, not a claim that four letters equal one Chinese
  character in every performance.
* Punctuation and whitespace do not count as spoken units.  Punctuation is
  counted only once, as a pause, so it is never double-counted.
* The default Chinese rate is 130 units/minute and the accepted planning
  range is 120--140.  An out-of-range project rate is clamped unless the
  project supplies ``rate_override_reason``; either way a warning is kept.
"""
from __future__ import annotations

import math
import re
from typing import Any

DEFAULT_RATE = 130.0
MIN_RATE = 120.0
MAX_RATE = 140.0

_PAUSE_TOKENS = (
    ("……", "emotional_pause_seconds", "emotional"),
    ("...", "emotional_pause_seconds", "emotional"),
    ("——", "emotional_pause_seconds", "emotional"),
    ("—", "emotional_pause_seconds", "emotional"),
    ("。", "sentence_pause_seconds", "sentence"),
    ("！", "sentence_pause_seconds", "sentence"),
    ("？", "sentence_pause_seconds", "sentence"),
    ("!", "sentence_pause_seconds", "sentence"),
    ("?", "sentence_pause_seconds", "sentence"),
    ("；", "breath_pause_seconds", "breath"),
    (";", "breath_pause_seconds", "breath"),
    ("：", "breath_pause_seconds", "breath"),
    (":", "breath_pause_seconds", "breath"),
    ("、", "breath_pause_seconds", "breath"),
    ("，", "comma_pause_seconds", "comma"),
    (",", "comma_pause_seconds", "comma"),
    (".", "sentence_pause_seconds", "sentence"),
)

_CJK_RE = re.compile(
    r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]"
)
_TOKEN_RE = re.compile(r"[A-Za-z]+|[0-9]+(?:[.,][0-9]+)?")
_SPLIT_RE = re.compile(r".*?(?:……|\.\.\.|——|[。！？!?；;：:，,、—]|\n+|$)", re.S)


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a number")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a number") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite (NaN/Infinity not allowed)")
    return number


def _seconds(value: Any, name: str, *, maximum: float = 3600.0) -> float:
    number = _finite_number(value, name)
    if number < 0 or number > maximum:
        raise ValueError(f"{name} must be between 0 and {maximum:g} seconds")
    return number


def _rate(cfg: dict[str, Any]) -> tuple[float, list[str]]:
    warnings: list[str] = []
    requested = _finite_number(
        cfg.get("characters_per_minute", DEFAULT_RATE), "characters_per_minute")
    if requested <= 0:
        warnings.append("characters_per_minute must be positive; default 130 used")
        return DEFAULT_RATE, warnings
    if MIN_RATE <= requested <= MAX_RATE:
        return requested, warnings
    reason = str(cfg.get("rate_override_reason") or "").strip()
    if reason and 30.0 <= requested <= 600.0:
        warnings.append(
            f"characters_per_minute={requested:g} is outside 120-140; "
            f"project override accepted with reason: {reason}"
        )
        return requested, warnings
    if reason:
        warnings.append(
            f"characters_per_minute={requested:g} override is outside the "
            "sane 30-600 range and was rejected")
    clamped = min(MAX_RATE, max(MIN_RATE, requested))
    warnings.append(
        f"characters_per_minute={requested:g} is outside 120-140 and has no "
        f"rate_override_reason; clamped to {clamped:g}"
    )
    return clamped, warnings


def count_spoken_units(text: str) -> dict[str, int]:
    """Return the explicit spoken-unit counts for *text*."""
    cjk = len(_CJK_RE.findall(text))
    latin_words = 0
    digit_tokens = 0
    token_units = 0
    for match in _TOKEN_RE.finditer(text):
        token = match.group(0)
        if token[0].isdigit():
            digit_tokens += 1
            digits = re.sub(r"\D", "", token)
            token_units += max(1, math.ceil(len(digits) / 2))
        else:
            latin_words += 1
            token_units += max(1, math.ceil(len(token) / 4))
    raw = len(re.sub(r"\s+", "", text))
    punctuation = len(re.findall(r"[^\w\s]", text, flags=re.UNICODE))
    return {
        "spoken_units": cjk + token_units,
        "cjk_character_count": cjk,
        "latin_word_count": latin_words,
        "digit_token_count": digit_tokens,
        "raw_nonspace_character_count": raw,
        "punctuation_count": punctuation,
    }


def _pause_points(text: str, cfg: dict[str, Any]) -> list[dict[str, Any]]:
    occupied: list[tuple[int, int]] = []
    points: list[dict[str, Any]] = []
    for token, key, kind in _PAUSE_TOKENS:
        for match in re.finditer(re.escape(token), text):
            start, end = match.span()
            if any(start < used_end and end > used_start for used_start, used_end in occupied):
                continue
            occupied.append((start, end))
            points.append(
                {
                    "after_character": end,
                    "token": token,
                    "kind": kind,
                    "seconds": round(_seconds(cfg.get(key, 0) or 0, key, maximum=60.0), 3),
                }
            )
    return sorted(points, key=lambda item: item["after_character"])


def speech_time(text: str | None, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = cfg or {}
    if text is None:
        text = ""
    if not isinstance(text, str):
        raise ValueError("dialogue/narration text must be a string")
    if len(text) > 50_000:
        raise ValueError("dialogue/narration text exceeds 50000 characters")
    rate, warnings = _rate(cfg)
    counts = count_spoken_units(text)
    pauses = _pause_points(text, cfg)
    pause_seconds = sum(item["seconds"] for item in pauses)
    base_seconds = counts["spoken_units"] / rate * 60 if counts["spoken_units"] else 0.0
    return {
        "estimated_character_count": counts["spoken_units"],
        "spoken_unit_count": counts["spoken_units"],
        "raw_nonspace_character_count": counts["raw_nonspace_character_count"],
        "cjk_character_count": counts["cjk_character_count"],
        "latin_word_count": counts["latin_word_count"],
        "digit_token_count": counts["digit_token_count"],
        "punctuation_count": counts["punctuation_count"],
        "characters_per_minute": rate,
        "pause_points": pauses,
        "pause_seconds": round(pause_seconds, 3),
        "base_read_seconds": round(base_seconds, 3),
        "recommended_read_seconds": round(base_seconds + pause_seconds, 3),
        "warnings": warnings,
        "counting_rule": (
            "CJK/kana/Hangul=1 unit each; Latin token=max(1,ceil(length/4)); "
            "digit token=max(1,ceil(digits/2)); punctuation/space=0 units and "
            "punctuation contributes only its pause"
        ),
    }


# Backwards-compatible public name used by the ChatGPT baseline.
def dialogue_time(text: str | None, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    return speech_time(text, cfg)


def _chunks_preserving_text(text: str) -> list[str]:
    chunks = [match.group(0) for match in _SPLIT_RE.finditer(text) if match.group(0)]
    return chunks or ([text] if text else [])


def split_speech(
    text: str,
    cfg: dict[str, Any],
    *,
    max_speech_seconds: float,
) -> list[dict[str, Any]]:
    """Split speech without changing a character when segments are rejoined."""
    if not text:
        return []
    if not math.isfinite(max_speech_seconds) or max_speech_seconds <= 0:
        max_speech_seconds = 1.0
    pieces: list[str] = []
    for chunk in _chunks_preserving_text(text):
        if speech_time(chunk, cfg)["recommended_read_seconds"] <= max_speech_seconds:
            pieces.append(chunk)
            continue
        # A single clause can still be too long.  Split it by characters;
        # concatenation remains byte-for-byte identical at the text level.
        current = ""
        for char in chunk:
            candidate = current + char
            if current and speech_time(candidate, cfg)["recommended_read_seconds"] > max_speech_seconds:
                pieces.append(current)
                current = char
            else:
                current = candidate
        if current:
            pieces.append(current)

    segments: list[str] = []
    current = ""
    for piece in pieces:
        candidate = current + piece
        if current and speech_time(candidate, cfg)["recommended_read_seconds"] > max_speech_seconds:
            segments.append(current)
            current = piece
        else:
            current = candidate
    if current:
        segments.append(current)

    result = []
    for index, segment in enumerate(segments, 1):
        timing = speech_time(segment, cfg)
        result.append(
            {
                "segment_index": index,
                "text": segment,
                "estimated_character_count": timing["estimated_character_count"],
                "pause_points": timing["pause_points"],
                "recommended_read_seconds": timing["recommended_read_seconds"],
            }
        )
    return result


def silent_shot_time(shot: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    action_scale = str(shot.get("action_scale") or cfg.get("default_action_scale") or "medium").lower()
    action_seconds_map = {
        "none": 0.4,
        "small": 0.8,
        "medium": 1.6,
        "large": 2.8,
    }
    warnings = []
    if action_scale not in action_seconds_map:
        warnings.append(f"unknown action_scale {action_scale!r}; medium used")
        action_scale = "medium"
    action_seconds = _seconds(
        shot.get("action_seconds", cfg.get(f"action_{action_scale}_seconds", action_seconds_map[action_scale])),
        "action_seconds", maximum=600.0)
    gaze_shifts = shot.get("gaze_shift_count")
    if gaze_shifts is None:
        degrees = _finite_number(shot.get("gaze_shift_degrees", 0) or 0,
                                 "gaze_shift_degrees")
        gaze_seconds = min(1.2, abs(degrees) / 90.0 * 0.6)
        gaze_detail = {"gaze_shift_degrees": degrees}
    else:
        if isinstance(gaze_shifts, bool) or not isinstance(gaze_shifts, int) \
                or not 0 <= gaze_shifts <= 1000:
            raise ValueError("gaze_shift_count must be an integer 0..1000")
        gaze_seconds = min(1.4, gaze_shifts * 0.35)
        gaze_detail = {"gaze_shift_count": gaze_shifts}
    emotional_pause = _seconds(
        shot.get("emotional_pause_seconds", cfg.get("silent_emotional_pause_seconds", 0.7)) or 0,
        "emotional_pause_seconds", maximum=600.0)
    environment = _seconds(
        shot.get("environmental_rhythm_seconds",
                 cfg.get("environmental_silence_seconds", 0.5)) or 0,
        "environmental_rhythm_seconds", maximum=600.0)
    total = action_seconds + gaze_seconds + emotional_pause + environment
    return {
        "action_scale": action_scale,
        "action_seconds": round(action_seconds, 3),
        **gaze_detail,
        "gaze_shift_seconds": round(gaze_seconds, 3),
        "emotional_pause_seconds": round(emotional_pause, 3),
        "environmental_rhythm_seconds": round(environment, 3),
        "silent_action_seconds": round(total, 3),
        "warnings": warnings,
    }


def shot_timing(shot: dict[str, Any], cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = cfg or {}
    dialogue = speech_time(shot.get("dialogue", ""), cfg)
    narration = speech_time(shot.get("narration", ""), cfg)
    handles = {
        key: round(_seconds(shot.get(key, cfg.get(key, 0)) or 0, key,
                            maximum=600.0), 3)
        for key in (
            "head_handle_seconds",
            "tail_handle_seconds",
            "reaction_seconds",
            "environmental_silence_seconds",
        )
    }
    speech_seconds = dialogue["recommended_read_seconds"] + narration["recommended_read_seconds"]
    silent = silent_shot_time(shot, cfg)
    if speech_seconds > 0:
        performance_seconds = speech_seconds + handles["reaction_seconds"] + handles["environmental_silence_seconds"]
        basis = "dialogue_narration"
    else:
        performance_seconds = silent["silent_action_seconds"]
        basis = "silent_action_gaze_emotion_environment"
    total = handles["head_handle_seconds"] + handles["tail_handle_seconds"] + performance_seconds
    max_shot = _seconds(shot.get("max_shot_seconds",
                                 cfg.get("max_shot_seconds", 10)) or 10,
                        "max_shot_seconds", maximum=3600.0)
    if max_shot <= 0:
        raise ValueError("max_shot_seconds must be positive")
    split_required = total > max_shot
    available_speech = max(
        1.0,
        max_shot
        - handles["head_handle_seconds"]
        - handles["tail_handle_seconds"]
        - handles["reaction_seconds"]
        - handles["environmental_silence_seconds"],
    )
    dialogue_segments = (
        split_speech(shot.get("dialogue", ""), cfg, max_speech_seconds=available_speech)
        if split_required and shot.get("dialogue")
        else []
    )
    narration_segments = (
        split_speech(shot.get("narration", ""), cfg, max_speech_seconds=available_speech)
        if split_required and shot.get("narration")
        else []
    )
    warnings = dialogue["warnings"] + narration["warnings"] + silent["warnings"]
    return {
        # Aggregate fields retained for baseline consumers.
        "estimated_character_count": dialogue["estimated_character_count"]
        + narration["estimated_character_count"],
        "pause_points": dialogue["pause_points"] + narration["pause_points"],
        "recommended_read_seconds": round(speech_seconds, 3),
        "pause_seconds": round(dialogue["pause_seconds"] + narration["pause_seconds"], 3),
        **handles,
        "total_shot_seconds": round(total, 3),
        "dialogue": dialogue,
        "narration": narration,
        "silent_shot": silent,
        "timing_basis": basis,
        "max_shot_seconds": max_shot,
        "split_suggestion": {
            "required": split_required,
            "reason": (
                f"total_shot_seconds {total:.3f} exceeds max_shot_seconds {max_shot:g}"
                if split_required
                else None
            ),
            "dialogue_segments": dialogue_segments,
            "narration_segments": narration_segments,
            "dialogue_concatenation_matches_source": (
                "".join(item["text"] for item in dialogue_segments) == shot.get("dialogue", "")
                if dialogue_segments
                else None
            ),
            "narration_concatenation_matches_source": (
                "".join(item["text"] for item in narration_segments) == shot.get("narration", "")
                if narration_segments
                else None
            ),
            "story_order_preserved": True,
        },
        "warnings": warnings,
    }
