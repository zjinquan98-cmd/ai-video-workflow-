---
name: validation
description: "Define and execute evidence-based quality assurance for AI video workflows, including module contracts, continuity, integration, stress, audiovisual synchronization, defect tracking, and release decisions."
---

Quality Validation Skill

1. Purpose

This skill independently evaluates whether workflow artifacts and production outputs satisfy documented requirements. It defines test coverage, executes available checks, records defects, verifies corrective actions, and makes evidence-based acceptance recommendations.

It must distinguish documentation review, static checks, simulated tests, tool execution, and inspection of actual generated media.

## Mandatory upstream readiness gate

Before starting structured M07 work, run:

```bash
python -m tools.workflow_engine check-readiness \
  --producer-envelope path/to/M01-envelope.json \
  --producer-envelope path/to/M02-envelope.json \
  --producer-envelope path/to/M03-envelope.json \
  --producer-envelope path/to/M04-envelope.json \
  --producer-envelope path/to/M05-envelope.json \
  --producer-envelope path/to/M06-envelope.json \
  --consumer M07 --verify-content
```

M07 requires the complete upstream evidence set. A readiness PASS is not a media-quality PASS; inspect generated media and verify all required evidence independently. With --verify-content, the gate reads repository-relative content_refs, checks optional SHA-256, validates catalog-registered JSON Schemas, checks project identity in JSON payloads, requires nonempty UTF-8 for plain text, and reports unregistered JSON and binary media separately. It does not establish full domain semantics or media quality. Continue with the domain-specific validators and manual/tool checks required by this skill.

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

Before visual continuity review, extract representative frames from the actual rendered video using a reviewer-authored `frame_sample_plan`:

```bash
python -m tools.media_frame_sampler \
  --video path/to/rendered-video.mp4 \
  --plan path/to/frame-sample-plan.json \
  --output-dir path/to/frame-evidence
python -m tools.validate_artifact --schema media_frame_evidence --input path/to/frame-evidence/frame-evidence-manifest.json
```

The sampler records timestamp, shot ID, purpose, image dimensions, file size, SHA-256, media metadata, and ffmpeg/ffprobe versions. It collects evidence only; a reviewer or capable vision system must inspect the frames and record actual findings. Frame extraction alone is never a visual-continuity PASS.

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

The validator checks exact frame IDs and SHA-256 values, re-hashes the actual frame files, requires one review per extracted frame, and blocks a PASS if any category is FAIL, BLOCKED, or NOT RUN. A category may be marked NOT APPLICABLE only with a specific nonblank rationale; this is neutral, while an all-N/A review is BLOCKED (not a vacuous PASS). It validates reviewer-authored findings; it does not itself recognize visual content.

## Final Evidence-aggregated Release Gate

After M04 continuity, frame extraction/review, audio onset measurement, and technical media QC are complete, execute the M07 release gate:

```bash
python -m tools.release_gate \
  --video path/to/rendered-video.mp4 \
  --continuity-sequence path/to/cross-shot-continuity-sequence.json \
  --frame-manifest path/to/frame-evidence/frame-evidence-manifest.json \
  --visual-review-report path/to/visual-review-report.json \
  --visual-review-input path/to/visual-review-input.json \
  --media-sync-report path/to/media-sync-report.json \
  --technical-qc-report path/to/media-technical-qc-report.json \
  --output path/to/release-gate-report.json
```

The gate independently validates the original reviewer-authored input against the extracted frame manifest and on-disk frame hashes, reconciles it with the submitted visual-review report, records SHA-256 hashes for every evidence input, verifies project/video identity, and checks complete structured continuity, measured sync status, and technical QC status. It returns PASS only when every required check passes. A technical QC REVIEW_REQUIRED remains a review gate, not an automatic defect. See `docs/release-gate.md`.

## Creator-first operating mode

Prioritize useful creative feedback over formal paperwork while preserving evidence honesty.

- Review only the actual prompt, reference images, generated frames/video, and audio supplied or accessible. State exactly which materials were inspected.
- Separate prompt/specification review from generated-media review. A strong prompt cannot prove the model followed it.
- Report findings as: what works, visible/audible defects, likely cause, severity, and the smallest practical correction to the prompt or edit.
- For a short task, use a compact checklist. Reserve evidence packages, hashes, schemas, synchronization markers, and release gates for projects that need traceable technical acceptance.
- Do not infer unseen frames, audio, or model behavior. Mark unavailable checks BLOCKED or NOT RUN rather than PASS.
- Preserve approved story, character identity, visual style, and continuity when proposing corrections unless the user authorizes a creative change.

Creator-facing delivery: prioritized findings and a revised copy-ready prompt or concrete correction list. Never represent a checklist or synthetic fixture as a real media test.



## M07 typed evidence, defect, and release artifacts

Use the dedicated schemas; do not place these records in generic JSON blobs:

- `test_report` → `contracts/test-report.schema.json`. Every test has a stable ID, category, objective, method, expected and actual result, execution status, evidence refs, and defect refs. Summary counts must reconcile exactly with individual test statuses. PASS requires evidence.
- `defect_record` → `contracts/defect-record.schema.json`. Preserve affected artifact IDs/types/versions, severity, category, reproduction steps, evidence, root cause when known, corrective action, and retest. VERIFIED requires a PASS retest with evidence. ACCEPTED_RISK requires a formal approval record; Critical/High defects cannot be silently closed.
- `evidence_bundle` → `contracts/evidence-bundle.schema.json`. Every evidence item carries a unique ID, content reference, media type, SHA-256, description, and source commit. The bundle's tested commit must match each evidence item's source commit. Hash the actual bytes; a filename or URL alone is not integrity evidence.
- `release_decision` → `contracts/release-decision.schema.json`. Identify candidate asset IDs/types/versions/hashes, evidence bundle, test report refs, required gate checks, defect dispositions, decision, rationale, approver, and timestamp. APPROVE requires all required gate checks PASS with evidence and no unresolved Critical/High defect. ACCEPTED_RISK dispositions require an approval reference.

Validate each record with:

```bash
python -m tools.validate_artifact --schema test_report --input path/to/test-report.json
python -m tools.validate_artifact --schema defect_record --input path/to/defect-record.json
python -m tools.validate_artifact --schema evidence_bundle --input path/to/evidence-bundle.json
python -m tools.validate_artifact --schema release_decision --input path/to/release-decision.json
```

Schema and semantic validation establish internal consistency and evidence references, not that referenced media was actually inspected. M07 must independently resolve each content reference, verify hashes against actual bytes, confirm tested-commit lineage, and inspect the referenced test logs/media reports before making a release recommendation.


## Typed M07 governance contracts: test report, defect record, evidence bundle, and release decision

M07 now has four dedicated governance artifacts in addition to the existing media-specific reports. Validate them with `tools.validate_artifact`. These artifacts describe actual execution and evidence; they do not replace the underlying logs, frames, audio, video, or measurements.

### A. `test_report`

Validate against `contracts/test-report.schema.json`.

- Bind the report to the exact tested commit, scope, platform, Python version, and relevant tool versions.
- Give every test a unique ID, category, objective, method, expected result, actual result, status, evidence references, and defect references.
- PASS and FAIL require an execution timestamp and evidence. BLOCKED requires a documented blocker. NOT RUN must not claim an execution timestamp.
- Summary counts are calculated from the test records and must reconcile exactly; never hand-enter totals that do not match the test inventory.
- A method of `simulated` or `static_analysis` must remain visible. Do not describe it as a live provider integration, actual generation, or media inspection.

### B. `defect_record`

Validate against `contracts/defect-record.schema.json`.

- Identify the defect, severity, category, affected artifact/media IDs and versions, expected behavior, actual behavior, reproduction steps, and evidence.
- Use CRITICAL, HIGH, MEDIUM, or LOW severity. Every defect must be reproducible or clearly explain why reproduction is currently blocked.
- VERIFIED requires a documented resolution and a passing retest with evidence. FIXED_PENDING_RETEST is not verified.
- ACCEPTED_RISK requires a named approver, approval ID, rationale, and approval timestamp. An informal note is not an accepted-risk authorization.
- Critical and High defects remain release blockers unless resolved or formally accepted under the release policy.

### C. `evidence_bundle`

Validate against `contracts/evidence-bundle.schema.json`.

- Treat the bundle as an index of evidence files, not as a substitute for the files themselves.
- Every evidence item has a unique ID, type, resolvable content reference, media type, actual SHA-256, description, and source commit.
- Keep test logs and workflow-run evidence tied to the exact tested commit. Media evidence may legitimately originate from an earlier render; preserve its own source commit and asset ID rather than relabeling it as newly generated.
- Include tool name/version and related test/defect IDs when applicable. Verify hashes against actual bytes before accepting the evidence.
- Preserve source media and raw logs. Do not replace evidence with a prose claim that an operation occurred.

### D. `release_decision`

Validate against `contracts/release-decision.schema.json`.

- Identify candidate asset IDs, versions, and hashes; the evidence bundle; test reports; mandatory gate checks; and defect dispositions.
- APPROVE requires at least one mandatory gate, every mandatory gate PASS with evidence, a named decision-maker, timestamp, and rationale.
- Any unresolved CRITICAL or HIGH defect blocks approval. ACCEPTED_RISK requires an explicit approval reference in the release disposition.
- REJECT requires at least one executed failed gate. BLOCKED requires a mandatory blocked, unrun, or review-required gate. NOT RUN must not be presented as an approval.
- A media-specific `release_gate_report` remains the evidence-aggregated media gate. The broader `release_decision` incorporates that result together with upstream contracts, integration tests, defects, exceptions, and the final candidate assets.

### Cross-artifact M07 acceptance

Before issuing a release decision, verify that:
1. Every test report refers to the exact commit and environment that actually ran.
2. Every PASS/FAIL test has traceable evidence; every BLOCKED test has a real blocker.
3. Every defect references affected artifact/media versions and supporting evidence.
4. VERIFIED defects have passing retest evidence; accepted risks have formal approvals.
5. Every evidence-bundle content reference resolves to actual bytes and its SHA-256 matches.
6. The release decision references the same candidate assets, evidence bundle, and test reports that were reviewed.
7. Every mandatory gate passes and no unresolved CRITICAL/HIGH defect remains before APPROVE.

JSON Schema and semantic validation check the governance records. They do not execute tests, inspect video/audio, validate a hash against unavailable bytes, or authorize a release on behalf of the responsible owner. Those actions must be performed and evidenced separately.


## Cross-artifact M07 governance validation

After creating the test report, defect records, evidence bundle, and release decision, run the cross-artifact validator:

```bash
python -m tools.m07_bundle_validator \
  --test-report path/to/test-report.json \
  --evidence-bundle path/to/evidence-bundle.json \
  --release-decision path/to/release-decision.json \
  --defect-record path/to/defect-record-1.json \
  --evidence-root path/to/evidence-root
```

Repeat `--defect-record` for each defect in the release disposition. The validator checks shared project identity, tested commit lineage, report/bundle references, test/defect/evidence links, defect status-to-release disposition consistency, candidate media hashes represented in the bundle, and the rule that APPROVE requires every supplied test to PASS. When `--evidence-root` is supplied, it resolves each content reference safely and re-hashes the actual bytes against the recorded SHA-256. The workflow engine also runs this cross-artifact gate automatically for M07 when `check-readiness --verify-content` is enabled, using the repository root to verify referenced evidence bytes.

A PASS from this validator establishes cross-artifact traceability and (when enabled) file-hash integrity only. It does not rerun tests, re-inspect media, perform new synchronization measurements, or replace the media-specific `tools.release_gate`. The responsible release owner still reviews the evidence and owns the final approval.


## M05→M06 audio handoff integration gate

Validate the M05 audio artifacts and M06 edit artifacts individually with `tools.validate_artifact`, then validate their cross-artifact references together:

```bash
python -m tools.validate_m05_m06_handoff --input path/to/m05-m06-handoff.json
```

The input JSON object contains these seven named objects: `dialogue_track_plan`, `audio_cue_sheet`, `sync_reference_set`, `audio_mix_spec`, `edit_decision_list`, `edit_timeline`, and `sync_report`.

The integration gate checks:
- One project identity across all seven artifacts.
- Every dialogue line has a cue; dialogue cues point back to known source line IDs; cue IDs are unique.
- Every sync marker references an existing cue; the final sync report has exactly the event/cue pairs declared in the planned sync reference set.
- Every timeline audio cue and sync event reference resolves.
- Every audio-mix stem source asset is declared in the EDL, and every timeline clip source ID/version is declared by the EDL.
- Dialogue line timing stays within the dialogue plan's declared duration.

This is a reference/contract integration check, not a media inspection. It does not prove that an audio asset exists, that an edit timeline was rendered, or that measured A/V synchronization is correct. Those claims require actual files, hash verification, waveform/frame inspection, and the M06 sync report evidence.


## M06 cross-artifact edit acceptance

After individually validating the EDL, edit timeline, continuity sequence, sync report, and export manifest, run the M06 bundle validator with the actual media asset records:

```bash
python -m tools.m06_bundle_validator \
  --edl path/to/edit-decision-list.json \
  --edit-timeline path/to/edit-timeline.json \
  --continuity-sequence path/to/cross-shot-continuity-sequence.json \
  --sync-report path/to/edit-sync-report.json \
  --export-manifest path/to/export-manifest.json \
  --video-asset path/to/video-asset-record.json \
  --audio-asset path/to/audio-asset-record.json \
  --asset-root path/to/media-root
```

The bundle gate checks EDL/timeline clip and track parity, source versions and trims, timeline positions, approved shot order, exact video/audio asset IDs and hashes, and export output identity. With `--asset-root`, it safely resolves content references and re-hashes actual media bytes. Omit `--asset-root` only when byte access is genuinely unavailable; record that hash verification is then not performed.

This validator does not render an edit or assess visual quality, intelligibility, lip sync, or creative intent. Those remain separate evidence-backed review tasks.


## M03 cinematography bundle acceptance

Before handing M03 outputs to M04, validate the shot-spec collection, camera plan, lighting plan, spatial map, and shot-spatial sequence together:

```bash
python -m tools.m03_bundle_validator \
  --shot-specs path/to/shot-specs.json \
  --camera-plan path/to/camera-plan.json \
  --lighting-plan path/to/lighting-plan.json \
  --spatial-map path/to/spatial-continuity-map.json \
  --shot-spatial-sequence path/to/shot-spatial-sequence.json
```

The validator requires exact shot order across shot specs, camera plan, and spatial sequence; scene-level lighting and spatial coverage; valid spatial zone adjacency/positions/routes; camera axis and side agreement; and blocking subjects present in the spatial scene map. This validates design artifacts, not generated-video continuity. Rendered media still requires independent frame review.


## M02 character bundle acceptance

Before handing M02 outputs to M03/M04/M05, validate the character bible, continuity sheet, prop ledger, voice identity specification, and continuity sequence together:

```bash
python -m tools.m02_bundle_validator \
  --character-bible path/to/character-bible.json \
  --continuity-sheet path/to/character-continuity-sheet.json \
  --prop-ledger path/to/prop-state-ledger.json \
  --voice-identity path/to/voice-identity-spec.json \
  --continuity-sequence path/to/character-continuity-sequence.json
```

The validator checks canonical character coverage, voice-to-character identity, character state shot references, prop custodians and transfer actors, and continuity event entity/shot references. It is a structured-data gate; generated character appearance and voice consistency still require actual image/video/audio review.


## M01 story bundle acceptance

Before handing M01 outputs to downstream modules, validate all seven story artifacts together:

```bash
python -m tools.m01_bundle_validator \
  --story-concept path/to/story-concept.json \
  --narrative-outline path/to/narrative-outline.json \
  --scene-breakdown path/to/scene-breakdown.json \
  --character-motivation-map path/to/character-motivation-map.json \
  --dialogue-script path/to/dialogue-script.json \
  --causal-chain path/to/causal-chain.json \
  --narrative-constraints path/to/narrative-constraints.json
```

The gate checks dramatic-question consistency, scene/beat sequence, causal predecessor order, character references, dialogue scene/speaker/response links, and scoped constraint targets. It validates structural story coherence, not creative merit, emotional effectiveness, or originality; those require editorial review.


## M05 audio bundle acceptance

Run the integrated workflow content gate with the M01 dialogue script, M02 voice identity specification, M04 timed shot instructions, and M05 dialogue track plan, cue sheet, sync reference set, audio mix specification, and audio asset. It checks exact dialogue/source hashes, voice-to-speaker identity, shot/action-phase references, cue timing and synchronization reference parity, and mix-stem asset routing. Audio bytes are hash-checked; listening and acoustic measurement remain separate acceptance activities.

## M06 edit and export bundle acceptance

Run the integrated workflow content gate with the EDL, edit timeline, exact M04 continuity sequence, sync report, export manifest, edited video, and final audio mix. It checks clip-level EDL/timeline parity, approved shot order, M05 source-audio and cue references, M05-to-M06 measured sync parity, export profile/duration/evidence, source asset hashes, and actual media byte hashes. A PASS on structural/hash checks does not claim that the video has passed visual review or that audio has passed listening review.
