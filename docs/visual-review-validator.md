# Evidence-linked Visual Review Validator

## Purpose

`tools/visual_review_validator.py` converts a human-authored frame review into a machine-checked report. It does not use computer vision to decide whether a frame is correct.

## Required review categories

For every frame in the evidence manifest, provide a status for:

- Character identity
- Wardrobe
- Prop continuity
- Screen direction
- Eyeline
- Spatial continuity
- Lighting continuity
- Camera continuity

Each status is `PASS`, `FAIL`, `BLOCKED`, or `NOT RUN`. A complete PASS requires every category for every extracted frame to be PASS.

## Run

```bash
python -m tools.visual_review_validator \\
  --manifest path/to/frame-evidence/frame-evidence-manifest.json \\
  --review path/to/visual-review-input.json \\
  --output path/to/visual-review-report.json
python -m tools.validate_artifact --schema visual_review_report --input path/to/visual-review-report.json
```

The validator verifies project/video identity, exact frame sample coverage, the declared SHA-256 for each frame, and the actual on-disk bytes. It rejects missing, extra, duplicate, or tampered frame evidence. It records category summaries and failed assessments.

## Acceptance boundary

This tool validates the integrity and completeness of reviewer-supplied visual findings. It does not inspect image semantics, recognize people/objects, or independently judge continuity. A PASS means all declared reviewer assessments are PASS and tied to the exact extracted frame bytes; it does not prove the reviewer judgment is correct.

## Multimodal review packet (candidate findings only)

Before a human reviewer writes `visual-review-input.json`, compile a frame-and-context packet:

```bash
python -m tools.visual_review_assistant_pack \\
  --manifest runs/archive/PROJECT/video/frame-evidence-manifest.json \\
  --continuity-sequence runs/project/continuity-sequence.json \\
  --output runs/archive/PROJECT/video/visual-review-assistant-packet.json
```

The compiler validates the frame-manifest and continuity contracts, project identity, frame file containment, regular-file status, byte size, and SHA-256. Each frame entry is linked to its sample ID, shot ID, timestamp, purpose, and the approved character/prop states, shot specification, camera-side/eyeline/screen-direction context, and planned events for that shot.

Attach the exact image files referenced by the packet to a multimodal vision model and provide the packet's `model_instructions`. The model response is restricted to candidate observations with a sample ID, category, visible evidence detail, confidence, and mandatory human confirmation; it has no PASS/FAIL or release-decision field. Unobservable categories must be reported as unobservable rather than guessed.

This is a packet compiler, not an AI inference integration: it does not call a vision model, upload images, or author the human review input. A human must inspect candidate findings and create the existing `visual-review-input.json`; the existing validator and M07 release gate remain authoritative. The tool reports `READY_FOR_MULTIMODAL_REVIEW`, never visual acceptance.
