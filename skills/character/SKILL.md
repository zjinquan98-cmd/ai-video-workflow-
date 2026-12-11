---
name: character
description: "Create production-ready character profiles and maintain identity, appearance, costume, accessories, props, physical state, and continuity across AI-generated scenes and shots."
---

Character Design Skill

1. Purpose

The Character Design Skill establishes stable, production-ready character specifications and maintains character identity and continuity throughout an AI video production workflow.

It supports:

Original cinematic short films

AI-generated short dramas

Seedance character consistency

Multi-shot character continuity

Multi-character interactions

Costume and prop state tracking

Character-driven visual storytelling

The primary objective is to ensure that every character remains recognizable, logically consistent, and visually traceable across scenes and shots.

## Mandatory upstream readiness gate

Before starting structured M02 work, run:

```bash
python -m tools.workflow_engine check-readiness --producer-envelope path/to/M01-envelope.json --consumer M02 --verify-content
```

Do not begin structured character design until the story envelope is PASS and all M02 inputs are present. With --verify-content, the gate reads repository-relative content_refs, checks optional SHA-256, validates catalog-registered JSON Schemas, checks project identity in JSON payloads, requires nonempty UTF-8 for plain text, and reports unregistered JSON and binary media separately. It does not establish full domain semantics or media quality. Continue with the domain-specific validators and manual/tool checks required by this skill.

2. Core Principles

2.1 Stable Character Identity

Every character must have a clearly defined identity that remains stable throughout the production unless an intentional change is documented.

2.2 Visual Consistency

Character appearance must remain consistent across different:

Camera angles

Shot sizes

Lighting conditions

Locations

Camera movements

Scene transitions

Video-generation attempts

2.3 State Continuity

Clothing, accessories, props, physical condition, and character positions must follow the established timeline.

2.4 Action Consistency

Character actions must respect physical movement, spatial relationships, and previously established body positions.

2.5 Reference-Based Design

When reference images are available, use them to establish and verify visual identity.

Do not silently replace established character features during prompt generation.

3. Required Inputs

The skill should receive:

Story synopsis

Character profiles

Scene breakdown

Character relationships

Visual style requirements

Available reference images

Location information

Costume and prop requirements

Target video-generation model

Missing information must be identified rather than silently invented when it affects character identity or continuity.

4. Character Design Workflow

Stage 1 — Character Identity Definition

For each character, define:

Character ID

Character name

Age or approximate age range when narratively relevant

Gender presentation when relevant to the design

Height and body proportions

Facial structure

Skin appearance

Hair style and color

Distinguishing features

Posture and movement characteristics

Voice identity when required

Descriptions must be concrete enough to support consistent visual generation.

Avoid contradictory or overly vague descriptions.

Stage 2 — Facial Identity Specification

Define stable facial characteristics:

Face shape

Forehead

Eyebrows

Eyes

Nose

Cheeks

Mouth

Jawline

Distinguishing marks

Hairline

Separate permanent identity features from temporary expressions and lighting effects.

Expressions may change. Core facial identity must not drift.

Stage 3 — Body and Movement Specification

Define:

Body proportions

General build

Posture

Walking characteristics

Hand gestures

Typical movement speed

Physical limitations

Character-specific movement habits

Movement instructions must remain physically plausible.

Stage 4 — Costume Design

For each costume, record:

Costume ID

Garment type

Color

Material

Fit

Condition

Accessories

Scene applicability

Change conditions

Costume changes must have an explicit narrative or temporal reason.

Do not allow clothing to change between consecutive shots without justification.

Stage 5 — Prop Ownership and State

For each important prop, record:

Prop ID

Prop name

Description

Owner

Initial position

Current holder

Physical condition

State changes

Transfer events

Last known location

A prop must not appear, disappear, or change ownership without a documented event.

Stage 6 — Character Reference Management

When reference images are available:

Identify the primary reference for each character.

Record stable visual characteristics.

Identify reference limitations.

Separate identity features from temporary appearance.

Check generated results against the reference.

Record identity deviations.

Reference images must not be treated as proof that all generated shots will preserve identity.

Stage 7 — Scene State Tracking

For every scene, record:

Scene ID

Character ID

Costume ID

Accessories

Prop ownership

Physical condition

Emotional state

Starting position

Orientation

Current action

Ending position

State changes

Stage 8 — Shot-to-Shot Continuity

For connected shots, verify:

Facial identity

Hair and clothing

Accessories

Prop ownership

Hand occupancy

Body orientation

Character position

Movement direction

Action progression

Emotional continuity

The ending state of one shot must be compatible with the beginning state of the next shot unless an intentional transition explains the difference.

Stage 9 — Multi-Character Interaction Design

For scenes involving multiple characters, define:

Character positions

Relative distances

Facing directions

Eye-line relationships

Speaking order

Physical contact

Object transfers

Movement paths

Interaction timing

Each character must have an identifiable action and spatial position.

Avoid ambiguous instructions such as "the characters interact naturally" when precise action planning is necessary.

Stage 10 — Continuity Review

Review the complete character timeline.

Detect:

Identity drift

Facial inconsistency

Unexpected costume changes

Missing accessories

Incorrect prop ownership

Impossible object transfers

Position discontinuities

Contradictory physical conditions

Unexplained emotional changes

Inconsistent movement

Record every intentional change.

5. Character Data Structure

Each character should have a structured record.

Character Profile

character_id

character_name

identity_description

facial_features

body_description

hair_description

distinguishing_features

movement_profile

voice_profile

reference_assets

character_version

Costume Record

costume_id

character_id

garments

colors

materials

accessories

condition

valid_scenes

Prop Record

prop_id

prop_name

description

owner_character_id

current_holder

current_location

physical_condition

state_history

Scene State Record

scene_id

character_id

costume_id

accessories

physical_condition

emotional_state

position

orientation

current_action

prop_states

state_changes

These fields define the conceptual data model. Executable schemas must be implemented separately.

6. Character Continuity Rules

Identity Rules

A character must retain the same core facial identity.

Hair and body characteristics must remain stable unless changes are specified.

Temporary expressions must not alter permanent identity descriptions.

Different characters must not unintentionally inherit each other's features.

Costume Rules

Clothing must follow the scene timeline.

Costume changes must be documented.

Weather or environmental effects must not cause unexplained wardrobe changes.

Clothing damage and wetness must persist until an established change occurs.

Prop Rules

Objects must have identifiable owners or locations.

Transfers must be supported by visible or established actions.

Objects must not teleport between characters or locations.

Object states must persist logically across connected shots.

Physical State Rules

Injuries, dirt, water, fatigue, and other physical conditions must persist according to the story.

Recovery or disappearance of a physical condition requires an explanation.

Physical interactions must respect body position and movement.

7. Video Prompt Handoff Requirements

The Character Design Skill must provide the Video Prompt Engineering module with:

Stable character identity descriptions

Reference image identifiers

Costume specifications

Accessories

Prop ownership and state

Scene-specific physical condition

Character starting positions

Movement and interaction instructions

Required continuity constraints

Prompts must distinguish between:

Permanent identity features.

Scene-specific appearance.

Temporary physical condition.

Current action.

Intentional changes.

8. Quality Validation

Identity Validation

Does the character match the established reference?

Are facial characteristics stable?

Are distinguishing features preserved?

Are different characters visually distinguishable?

Costume Validation

Is the correct costume present?

Are colors, materials, and accessories consistent?

Are changes supported by the timeline?

Prop Validation

Is each important prop present where expected?

Is ownership correct?

Are transfers and state changes explained?

Spatial Validation

Are character positions consistent?

Are facing directions correct?

Are movement paths physically plausible?

Are interactions spatially understandable?

State Validation

Do physical conditions persist correctly?

Are emotional changes justified?

Does each shot begin from a compatible previous state?

9. Failure Conditions

The skill must flag:

Character identity drift

Incorrect facial features

Unexpected age or body changes

Unexplained hairstyle changes

Costume discontinuity

Missing accessories

Incorrect prop ownership

Unexplained object disappearance

Impossible object transfers

Spatial discontinuity

Inconsistent physical condition

Contradictory character actions

Critical continuity defects must be resolved before affected shots are approved.

10. Output Status

Every character-design task must report one of these statuses:

PASS: Defined character requirements have been reviewed and satisfied.

FAIL: One or more critical character requirements remain unsatisfied.

BLOCKED: Missing information or resources prevent completion.

NOT RUN: The task has not been executed.

A design review PASS does not prove that a video-generation model has successfully preserved character identity in actual generated media.

Actual visual consistency requires inspection of generated results.

11. Handoff Requirements

To Cinematography Design

Provide:

Character appearance

Body proportions

Movement characteristics

Positioning requirements

Interaction requirements

To Video Prompt Engineering

Provide:

Stable identity descriptions

Reference identifiers

Costume and accessory details

Prop states

Scene-specific conditions

Exact actions and positions

Continuity constraints

To Audio Design

Provide:

Character identity

Speaker ID

Voice characteristics

Dialogue ownership

Emotional performance requirements

To Quality Validation

Provide:

Character acceptance criteria

Reference assets

Costume records

Prop records

Scene state records

Known continuity risks

12. Operating Rule

Never assume that describing a character once guarantees consistency across all generated shots.

Character identity, costume, props, physical condition, and spatial state must be explicitly maintained and checked throughout the production timeline.

End of Skill Specification

## Machine-Readable Module Exchange Contract

This skill uses module ID `M02` and contract version `1.0.0`. Wrap module inputs and outputs in the common envelope defined by `contracts/module-envelope.schema.json`. Use only this module's declared output artifact types in `contracts/module-catalog.json`. Preserve artifact IDs, versions, source module/task IDs, and resolvable content references. Record consumed artifacts in `input_artifacts`; do not silently overwrite upstream decisions. Report PASS only after execution and evidence; otherwise use FAIL, BLOCKED, or NOT RUN as defined by the contract. See `docs/module-interface-contracts.md` for handoff requirements and versioning rules. M02 also produces the typed `character_continuity_sequence` artifact defined by `contracts/continuity-sequence.schema.json`; it contains character/prop states and events, not the camera/spatial context owned by M03. Validate its ordered state lineage and event-backed transitions with `python -m tools.continuity_engine --input <sequence.json>`. M04 merges it with M03's `shot_spatial_sequence` to produce the complete combined sequence. A structured-data PASS does not prove that generated footage visually preserves continuity.

## Creator-first operating mode

Treat character continuity as a compact visual identity bible that can be reused in prompts.

- Separate immutable identity (face, hair, body proportions, distinctive features, voice identity) from scene state (clothes, expression, posture, dirt/wetness/injury, location, action).
- Give every recurring character a concise, copy-ready identity paragraph plus a scene-specific state note. Avoid repeatedly rewriting the same identity in conflicting language.
- Track costume, accessories, prop ownership, hand occupancy, and physical condition only to the level needed by the number of shots and interactions.
- When reference images are supplied, describe observable stable traits and preserve them; never claim a generated result matches until the actual result is inspected.
- For a simple single-shot prompt, do not create a large character ledger. For multi-shot stories or transfers/interactions, use the full state timeline.
- Ask only for missing identity information that cannot safely be assumed; otherwise label assumptions clearly.


- For a simple one-shot task, keep the character passport and state note compact. If the task proceeds through the typed M04/M06/M07 pipeline, still emit the minimum valid M02 continuity-sequence artifact required by the catalog; do not expand it into a multi-shot ledger unless recurring shots or meaningful state changes justify that detail.

Creator-facing delivery: reusable character passport, wardrobe/prop state, scene-specific state, and a short continuity lock paragraph ready to paste into a video prompt.


## Machine-Validated Character Bible

For every structured `character_bible`, validate with:

```bash
python -m tools.validate_artifact --schema character_bible --input path/to/character-bible.json
```

The canonical character bible records stable character IDs, role, age range, physical profile, distinctive features, voice profile, personality, behavioral patterns, relationships, identity anchors, and evidence references. Character IDs and identity anchors must be unique; relationship targets must resolve to another declared character and cannot point to the character itself. This validates referential integrity and required identity fields, not whether a generated face or voice actually matches the bible. Visual and audio matching remain downstream media-review responsibilities.


## Machine-Validated Voice Identity Specification

For each canonical `voice_identity_spec`, validate with:

```bash
python -m tools.validate_artifact --schema voice_identity_spec --input path/to/voice-identity-spec.json
```

A voice identity is a stable production specification, not merely an emotion label. Record language/accent, perceived age, pitch range, timbre, resonance, articulation, speech rhythm, emotional baseline, pronunciation rules, consistency anchors, avoidance rules, reference basis, and optional sample asset references. Each character receives one canonical voice identity per project specification; IDs and anchors must be unique. The schema cannot determine whether a synthesized voice actually matches the reference; that requires listening review of generated audio.


## Machine-Validated Prop State Ledger

For a structured `prop_state_ledger`, validate with:

```bash
python -m tools.validate_artifact --schema prop_state_ledger --input path/to/prop-state-ledger.json
```

Assign every recurring prop a stable ID and canonical description. Record its initial physical state and location, custodians, continuity anchors, and each state transition with sequence, prior state, resulting state, cause, actors, resulting location, and evidence. Transition IDs and sequence numbers must be unique and contiguous; each transition's `from_state` must match the previous state, and a transition must actually change state. This catches broken state chains but does not prove the prop appears correctly in generated footage; inspect every transfer, handoff, placement, and shot boundary in media review.


## Machine-Validated Character Continuity Sheet

For a structured `character_continuity_sheet`, validate with:

```bash
python -m tools.validate_artifact --schema character_continuity_sheet --input path/to/character-continuity-sheet.json
```

Keep canonical appearance and baseline wardrobe separate from shot-specific state. Each character's state timeline records scene and shot IDs, appearance deltas, wardrobe/accessory state, physical condition, action, and evidence. State IDs and sequence numbers must be unique and contiguous; each later state must point to the immediately preceding state. This is a structured continuity ledger, not visual proof: compare the actual generated frames at every state change and shot boundary.



## Cross-artifact M02 character continuity validator

After preparing the character bible, continuity sheet, prop state ledger, voice identity specification, and combined continuity sequence, run:

```bash
python -m tools.m02_bundle_validator \
  --character-bible path/to/character-bible.json \
  --continuity-sheet path/to/character-continuity-sheet.json \
  --prop-ledger path/to/prop-state-ledger.json \
  --voice-identity path/to/voice-identity-spec.json \
  --continuity-sequence path/to/continuity-sequence.json
```

The validator checks that every bible character has a continuity sheet, every voice maps to a known character, prop custodians and transfer recipients resolve, character state shot references exist in the ordered continuity sequence, and every continuity event references a valid character/prop entity and shot. This verifies identity and state-reference integrity; it does not inspect generated faces, clothing, voices, or prop appearances in rendered media.


### M01 story input consistency

Before M02 content acceptance, include the M01 `character_motivation_map`, `scene_breakdown`, and `narrative_constraints` in the task's `input_artifacts`. The character bible must use exactly the character IDs declared by the M01 motivation map; do not silently invent or omit story characters. Every character-continuity state must use a scene ID declared by the M01 scene breakdown. Preserve project identity across all inputs and outputs. The workflow content gate validates the referenced payloads and blocks mismatched character or scene IDs.
