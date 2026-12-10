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

## Safety and acceptance boundaries

- This command does **not** submit images to a vision provider. It calls `run_batch_review(..., submit=False)` only to prepare the offline workspace.
- It does not spend provider credits, transmit media, or make a release decision.
- The pipeline report status `READY_FOR_HUMAN_REVIEW` is never an overall quality PASS.
- Technical QC may independently be `REVIEW_REQUIRED`; the pipeline still packages evidence for review.
- The generated offline worksheet contains no AI findings; it is a manual review surface only. Visual AI suggestions, if separately obtained later, are not final findings. Human review and confirmation remain mandatory.
- The continuity engine validates structured state/event lineage; it does not inspect pixels or prove that the video matches the continuity plan.
- The audio sync analyzer remains a separate measured-event workflow because it requires reviewer-authored visual event markers.

The output directory must not already exist. Failed runs preserve partial evidence for diagnosis rather than deleting files.
