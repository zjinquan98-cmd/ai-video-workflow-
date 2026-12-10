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

## Human confirmation of AI candidate findings

The vision model output is advisory and must never be copied directly into the reviewer-authored input. Use the human-confirmation tool to create an intentionally incomplete decision worksheet:

```bash
python -m tools.visual_review_human_confirm \\
  --packet runs/archive/PROJECT/video/visual-review-assistant-packet.json \\
  --candidates runs/archive/PROJECT/video/vision-candidate-findings.json \\
  --create-template \\
  --output runs/archive/PROJECT/video/visual-review-human-decisions.json
```

Edit the worksheet manually. Replace every `REQUIRES_*` placeholder, identify the human reviewer and UTC review time, and explicitly assign one status to all eight categories for every frame. Add a non-empty explanation for every `FAIL`, `BLOCKED`, or `NOT RUN` decision.

Every AI candidate finding must receive exactly one human disposition:

- `CONFIRMED`: the corresponding category must be `FAIL`.
- `REJECTED`: record why the model suggestion was not supported.
- `NEEDS_RECHECK`: the corresponding category must be `BLOCKED` or `NOT RUN`.

Every model-reported unobservable item must also be acknowledged or disputed. Acknowledging an unobservable item requires `BLOCKED` or `NOT RUN` for that category. AI output never supplies a category status.

Compile the completed human decisions into the existing reviewer input contract:

```bash
python -m tools.visual_review_human_confirm \\
  --packet runs/archive/PROJECT/video/visual-review-assistant-packet.json \\
  --candidates runs/archive/PROJECT/video/vision-candidate-findings.json \\
  --decisions runs/archive/PROJECT/video/visual-review-human-decisions.json \\
  --manifest runs/archive/PROJECT/video/frame-evidence-manifest.json \\
  --output runs/archive/PROJECT/video/visual-review-input.json
```

The compiler checks packet/manifest identity and hashes, re-verifies the actual frame bytes, validates the candidate response against the packet's restricted response schema, requires complete human dispositions and all eight explicit category assessments for every frame, and enforces the status/disposition consistency rules. It then emits the existing `visual-review-input.json` format. Run the existing `visual_review_validator` afterward; its report and the M07 release gate remain authoritative.

The generated worksheet deliberately contains invalid `REQUIRES_*` sentinels. It cannot be compiled until a human replaces them with explicit decisions. The tool does not call a vision model, does not infer human decisions, and does not grant release approval.

Once the packet is ready, the optional real vision-model call is an explicit, separate step. It sends actual JPEG bytes to the endpoint configured in the local environment:

```bash
python -m adapters.openai_compatible_vision_review \\
  --packet runs/archive/PROJECT/video/visual-review-assistant-packet.json \\
  --output runs/archive/PROJECT/video/vision-candidate-findings.json \\
  --submit
```

The `--submit` flag is mandatory; without it, no image is transmitted. The adapter has bounded image count/size limits and validates image bytes before upload. Confirm that the configured endpoint is trusted, that the selected model supports image input, and that its usage charges are acceptable. Repository tests use a local mock server only; no live provider call has been verified.

The complete sequence is therefore: compile packet → optionally obtain AI candidate findings → create and complete the human decision worksheet → compile the reviewer input → run the existing validator → run M07. If no vision model is configured or image transmission is not approved, skip the AI step and perform the human review directly.
