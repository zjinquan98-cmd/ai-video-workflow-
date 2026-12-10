# Media Frame Evidence Collection

## Purpose

`tools/media_frame_sampler.py` extracts still frames from a real video at reviewer-authored timestamps. It produces hash-addressed image files and a manifest suitable for human or vision-assisted review.

## Plan

Create JSON conforming to `contracts/frame-sample-plan.schema.json`. Each sample specifies a unique safe `sample_id`, `shot_id`, timestamp in seconds, and purpose (`shot_start`, `shot_midpoint`, `shot_end`, `visual_event`, `continuity_check`, or `custom`).

## Run

```bash
python -m tools.media_frame_sampler \
  --video path/to/rendered-video.mp4 \
  --plan path/to/frame-sample-plan.json \
  --output-dir path/to/frame-evidence
python -m tools.validate_artifact --schema media_frame_evidence --input path/to/frame-evidence/frame-evidence-manifest.json
```

The sampler validates timestamps against video duration, extracts frames using ffmpeg, probes image dimensions, hashes every frame with SHA-256, and writes a schema-validated manifest containing media and tool metadata. Existing non-empty output directories are protected unless `--overwrite` is specified.

## Acceptance boundary

A frame manifest proves which stills were extracted from which input video and at what timestamps. It does not establish that a character, prop, costume, eyeline, screen direction, lighting setup, or camera move is correct. A human reviewer or a separately validated vision system must inspect the extracted images and record findings. Extraction success is not visual-quality PASS.
