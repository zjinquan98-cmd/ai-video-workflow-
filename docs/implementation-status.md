# Repository Implementation Status

**Repository:** `zjinquan98-cmd/ai-video-workflow-`  
**Branch:** `main`  
**Latest verified CI run:** [Run #201](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48456477750)  
**Verified commit:** `d4052b3baa9c69f92a259d3fcc82c17481f9689b`

## Implemented

- Seven canonical skill specifications and seven matching `.agents/skills/` project copies.
- Versioned module exchange envelope and seven-module catalog with typed handoff edges.
- Domain schemas for shot/camera plans, character/prop continuity, ordered character sequences, ordered spatial shot sequences, audio cues/synchronization, and edit timelines.
- Executable artifact validator: `tools/validate_artifact.py`, with cached JSON Schema validators for repeated state validation.
- Executable catalog-driven workflow router: `tools/workflow_engine.py`.
  - Validates module envelopes, declared output types, artifact provenance, producer status, and required handoff artifacts.
  - M02-to-M04 requires `character_continuity_sequence`.
  - M03-to-M04 requires `shot_spatial_sequence`.
  - M04-to-M06 and M04-to-M07 require `cross_shot_continuity_sequence`.
- Executable cross-shot continuity engine: `tools/continuity_engine.py`.
  - Validates per-shot character state schemas, unique state IDs, per-character state lineage, immutable core identity references, and appearance revision changes.
  - Requires exactly one traceable event for costume, appearance revision, accessory, physical condition, action, scene, character position/orientation, prop ownership/state/location, and prop presence changes.
  - Validates registered prop owners, unique garment/accessory/prop identifiers, exact `transfer_event_id` linkage, and no conflicting prop snapshots.
  - Checks 180-degree axis transitions, explicit neutral establishing shots, screen direction, eyelines, fixed anchors, camera paths/endpoints/speed, camera joins, action-cut blocking, lighting changes, and lens changes.
  - Reports PASS/PARTIAL/NOT RUN coverage. `--require-complete` blocks incomplete structured acceptance. Generated-media visual inspection always remains NOT RUN for this tool.
- Deterministic M02/M03 sequence merger: `tools/merge_continuity_sequence.py`.
  - Validates the M02 and M03 source schemas.
  - Requires matching project IDs and exact shot order.
  - Requires one shot spec and one spatial context per ordered shot, in the exact order.
  - Runs the full continuity engine before writing, atomically persists the combined JSON, then reads it back and validates it again.
  - Protects an existing output unless `--overwrite` is explicitly supplied.
- Typed artifact flow: M02 character states -> M03 spatial shot plan -> M04 combined sequence -> M06/M07.
- Runnable examples:
  - `examples/continuity-sequence.example.json`
  - `examples/character-continuity-sequence.example.json`
  - `examples/shot-spatial-sequence.example.json`
- Unit tests for skill synchronization, schemas, module routing, artifact semantics, continuity engine, and M02/M03 merge behavior.
- Synthetic continuity scale test: `tests/stress/test_continuity_scale.py`, including event-backed state transitions.
- Measured media audio-onset analyzer: `tools/media_sync_analyzer.py`.
- Hash-addressed media frame evidence sampler: `tools/media_frame_sampler.py`.
  - Uses ffprobe to inspect the video stream and ffmpeg to extract frames at reviewer-authored timestamps.
  - Enforces safe sample IDs, unique IDs, in-range timestamps, and output-directory overwrite protection.
  - Records shot ID, purpose, timestamp, dimensions, byte size, SHA-256, and tool versions in a schema-validated manifest.
  - Frame extraction is evidence collection only; it does not infer visual continuity or assert PASS.
  - Uses ffprobe to inspect the actual video/audio streams and records ffmpeg/ffprobe versions.
  - Uses ffmpeg to extract the first audio stream as mono 16-bit PCM.
  - Measures sustained RMS threshold crossings around frame-reviewed visual event timestamps.
  - Computes signed audio-minus-visual offsets and evaluates declared expected offsets/tolerances.
  - Validates marker inputs and output reports against dedicated JSON Schemas and report-level count/evidence invariants.
  - Does not infer visual event timestamps or perform speech/phoneme/lip-sync alignment.
- Media sync contracts and example: `contracts/sync-marker-set.schema.json`, `contracts/media-sync-report.schema.json`, and `examples/sync-marker-set.example.json`.
- Frame evidence contracts and example: `contracts/frame-sample-plan.schema.json`, `contracts/media-frame-evidence.schema.json`, and `examples/frame-sample-plan.example.json`.
- Frame evidence contracts: `contracts/frame-sample-plan.schema.json` and `contracts/media-frame-evidence.schema.json`.
- Unit tests for waveform onset detection, frame-plan safety, and real ffmpeg/ffprobe integration tests using generated synthetic audiovisual clips and extracted still frames.
- GitHub Actions installs ffmpeg and executes the media integration suite.

## Executed verification

| Check | Result | Evidence |
|---|---|---|
| Seven canonical skills and seven project copies match | PASS | Run #201 |
| Catalog/schema consistency and M02/M03/M04 typed handoffs | PASS | Run #201 |
| Character/prop state lineage, identity, event cardinality, and transfer provenance | PASS | Run #201 |
| Axis, neutral establishing, screen direction, eyelines, anchors, camera, blocking, lighting, and lens gates | PASS | Run #201 |
| M02/M03 merge: matching project, exact shot order, per-shot specs/contexts, atomic output and read-back | PASS | Run #201 |
| CLI strict complete-coverage gate and negative exit-code behavior | PASS | Run #201 |
| M02-to-M04, M03-to-M04/M07, and M04-to-M06/M07 handoff fixtures | PASS | Run #201 |
| Complete unit suite | PASS — 126 tests | [Run #48456477750](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48456477750) |
| ffmpeg/ffprobe integration suite | PASS — 3 tests: audio onset alignment, missing-event detection, and frame extraction with SHA-256 manifest | [Run #48456477750](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48456477750) |
| Real ffmpeg/ffprobe media sync CLI integration | PASS — 2 tests: aligned event and missing event detection on generated synthetic MP4 | [Run #48456477750](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48456477750) |
| Continuity scale test | PASS — 200 shots, 20 characters, 4,000 state records, 12,000 prop snapshots, 140 transition events in 1.402 seconds | [Run #48456477750](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48456477750) |

The continuity scale test uses synthetic structured JSON. The media integration test generates a synthetic MP4 and exercises the real ffprobe/ffmpeg extraction and waveform analyzer; it is not a test of a user-produced video or a live AI creative-module workflow.

## Not yet implemented or verified

| Capability | Status |
|---|---|
| Runtime discovery and invocation of skills in an actual Codex project | NOT RUN |
| AI/model-backed execution of the seven creative modules | NOT IMPLEMENTED |
| Automatic retrieval of M02/M03 artifacts from live model/agent runs | NOT IMPLEMENTED |
| Automatic persistence of model-generated module artifacts | NOT IMPLEMENTED |
| Live module-to-module integration using actual creative outputs | NOT RUN |
| Visual identity, costume, accessory, prop, eyeline, screen direction, and spatial verification from generated video frames | NOT IMPLEMENTED; timestamped frame evidence extraction is available, but semantic review is still manual/not run |
| Independent detection of the actual 180-degree axis and camera movement from footage | NOT IMPLEMENTED |
| Video rendering, media inspection, audio mixing, and export | NOT IMPLEMENTED; frame/audio evidence extraction and onset analysis are available, but rendering/mixing and full media review are not |
| Independent waveform/frame-based A/V offset measurement from actual media | PARTIALLY IMPLEMENTED: audio onset measured against reviewer-authored visual timestamps; no automated visual/phoneme alignment |
| End-to-end generated-media acceptance | NOT RUN |

## How to run

Install dependencies:

```bash
python -m pip install -r requirements-dev.txt
```

Run unit tests, ffmpeg integration tests, and the scale test:

```bash
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/integration -v
python tests/stress/test_continuity_scale.py
```

Merge M02 and M03 JSON artifacts:

```bash
python -m tools.merge_continuity_sequence \
  --character-input path/to/character-continuity-sequence.json \
  --spatial-input path/to/shot-spatial-sequence.json \
  --output path/to/cross-shot-continuity-sequence.json
```

Measure audio onset in an actual rendered video (visual timestamps must first be frame-reviewed):

```bash
python -m tools.media_sync_analyzer \\
  --video path/to/rendered-video.mp4 \\
  --markers path/to/reviewed-sync-markers.json \\
  --output path/to/media-sync-report.json
python -m tools.validate_artifact --schema media_sync_report --input path/to/media-sync-report.json
```

Run strict structured continuity acceptance:

```bash
python -m tools.continuity_engine \
  --input path/to/cross-shot-continuity-sequence.json \
  --require-complete
```

Run the module router:

```bash
python -m tools.workflow_engine list-modules
python -m tools.workflow_engine check-handoff --producer-envelope path/to/producer-envelope.json --consumer M04
```

## Important acceptance boundary

A merger or continuity-engine PASS means that the submitted JSON records satisfy the implemented schemas and semantic rules. `COMPLETE_STRUCTURED` means shot specs and explicit spatial context categories were supplied for every ordered shot. Neither result proves that generated footage visually matches the records.

The media analyzer measures audio onset from the actual audio track but relies on reviewer-authored visual timestamps and a configured RMS threshold; it does not infer visual events or align phonemes. A media-sync PASS is not full lip-sync acceptance. An `evidence_ref` is checked for presence and linkage only; the continuity engine does not fetch or authenticate the referenced asset. Live AI module execution, automatic artifact retrieval/persistence, automated visual event detection, phoneme/lip-sync alignment, semantic visual continuity review of generated footage, and end-to-end media acceptance remain NOT RUN or NOT IMPLEMENTED as listed above.
