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
| M04 Video Prompt | M05 Audio | timed_shot_instruction, generation_constraints, model_compatibility_report |
| M05 Audio | M04 Video Prompt | dialogue_track_plan, audio_cue_sheet (conditional: native audio prompt revision only) |
| M04 Video Prompt | M06 Editing | video_prompt_package, timed_shot_instruction, generation_constraints, cross_shot_continuity_sequence |
| M05 Audio | M06 Editing | dialogue_track_plan, audio_cue_sheet, audio_asset, sync_reference_set, audio_mix_spec |
| M06 Editing | M07 Validation | edit_decision_list, edit_timeline, edited_video, sync_report, export_manifest |
| M01 Story | M07 Validation | narrative_outline, scene_breakdown, causal_chain |
| M02 Character | M07 Validation | character_bible, character_continuity_sheet, prop_state_ledger |
| M03 Cinematography | M07 Validation | shot_list, camera_plan, spatial_continuity_map |
| M04 Video Prompt | M07 Validation | video_prompt_package, timed_shot_instruction, generation_constraints, model_compatibility_report, cross_shot_continuity_sequence |
| M05 Audio | M07 Validation | dialogue_track_plan, audio_cue_sheet, sync_reference_set, audio_mix_spec |

M07 receives a typed evidence handoff from every production module, in addition to test cases, source assets, execution logs, and supporting evidence. The validation module must preserve provenance rather than flattening away source versions.

### Conditional native-audio prompt revision

The normal production dependency is M04 timed visual prompt instructions → M05 audio design. M05 finalizes cue timing against those shot instructions. If (and only if) the chosen generator is expected to create native audio from the prompt, M05 may return its approved `dialogue_track_plan` and `audio_cue_sheet` to M04 for a controlled final prompt revision. This is an additional catalog-declared M05 → M04 handoff, not a requirement for post-produced audio. The machine-readable condition key is `native_audio_generation`; set it to boolean `true` only after the user has selected native-audio generation and the exact model/interface capability has been verified. The workflow router requires an explicit JSON context value of boolean `true` (for example, `{"native_audio_generation": true}`) before it will permit this edge. Missing, false, or non-boolean values block the handoff. This is an explicit caller attestation; the router does not independently query the provider or verify the evidence. M04 may incorporate only cues compatible with the verified model/interface; it must preserve story-owned dialogue wording, M02 voice identity, and approved visual/timing decisions. The revised M04 package increments its version and records the M05 artifact in `input_artifacts`. If the cue sheet changes after that revision, repeat the revision/approval loop; do not silently overwrite either artifact.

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
| Edit timeline and delivery sequence | `contracts/edit-timeline.schema.json` | Timeline identity/version, explicit timebase, track and clip identity, source/timeline ranges, sync references, delivery metadata |
| M04 prompt package | `contracts/video-prompt-package.schema.json` | Universal intent, exact model/interface route, generation mode, canonical per-shot prompts, source hashes, and compatibility report reference |
| M04 timed shot instructions | `contracts/timed-shot-instruction.schema.json` | Explicit timebase, frame-rate requirement, ordered shot/action intervals, resulting states, and camera timing |
| M04 generation constraints | `contracts/generation-constraints.schema.json` | Shot-scoped hard/soft requirements, enforcement, fallback, and failure behavior |
| M04 model compatibility | `contracts/model-compatibility-report.schema.json` | Exact provider/model/interface/version, per-capability evidence, UNKNOWN/CONDITIONAL handling, and route readiness |
| M05 dialogue track plan | `contracts/dialogue-track-plan.schema.json` | Exact approved script text, source beat references, speaker/voice identity, timed delivery, and intentional overlap groups |
| M05 audio mix specification | `contracts/audio-mix-spec.schema.json` | Independent stems, source assets, bus routing, processing intent, automation, and delivery format constraints |
| M06 edit decision list | `contracts/edit-decision-list.schema.json` | Versioned source references, trims, ordered timeline decisions, transitions, audio behavior, and continuity lineage |
| M06 synchronization report | `contracts/edit-sync-report.schema.json` | Actual media hashes, reviewed visual events, measured audio offsets, tolerance, and evidence-backed status |
| M06 export manifest | `contracts/export-manifest.schema.json` | Requested-vs-actual delivery profile, file hash, export metadata, and evidence-gated completion |
| M07 test report | `contracts/test-report.schema.json` | Tested commit/environment, execution method/status, evidence, defects, and reconciled counts |
| M07 defect record | `contracts/defect-record.schema.json` | Severity, affected versions, reproducibility, evidence, verified retest, and accepted-risk approval |
| M07 evidence bundle | `contracts/evidence-bundle.schema.json` | Content-addressed evidence files, source commits/assets, tool provenance, and test/defect links |
| M07 release decision | `contracts/release-decision.schema.json` | Candidate assets, mandatory gates, defect dispositions, evidence bundle, and formal approval decision |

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


## Aggregate Module Readiness Gate

A successful single producer-to-consumer handoff does not prove that a module has received every required upstream input. Before starting a structured module task, run the aggregate readiness gate with one producer envelope for every required upstream module:

```bash
python -m tools.workflow_engine check-readiness \
  --producer-envelope path/to/M02-envelope.json \
  --producer-envelope path/to/M03-envelope.json \
  --consumer M04
```

The gate reads all incoming catalog edges for the selected consumer, validates each producer envelope, requires producer status `PASS`, rejects duplicate/unexpected producers, verifies all required artifact types, and requires a consistent `project_id` across the supplied envelopes. It returns `PASS` only when every unconditional upstream dependency is present.

Conditional incoming edges remain optional unless their condition is explicitly set to JSON boolean `true` in the optional `--context` JSON object. For M04, the M05 dialogue-track and audio cue-sheet producer is therefore not required for post-produced audio; it becomes required only when native-audio generation is selected and the exact model/interface capability has been verified. Unknown condition keys and non-boolean condition values are rejected.

This command is a readiness gate, not a module executor. A PASS confirms the declared upstream envelope/artifact-type prerequisites only; it does not validate referenced artifact file contents, invoke a creative skill, generate media, or establish visual/audio quality. Continue to run the domain schema validators and module-specific tools described below.


## Repository Artifact Content Verification

The aggregate readiness command supports an additional `--verify-content` flag. This resolves every producer artifact's `content_ref` as a repository-relative file, rejects absolute paths and traversal/symlink escapes, and checks an optional declared SHA-256 against the exact file bytes. JSON payloads must have an object root and any embedded `project_id` must match the producer envelope; plain text and binary media follow their respective checks below.

For artifact types registered in `artifact_schemas`, the referenced payload is validated with the corresponding JSON Schema and semantic checks in `tools/validate_artifact.py`. The continuity-sequence and shot-spatial-sequence schemas are registered in that validator. Artifact types without a catalog schema mapping receive only JSON-object, path, hash, and project-identity checks and are listed separately as `structure_only_artifact_ids`; they must not be described as schema-validated or semantically validated. Plain-text payloads (for example, Markdown prompt files) must be readable UTF-8 and nonempty and are listed as `text_content_only_artifact_ids`. Non-text media payloads (for example, MP4 files) are not parsed as JSON; their path and optional SHA-256 are checked and they are listed as `binary_integrity_only_artifact_ids`. This is not a media decode or quality inspection.

Example:

```bash
python -m tools.workflow_engine check-readiness \
  --producer-envelope path/to/M02-envelope.json \
  --producer-envelope path/to/M03-envelope.json \
  --consumer M04 --verify-content
```

A PASS with `--verify-content` means all referenced payloads passed the checks available for their registered schema coverage. It does not establish that free-form story/prompt content is creatively sound, that external references are authentic, or that generated audio/video is visually or acoustically correct.





### M01 story bundle acceptance

`tools.m01_bundle_validator` joins the story concept, narrative outline, scene breakdown, character motivation map, dialogue script, causal chain, and narrative constraints. It checks project identity, dramatic-question consistency, scene and beat order, predecessor causality, character references, dialogue scene/speaker/response lineage, and scoped constraint targets. It does not automate subjective story quality or originality judgments.

When `check-readiness --verify-content` receives an M01 producer envelope, the workflow engine validates all seven registered payload schemas and automatically executes the M01 cross-artifact gate. Missing payloads or unresolved causal/dialogue/scene references fail readiness.


### M02 character bundle acceptance

`tools.m02_bundle_validator` joins the character bible, character continuity sheet, prop-state ledger, voice identity specification, and character continuity sequence. It checks shared project identity, exact character coverage between the bible and continuity sheet, voice-to-character references, state shot references, prop custodians/actors/transfer recipients, and continuity event entity/shot references. It validates canonical design data only; it does not inspect generated character imagery or voice audio.

When `check-readiness --verify-content` receives an M02 producer envelope, the workflow engine validates all five registered payload schemas and automatically executes this M02 cross-artifact gate. Missing payloads or broken identity/prop/continuity references fail readiness.



### M02 story-to-character consistency

M02 content acceptance includes the M01 `character_motivation_map`, `scene_breakdown`, and `narrative_constraints` input artifacts. The character bible must cover exactly the story's declared character IDs, and every character-continuity state must reference a scene declared by M01. The inputs are schema-validated and project IDs must agree before the M02 bundle can pass.


### M03 cinematography bundle acceptance

`tools.m03_bundle_validator` joins the shot-spec collection, camera plan, lighting plan, spatial continuity map, and shot-spatial sequence. It checks project identity, exact shot order, scene coverage, lighting coverage, spatial-zone references, camera-axis/side agreement, and blocking-subject presence. It validates authored plans only; it does not inspect rendered video.

When `check-readiness --verify-content` receives an M03 producer envelope, the workflow engine now validates every registered M03 payload schema and automatically executes this cross-artifact M03 gate. A missing required payload or cross-artifact mismatch fails readiness. Without `--verify-content`, the generic router checks envelope and artifact-type readiness only.


### M04 capability and prompt acceptance

M04 emits four typed payloads: `video_prompt_package`, `timed_shot_instruction`, `generation_constraints`, and `model_compatibility_report`. The compatibility report is scoped to the exact provider/model/interface/version. `SUPPORTED` requires verified evidence references; `UNKNOWN` is never promoted to support by inference. A READY route requires every required capability to be verified SUPPORTED. Timecoded instructions declare seconds or frames; frame timebases require frame rate. Shot/action/camera intervals are checked for ordering and containment. Hard constraints cannot be warning-only. These are contract and lint checks, not proof that a provider obeys a prompt or that rendered media passes review.


M04 structured handoff must also pass `python -m tools.m04_bundle_validator` with the four payload files. This cross-artifact gate compares project identity, ordered shot IDs, declared constraint scope, exact provider route identity, compatibility-report linkage, required M02/M03 source references, generation-mode support evidence, and verified prompt-length limits. It does not submit provider tasks or validate generated media.


When `check-readiness --verify-content` receives an M04 producer envelope, it validates the four registered M04 JSON payloads and automatically runs the cross-artifact M04 bundle gate. Downstream readiness therefore fails closed on missing payloads, route or shot-set mismatches, unverified generation-mode capability, or prompt-limit violations. Without `--verify-content`, the generic router checks envelope and artifact-type readiness only; it does not claim payload-level M04 acceptance.


### M05 dialogue and mix acceptance

M05 emits `dialogue_track_plan` and `audio_mix_spec` in addition to its cue sheet and synchronization references. Dialogue lines retain exact approved script text and source beat IDs; speaker/voice identity is explicit; intervals use a declared timebase and frame-based plans require frame rate. Mix stems have unique IDs, source assets, bus routing, gain/pan, and explicit delivery format. The master bus must route every declared stem exactly once. These checks validate the production plan, not rendered audio quality or measured synchronization.


### M06 editorial, sync, and export acceptance

M06 emits `edit_decision_list`, the existing `edit_timeline`, `sync_report`, and `export_manifest`. The EDL resolves every source asset ID/version/hash and references M04 continuity lineage. Synchronization PASS/FAIL requires actual event timestamps and measured offsets under the declared sign convention and tolerance; BLOCKED/NOT RUN cannot claim measurements. Export PASS requires actual output bytes, hash, job/timestamp, technical metadata, and evidence; actual properties must match the requested delivery profile. Rendered video and audio remain binary assets and are never replaced by metadata-only claims.





### M03 upstream story and character references

When M03 receives M01 `scene_breakdown` and M02 `character_bible` inputs, the content gate checks that every shot's `scene_id` exists in the story scene breakdown and every blocking `subject_id` exists in the approved character bible. Project identity must match across these inputs and the M03 shot/design outputs. Input records must also declare the expected producer module (M01 for scene breakdown; M02 for character bible), preventing a caller from relabeling an unrelated artifact as an approved upstream source. These checks are applied to supplied upstream payloads; they do not infer missing story or character data.



### M05/M06 producer provenance

M05 must consume `dialogue_script` and `narrative_constraints` from M01, `voice_identity_spec` from M02, and `timed_shot_instruction`, `generation_constraints`, and `model_compatibility_report` from M04. Its dialogue plan, cue sheet, sync references, mix specification, and audio asset must be declared as M05 outputs.

M06 must consume `video_prompt_package`, `timed_shot_instruction`, `generation_constraints`, and `cross_shot_continuity_sequence` from M04, plus `dialogue_track_plan`, `audio_cue_sheet`, `audio_asset`, `sync_reference_set`, and `audio_mix_spec` from M05. Its EDL, timeline, measured sync report, export manifest, edited video, and final mix must be declared as M06 outputs. Content verification checks every supplied input's producer against the module catalog, including inputs that are not directly used by a particular cross-artifact comparison.


### M04 upstream source provenance

During `check-readiness --verify-content`, M04 input artifacts from M02/M03 are read from their repository-relative content references. Every `video_prompt_package.source_artifact_refs` entry must resolve to an actual supplied `input_artifacts` record by exact artifact ID, and its artifact type, version, and SHA-256 must match the upstream metadata and bytes. The producer module is also checked: character/prop continuity artifacts must originate from M02, and shot/camera/lighting/spatial artifacts must originate from M03. Missing inputs, invented IDs, stale versions, or altered content hashes block M04 acceptance. This is provenance validation; it does not establish that a provider executed the prompt or that rendered media is correct.




### Exact consumer-input binding

`check-readiness` can receive a consumer envelope through `--consumer-envelope`. In this mode, each consumer `input_artifacts` reference must resolve to exactly one artifact in the supplied producer envelopes and match its artifact ID, type, version, producer module, producer task, content reference, and media type when declared. An optional SHA-256 on an input reference must match the producer output declaration. Every catalog-required artifact type must be referenced; stale paths, wrong versions, missing inputs, duplicate IDs, and producer relabeling block readiness. This binds the declared consumer inputs to producer outputs; it does not execute the consumer module.


### M03 input producer provenance

Every supplied M03 input artifact is checked against the catalog's producing module. Story outline, scene breakdown, and narrative constraints must originate from M01; an optional character bible must originate from M02. Scene IDs are reconciled against the supplied M01 scene breakdown, and blocking subject IDs are reconciled against the supplied M02 character bible when that input is provided.

### M07 release input and candidate binding

A production M07 envelope must include every catalog-required input artifact from M01–M06. Content verification reads and schema-validates those upstream payloads, rejects duplicate artifact types and incorrect producer-module declarations, and checks that the release decision's candidate asset type is `edited_video` and its asset ID, version, and SHA-256 match the actual bytes of the supplied M06 `edited_video` artifact. The M07 evidence bundle is then independently checked against its on-disk evidence bytes. An isolated evidence-only validator test may omit the `input_artifacts` key, but a schema-valid production envelope cannot omit or empty it.


### M05 audio bundle acceptance

`tools.m05_bundle_validator` validates the dialogue track plan, approved dialogue script, voice identity specification, timed shot instructions, audio cue sheet, synchronization reference set, mix specification, and declared audio assets as one bundle. The workflow content gate resolves the upstream M01/M02/M04 input artifact references and M05 outputs, verifies dialogue source hashes, speaker/voice identity, exact dialogue text, shot and action-phase references, cue timing, synchronization cue parity, and mix-stem asset routing. Binary audio is hash-checked; this gate does not listen to or acoustically measure the audio.

### M06 edit and export bundle acceptance

`tools.m06_bundle_validator` joins the EDL, edit timeline, approved cross-shot continuity sequence, measured sync report, export manifest, and actual edited video/audio-mix assets. The workflow gate verifies the EDL continuity reference resolves to the exact upstream artifact, timeline clips match EDL decisions, video shot order matches approved continuity, M05 source-audio assets and mix-stem routing resolve, every M05 cue has a corresponding M06 measured sync result with matching visual event/relationship/offset/tolerance, sync PASS claims are within tolerance, export metadata matches the requested profile and duration, source asset hashes are preserved, and actual video/audio bytes match their declared SHA-256 values. Hash verification is not a substitute for visual or listening review.


### M07 governance and release acceptance

M07 emits `test_report`, `defect_record`, `evidence_bundle`, and `release_decision` alongside media-specific reports. Test counts must reconcile with individual records; executed PASS/FAIL tests require timestamps and evidence; BLOCKED tests require a blocker. Verified defects require passing retest evidence, and accepted risks require formal approval. Release APPROVE requires at least one mandatory gate, every mandatory gate PASS with evidence, and no unresolved CRITICAL/HIGH defect. Evidence items retain actual hashes and their own source commit/asset lineage.


### M07 cross-artifact governance validator

`tools.m07_bundle_validator` joins the M07 test report, evidence bundle, release decision, and all supplied defect records. It checks shared project identity, exact tested commit linkage, report/bundle references, test/defect/evidence references, defect status-to-disposition consistency, candidate media hash representation, and that APPROVE contains only passing tests and mandatory gates. With `--evidence-root`, it resolves evidence content references and re-hashes actual bytes. This is a traceability/hash gate only; it does not execute tests or inspect media. When `check-readiness --verify-content` receives an M07 producer envelope, the workflow engine validates the four governance payload types and automatically runs this gate with the repository root as the evidence root, re-hashing every referenced evidence file.


### M05 cross-artifact audio validator

`tools.m05_bundle_validator` validates the dialogue plan against the approved M01 script, M02 voice identity, M04 timed shots, dialogue/sound cues, synchronization references, audio asset manifest, and M05 mix specification. It checks exact dialogue text and speaker ownership, voice-to-character mapping, shot/time references, dialogue cue coverage/timing, sync-event references, and mix stem asset resolution. It is a structured plan-consistency check, not an audio generation, listening, or measured synchronization test.


### M06 cross-artifact edit validator

`tools.m06_bundle_validator` links the EDL, edit timeline, approved continuity sequence, measured synchronization report, export manifest, and actual video/audio asset records. It checks clip/track/source trim/timeline consistency, video-track shot order, exact final media IDs and hashes, export-to-video byte identity, and optional actual-file SHA-256 verification via `--asset-root`. It does not render or visually/audio-inspect the media.


### M03 cross-artifact cinematography validator

`tools.m03_bundle_validator` links the shot-spec list, camera plan, lighting setups, spatial continuity map, and ordered shot-spatial sequence. It checks exact shot identity/order, scene coverage, lighting/spatial coverage, valid zone adjacency and movement routes, and camera axis/side consistency. It validates authored plans only; it does not inspect rendered frames.


### M01 cross-artifact story validator

`tools.m01_bundle_validator` links the story concept, outline, scene breakdown, character motivation map, dialogue script, causal chain, and narrative constraints. It checks project identity, dramatic-question agreement, ordered scene/beat references, character and speaker resolution, causal predecessor direction, and scoped constraint targets. It validates referential consistency, not subjective story quality.


### M02 cross-artifact character validator

`tools.m02_bundle_validator` links the character bible, continuity sheet, prop-state ledger, voice identity specification, and combined continuity sequence. It checks character coverage, voice-to-character ownership, prop custodian/transfer references, state-to-shot references, and continuity-event entity/shot resolution. It validates the authored identity/state graph, not rendered character or prop consistency.
