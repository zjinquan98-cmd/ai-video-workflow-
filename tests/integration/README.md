# Integration Test Plan

**Contract baseline:** 1.0.0  
**Execution status:** NOT RUN

Integration tests must execute actual module handoffs rather than merely describe them. The required artifact types and producer/consumer pairs are defined in `contracts/module-catalog.json`; the common exchange envelope is defined in `contracts/module-envelope.schema.json`.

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
