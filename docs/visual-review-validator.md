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
