# Artifact Payload Schema Coverage Audit

Audit scope: current module catalog and the JSON Schema registry used by `tools.validate_artifact`.

## Summary

- Unique declared output artifact types: **42**
- Types with catalog schema mappings: **35**
- Types without a catalog schema mapping: **7**
- Current `--verify-content` behavior for unmapped types is intentionally limited: JSON object/path/hash/project checks, nonempty UTF-8 for text, or path/hash for binary. It does not claim domain-specific semantic validation.

## Unmapped output types by module

| Module | Types without registered schemas |
|---|---|
| M01 — Story Design | — |
| M02 — Character Design | — |
| M03 — Cinematography Design | — |
| M04 — Video Prompt Engineering | — |
| M05 — Audio Design | `audio_asset` (binary asset; provenance/hash validation rather than JSON schema) |
| M06 — Editing and Assembly | `edited_video`, `audio_mix` (binary media; validate actual bytes and technical metadata) |
| M07 — Quality Validation | `test_report`, `defect_record`, `evidence_bundle`, `release_decision` |

## Newly registered story and character schemas

- `scene_breakdown` → `contracts/scene-breakdown.schema.json`: ordered scenes with objectives, conflict, action, emotional progression, state transitions, and causal predecessor references constrained to earlier scenes.
- `character_motivation_map` → `contracts/character-motivation-map.schema.json`: character objectives, internal needs, fears, beliefs, stakes, constraints, chronological knowledge, decision logic, conflicts, and arc states.
- `story_concept` → `contracts/story-concept.schema.json`: premise, logline, genre, theme, dramatic question, synopsis, tone, audience, duration, perspective, emotional promise, and production constraints.
- `dialogue_script` → `contracts/dialogue-script.schema.json`: scene-ordered dialogue beats with speaker, delivery intent, subtext, response references, and explicit nonverbal handling.
- `narrative_constraints` → `contracts/narrative-constraints.schema.json`: global point-of-view/tone/continuity/physical-realism policies plus scoped constraints with severity, enforcement, validation, and affected IDs.
- `character_bible` → `contracts/character-bible.schema.json`: canonical physical and voice identity, behavioral patterns, relationship references, and identity anchors.
- `voice_identity_spec` → `contracts/voice-identity-spec.schema.json`: stable voice-generation parameters, pronunciation and consistency anchors, avoidance rules, and reference basis.
- `prop_state_ledger` → `contracts/prop-state-ledger.schema.json`: canonical prop identity, initial state/location, custodians, causal state transitions, transfer/location changes, and continuity anchors.
- `character_continuity_sheet` → `contracts/character-continuity-sheet.schema.json`: immutable appearance and baseline wardrobe separated from chronological scene/shot-specific state changes.
- `camera_plan` → `contracts/camera-plan.schema.json`: shot-by-shot story purpose, framing, lens intent, focus, movement path, start/end framing, and screen direction.
- `lighting_plan` → `contracts/lighting-plan.schema.json`: scene lighting sources, direction, quality, color temperature, exposure intention, and continuity anchors.
- `spatial_continuity_map` → `contracts/spatial-continuity-map.schema.json`: spatial zones, orientation anchors, character positions, and movement paths.

- `causal_chain` → `contracts/causal-chain.schema.json`: unique ordered events, explicit actors, cause references restricted to earlier events, resulting state changes, and evidence references.
- `narrative_outline` → `contracts/narrative-outline.schema.json`: ordered dramatic beats, scene/character references, state changes, and causal predecessors restricted to earlier beats.

Both have cross-field semantic checks and positive/negative unit tests. They validate structural consistency, not subjective narrative quality.

- `video_prompt_package` → `contracts/video-prompt-package.schema.json`: universal creative intent separated from provider-specific prompt adaptation, exact route identity, generation mode, ordered shots, source artifact hashes, and compatibility-report reference.
- `timed_shot_instruction` → `contracts/timed-shot-instruction.schema.json`: explicit seconds/frames timebase, frame-rate requirement for frame timelines, ordered shot boundaries, action phases with resulting states, and bounded camera timing.
- `generation_constraints` → `contracts/generation-constraints.schema.json`: shot-scoped hard/soft requirements, enforcement methods, explicit failure behavior, fallback instructions, and declared shot-ID set.
- `model_compatibility_report` → `contracts/model-compatibility-report.schema.json`: exact provider/model/interface/version route, per-capability status, evidence scope, verified evidence references, conditional requirements, adaptations, and readiness status.
- `dialogue_track_plan` → `contracts/dialogue-track-plan.schema.json`: exact script-derived dialogue lines, source beat IDs, speaker/voice identity, performance direction, explicit timing, and overlap groups.
- `audio_mix_spec` → `contracts/audio-mix-spec.schema.json`: independently addressable stems, source asset IDs, bus routing, processing intent, automation, and explicit delivery constraints.
- `edit_decision_list` → `contracts/edit-decision-list.schema.json`: source asset/version/hash, ordered editorial decisions, source trims, timeline positions, transitions, audio behavior, and continuity lineage.
- `sync_report` → `contracts/edit-sync-report.schema.json`: actual audio/video hashes, reviewed visual event times, measured audio event times, offset sign convention, tolerance, evidence, and honest PASS/FAIL/BLOCKED/NOT RUN states.
- `export_manifest` → `contracts/export-manifest.schema.json`: requested profile separated from actual exported file bytes and measured technical metadata, with evidence-gated PASS.

## Registered schema-backed types

- `shot_list` → `contracts/shot-spec.schema.json`
- `camera_plan` → `contracts/shot-spec.schema.json`
- `spatial_continuity_map` → `contracts/shot-spec.schema.json`
- `character_continuity_sheet` → `contracts/character-continuity.schema.json`
- `prop_state_ledger` → `contracts/character-continuity.schema.json`
- `audio_cue_sheet` → `contracts/audio-cue.schema.json`
- `sync_reference_set` → `contracts/audio-cue.schema.json`
- `edit_timeline` → `contracts/edit-timeline.schema.json`
- `character_continuity_sequence` → `contracts/continuity-sequence.schema.json`
- `shot_spatial_sequence` → `contracts/shot-spatial-sequence.schema.json`
- `cross_shot_continuity_sequence` → `contracts/continuity-sequence.schema.json`
- `media_sync_report` → `contracts/media-sync-report.schema.json`
- `media_frame_evidence` → `contracts/media-frame-evidence.schema.json`
- `media_technical_qc_report` → `contracts/media-technical-qc-report.schema.json`
- `visual_review_report` → `contracts/visual-review-report.schema.json`
- `release_gate_report` → `contracts/release-gate-report.schema.json`
- `dialogue_track_plan` → `contracts/dialogue-track-plan.schema.json`
- `audio_mix_spec` → `contracts/audio-mix-spec.schema.json`
- `edit_decision_list` → `contracts/edit-decision-list.schema.json`
- `sync_report` → `contracts/edit-sync-report.schema.json`
- `export_manifest` → `contracts/export-manifest.schema.json`

- `video_prompt_package` → `contracts/video-prompt-package.schema.json`
- `timed_shot_instruction` → `contracts/timed-shot-instruction.schema.json`
- `generation_constraints` → `contracts/generation-constraints.schema.json`
- `model_compatibility_report` → `contracts/model-compatibility-report.schema.json`

## Next schema-engineering priorities

1. Continue M01/M05/M06/M07 domain schemas, prioritizing dialogue-track and mix specifications while keeping binary media as provenance-tracked assets.
2. Define a versioned character bible and voice-identity model for M02; retain the existing state/sequence schemas for continuity.
3. M03 now has dedicated camera, lighting, spatial, and shot-sequence contracts; next verify their cross-artifact invariants against rendered shot plans.
4. M04 now has dedicated prompt-package, timed-shot, generation-constraint, and model-capability report schemas. Future M04 work should focus on cross-artifact semantic validation and live provider-route evidence, not adding generic fields.
5. M05 now has dedicated dialogue-track and mix-spec contracts; next validate audio cue, dialogue, mix, and measured synchronization as one traceable chain. Keep actual audio files as binary assets with provenance and hashes, not JSON payloads.
6. M06 now has dedicated EDL, measured synchronization, and export-manifest schemas. Next validate their cross-artifact linkage to actual edited media and the approved continuity sequence; keep rendered media binary.
7. Define evidence-bundle indexing, defect records, test reports, and release decisions for M07. Do not let a report schema turn an unperformed inspection into a PASS.

Do not create placeholder schemas that merely require a generic `content` string and then call them semantic validation. Each schema should encode the actual domain fields, required evidence, units/timebase, provenance, and cross-field invariants used by its skill and validators.

## M04 semantic validation boundary

The M04 validator now checks unique and ordered shot identities, prompt character-count integrity when supplied, frame-timebase requirements, non-overlapping shot intervals, action-phase and camera interval containment, declared constraint shot IDs, hard-constraint fail-closed behavior, and evidence requirements for SUPPORTED model capabilities. It does not query providers, verify live account entitlements, submit generation jobs, or judge rendered media.


The executable `tools.m04_bundle_validator` adds cross-artifact checks beyond individual schemas: shared project identity, exact ordered shot-set agreement, exact provider/model/interface/version agreement, compatibility-report linkage, required M02/M03 source references, verified support for the selected generation mode, and verified prompt-length enforcement when a character limit is declared. It remains an artifact/evidence-reference gate, not a live provider or media test.
