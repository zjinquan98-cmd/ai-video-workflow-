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

## Build a review plan from the approved M06 timeline

Every video clip in the edit timeline should include an explicit `shot_id`. This preserves the mapping from the final edit back to the generated shot asset. Build a deterministic three-point review plan (near start, midpoint, near end) for each video clip:

```bash
python -m tools.frame_sample_plan_builder \
  --timeline path/to/edit-timeline.json \
  --video-asset-id final-video-001 \
  --output path/to/frame-sample-plan.json
```

The builder converts seconds, milliseconds, or frame-based timeline positions to seconds, sorts the sample points by final timeline time, and refuses video clips without safe explicit shot IDs. It does not inspect the video. Feed the resulting plan into `tools.media_frame_sampler` to extract hash-addressed stills from the actual final render.

## Acceptance boundary

A frame manifest proves which stills were extracted from which input video and at what timestamps. It does not establish that a character, prop, costume, eyeline, screen direction, lighting setup, or camera move is correct. A human reviewer or a separately validated vision system must inspect the extracted images and record findings. Extraction success is not visual-quality PASS.

## Release-time frame-byte verification

The release gate does not trust the frame manifest's declared dimensions or a `.jpg` filename. For every sample it rechecks the file's size and SHA-256, uses `ffprobe` to require the JPEG/MJPEG codec and read the actual width/height, and fully decodes the image with FFmpeg (`-xerror`). A missing/undecodable/non-JPEG image is `BLOCKED`; a valid image whose decoded dimensions differ from the manifest is `FAIL`. This closes the gap where arbitrary bytes renamed `.jpg`, or a forged dimension declaration, could previously pass hash-only checks. FFmpeg/ffprobe must therefore be available at release validation time.
