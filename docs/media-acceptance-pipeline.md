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
  --output-dir path/to/acceptance-run
```

The output package contains objective technical QC, a deterministic frame sample plan, hash-addressed JPEG evidence, an evidence-linked visual-review packet, an offline human-review HTML worksheet, an explicitly empty manual candidate file, and a prepared vision-review workspace.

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
