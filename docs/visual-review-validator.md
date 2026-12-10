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

## Batch execution, checkpoint recovery, and per-batch provenance

For a packet with more than eight frames, use the batch runner. It partitions frames into batches of at most eight images and no more than 20 MiB of image bytes, validates and stages every image before the first provider call, then writes a durable run manifest:

```bash
# Prepare and validate every batch without transmitting images
python -m tools.vision_review_batch \\
  --packet runs/archive/PROJECT/video/visual-review-assistant-packet.json \\
  --workspace runs/archive/PROJECT/video/vision-review-batches \\
  --manifest runs/archive/PROJECT/video/frame-evidence-manifest.json

# Explicitly submit prepared batches
python -m tools.vision_review_batch \\
  --packet runs/archive/PROJECT/video/visual-review-assistant-packet.json \\
  --workspace runs/archive/PROJECT/video/vision-review-batches \\
  --manifest runs/archive/PROJECT/video/frame-evidence-manifest.json \\
  --resume --submit
```

Each batch records its packet hash, sample IDs, image byte total, attempt count, provider response ID/model, reported usage, candidate-response hash, and state. Completed batches are verified and skipped on resume. An exclusive sibling lock prevents two processes from submitting the same workspace concurrently; a crash leaves the lock in place and requires manual reconciliation before removal. Once every batch succeeds, the runner writes `combined-candidate-findings.json`, then automatically runs candidate aggregation and writes `deduplicated-candidate-findings.json`, `candidate-review-index.json`, and an intentionally incomplete `human-decision-template.json`. All three outputs are checkpointed by SHA-256 in the run manifest and checked on resume. The worksheet contains `REQUIRES_*` placeholders and is not valid reviewer input until a human completes every disposition and all frame/category assessments. When `--manifest` is supplied, its SHA-256 and project/video identity must match the source packet; after every batch succeeds, the runner also creates `human-review-workspace.html` and records its SHA-256 in `run-manifest.json`. The HTML is generated only for packets of at most 200 frames. Without `--manifest`, the runner reports `NOT_GENERATED_MANIFEST_REQUIRED`; above 200 frames it reports `NOT_GENERATED_FRAME_LIMIT`. The page is offline and its exported decisions still require the existing human-confirmation compiler, visual-review validator, and M07 provenance checks. The deduplicated file retains the exact candidate response shape accepted by the human-confirmation compiler. Pass that combined file to `tools.visual_review_human_confirm`; it is not reviewer input and does not carry category PASS/FAIL decisions.

**Ambiguous failure handling:** the runner durably records `SUBMITTING` before network I/O. If a request raises an exception or the process exits during submission, its outcome is treated as `UNKNOWN`/reconciliation-required. It is never automatically resent. Inspect the provider console and billing/task history first. If a human decides to retry that exact batch, the command requires both the batch ID and explicit duplicate-charge acknowledgement:

```bash
python -m tools.vision_review_batch \\
  --packet runs/archive/PROJECT/video/visual-review-assistant-packet.json \\
  --workspace runs/archive/PROJECT/video/vision-review-batches \\
  --resume --submit --retry-batch batch-0002 \\
  --confirm-possible-duplicate-charge
```

A retry may create a duplicate provider task or charge. The manifest records that retry as a new attempt. The runner does not claim idempotency from a client-generated request ID. Provider usage values are reported as returned by the endpoint; they are not independently reconciled against an invoice.

The batch workspace contains copies of the exact source JPEG evidence. Keep it with the project archive. Do not modify staged packet or image files: resume rechecks packet hashes, image hashes, and actual JPEG decodability before continuing. The batch runner only prepares/transmits vision requests and aggregates candidate observations. Human confirmation, the existing visual-review validator, and M07 remain mandatory.

## Candidate aggregation, exact deduplication, and evidence index

After every vision batch succeeds, the batch runner automatically creates the deduplicated candidate file and evidence index. If you need to regenerate or independently audit the aggregation, run:

```bash
python -m tools.visual_review_candidate_aggregate \\
  --packet runs/archive/PROJECT/video/visual-review-assistant-packet.json \\
  --candidates runs/archive/PROJECT/video/vision-review-batches/combined-candidate-findings.json \\
  --output-candidates runs/archive/PROJECT/video/deduplicated-candidate-findings.json \\
  --output-index runs/archive/PROJECT/video/candidate-review-index.json

python -m tools.visual_review_human_confirm \\
  --packet runs/archive/PROJECT/video/visual-review-assistant-packet.json \\
  --candidates runs/archive/PROJECT/video/deduplicated-candidate-findings.json \\
  --output runs/archive/PROJECT/video/human-decisions.json \\
  --create-template
```

The aggregate candidate file preserves the exact candidate-response schema, so the existing human confirmation compiler can validate it without treating index metadata as model output. The separate index links every retained candidate to the authoritative sample ID, shot ID, timestamp, purpose, original image filename, category, observation, evidence detail, and confidence. Both output files are created only at new paths; existing files and symlinks are refused.

Only exact normalized duplicates (same sample, category, observation, and evidence detail) are removed. Distinct findings are retained. The index flags multiple distinct findings for one frame/category, a finding and an unobservable declaration for the same frame/category, and a narrow set of opposing state words across frames in the same shot/category. These are **review flags, not semantic contradiction verdicts**. Text heuristics can miss conflicts or raise false positives; inspect the original frames and approved action/state transitions. No finding is automatically confirmed, rejected, or translated into PASS/FAIL.

Use the deduplicated candidate file as the `--candidates` input to the human confirmation compiler. Keep the index beside the worksheet so the reviewer can navigate directly to the supporting frame/time. The existing compiler still requires a human disposition for every retained finding and every unobservable item, plus all eight category assessments for every frame. AI candidate text and aggregation flags never become reviewer decisions.

## Offline browser-based human review workspace

The JSON decision template remains the canonical interchange format. For a more usable review experience, generate a self-contained HTML worksheet that embeds the verified JPEG evidence and runs locally in a browser:

```bash
python -m tools.visual_review_html \\
  --packet runs/archive/PROJECT/video/visual-review-assistant-packet.json \\
  --candidates runs/archive/PROJECT/video/deduplicated-candidate-findings.json \\
  --manifest runs/archive/PROJECT/video/frame-evidence-manifest.json \\
  --output runs/archive/PROJECT/video/human-review-workspace.html
```

Open the generated HTML file in a browser. It displays each candidate finding and unobservable item with its exact frame, shot, timestamp, category, evidence text, and confidence. It also displays every frame with the eight required human continuity assessments. The reviewer must supply a reviewer reference, a disposition and notes for every candidate/unobservable item, and a status for every frame/category. Non-PASS assessments require notes. The page exports `human-decisions.json` matching the existing human-decision contract; the existing CLI remains the authority for cross-field rules and evidence lineage:

```bash
python -m tools.visual_review_human_confirm \\
  --packet runs/archive/PROJECT/video/visual-review-assistant-packet.json \\
  --candidates runs/archive/PROJECT/video/deduplicated-candidate-findings.json \\
  --decisions runs/archive/PROJECT/video/human-decisions.json \\
  --manifest runs/archive/PROJECT/video/frame-evidence-manifest.json \\
  --output runs/archive/PROJECT/video/visual-review-input.json
```

The HTML is self-contained and offline: it has no external scripts, fonts, stylesheets, analytics, or network requests. JPEGs are embedded only after manifest identity, SHA-256, byte size, actual JPEG decoding, and dimensions are checked. Limits are 200 frames, 10 MiB per image, and 100 MiB total embedded image bytes. Existing output files are never overwritten. The browser page attempts best-effort local autosave; for durable recovery, export the partial JSON draft and keep it with the source evidence.

The browser worksheet is a convenience interface, not a validator or release gate. It cannot infer correctness, approve AI suggestions, or produce the final visual-review report by itself. The exported JSON must pass `visual_review_human_confirm`, then the reviewer-authored input must pass the existing visual-review validator and M07 provenance checks.

The worksheet now supports version-1 partial drafts through JSON export/import and best-effort localStorage autosave. The portable JSON draft is the recommended recovery mechanism; browser-local data is limited to the same browser profile and may be cleared by browser storage cleanup. Drafts bind project/video identity and the packet, frame-manifest, and candidate-file SHA-256 values. A draft restores only partial form state; it is not a human decision export and cannot bypass the confirmation compiler, visual-review validator, or M07 provenance checks.


## Resumable offline review drafts

The offline HTML worksheet supports two draft recovery paths:

- **Export/import JSON draft:** use “导出审核草稿” to save a portable partial draft and “导入审核草稿” to resume it later, including on another device. This is the recommended durable recovery method.
- **Browser-local autosave:** the page attempts to save each change in the current browser local storage. This is only a convenience for reopening the same browser profile; clearing site data, using private browsing, changing browsers/devices, or browser storage restrictions can remove or prevent this copy. Export JSON regularly when the review matters.

Draft version 1 binds the project ID, video asset ID, review-packet SHA-256, frame-manifest SHA-256, and candidate-file SHA-256. Import rejects a different version, project/video, packet, manifest, candidate set, frame/category coverage, or malformed decision values before changing the worksheet. A valid draft restores only the entered text and selections; blank or unfinished values remain blank. Draft recovery does not create human-decisions.json, does not satisfy the human-confirmation compiler, does not create reviewer input, and cannot set any M07 status. Only the separate final export plus visual_review_human_confirm validation can enter the existing review flow.


### Machine-checkable partial draft contract

Portable partial drafts use `contracts/visual-review-draft.schema.json` and can be checked independently before transfer or archival:

```bash
python -m tools.validate_artifact \\
  --schema visual_review_draft \\
  --input runs/archive/PROJECT/video/visual-review-draft.json
```

The schema deliberately permits empty reviewer identity, blank dispositions, and blank category statuses because a draft may be incomplete. It still requires version 1, all three evidence hashes, project/video identity, a save timestamp, and the complete eight-category structure for each included frame. Passing this schema check means only that the partial draft is structurally valid; it does not mean the review is complete, and it cannot replace `visual-review-human-decisions.schema.json` or the human-confirmation compiler.


## Mobile browser usability and accidental-action safeguards

The offline worksheet includes a narrow-screen layout at viewport widths up to 640 CSS pixels: a single-column reviewer form, compact cards, responsive evidence images, 16px form controls to avoid mobile browser auto-zoom, and touch targets with a 44px minimum height. The header provides a quick-jump selector for the reviewer section, candidate findings, unobservable items, the frame section, and each individual frame. Smooth scrolling is disabled when the operating system requests reduced motion.

The final `human-decisions.json` export validates the required fields first, then asks for explicit confirmation before downloading. The export control is temporarily disabled during the download action to reduce accidental repeated taps. Importing a draft validates it before changing the page; if any current reviewer entries exist, a second confirmation is required before those entries can be overwritten. Cancelling leaves the current form unchanged. This confirmation is an interaction safeguard only; it does not replace command-line schema validation, human-confirmation compilation, visual-review validation, or M07 provenance checks.

These are source-level responsive and interaction safeguards. CI checks generated HTML content and behavior hooks, but does not emulate a real Android browser, test device-specific file-picker/download behavior, or certify actual touch usability. Perform a manual Android check before production use.
## Temporal video-quality review (motion and cut-boundary evidence)

The still-frame review above covers identity, wardrobe, props, screen direction, eyeline, spatial, lighting and camera continuity. It cannot establish motion coherence or physical plausibility. Use the separate temporal review workflow for those judgments:

```bash
python -m tools.temporal_review build \
  --video runs/archive/PROJECT/final.mp4 \
  --timeline runs/project/edit-timeline.json \
  --archive-root runs/archive \
  --output-dir runs/archive/PROJECT/temporal-review

# After a human watches the source video and the ordered evidence page,
# complete temporal-review-input.json with one assessment per clip,
# then validate it:
python -m tools.temporal_review validate \
  --manifest runs/archive/PROJECT/temporal-review/temporal-review-manifest.json \
  --review runs/archive/PROJECT/temporal-review/temporal-review-input.json \
  --output runs/archive/PROJECT/temporal-review/temporal-review-report.json
```

The evidence page includes five summary frames per clip, a default 0.5-second temporal sampling sequence, and denser 0.1-second sampling within 0.5 seconds of adjacent cuts. The default total temporal sample limit is 5,000 frames; the builder refuses larger plans rather than silently truncating them. Use `--motion-interval`, `--boundary-window`, `--boundary-interval`, or `--max-temporal-frames` only when the review plan requires it.

The human reviewer must explicitly assess six categories for every clip: motion coherence, physical plausibility, temporal stability/flicker, anatomy and geometry stability, prompt adherence, and style fidelity. Every FAIL, BLOCKED or NOT RUN requires a written explanation. A complete PASS is still a reviewer-authored judgment, not an automatic AI verdict. Dense stills are temporal sampling evidence, not a substitute for watching the actual video at normal speed.

Pass all three temporal artifacts to M07 using `--temporal-review-manifest`, `--temporal-review-input`, and `--temporal-review-report`. Release-time validation re-extracts every summary and dense temporal frame from the current final video and approved timeline, verifies all frame/HTML hashes and decodability, and reproduces the human report from the exact input.
