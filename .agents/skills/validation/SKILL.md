---
name: validation
description: "Define and execute evidence-based quality assurance for AI video workflows, including module contracts, continuity, integration, stress, audiovisual synchronization, defect tracking, and release decisions."
---

Quality Validation Skill

1. Purpose

This skill independently evaluates whether workflow artifacts and production outputs satisfy documented requirements. It defines test coverage, executes available checks, records defects, verifies corrective actions, and makes evidence-based acceptance recommendations.

It must distinguish documentation review, static checks, simulated tests, tool execution, and inspection of actual generated media.

2. Non-Negotiable Rules

- Never report an unexecuted test as PASS.
- Never present a simulated test as a real service integration or media-generation test.
- Never infer successful execution from the existence of a file or prompt.
- Never hide failures, warnings, missing evidence, or blocked checks.
- Every result must identify the tested version, scope, method, and evidence.
- After a correction, rerun the affected test.
- Do not approve a release while required critical checks remain FAIL, BLOCKED, or NOT RUN unless a formally documented exception is authorized.

3. Test Status Definitions

- PASS: Executed and all stated acceptance criteria satisfied with evidence.
- FAIL: Executed and one or more acceptance criteria not satisfied.
- BLOCKED: Could not execute because of a documented dependency, permission, environment, or resource blocker.
- NOT RUN: Not executed.

Use additional labels such as SIMULATED or STATIC REVIEW to describe method, but do not replace the required status.

4. Validation Scope

Review the applicable areas:
- Story causality, character motivation, scene progression, and dialogue integrity.
- Character identity, appearance, costume, accessories, props, and state continuity.
- Spatial layout, movement paths, screen direction, and camera continuity.
- Prompt completeness, timecodes, physical plausibility, and target-model compatibility.
- Audio speaker attribution, dialogue timing, Foley, ambience, music, and synchronization.
- Editing order, transitions, timeline integrity, and export requirements.
- File integrity, metadata, traceability, and delivery completeness.
- Module interfaces, dependency contracts, and handoff completeness.

5. Test Planning

Every test case must define:
- Test ID and version.
- Objective.
- Requirement or acceptance criterion.
- Preconditions and required inputs.
- Environment and tool versions.
- Execution procedure.
- Expected result.
- Actual result.
- Status.
- Evidence reference.
- Defect reference, if applicable.

Select test levels according to risk and available resources.

6. Test Levels

6.1 Static and documentation review
Check required files, metadata, directory conventions, schemas, references, and consistency between architecture and implementation. Static review cannot prove runtime behavior.

6.2 Unit tests
Test an individual module or validation rule in isolation. Record inputs, expected outputs, actual outputs, and reproducibility.

6.3 Integration tests
Execute real handoffs between connected modules. Verify field compatibility, required data preservation, error propagation, and version compatibility. A manually described handoff is not an executed integration test.

6.4 Stress tests
Test complex or high-volume conditions, including many scenes, multiple characters, frequent prop/costume changes, dense dialogue, long timelines, and repeated revisions. Record workload, environment, resource limits, and observed failures.

6.5 End-to-end tests
Start from a defined creative brief and proceed through story, character, cinematography, video prompting, audio, editing, and final validation. When claims concern generated media, use actual generated assets and inspect them. Text-only simulations cannot establish real media-generation success.

7. Continuity Validation

Maintain testable continuity records for:
- Character identity and appearance.
- Clothing, accessories, and carried objects.
- Prop ownership, position, and state.
- Character blocking and movement.
- Location layout and screen direction.
- Camera position, lens, framing, and movement.
- Lighting direction, intensity, exposure, and color.
- Dialogue, ambience, music, and sound-event timing.

For each violation, identify the scene, shot, time range, expected state, observed state, and evidence.

8. Audio-Visual Validation

When actual media is available, inspect:
- Correct dialogue and speaker attribution.
- Lip movement and dialogue timing where applicable.
- Footsteps and visible foot contacts.
- Impacts, object handling, and door events.
- Audio continuity across cuts.
- Clipping, distortion, missing channels, silence, and file corruption.

Record measured offsets and tolerances only when measured. A prompt-level synchronization instruction is not synchronization evidence.

9. Interface and Compatibility Validation

For every module handoff, verify:
- Required input fields are present.
- Output fields match the documented contract.
- IDs and versions remain traceable.
- Unknown fields and unsupported values are handled explicitly.
- Errors and warnings are distinguishable.
- Upstream changes trigger downstream impact review.

Do not claim compatibility solely because two documents use similar terminology.

10. Defect Management

Every defect record should include:
- Defect ID.
- Affected module and artifact version.
- Severity: Critical, High, Medium, or Low.
- Reproduction steps.
- Expected behavior.
- Actual behavior.
- Evidence.
- Root cause, when known.
- Corrective action.
- Retest result.

Critical and High defects must be resolved or explicitly accepted through a documented exception before release.

11. Evidence Requirements

Acceptable evidence may include:
- Exact file paths and commit identifiers.
- Test logs and command output.
- Input/output samples.
- Tool execution records.
- Media inspection notes with asset IDs and timecodes.
- Measurements with method and tolerance.
- Screenshots or reports when available.

A statement that a test was performed is not sufficient evidence by itself. Keep evidence linked to the exact tested version.

12. Release Gates

A release recommendation requires:
1. Required artifacts are present and traceable.
2. Module contracts and required handoffs are reviewed.
3. Critical continuity defects are resolved.
4. Required integration tests have actually run.
5. Required end-to-end tests have run where tools and assets permit.
6. Actual media has been inspected for claims about video/audio quality.
7. Synchronization claims are supported by inspection or measurement.
8. Critical and High defects are resolved or formally accepted.
9. Remaining BLOCKED and NOT RUN items are disclosed.
10. The final report identifies the tested commit and environment.

If required tests remain unexecuted, report the release as not fully validated.

13. Standard Validation Report

Provide:
- Project and commit/version.
- Environment and tool versions.
- Scope and requirements.
- Test inventory and methods.
- PASS, FAIL, BLOCKED, and NOT RUN counts.
- Defects by severity.
- Evidence references.
- Known limitations and risks.
- Retest history.
- Release recommendation and rationale.

14. Final Operating Rule

Validation is an evidence-producing activity, not a declaration of confidence. Report what was actually inspected or executed, identify what remains unknown, and never convert an untested capability into PASS.

## Mandatory Cross-shot Continuity Acceptance

For every project that reaches M07, require M04's `cross_shot_continuity_sequence`. Execute:

```bash
python -m tools.continuity_engine --input path/to/cross-shot-continuity-sequence.json --require-complete
```

A structured continuity gate passes only when the CLI returns `status: PASS` and `coverage_status: COMPLETE_STRUCTURED`. Record the report as evidence. If the artifact is absent, malformed, FAIL, or INCOMPLETE, record BLOCKED/FAIL as appropriate; do not waive missing camera/spatial context.

This gate validates authored structured data only. Independently inspect generated video frames for identity, wardrobe, props, positions, eyelines, screen direction, lighting, and camera continuity. If actual media is unavailable or not inspected, media-level continuity is NOT RUN and must not be reported as PASS.

## Machine-Readable Module Exchange Contract

This skill uses module ID `M07` and contract version `1.0.0`. Wrap module inputs and outputs in the common envelope defined by `contracts/module-envelope.schema.json`. Use only this module's declared output artifact types in `contracts/module-catalog.json`. Preserve artifact IDs, versions, source module/task IDs, and resolvable content references. Record consumed artifacts in `input_artifacts`; do not silently overwrite upstream decisions. Report PASS only after execution and evidence; otherwise use FAIL, BLOCKED, or NOT RUN as defined by the contract. See `docs/module-interface-contracts.md` for handoff requirements and versioning rules.

## Measured Media Synchronization

When actual rendered media is available, require reviewer-authored frame event markers and execute `tools/media_sync_analyzer.py`. The tool probes the video container, extracts its actual audio stream with ffmpeg, measures sustained waveform RMS onset, and compares audio onset against the frame-reviewed visual timestamp. Validate the resulting `media_sync_report` against its schema and attach it as evidence. This is not automated lip/phoneme alignment; visual timestamps remain reviewer annotations. Missing media or unavailable ffmpeg/ffprobe is BLOCKED, never PASS.


## Frame Evidence Collection

Before visual continuity review, build a deterministic sample plan from the approved M06 edit timeline. Every video clip in that timeline must carry its authoritative M04 `shot_id`:

```bash
python -m tools.frame_sample_plan_builder \
  --timeline path/to/edit-timeline.json \
  --video-asset-id final-video-001 \
  --output path/to/frame-sample-plan.json

python -m tools.media_frame_sampler \
  --video path/to/rendered-video.mp4 \
  --plan path/to/frame-sample-plan.json \
  --output-dir path/to/frame-evidence
python -m tools.validate_artifact --schema media_frame_evidence --input path/to/frame-evidence/frame-evidence-manifest.json
```

The builder creates near-start, midpoint, and near-end samples for each video clip, converts the declared timeline timebase, and refuses missing/unsafe shot IDs. The sampler records timestamp, shot ID, purpose, image dimensions, file size, SHA-256, media metadata, and ffmpeg/ffprobe versions. The release gate requires all three sample purposes for every ordered shot. Extraction and hashing establish provenance only; a reviewer or capable vision system must inspect the actual frames and record findings.

## Objective Technical Media QC

Run the FFmpeg technical inspection on an actual rendered video:

```bash
python -m tools.media_qc_analyzer \
  --video path/to/rendered-video.mp4 \
  --output path/to/media-technical-qc-report.json
python -m tools.validate_artifact --schema media_technical_qc_report --input path/to/media-technical-qc-report.json
```

The report identifies black intervals, freeze intervals, silence intervals, and sample-level audio volume statistics. Any detected interval yields `REVIEW_REQUIRED`, not an automatic defect: intentional black, silence, and static shots must be dispositioned by a reviewer. Sample peak is not true peak or loudness-standard compliance.

## Evidence-linked Visual Review

After extracting frames, reviewers must assess each frame across identity, wardrobe, props, screen direction, eyeline, spatial continuity, lighting, and camera continuity. Create review JSON conforming to `contracts/visual-review-input.schema.json`, then run:

```bash
python -m tools.visual_review_validator \
  --manifest path/to/frame-evidence/frame-evidence-manifest.json \
  --review path/to/visual-review-input.json \
  --output path/to/visual-review-report.json
python -m tools.validate_artifact --schema visual_review_report --input path/to/visual-review-report.json
```

The validator checks exact frame IDs and SHA-256 values, re-hashes the actual frame files, requires one review per extracted frame, and blocks a PASS if any category is FAIL, BLOCKED, or NOT RUN. It validates reviewer-authored findings; it does not itself recognize visual content.

## Final Evidence-aggregated Release Gate

After M04 continuity, frame extraction/review, audio onset measurement, and technical media QC are complete, execute the M07 release gate.

First complete the full-duration human listening checklist and generate its validated report:

\`\`\`bash
python -m tools.audio_review_validator \
  --video path/to/rendered-video.mp4 \
  --review path/to/audio-review-input.json \
  --output path/to/audio-review-report.json
\`\`\`

Then execute the M07 release gate with **both** audio evidence files. Omitting either option leaves the audio-listening check NOT RUN and prevents release PASS.

\`\`\`bash
python -m tools.release_gate \
  --video path/to/rendered-video.mp4 \
  --continuity-sequence path/to/cross-shot-continuity-sequence.json \
  --frame-manifest path/to/frame-evidence/frame-evidence-manifest.json \
  --edit-timeline path/to/edit-timeline.json \
  --frame-sample-plan path/to/frame-sample-plan.json \
  --visual-review-report path/to/visual-review-report.json \
  --visual-review-input path/to/visual-review-input.json \
  --media-sync-report path/to/media-sync-report.json \
  --technical-qc-report path/to/media-technical-qc-report.json \
  --audio-review-input path/to/audio-review-input.json \
  --audio-review-report path/to/audio-review-report.json \
  --shot-acceptance-dir path/to/media-archive/PROJECT_ID \
  --output path/to/release-gate-report.json
\`\`\`

The gate verifies project/video identity, source-video SHA-256 consistency across all media reports, the exact frame-manifest hash referenced by the visual review, complete structured continuity, three-point frame coverage for every ordered shot, per-shot metadata acceptance and archive hashes, measured sync status, and technical QC status. It returns PASS only when every required check passes. A technical QC REVIEW_REQUIRED remains a review gate, not an automatic defect. See \`docs/release-gate.md\`.
## External Module Execution Adapter

When an actual external agent adapter is configured, execute a module with:

```bash
python -m tools.module_executor \
  --request path/to/module-request.json \
  --adapter-command path/to/adapter-command.json \
  --output-dir path/to/module-output
```

The executor provides the canonical skill instructions and declared inputs, validates the returned envelope against the module catalog, and persists JSON outputs with SHA-256 hashes. It uses a no-shell argv protocol. The adapter inherits environment variables but the executor does not save credentials. A synthetic adapter test is not proof of a real AI provider integration.

## Executor-side trusted release decision

When M07 is executed through `tools.module_executor`, an adapter-generated `release_gate_report` is not authoritative. A PASS execution must receive exactly one EXTERNAL input artifact of type `release_gate_execution_manifest`, validated by `contracts/release-gate-execution-manifest.schema.json`.

Use `examples/release-gate-execution-manifest.example.json` as the field template. Replace every placeholder with the actual project/video identity and repository-workspace-relative evidence paths. The video path is intentionally absent from this manifest: the executor resolves the final MP4 only from M06's hash-verified `edited_video` input and cross-checks the matching `export_manifest`.

The executor compares M07 evidence payloads with their independently addressed files, then calls `tools.release_gate.build_release_report()` itself. It replaces the adapter's claimed release report with this trusted result. A missing manifest, missing evidence, path escape, changed input, or any non-PASS trusted check blocks M07 PASS.

The standalone `python -m tools.release_gate` command remains available for local/manual preparation and diagnostics. Its output alone does not bypass executor-side trusted execution when M07 is run through the module executor.
