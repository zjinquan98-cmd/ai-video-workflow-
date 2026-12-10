# Unified Media Acceptance Pipeline

## Purpose

`tools/media_acceptance_pipeline.py` composes existing project components into one repeatable local preparation run. It does not replace the individual analyzers.

## Inputs

- A real rendered video file.
- An approved M06 edit timeline JSON with traceable `shot_id` values.
- A continuity sequence JSON that passes `ContinuityEngine`.
- A unique video asset ID and a new output directory.

## Run

```bash
python -m tools.media_acceptance_pipeline \
  --video path/to/rendered.mp4 \
  --timeline path/to/edit-timeline.json \
  --continuity-sequence path/to/continuity-sequence.json \
  --video-asset-id rendered-cut-v1 \
  --asset-archive-root runs/archive \
  --output-dir path/to/acceptance-run
```

When `--asset-archive-root` is supplied, the pipeline first verifies every M06 video clip's source asset ID and version against the archived manifest, recomputes each source file's SHA-256 and size, probes the actual media duration, and checks source-in/source-out boundaries and clip duration mapping. A mismatch blocks the run before the review workspace is created. If the archive root is omitted, the report marks this stage `NOT RUN`; the release gate will not allow an overall PASS without the separate archive check.

The output package contains a timeline asset provenance report, objective technical QC, a deterministic frame sample plan, hash-addressed JPEG evidence, an evidence-linked visual-review packet, an offline human-review HTML worksheet, an explicitly empty manual candidate file, and a prepared vision-review workspace.

The HTML worksheet embeds the sampled frames and approved continuity context for local, offline review. Its candidate list is intentionally empty: no vision model was called and no AI findings are implied. A reviewer can assess the eight continuity categories per frame, export the human decision JSON, and then validate/compile it with the existing human-confirmation tools. The worksheet does not make a release decision.

## Human review and optional synchronization checks

1. Open `human-review-workspace.html` locally in a browser. It is self-contained and works offline. Review every sampled frame against its continuity context; the eight categories must receive explicit human decisions. The candidate file is deliberately empty because this run made no vision-provider request.
2. Export `human-decisions.json` from the worksheet. Keep it with the complete acceptance output directory; it is bound to the packet and frame hashes.
3. Compile the human decisions and validate the result:

```bash
python -m tools.visual_review_human_confirm \
  --packet acceptance-run/frame-evidence/visual-review-assistant-packet.json \
  --candidates acceptance-run/manual-review-candidates.json \
  --decisions path/to/human-decisions.json \
  --manifest acceptance-run/frame-evidence/frame-evidence-manifest.json \
  --output acceptance-run/visual-review-input.json

python -m tools.visual_review_validator \
  --manifest acceptance-run/frame-evidence/frame-evidence-manifest.json \
  --review acceptance-run/visual-review-input.json \
  --output acceptance-run/visual-review-report.json
```

A visual-review report of `PASS` means the explicitly reviewed sampled frames passed the configured categories. It does not prove every frame, motion event, or audio cue is correct, and it is not by itself a release decision.

For audio-event timing, use `docs/media-sync-analyzer.md` as a separate optional stage. A reviewer must first mark the visual event time from frame-by-frame inspection and author a marker JSON (see `examples/sync-marker-set.example.json`). Then run:

```bash
python -m tools.media_sync_analyzer \
  --video path/to/rendered-video.mp4 \
  --markers path/to/reviewed-sync-markers.json \
  --output path/to/media-sync-report.json
```

This measures audio onset relative to human-authored visual timestamps; it is not automatic lip-sync recognition. No marker timestamps or expected offsets should be invented by the pipeline.

## Safety and acceptance boundaries

- This command does **not** submit images to a vision provider. It calls `run_batch_review(..., submit=False)` only to prepare the offline workspace.
- It does not spend provider credits, transmit media, or make a release decision.
- The pipeline report status `READY_FOR_HUMAN_REVIEW` is never an overall quality PASS.
- Technical QC may independently be `REVIEW_REQUIRED`; the pipeline still packages evidence for review.
- The generated offline worksheet contains no AI findings; it is a manual review surface only. Visual AI suggestions, if separately obtained later, are not final findings. Human review and confirmation remain mandatory.
- The continuity engine validates structured state/event lineage; it does not inspect pixels or prove that the video matches the continuity plan.
- The audio sync analyzer remains a separate measured-event workflow because it requires reviewer-authored visual event markers.

The output directory must not already exist. Failed runs preserve partial evidence for diagnosis rather than deleting files.

## Final M07 release-gate handoff

The offline preparation pipeline intentionally stops before release. After the human worksheet has been completed and exported, run the following sequence from the repository root (replace paths with the actual evidence paths):

```bash
# 1. Compile the completed human decisions. This rejects missing categories,
#    missing frames, stale packet/manifest hashes, and unresolved placeholders.
python -m tools.visual_review_human_confirm \
  --packet acceptance-run/frame-evidence/visual-review-assistant-packet.json \
  --candidates acceptance-run/manual-review-candidates.json \
  --decisions path/to/human-decisions.json \
  --manifest acceptance-run/frame-evidence/frame-evidence-manifest.json \
  --output acceptance-run/visual-review-input.json

# 2. Validate the reviewer-authored input against the actual extracted frames.
python -m tools.visual_review_validator \
  --manifest acceptance-run/frame-evidence/frame-evidence-manifest.json \
  --review acceptance-run/visual-review-input.json \
  --output acceptance-run/visual-review-report.json

# 3. Measure audio-event onset using reviewer-authored visual event timestamps.
#    This is a separate stage; do not invent markers or timestamps.
python -m tools.media_sync_analyzer \
  --video path/to/rendered-video.mp4 \
  --markers path/to/reviewed-sync-markers.json \
  --output acceptance-run/media-sync-report.json

# 4. Run the authoritative M07 evidence-aggregated release gate.
python -m tools.release_gate \
  --video path/to/rendered-video.mp4 \
  --continuity-sequence path/to/continuity-sequence.json \
  --frame-manifest acceptance-run/frame-evidence/frame-evidence-manifest.json \
  --edit-timeline path/to/edit-timeline.json \
  --frame-sample-plan acceptance-run/frame-sample-plan.json \
  --visual-review-report acceptance-run/visual-review-report.json \
  --visual-review-input acceptance-run/visual-review-input.json \
  --media-sync-report acceptance-run/media-sync-report.json \
  --technical-qc-report acceptance-run/media-technical-qc-report.json \
  --audio-review-input acceptance-run/audio-review-input.json \
  --audio-review-report acceptance-run/audio-review-report.json \
  --shot-acceptance-dir path/to/project-archive \
  --output acceptance-run/release-gate-report.json

python -m tools.validate_artifact \
  --schema release_gate_report \
  --input acceptance-run/release-gate-report.json
```

The release gate is authoritative; READY_FOR_HUMAN_REVIEW from this preparation pipeline is not. The gate requires the same exact video bytes across the frame manifest, visual review, sync report, and technical QC report; the approved timeline and freshly reproducible sample plan; complete per-shot start/midpoint/end coverage; and one identity-matched, hash-verified per-shot acceptance report for every ordered shot. The project archive must contain the archived media and each <shot_id>/shot-acceptance.json expected by the gate.

A missing sync report, missing per-shot acceptance report, incomplete human assessment, unresolved technical finding, stale hash, or any non-PASS mandatory check prevents an overall release PASS. A FAIL, BLOCKED, NOT RUN, or REVIEW_REQUIRED result must remain visible and be resolved with new evidence; never edit a report status by hand to force a pass. See docs/release-gate.md for the authoritative check definitions and status precedence.

The generated pipeline workspace is a preparation package, not a complete production archive. It does not manufacture per-shot acceptance reports, sync markers, provider provenance, or human judgments. No live vision provider is required for this workflow.

## Paired source-to-render frame comparison

When `--asset-archive-root` is supplied, the pipeline also creates:

- `source-render-comparison/source-render-frame-comparison.json`: a hash-bound manifest for each source/render frame pair.
- `source-render-comparison/source-render-frame-comparison.html`: a self-contained offline side-by-side review page.

For every video clip, three deterministic positions are sampled (5%, 50%, and 95% of the declared clip interval). The source timestamp is mapped through `source_in/source_out`; the final timestamp is mapped through `timeline_start/timeline_end`. Both extracted JPEGs are probed for decodability and dimensions and receive independent SHA-256 hashes. The manifest also binds the timeline hash, final-video hash, and archived source asset hash.

Open the HTML file locally and compare the source frame with the corresponding final-render frame. This is evidence preparation only: no image similarity threshold or automatic edit-correctness decision is asserted. Transitions, speed changes, overlays, audio, and motion between the sampled instants still require dedicated review. If the archive root is omitted, this comparison stage is explicitly `NOT RUN`.

## Dense temporal motion and cut-boundary evidence

When `--asset-archive-root` is supplied, the acceptance pipeline now also invokes the canonical `tools.temporal_review` builder and writes:

- `temporal-review/temporal-review-manifest.json`
- `temporal-review/temporal-review.html`

In addition to the existing five summary positions per clip, the default evidence samples the rendered video every 0.5 seconds within each clip and samples adjacent hard-cut neighborhoods every 0.1 seconds across a 0.5-second window on either side. The default maximum is 5,000 temporal frames; exceeding the cap blocks the run instead of silently reducing coverage.

The HTML contains separate ordered sections for the motion sequence and cut-boundary sequence. The manifest binds each image to its video/timeline/source archive identities, clip/shot/track, source and render timestamps, image hash, byte size, and decoded dimensions. M07 can independently rebuild and verify the temporal manifest using the current media inputs.

This remains a human-review preparation stage. It does not infer motion coherence, physical plausibility, anatomy stability, camera movement, transition quality, or prompt adherence. A 0.5-second interval is not frame-by-frame coverage. See `docs/temporal-video-quality-review.md` for the review-input contract and M07 handoff.

