# Integration Test Plan

**Contract baseline:** 1.0.0  
**Execution status:** PARTIAL — media-tool integration suite executed; end-to-end module handoffs remain NOT RUN

Integration tests must execute actual module handoffs rather than merely describe them. The required artifact types and producer/consumer pairs are defined in `contracts/module-catalog.json`; the common exchange envelope is defined in `contracts/module-envelope.schema.json`.

## Executed media-tool integration suite

`tests/integration/test_media_sync_cli.py` runs against an actual FFmpeg/FFprobe-generated audiovisual fixture (not an AI-generated video). The four passing cases exercise frame extraction and SHA-256 manifests, visual-review report validation, audio-onset versus visual-marker offset measurement, black/freeze/silence technical QC, and release-gate outcomes for clean versus review-required media.

This proves the local media inspection tools can execute on real encoded audiovisual bytes. It does **not** prove that Muse, Seedance, Kling, or another external generative-video service produced the fixture, and it does not count as a completed M01–M07 producer/consumer handoff. Those end-to-end scenarios below remain NOT RUN until actual module outputs are passed between modules.

## Required handoff scenarios

| Test ID | Producer → Consumer | Required artifact types | Primary assertions | Status |
|---|---|---|---|---|
| INT-001 | M01 Story → M02 Character | character_motivation_map, scene_breakdown, narrative_constraints | Character IDs, motivations, and scene references preserved | NOT RUN |
| INT-002 | M01 Story → M03 Cinematography | narrative_outline, scene_breakdown, narrative_constraints | Dramatic beats and scene geography traceable | NOT RUN |
| INT-003 | M02 Character → M04 Video Prompt | character_bible, character_continuity_sheet, prop_state_ledger | Identity, costume, prop ownership and state preserved | NOT RUN |
| INT-004 | M03 Cinematography → M04 Video Prompt | shot_list, camera_plan, lighting_plan, spatial_continuity_map | Shot IDs, camera paths, lighting and spatial constraints preserved | NOT RUN |
| INT-005 | M01/M02/M04 → M05 Audio | dialogue_script, voice_identity_spec, timed_shot_instruction, generation_constraints | Speaker identity, dialogue, physical actions and timing reconcile | NOT RUN |
| INT-006 | M04/M05 → M06 Editing | video_prompt_package, timed_shot_instruction, audio_cue_sheet, audio_asset, sync_reference_set, audio_mix_spec | Shot and audio event IDs align on an explicit timebase | NOT RUN |
| INT-007 | M01–M06 → M07 Validation | Each producer's declared validation evidence artifacts | Source versions, evidence refs, defects and status remain traceable | NOT RUN |

## Execution record requirements

For every executed case, record:
- Test ID and contract version.
- Commit SHA and module versions.
- Environment and tools.
- Input envelope and artifact references.
- Expected and actual outputs.
- Required-field preservation and unknown-field behavior.
- Error and warning propagation.
- Evidence references and status.
- Defect IDs and retest result, if applicable.

A catalog consistency unit test is not an integration test. These scenarios remain NOT RUN until actual module outputs are passed between the modules and the assertions are executed.
