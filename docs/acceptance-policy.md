Acceptance and Testing Policy

1. Purpose

This policy defines how the AI Video Workflow project verifies correctness, compatibility, reliability, and production quality.

The objective is to ensure that every reported result is supported by actual execution evidence.

2. Non-Negotiable Rules

1. Never claim that an unexecuted test has passed.
2. Never present simulated results as real service integration results.
3. Never hide failures, warnings, or unresolved defects.
4. Never mark a feature as production-ready solely because its documentation exists.
5. Every acceptance result must identify its test scope and evidence.
6. A failed test must be recorded before corrective work begins.
7. After a correction, rerun the relevant test instead of assuming the defect is resolved.

3. Test Status Definitions

Status| Definition| Acceptance
PASS| Test executed successfully with evidence| Eligible
FAIL| Test executed and failed| Not accepted
BLOCKED| Execution prevented by an external or technical blocker| Not accepted
NOT RUN| Test has not been executed| Not accepted

BLOCKED and NOT RUN must never be counted as successful tests.

4. Test Levels

4.1 Unit Testing

Verify individual functions and modules independently.

Examples:

- Input validation
- Output structure validation
- Prompt formatting
- Timeline calculations
- Metadata handling

4.2 Integration Testing

Verify actual communication between connected modules.

Examples:

- Story output consumed by Character module
- Character constraints consumed by Video Prompt module
- Audio timeline consumed by Editing module
- Validation module correctly interpreting upstream outputs

A manually assembled example is not sufficient evidence of automated integration.

4.3 Stress Testing

Evaluate behavior under complex workloads.

Examples:

- Long multi-scene narratives
- Large character and prop inventories
- Numerous simultaneous continuity constraints
- Long audio and video timelines
- Missing, malformed, or conflicting inputs

Record workload, environment, execution method, observed failures, and recovery behavior.

4.4 End-to-End Testing

Verify the complete workflow from initial story input to final deliverable.

A complete end-to-end test must identify:

- Input materials
- Module versions
- External services used
- Execution records
- Generated outputs
- Validation results

If an external generation service is unavailable, report the test as BLOCKED rather than PASS.

5. Audiovisual Synchronization Acceptance

Audio and video synchronization must be evaluated using measurable evidence.

Required checks include:

- Dialogue onset alignment
- Lip movement and phoneme correspondence
- Sound effect synchronization
- Music and scene transition alignment
- Audio continuity across cuts
- Missing or duplicated audio events
- Timeline drift over longer sequences

Where measurable timestamps are available, record the observed offset in milliseconds.

Do not invent synchronization measurements when source timestamps or suitable analysis tools are unavailable.

6. Evidence Requirements

Each test record should include:

- Test ID
- Test name
- Test level
- Tested module or interface
- Software and dependency versions
- Input data or fixture
- Execution command or procedure
- Expected result
- Actual result
- Evidence location
- Final status
- Date of execution

Screenshots, logs, generated files, and machine-readable reports may be used as evidence.

7. Defect Management

Every confirmed defect should include:

- Unique defect ID
- Severity
- Affected module
- Reproduction steps
- Expected behavior
- Actual behavior
- Root cause, if known
- Corrective action
- Retest result

Severity levels:

- Critical: prevents core workflow execution or causes serious data corruption.
- High: breaks a major production capability.
- Medium: causes a limited functional or quality defect.
- Low: minor issue with a workaround.

8. Release Gates

A release cannot be accepted until:

1. Required unit tests have passed.
2. Required integration tests have passed.
3. Critical and high-severity defects are resolved.
4. Required audiovisual checks have actual evidence.
5. Compatibility changes have been reviewed.
6. The acceptance report is complete.

Any exception must be explicitly documented and must not be described as a full acceptance.

9. Reporting Format

Every acceptance report must contain:

- Scope
- Environment
- Test coverage
- PASS count
- FAIL count
- BLOCKED count
- NOT RUN count
- Defect summary
- Evidence references
- Outstanding risks
- Final acceptance decision

10. Current Policy Status

This document establishes the acceptance rules. It does not claim that any test has already been executed or passed.

## Actual Media Audio-Onset Measurement

For a rendered video with audio, reviewers may supply frame-reviewed visual event timestamps in a `sync_marker_set`. Run `python -m tools.media_sync_analyzer --video <video> --markers <markers.json> --output <report.json>`. The tool uses ffprobe/ffmpeg to inspect the actual media and measure sustained audio waveform onset. The report records measured offsets, thresholds, tolerances, media stream metadata, and explicit limitations. Validate it with `python -m tools.validate_artifact --schema media_sync_report --input <report.json>`.

The visual event timestamp is human-reviewed input. The tool does not infer video events, recognize speech, or measure lip/phoneme alignment. A passing onset measurement is not a full lip-sync or audiovisual quality PASS.

A final media release also requires a full-duration human listening review bound to the exact final video SHA-256. The reviewer must assess dialogue accuracy, speaker attribution, intelligibility/pronunciation, voice consistency, Foley/effects, ambience continuity, music balance, clipping/distortion/noise, channel integrity, and perceived audio-video synchronization. Onset measurement and technical QC do not replace listening. Missing listening evidence is NOT RUN and prevents M07 release PASS.

## Evidence-linked visual review and objective media QC

For generated footage, extract timestamped frame evidence with `tools/media_frame_sampler.py`. A reviewer-authored report must cover character identity, wardrobe, prop continuity, screen direction, eyeline, spatial continuity, lighting, and camera continuity for every extracted frame. `tools/visual_review_validator.py` verifies exact sample coverage and re-hashes the on-disk frames. It does not independently judge the reviewer’s visual conclusion.

Run `tools/media_qc_analyzer.py` to detect black intervals, frozen frames, silence, and sample-level volume. These are objective observations; intentional editorial intervals require reviewer disposition. Sample peak is not true peak or integrated loudness compliance.

A visual-review PASS means the submitted reviewer assessments all say PASS and are bound to the exact evidence bytes. It is not an automated vision-model PASS. A technical QC PASS means only that the configured FFmpeg filters found no intervals; it does not establish overall media quality.

## Evidence-aggregated release gate

A final media release decision must be derived from a single report that joins:
- Complete structured continuity acceptance.
- Extracted frame evidence and reviewer assessments bound to exact frame SHA-256 values.
- Measured audio onset against frame-reviewed visual event timestamps.
- Objective black/freeze/silence and sample-volume inspection.
- Matching source-video SHA-256 across all media reports.

Use `tools/release_gate.py`. A release-gate PASS is valid only when all required checks pass. REVIEW_REQUIRED, BLOCKED, NOT RUN, and FAIL must remain distinct. Synthetic integration success validates the gate implementation, not a production video's content.

The synthetic M07 integration fixture must create its per-shot archive evidence through the same `archive_video` FFprobe path and `evaluate_shot_media` logic used by the worker; a hand-authored `PASS` report with empty checks is not sufficient evidence for this integration test. The end-to-end test also mutates reviewer input, archived shot bytes, and extracted frame bytes in turn and verifies that each mismatch makes the release gate FAIL. These tests prove that the gate detects the tested provenance/tamper conditions; they do not prove the source footage is creatively correct. The visual-review integration suite separately exercises actual extracted frame bytes through packet compilation, a local-only mock vision endpoint, batch aggregation and HTML generation, explicit human disposition, human-confirmation compilation, and the existing visual-review validator. The mock endpoint validates request/response wiring only; it is not a live model-quality test. The pipeline integration test also feeds the human-confirmed, validator-produced report into M07 alongside independently measured sync/QC reports and FFprobe-derived per-shot archive acceptance, then requires all ten release checks to PASS on the synthetic fixture.

## External module execution adapter

A provider-neutral executor may launch a configured external agent process, but a synthetic adapter fixture is not a real AI-service integration. A model-backed module execution may be marked PASS only when the configured provider/agent identity, input artifacts, execution record, returned envelope, output artifact files, and validation evidence are available and tied to the same task. The executor itself does not establish the identity or correctness of the external service.

## OpenAI-compatible provider adapter

The optional `adapters/openai_compatible_chat.py` uses the Chat Completions `/chat/completions` endpoint with JSON mode. Provider base URL, model, and API key must be configured explicitly through environment variables. For a gateway such as OpenRouter, use that gateway's documented base URL rather than sending its key to the OpenAI host. Never commit keys or include them in logs or execution records. A local HTTP mock test is not evidence of a live provider integration.

## Multi-module execution

Use `tools/workflow_runner.py` to run module tasks in catalog dependency order. Every consumer must receive the required upstream artifacts from a prior PASS producer; missing or failed handoffs block downstream execution. The runner records each task status and does not continue past a blocked/failed module. Synthetic adapter tests validate orchestration mechanics only; real model-backed execution must be separately configured and evidenced.
