# Temporal motion and cut-boundary review

## Purpose

`tools.temporal_review` prepares hash-bound temporal evidence from a real final MP4 and the approved M06 timeline. It extends the five-position per-clip summary with a denser ordered motion sequence and high-density sampling around adjacent hard cuts.

The default sampling profile is:

- Five summary positions per clip: 10%, 30%, 50%, 70%, and 90%.
- Motion sequence: one rendered frame every 0.5 seconds inside each video clip.
- Adjacent hard-cut window: 0.5 seconds on each side of the cut, sampled every 0.1 seconds (up to 11 frames per cut).
- Maximum 5,000 temporal frames by default. If the plan exceeds the limit, the build is blocked rather than silently dropping evidence.

Only adjacent clips on the same video track whose outgoing end and incoming start agree within 1 ms are treated as a hard cut. Gaps, overlaps, transitions, and multi-track composites are not silently relabelled as cuts.

## Build

```bash
python -m tools.temporal_review build \
  --video path/to/rendered.mp4 \
  --timeline path/to/edit-timeline.json \
  --archive-root runs/archive \
  --output-dir acceptance-run/temporal-review \
  --motion-interval 0.5 \
  --boundary-window 0.5 \
  --boundary-interval 0.1 \
  --max-temporal-frames 5000
```

The output includes:

- `temporal-review-manifest.json`: binds video/timeline/source-asset identity, per-clip summary frames, dense motion samples, cut-boundary frames, timestamps, dimensions, and hashes.
- `temporal-review.html`: self-contained offline visual worksheet with per-clip summaries, ordered motion frames, and dense cut-boundary frames.

For every dense sample, the manifest records the clip/shot/track, rendered timestamp, linearly mapped source timestamp, sample purpose, optional boundary ID, JPEG SHA-256, byte size, and decoded dimensions. Source assets are checked against the archive before extraction.

## Human review

The manifest does not create human judgements. Create `temporal-review-input.json` using the `temporal_review_input` contract. There must be exactly one assessment for every clip, with explicit status and notes for non-PASS outcomes across:

- `motion_coherence`
- `physical_plausibility`
- `temporal_stability`
- `anatomy_geometry_stability`
- `prompt_adherence`
- `style_fidelity`

The review input must bind the exact manifest SHA-256, timeline SHA-256, video SHA-256, reviewer identity, and review time. Validate it:

```bash
python -m tools.temporal_review validate \
  --manifest acceptance-run/temporal-review/temporal-review-manifest.json \
  --review path/to/temporal-review-input.json \
  --output acceptance-run/temporal-review/temporal-review-report.json
```

## M07 release handoff

Pass all three temporal review artifacts to the release gate:

```bash
python -m tools.release_gate \
  ...required existing evidence arguments... \
  --edit-timeline path/to/edit-timeline.json \
  --asset-archive-dir runs/archive \
  --temporal-review-manifest acceptance-run/temporal-review/temporal-review-manifest.json \
  --temporal-review-input path/to/temporal-review-input.json \
  --temporal-review-report acceptance-run/temporal-review/temporal-review-report.json \
  --output acceptance-run/release-gate-report.json
```

At release time M07 rechecks every summary and dense JPEG file, the HTML artifact, current video/timeline hashes, source archive, and deterministic regeneration of the entire temporal evidence manifest. Modified, missing, unsafe, or non-reproducible evidence is blocked.

## Acceptance boundary

Dense sampling improves temporal visibility; it is not continuous full-frame analysis. A 0.5-second sample interval can miss brief defects between samples. The 0.1-second cut window only examines adjacent hard-cut neighborhoods. It does not prove transition quality for dissolves, speed ramps, overlays, camera motion, character action, physics, audio synchronization, or prompt adherence. A human reviewer must play the actual video and assess the required categories. A temporal review PASS means only that the reviewer marked all declared categories PASS and that the review is tied to reproducible evidence; it is not an independent machine judgement.
