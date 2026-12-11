# Integration Test Plan

**Contract baseline:** 1.0.0  
**Execution status:** All seven fixture-backed module handoff scenarios and the media-tool integration suite passed CI. This does not constitute live AI module execution or provider generation.

Integration tests must execute actual module handoffs rather than merely describe them. The required artifact types and producer/consumer pairs are defined in `contracts/module-catalog.json`; the common exchange envelope is defined in `contracts/module-envelope.schema.json`.

## Executed media-tool integration suite

`tests/integration/test_media_sync_cli.py` runs against an actual FFmpeg/FFprobe-generated audiovisual fixture (not an AI-generated video). The four passing cases exercise frame extraction and SHA-256 manifests, visual-review report validation, audio-onset versus visual-marker offset measurement, black/freeze/silence technical QC, and release-gate outcomes for clean versus review-required media.

This proves the local media inspection tools can execute on real encoded audiovisual bytes. It does **not** prove that Muse, Seedance, Kling, or another external generative-video service produced the fixture, and it does not count as a completed live M01–M07 creative-production run. The scenarios below are fixture-backed executable contract integrations.

## Required handoff scenarios

| Test ID | Producer → Consumer | Required artifact types | Primary assertions | Status |
|---|---|---|---|---|
| INT-001 | M01 Story → M02 Character | character_motivation_map, scene_breakdown, narrative_constraints | Fixture-backed, schema-valid M01 payload files are read by M02; character IDs and scene references reconcile; incorrect producer provenance blocks acceptance | PASS — CI verified |
| INT-002 | M01 Story → M03 Cinematography | narrative_outline, scene_breakdown, narrative_constraints | Fixture-backed M01 scene payload is consumed by M03; shot scene IDs reconcile and producer provenance is enforced | PASS — CI verified |
| INT-003 | M02 Character → M04 Video Prompt | character_bible, character_continuity_sheet, prop_state_ledger | M02 character/prop artifacts are schema- and bundle-validated, then bound by exact ID, version, and SHA-256 into M04 prompt source refs | PASS — CI verified |
| INT-004 | M03 Cinematography → M04 Video Prompt | shot_list, camera_plan, lighting_plan, spatial_continuity_map | M03 shot/design artifacts are schema- and bundle-validated, then bound by exact ID, version, and SHA-256 into M04 prompt source refs | PASS — CI verified |
| INT-005 | M01/M02/M04 → M05 Audio | dialogue_script, voice_identity_spec, timed_shot_instruction, generation_constraints, model_compatibility_report | M05 readiness requires all three producers; dialogue bytes/hash, voice identity, timed shots, cues, sync refs and audio asset are reconciled | PASS — CI verified |
| INT-006 | M04/M05 → M06 Editing | video_prompt_package, timed_shot_instruction, cross_shot_continuity_sequence, audio_cue_sheet, audio_asset, sync_reference_set, audio_mix_spec | M06 readiness checks both producers; EDL/timeline, cue and sync IDs, source audio hash, final media hashes, and export manifest reconcile | PASS — CI verified |
| INT-007 | M01–M06 → M07 Validation | Catalog-required outputs from all six production modules | All six producer envelopes satisfy M07 readiness; M07 release evidence is byte-hash verified; missing producer artifacts and tampered evidence block acceptance | PASS — CI verified |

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

A catalog consistency unit test is not an integration test. INT-001 writes schema-valid M01 output payloads to disk, validates the producer bundle, routes the producer envelope through the readiness gate, and supplies the exact files as M02 input artifacts before executing the M02 cross-artifact acceptance gate. INT-002 independently passes a fixture-backed M01 scene-breakdown file into M03, validates the M03 shot/design bundle against that scene, and verifies that incorrect producer provenance is rejected. INT-001 and INT-002 use complete fixture-backed M01 output bundles and actual on-disk JSON files; they do not invoke an AI creative module. INT-003 and INT-004 validate the M02/M03 fixture bundles, check M04 readiness, write all nine upstream payloads to disk, calculate their byte hashes, bind those exact hashes and producer identities into the M04 package, and run the M04 content gate. INT-005 checks M05 readiness across M01/M02/M04, writes the dialogue/voice/timing inputs and audio outputs, binds the dialogue plan to the exact source bytes, and runs the M05 cross-artifact gate including audio asset provenance. INT-006 checks M06 readiness across M04/M05, passes continuity/audio artifacts as inputs (not mislabeled M06 outputs), writes distinct source/final media bytes, binds measured-sync and export metadata to those exact hashes, and runs the M06 edit/export acceptance gate. INT-007 passes all catalog-required artifacts from six producers into M07, validates their schemas and producer provenance, and binds the release candidate's asset ID, version, and SHA-256 to the supplied M06 edited-video bytes. It rejects empty upstream inputs, spoofed producer provenance, mismatched release hashes, tampered evidence bytes, and missing required producer artifacts. The six-producer readiness router is envelope/type-level; M07's content gate now validates the supplied upstream payloads and the M06 video byte identity. These are executable fixture-backed contract integrations, not proof of live model generation or a complete production project. Latest completed run 1376 passed 57 targeted workflow tests, 352 unit/artifact tests, 27 integration tests (including INT-001 through INT-007 and the media-tool suite), and the continuity scale stress test. Run 1376: https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48716639556.
