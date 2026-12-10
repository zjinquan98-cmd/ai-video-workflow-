# Test Suite

This directory contains executable repository checks and plans for higher-level workflow tests.

## Current executable checks

- `unit/test_skill_layout.py`: verifies all seven canonical skill files and Codex project copies, frontmatter, byte-for-byte equality, and documented paths.
- `unit/test_module_contracts.py`: checks schema/catalog structure, module IDs, typed handoffs, and skill-to-module consistency.
- `unit/test_semantic_validation.py`: exercises JSON Schema validation and cross-field rules for audio synchronization measurements, frame-based timebases, PASS evidence requirements, and edit-timeline clip ranges.
- `unit/test_release_gate.py`: tests release gate status precedence and acceptance.
- `unit/test_video_generation_router.py`: tests normalized request validation, routing to Jimeng/Ark adapters, explicit Muse/LibTV manual handoffs, path safety, and rejection of unsupported parameters rather than silently dropping them.
- `unit/test_jimeng_visual_adapter.py`: tests the direct 即梦 Visual SDK adapter's AK/SK config redaction, text and first-frame task submission, status normalization, bounded polling, invalid inputs, and provider error mapping with an injected fake SDK service; no live provider calls.
- `unit/test_volcengine_video_adapter.py`: tests Ark async task submission, status normalization, bounded polling, HTTPS media download, streaming SHA-256, redacted configuration, unsafe task IDs, and credential non-forwarding using local HTTP fixtures/mocks; no live provider calls.
- `unit/test_openai_compatible_adapter.py`: tests the OpenAI-compatible adapter against a local HTTP mock, including JSON mode, authentication header, optional attribution headers, redacted config check, placeholder rejection, missing configuration, and HTTPS enforcement.
- `unit/test_workflow_runner.py`: tests two-module execution, catalog handoff routing, missing required artifacts, and stop-on-block behavior.
- `unit/test_module_executor.py`: runs a synthetic local adapter process and verifies skill request delivery, envelope validation, safe artifact persistence, SHA-256, and failure cases.
- `unit/test_visual_review_validator.py`: tests complete frame coverage, exact manifest hash binding, on-disk evidence integrity, and visual finding status.
- `unit/test_media_qc_analyzer.py`: tests parsing of FFmpeg black-frame, freeze, silence, and sample-level audio statistics.
- `unit/test_media_frame_sampler.py`: tests frame-plan schema validation, unique sample IDs, safe output identifiers, and timestamp bounds.
- `unit/test_media_sync_analyzer.py`: tests PCM onset detection, lead/lag sign, tolerance evaluation, missing events, marker validation, report schema, and anti-false-PASS semantics.
- `integration/test_media_sync_cli.py`: uses ffmpeg to generate a synthetic audiovisual clip, then runs real ffprobe/ffmpeg frame extraction, hash-verified visual review, measured audio onset, technical QC, actual media archival/probing and per-shot metadata acceptance. It executes the M07 release gate on a clean synthetic evidence set and verifies that altered reviewer input, archived shot bytes, and extracted frame bytes each force a release FAIL. These synthetic fixtures validate tooling and provenance enforcement, not production-video quality.
- `integration/test_visual_review_pipeline.py`: runs six real FFmpeg-extracted frames through the continuity-aware assistant packet compiler, a local-only mock vision endpoint, batch staging/checkpointing, candidate aggregation, automatic offline HTML worksheet generation, explicit human candidate disposition, human-confirmation compilation, the existing visual-review validator, and the full M07 release gate with real FFmpeg audio onset, technical QC, archived media probing, and per-shot acceptance. No external vision provider, API credential, or billing is involved.
- `unit/test_continuity_merge.py`: tests deterministic M02/M03 artifact merging, project/shot-order matching, ordered per-shot coverage, output persistence/read-back, and overwrite protection.
- `unit/test_continuity_engine.py`: exercises ordered per-character state lineage, immutable identity references, event-backed costume/accessory/physical/action/scene/position changes, prop ownership/state/location and presence changes, conflicting same-shot prop snapshots, event integrity, 180-degree axis gates, screen direction, eyelines, fixed anchors, camera-path speed and endpoint checks, action-cut blocking, lighting and lens-change gates, and camera-position joins.
- `stress/test_continuity_scale.py`: exercises a multi-hundred-shot, multi-character, multi-prop state ledger with event-backed costume and prop transitions to detect unacceptable validation regressions.
- `examples/continuity-sequence.example.json`: complete two-character/two-shot example with shot specs, spatial contexts, and a traceable prop transfer.
- `tools/continuity_engine.py`: validates ordered multi-shot continuity sequences against `contracts/continuity-sequence.schema.json` and the existing per-state character continuity schema.
- `tools/validate_artifact.py`: command-line validator for module envelopes, shot/character/audio/timeline artifacts, sync marker sets, and measured media sync reports.
- `tools/media_sync_analyzer.py`: extracts actual video audio with ffmpeg and measures threshold-based waveform onset against reviewer-authored visual timestamps.
- `tools/media_frame_sampler.py`: extracts selected review frames, records dimensions and SHA-256 hashes, and writes a schema-validated evidence manifest.
- `tools/media_qc_analyzer.py`: detects black intervals, frozen frames, silence intervals, and sample-peak/mean-volume metrics in actual media.
- `tools/visual_review_validator.py`: validates human-authored visual continuity assessments against the exact extracted frame hashes and requires complete category coverage.
- `tools/release_gate.py`: aggregates continuity, frame-linked visual review, measured A/V onset, technical QC, and source-video hash identity into a single M07 decision.
- `tools/module_executor.py`: invokes a configured external adapter process and persists validated module outputs.
- `tools/workflow_runner.py`: runs ordered multi-module plans, routes required artifacts through catalog handoffs, and stops when upstream execution does not PASS.
- `.github/workflows/skill-layout-tests.yml`: installs Python dependencies and ffmpeg/ffprobe, then runs unit, real-media synthetic integration, and continuity scale tests on pushes to `main`, pull requests, and manual dispatch.

Install the development dependency and run tests from the repository root:

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests/unit -v
```

Validate an artifact:

```bash
python tools/validate_artifact.py --schema audio_cue --input path/to/audio-cue.json
python tools/validate_artifact.py --schema edit_timeline --input path/to/edit-timeline.json
python -m tools.continuity_engine --input path/to/continuity-sequence.json
python -m tools.continuity_engine --input examples/continuity-sequence.example.json
```

The frame sampler creates hash-addressed still-frame evidence but does not perform semantic visual review. The release gate returns PASS only when all evidence checks pass; detected technical QC intervals remain REVIEW_REQUIRED. The artifact validator and continuity engine check JSON structure and defined cross-field invariants. The separate `tools/media_sync_analyzer.py` probes actual video files and measures audio onset from the extracted waveform against reviewer-authored visual timestamps. It does not infer visual events or measure phoneme-level lip sync. A supplied `measured_offset` in a cue record remains input evidence; the new media analyzer independently measures audio onset when run against actual media.

## Test levels

- `unit/`: deterministic checks of repository artifacts and validation logic.
- `integration/`: real handoff checks between modules; each test must record inputs, outputs, and evidence.
- `stress/`: high-complexity and high-volume scenarios; record workload and environment.

Until a test is actually executed in its target environment, its status remains NOT RUN.


## Provider submission safety

- `unit/test_jimeng_visual_adapter.py` and `unit/test_volcengine_video_adapter.py` verify that direct 即梦 Visual and Ark adapter submissions refuse to call the provider without explicit paid-submit authorization. Router tests also verify the same default-deny behavior. Jimeng tests require an explicitly configured request key rather than silently defaulting to a potentially retired model identifier.
