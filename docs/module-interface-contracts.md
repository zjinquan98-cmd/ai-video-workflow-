# Module Interface Contracts

**Contract version:** 1.0.0  
**Machine-readable definitions:** `contracts/module-envelope.schema.json` and `contracts/module-catalog.json`

## 1. Purpose and scope

This document turns the conceptual interfaces in `docs/module-map.md` into a versioned exchange contract. It defines a common envelope, artifact traceability, module output types, and mandatory handoff dependencies.

The contract standardizes the outer exchange structure. It does not pretend that every creative artifact has one universal internal schema: storyboards, character bibles, camera plans, audio cues, and edit timelines retain domain-specific payloads and must be versioned separately when formalized.

## 2. Common module envelope

Every module exchange uses the JSON Schema at `contracts/module-envelope.schema.json`.

Required top-level fields:

| Field | Meaning |
|---|---|
| `schema_version` | Envelope schema version; currently `1.0.0`. |
| `project_id`, `task_id` | Stable project and execution identifiers. |
| `module_id` | One of M01–M07. |
| `status` | PASS, FAIL, BLOCKED, or NOT RUN. |
| `contract_version`, `module_version` | Interface and producing-module versions. |
| `input_artifacts` | Traceable references to consumed upstream artifacts. |
| `artifacts` | Artifacts produced by this module. |
| `decisions` | Explicit decisions and rationale, including downstream impact. |
| `warnings`, `errors` | Separate non-blocking and blocking/failed conditions. |
| `validation_results` | Check ID, result, method, summary, and evidence references. |

Unknown envelope and nested-record fields are rejected. Add a versioned schema change instead of relying on undocumented fields.

## 3. Artifact identity and provenance

Each artifact reference must identify:

- `artifact_id`: immutable logical identifier within the project.
- `artifact_type`: machine-readable type from the module catalog.
- `version`: artifact revision.
- `source_module_id` and `source_task_id`: origin.
- `content_ref`: repository path, managed file reference, or other resolvable location.
- `media_type`, where known.

Produced artifacts additionally carry a human-readable `title`. A SHA-256 digest may be supplied when the underlying bytes are available. Never invent a digest for a remote or unavailable asset.

Reviewer-authored evidence supplied from outside M01–M07 uses `source_module_id: "EXTERNAL"` and a descriptive `source_task_id`; do not misattribute a human review file to a production module. For the M07 audio checklist, use artifact type `audio_review_input` and the registered `contracts/audio-review-input.schema.json`. Its repository-relative `content_ref` is loaded and SHA-256 hashed by the module executor before it is provided to the adapter. M07 must still run `tools.audio_review_validator` against the exact final video and pass both the original input and generated report to `tools.release_gate`.

## 4. Seven-module artifact registry

| ID | Module | Canonical output types |
|---|---|---|
| M01 | Story | story_concept, narrative_outline, scene_breakdown, character_motivation_map, dialogue_script, causal_chain, narrative_constraints |
| M02 | Character | character_bible, character_continuity_sheet, prop_state_ledger, voice_identity_spec |
| M03 | Cinematography | shot_list, camera_plan, lighting_plan, spatial_continuity_map |
| M04 | Video Prompt | video_prompt_package, timed_shot_instruction, generation_constraints, model_compatibility_report |
| M05 | Audio | dialogue_track_plan, audio_cue_sheet, audio_asset, sync_reference_set, audio_mix_spec |
| M06 | Editing | edit_decision_list, edit_timeline, edited_video, audio_mix, sync_report, export_manifest |
| M07 | Validation | test_report, defect_record, evidence_bundle, release_decision |

The registry in `contracts/module-catalog.json` is authoritative for machine-readable module IDs, slugs, output types, and typed handoff requirements.

## 5. Required handoffs

| Producer | Consumer | Required artifact types |
|---|---|---|
| M01 Story | M02 Character | character_motivation_map, scene_breakdown, narrative_constraints |
| M01 Story | M03 Cinematography | narrative_outline, scene_breakdown, narrative_constraints |
| M02 Character | M04 Video Prompt | character_bible, character_continuity_sheet, prop_state_ledger |
| M03 Cinematography | M04 Video Prompt | shot_list, camera_plan, lighting_plan, spatial_continuity_map |
| M01 Story | M05 Audio | dialogue_script, narrative_constraints |
| M02 Character | M05 Audio | voice_identity_spec |
| M04 Video Prompt | M05 Audio | timed_shot_instruction, generation_constraints, video_generation_requests |
| M04 Video Prompt | M06 Editing | video_prompt_package, timed_shot_instruction |
| M05 Audio | M06 Editing | audio_cue_sheet, audio_asset, sync_reference_set, audio_mix_spec |
| M06 Editing | M07 Validation | edit_timeline, edited_video, sync_report, export_manifest |
| M01 Story | M07 Validation | narrative_outline, scene_breakdown, causal_chain |
| M02 Character | M07 Validation | character_bible, character_continuity_sheet, prop_state_ledger |
| M03 Cinematography | M07 Validation | shot_list, camera_plan, spatial_continuity_map |
| M04 Video Prompt | M07 Validation | video_prompt_package, timed_shot_instruction, generation_constraints |
| M05 Audio | M07 Validation | audio_cue_sheet, sync_reference_set, audio_mix_spec |

M07 receives a typed evidence handoff from every production module, in addition to test cases, source assets, execution logs, and supporting evidence. The validation module must preserve provenance rather than flattening away source versions.

## 6. Interface rules

1. **Upstream authority:** downstream modules may recommend changes but may not silently overwrite approved upstream decisions.
2. **Change propagation:** a changed artifact must increment its version and identify affected downstream modules and regression tests.
3. **No silent field loss:** required inputs must be preserved or reported as unsupported/missing.
4. **Explicit timebase:** time values must declare seconds, milliseconds, or frame units; frame values require an explicit frame rate.
5. **Synchronization evidence:** offsets use `audio_event_time - visual_event_time`; record unit, tolerance, and method. A numeric offset requires actual measurement.
6. **Status honesty:** a prompt or plan is not a generated asset; an edit plan is not a rendered edit; static validation is not runtime integration.
7. **Resolvable references:** consumers must be able to resolve every required `content_ref` or return a structured error.
8. **Version compatibility:** consumers must state supported contract versions and reject unsupported breaking versions.

## 7. Status semantics

- **PASS:** executed; all stated acceptance criteria passed with evidence.
- **FAIL:** executed; one or more acceptance criteria failed.
- **BLOCKED:** execution could not proceed; the blocker is recorded.
- **NOT RUN:** not executed.

A module may return a BLOCKED or NOT RUN envelope with empty output artifacts. It must not fabricate successful artifacts to satisfy a handoff.


## 9. Domain payload schemas

The following high-risk payloads now have dedicated JSON Schemas and are registered in `contracts/module-catalog.json`:

| Payload family | Schema | Core checks |
|---|---|---|
| Shot and camera specification | `contracts/shot-spec.schema.json` | Shot identity, duration, frame rate, framing, lens, camera path, movement speed, lighting, blocking, continuity constraints |
| Character and prop continuity | `contracts/character-continuity.schema.json` | Stable character/state IDs, appearance revision, costume, accessories, prop ownership/state, physical condition, action |
| Audio cue and synchronization event | `contracts/audio-cue.schema.json` | Cue identity/type, explicit timebase, cue boundaries, synchronization convention, tolerance, measurement evidence fields |
| M04 per-shot video-generation manifest | `contracts/video-generation-manifest.schema.json` | One target platform and canonical prompt per shot; all eight visual/audio continuity context fields; no undeclared fields |
| M05 per-shot audio continuity context | `contracts/shot-audio-context.schema.json` | Exact project and shot IDs, shot-specific sound/sync instructions, unique cue IDs, intentional-silence support |
| Edit timeline and delivery sequence | `contracts/edit-timeline.schema.json` | Timeline identity/version, explicit timebase, track and clip identity, source/timeline ranges, sync references, delivery metadata |

Frame-based audio and edit timelines require an explicit frame rate. A measured synchronization offset must include its measurement method, unit, and verification status. The schema describes required data; it does not itself prove that a measurement or media operation occurred.

Cross-field semantic checks remain necessary in addition to JSON Schema validation. Examples include end time being later than start time, source out-points exceeding source in-points, timeline clips not overlapping unintentionally, movement duration matching shot constraints, prop ownership transitions being causally valid, and audio/video event offsets falling within the declared tolerance. These checks must be implemented and executed before those behaviors can be marked PASS.

## 10. Validation and implementation boundary

The unit tests verify registry consistency, unique module identifiers, valid handoff endpoints, producer-declared artifacts, skill-to-module ID consistency, and the presence and required-field structure of the registered domain schemas. They do not yet run a full JSON Schema validator against representative payload instances, execute cross-field semantic checks, execute the seven creative skills, or prove runtime Codex discovery.

The next implementation increment should add domain-specific schemas for the highest-risk payloads in this order: shot timing and camera movement, character/prop continuity, audio cue and synchronization events, then edit timeline and delivery manifest.


## Cross-shot Character Continuity Sequence

Module M02 may publish the additional typed artifact `character_continuity_sequence`, defined by `contracts/continuity-sequence.schema.json`. It contains the authoritative `shot_order`, per-character state snapshots validated against `character-continuity.schema.json`, and event-backed state transitions. The deterministic validator is `python -m tools.continuity_engine --input <sequence.json>`. The M02 handoffs to M04 and M07 require this artifact alongside the existing character bible, continuity sheet, and prop ledger. A PASS validates structured records and traceability only; it does not prove visual continuity in generated footage.


## Staged Cross-shot Continuity Artifacts

The continuity handoff is deliberately split by module ownership:

- M02 produces `character_continuity_sequence` (`contracts/continuity-sequence.schema.json`) containing ordered character/prop states and transition events.
- M03 produces `shot_spatial_sequence` (`contracts/shot-spatial-sequence.schema.json`) containing the ordered shot specs and per-shot spatial contexts. Every shot must carry explicit `screen_direction`, `eyelines`, and `anchors` fields; empty values are permitted when not applicable.
- M04 consumes both artifacts, requires identical `project_id` and `shot_order`, assembles `cross_shot_continuity_sequence` using `contracts/continuity-sequence.schema.json`, and runs `python -m tools.continuity_engine --input <combined-sequence.json> --require-complete` before declaring its structured continuity gate complete.
- M06 and M07 require the combined sequence from M04. M07 must still inspect actual generated media separately; structured-data PASS is not visual media PASS.


## Deterministic M02/M03 Merge

M04 uses `python -m tools.merge_continuity_sequence --character-input <M02.json> --spatial-input <M03.json> --output <combined.json>` to create `cross_shot_continuity_sequence`. The merger checks source schemas, project ID equality, exact ordered shot ID equality, one shot spec and one context per shot, then runs the full continuity engine before atomically writing and re-reading the result. Existing outputs are protected unless `--overwrite` is supplied. M04 then runs the final `--require-complete` gate.


## M04/M05 Per-shot generation handoff

M04 declares `video_generation_requests` and passes it to M05. M05 uses the exact shot IDs from that manifest and declares `shot_audio_context`, with one entry per shot. The local compiler `tools/shot_request_builder.py` verifies both producer envelopes are PASS, verifies each persisted payload SHA-256, checks exact project and shot identity, merges the M05 sound plan and cue IDs into the M04 visual continuity context, and emits normalized requests. The workflow runner can perform this step with `--build-video-queue`; it creates a local queue only and never submits provider jobs. See `docs/video-platform-integration.md` for the command and the separate live-submit safety gate.

### M06 rendered-video delivery contract

The M06 `edited_video` output is not a generic note or a remote link. It must use `contracts/edited-video.schema.json` and identify the actual MP4 bytes by a repository-workspace-relative `file_path`, filename, media type, byte size, SHA-256, project ID, and video asset ID.

The companion `export_manifest` uses `contracts/export-manifest.schema.json`. It must reference the exact `edited_video` artifact ID and repeat the same file identity and hash, alongside the declared export delivery profile.

The module executor independently validates both payload schemas, confines the resolved path to the repository workspace, rejects symlink traversal, and recomputes the file size and SHA-256 before accepting M06 PASS. This establishes a verifiable handoff to M07; it does not itself prove the file is a playable or creatively acceptable video. M07's trusted release-gate execution must still probe and analyze the actual MP4 bytes.

### Trusted M07 release-gate execution input

A module-executor M07 PASS requires one EXTERNAL input artifact of type `release_gate_execution_manifest`, registered to `contracts/release-gate-execution-manifest.schema.json`. The manifest identifies repository-relative evidence paths and the expected project/video asset/SHA-256. It deliberately cannot select the final video path: the executor derives that path from M06's verified `edited_video` payload and checks the companion `export_manifest`.

The executor rechecks loaded input-file hashes after the adapter exits, resolves evidence paths inside the workspace without symlink traversal, compares M07 output payloads with their addressed evidence files, and invokes the trusted `tools.release_gate.build_release_report()` implementation in-process. The generated report replaces any adapter claim. A missing manifest or any non-PASS result blocks M07 PASS. The manifest example is `examples/release-gate-execution-manifest.example.json`.
