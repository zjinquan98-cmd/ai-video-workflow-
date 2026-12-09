# Cross-shot Continuity Engine

## Purpose

`tools/continuity_engine.py` validates an ordered set of character/prop state snapshots against the existing `character-continuity.schema.json` and requires traceable transition events whenever tracked state changes.

## Input contract

The sequence wrapper is defined in `contracts/continuity-sequence.schema.json`:

- `project_id`: one project identifier shared by every state.
- `shot_order`: authoritative ordered list of shot IDs; duplicates are rejected by the schema.
- `states`: one character state snapshot per character per shot, each independently validated against the existing character continuity schema.
- `events`: documented transitions with unique IDs, event type, entity ID, source and destination state IDs, description, and evidence reference.

Each character's `previous_state_id` must point to that character's immediately preceding snapshot in the declared shot order. A character's `identity_ref` is immutable across the sequence; an event cannot legitimize identity drift.

## Change gates

| State change | Required event |
|---|---|
| Costume | `costume_change` |
| Accessories | `accessory_change` |
| Physical condition | `physical_condition_change` |
| Character position | `character_reposition` |
| Action | `action_transition` |
| Scene | `scene_transition` |
| Prop owner | `prop_transfer` |
| Prop state | `prop_state_change` |
| Prop position | `prop_relocation` |

Events must reference existing state IDs and their target shot must match the destination state. Evidence references are traceability identifiers supplied by the producer; the engine checks their presence, not the underlying media or external evidence file's truth.

When the same prop is included in multiple character snapshots for one shot, its owner, position, and state must agree. Prop changes are compared between consecutive observations of that prop.

## Run

```bash
python -m pip install -r requirements-dev.txt
python -m tools.continuity_engine --input path/to/continuity-sequence.json
```

Exit codes: `0` PASS, `1` FAIL, `2` malformed/unreadable input.

## Scope and limitations

This is deterministic structured-data validation, not computer vision. It does not inspect generated frames, infer whether an event actually happened, estimate physical trajectories, validate 180-degree-line geometry, identify a face, or prove that a video model followed the state sheet. A non-empty `evidence_ref` establishes a traceability pointer only. Media-level continuity acceptance requires actual generated footage and independent inspection.

A PASS means only that the submitted structured states are schema-valid, correctly linked, and all detected changes have matching event records.

## Spatial and camera continuity

The sequence may additionally include `shot_specs` and `shot_contexts`. Every supplied shot specification is validated against the existing shot/camera schema. When contexts are supplied, there must be exactly one for every ordered shot.

A shot context records the scene's interaction-axis ID, the camera side (`A`, `B`, or `NEUTRAL`), per-subject screen direction, fixed environmental anchors, and subject-to-target eyelines. Within one scene:

- A camera-side change requires a documented `continuous_camera_move`, `neutral_establishing`, or `motivated_axis_crossing` transition.
- Changing the interaction-axis ID requires `axis_reestablished` or `neutral_establishing`.
- A changed subject screen direction or eyeline relation requires evidence in the destination shot context.
- A repeated fixed anchor may not move more than 0.05 m.
- A continuous camera move requires shot specs on both sides, the same camera ID, and a previous-end to next-start camera-position gap no greater than 0.25 m.

These checks validate declared geometry and editorial intent. They do not infer the true 180-degree axis from footage, calculate occlusion, or verify screen direction from pixels. The axis IDs and camera-side labels must be authored against a consistent scene coordinate system.

## Camera-path, blocking, lighting, and lens checks

Every supplied shot spec is checked for camera-path endpoint agreement (0.05 m tolerance), declared average path speed (15% or 0.05 m/s tolerance, whichever is larger), and static-camera path consistency. Duplicate blocking subject IDs and conflicts between blocking screen direction and the shot context are rejected.

Across adjacent shots in one scene, a documented `action_cut` requires matching subjects' previous end and next start positions to be within 0.5 m. Changes to key-light direction, intensity, or color temperature require `lighting_change_evidence_ref`; lens configuration changes require a `lens_change_note`. These are structured planning checks, not pixel-based measurements of lighting, lens metadata, or actual subject trajectories.

## Prop presence and character orientation

A tracked prop that enters or leaves the shot-level state inventory between adjacent shots requires a `prop_presence_change` event. This distinguishes a documented exit/entry from an unexplained disappearance. The event is anchored to representative character state records in both adjacent shots. If a shot has no state record, the engine reports that the transition cannot be anchored.

Character `orientation_degrees` changes are treated as spatial repositioning and require a `character_reposition` event. This checks declared state records; it does not determine whether the prop or character is actually visible in generated frames.

A neutral-axis transition is itself explicit: moving from side A/B into a neutral shot requires `neutral_establishing`, and leaving that neutral shot for the opposite side requires that neutral-establishing transition to be recorded on the neutral shot. A neutral first shot may establish the axis without a preceding transition.

Character `appearance_revision` changes require an `appearance_revision_change` event, while the core `identity_ref` remains immutable. Garment, accessory, and prop identifiers must be unique within each character state. Every prop `owner_character_id` must resolve to a character registered somewhere in the sequence.

For an ownership transfer, the destination prop snapshot must set `transfer_event_id` to the exact `event_id` of its matching `prop_transfer` event. This binds the prop ledger row to the documented transfer rather than merely requiring an unrelated event with the right type.

Use `--require-complete` when the sequence is an acceptance gate rather than an intermediate M02 character-state artifact. This mode exits with code 1 and status `INCOMPLETE` unless every ordered shot has a validated shot spec and an explicit spatial context containing `screen_direction`, `eyelines`, and `anchors` (empty values are allowed when not applicable).


## Deterministic M02/M03 artifact merge

Run the merger after M02 and M03 have each produced their typed sequence artifact:

```bash
python -m tools.merge_continuity_sequence \\
  --character-input path/to/character-continuity-sequence.json \\
  --spatial-input path/to/shot-spatial-sequence.json \\
  --output path/to/cross-shot-continuity-sequence.json
python -m tools.continuity_engine --input path/to/cross-shot-continuity-sequence.json --require-complete
```

The merger validates both input contracts, requires identical project IDs and exact shot order, checks one shot spec/context per ordered shot, invokes the continuity engine, atomically writes the combined artifact, and re-validates the persisted file. It refuses to overwrite an existing output unless `--overwrite` is passed. A merger PASS is still structured-data validation, not visual inspection of generated media.
