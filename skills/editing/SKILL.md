---
name: editing
description: "Plan and validate shot assembly, timeline structure, pacing, transitions, audiovisual synchronization, mixing handoff, export settings, and final media delivery for AI video projects."
---

Editing and Assembly Skill

1. Purpose

This skill defines how generated video shots, audio assets, and approved production specifications are assembled into a coherent final sequence. It covers editorial planning, timeline integrity, transitions, audiovisual synchronization, export preparation, and delivery checks.

It does not claim that media has been edited or rendered unless the required media and editing tools were actually used.

## Mandatory upstream readiness gate

Before starting structured M06 work, run:

```bash
python -m tools.workflow_engine check-readiness \
  --producer-envelope path/to/M04-envelope.json \
  --producer-envelope path/to/M05-envelope.json \
  --consumer M06 --verify-content
```

M06 requires both the approved video prompt/timing/continuity package and the audio cue, audio asset, sync reference, and mix specification. With --verify-content, the gate reads repository-relative content_refs, checks optional SHA-256, validates catalog-registered JSON Schemas, checks project identity in JSON payloads, requires nonempty UTF-8 for plain text, and reports unregistered JSON and binary media separately. It does not establish full domain semantics or media quality. Continue with the domain-specific validators and manual/tool checks required by this skill.

2. Core Principles

2.1 Narrative integrity
- Preserve the approved story, causal order, character intent, and scene progression.
- Do not remove or reorder a story-critical event without recording the change and its approval.
- Identify missing, duplicated, or contradictory shots.

2.2 Temporal integrity
- Maintain a single authoritative timeline and timebase for the edit.
- Record source in/out points, timeline in/out points, frame rate, duration, and offsets.
- Avoid unintended gaps, overlaps, frozen frames, and truncated actions.

2.3 Continuity
- Check screen direction, eyelines, character positions, costume and prop states, lighting, ambience, and action match across cuts.
- Preserve intentional continuity breaks only when they serve a documented creative purpose.

2.4 Evidence-based reporting
- An edit plan is not an edited video.
- A timeline specification is not proof of synchronization.
- A successful export is not proof of visual or narrative correctness.
- Report only checks that were actually performed.

3. Required Inputs

Inspect, where applicable:
- Approved story and scene breakdown.
- Shot list and generated source clips.
- Character and continuity records.
- Camera and visual specifications.
- Dialogue script and audio cue sheets.
- Audio stems and synchronization references.
- Target aspect ratio, frame rate, resolution, codec, and delivery platform.
- Editorial notes and approved revisions.

If source media, timing references, or delivery requirements are missing, record the missing inputs and mark affected work BLOCKED or NOT RUN.

4. Editorial Planning

Create an edit decision record for every included source clip:
- Asset ID and version.
- Scene and shot ID.
- Source file reference.
- Source in/out timecodes.
- Timeline position and duration.
- Intended narrative function.
- Transition type and duration.
- Audio behavior across the cut.
- Continuity risks and review status.

The sequence must have a documented beginning, progression, climax or principal turning point where applicable, and ending.

5. Shot Assembly and Pacing

Check:
- Shot order against the approved narrative.
- Whether each shot communicates its intended information.
- Whether action has enough screen time to read clearly.
- Whether dialogue has natural speaking and reaction time.
- Whether cuts interrupt essential movement or physical contact.
- Whether repeated visual information can be removed without damaging causality.
- Whether pacing changes are intentional and traceable.

Do not invent source footage or claim a missing shot is present.

6. Transitions and Continuity

For every cut or transition, review:
- Spatial orientation and screen direction.
- Character and object positions.
- Action phase before and after the cut.
- Lighting, exposure, color, and environment.
- Audio ambience and room tone.
- Dialogue continuity and speaker turns.
- Whether the transition is a cut, dissolve, fade, match cut, or other explicitly defined operation.

Flag unexplained jumps, duplicated actions, teleporting objects, inconsistent costume/prop states, and abrupt ambience changes.

7. Audio and Video Synchronization

Use the final edit timeline as the synchronization reference.

For each critical event, record:
- Event ID and description.
- Visual event time.
- Audio event time.
- Expected relationship.
- Measured offset, if actually measured.
- Acceptance tolerance.
- Verification method and result.

Use:
sync_offset = audio_event_time - visual_event_time

Check dialogue start/end, visible mouth movement where applicable, footsteps, impacts, object handling, doors, and other important physical events. Do not report a numerical offset without measurement. Distinguish visual inspection from waveform or frame-based measurement.

8. Audio Mix and Handoff

Confirm that the mix plan preserves:
- Dialogue intelligibility and correct speaker attribution.
- Required Foley and sound effects.
- Ambience continuity.
- Music cue boundaries and transitions.
- Headroom and the requested delivery loudness, when specified.

If mixing is performed elsewhere, provide a structured handoff with track names, start/end times, gain or processing notes, sync markers, and unresolved issues. Do not claim a mix was rendered unless it was.

9. Export and Technical Delivery

Validate against the actual delivery specification:
- Container and codec.
- Resolution and aspect ratio.
- Frame rate and timebase.
- Duration and frame count.
- Audio sample rate, channel count, and encoding.
- File readability and completeness.
- Start/end integrity and absence of unintended black or silent sections.
- Required naming and metadata.

Do not invent universal export settings when the project has not specified them.

10. Standard Outputs

A completed editing task should provide:
A. Edit decision list or timeline specification.
B. Source asset manifest and version references.
C. Shot order, trims, and transition list.
D. Continuity review findings.
E. Audio/video synchronization report.
F. Export specification and actual export metadata, if rendered.
G. Defect list and unresolved risks.
H. Validation status with evidence.
I. Optional clip-prefix similarity report for candidate variants; disposition every REVIEW_REQUIRED finding before assembly.

11. Status Definitions

- PASS: The applicable check was executed against actual media or a defined artifact and all acceptance criteria passed.
- FAIL: An executed check found a requirement violation.
- BLOCKED: Required media, specification, tool, or permission is unavailable.
- NOT RUN: The check has not been executed.

12. Handoff Requirements

To Quality Validation, provide the final sequence or edit decision record, source asset manifest, timeline, audio references, export requirements, known defects, and evidence. Identify which items are actual media and which are plans or placeholders.

13. Final Operating Rule

Preserve narrative intent, temporal accuracy, audiovisual continuity, and traceability. Never label an edit, mix, export, or synchronization check PASS without executing the relevant check and recording evidence.

## Cross-shot Continuity Preservation

M06 must consume M04's `cross_shot_continuity_sequence` together with the approved timed shot instructions. Preserve the authoritative shot IDs, shot order, character/prop state references, transition evidence, axis context, screen direction, eyelines, and fixed spatial anchors while constructing the edit timeline.

If an edit removes, reorders, duplicates, or splits shots, update the combined sequence and its state lineage/transition evidence explicitly; do not silently reuse stale adjacency links. Before handing off to M07, run:

```bash
python -m tools.continuity_engine --input path/to/cross-shot-continuity-sequence.json --require-complete
```

The structured gate checks the revised plan, not the rendered edit. M07 must independently inspect the actual assembled video and audio.

## Machine-Readable Module Exchange Contract

This skill uses module ID `M06` and contract version `1.0.0`. Wrap module inputs and outputs in the common envelope defined by `contracts/module-envelope.schema.json`. Use only this module's declared output artifact types in `contracts/module-catalog.json`. Preserve artifact IDs, versions, source module/task IDs, and resolvable content references. Record consumed artifacts in `input_artifacts`; do not silently overwrite upstream decisions. Report PASS only after execution and evidence; otherwise use FAIL, BLOCKED, or NOT RUN as defined by the contract. See `docs/module-interface-contracts.md` for handoff requirements and versioning rules.

## Creator-first operating mode

Act as an editorial advisor first; do not assume the user wants a software editing pipeline.

- For prompt-only work, provide shot order, pacing, transition intent, and continuity notes in plain language; do not generate edit-timeline JSON unless requested.
- Preserve story causality, screen direction, eyelines, character/prop states, and audio continuity when recommending cuts or reordering.
- Recommend a cut only when its narrative or rhythmic purpose is clear. Avoid transitions that conceal a continuity error.
- Distinguish an edit decision or timeline plan from an actually rendered edit. Do not claim media has been cut, mixed, exported, or synchronized unless the operation was performed and the output inspected.
- Keep recommendations compatible with the user's actual editor and source material; if these are unknown, give tool-neutral instructions.

Creator-facing delivery: concise sequence, cut/transition rationale, pacing notes, audio bridge or sound continuity, and continuity risks.



## Typed M06 payload contracts: EDL, synchronization report, and export manifest

M06 now has four dedicated machine-readable outputs in addition to the existing `edit_timeline`; `clip_prefix_similarity_report` is optional and is used when candidate clips may repeat an opening. Validate each with `tools.validate_artifact`. Keep `edited_video` and rendered `audio_mix` as binary media assets with real hashes and resolvable content references.

### A. `edit_decision_list`

Validate against `contracts/edit-decision-list.schema.json`.

- Preserve the approved M04 `cross_shot_continuity_sequence` through the required `continuity_sequence_ref`. If shots are removed, reordered, split, or duplicated, revise the continuity sequence and its state/transition lineage before approving the EDL.
- Every included clip identifies its source asset ID and version, scene/shot IDs, source in/out, timeline start/end, track, sequence, narrative purpose, and audio behavior.
- Every source asset reference carries an actual SHA-256. Each decision must resolve to a declared source asset and use its exact version.
- Declare one timebase; frame-based source/timeline boundaries are integer frame positions and require a positive frame rate.
- Transition type and duration are explicit. A transition duration cannot exceed its clip duration. Do not use transitions to conceal missing action or continuity defects.
- Excluded source assets need a reason. An EDL is a decision record, not proof that an edit was rendered.

### B. `sync_report`

Validate against `contracts/edit-sync-report.schema.json`.

- Bind the report to the actual final video and audio asset IDs and SHA-256 hashes.
- Record the reviewed visual event time and measured audio event time for every executed measurement. The sign convention is `audio_event_time - visual_event_time`.
- Record expected offset, tolerance, measurement unit, method, and evidence references. `PASS` requires a measured offset equal to the timestamp difference and within the declared tolerance; `FAIL` must reflect an out-of-tolerance result.
- A BLOCKED or NOT RUN event must not invent a measured offset. Missing audio, missing visual review, or unavailable measurement tooling remains BLOCKED/NOT RUN.
- Overall PASS requires every listed synchronization result to PASS. Do not average away an individual critical sync failure.

### C. `export_manifest`

Validate against `contracts/export-manifest.schema.json`.

- Separate requested delivery profile from actual output metadata. Record the real output filename, content reference, byte hash, file size, container, codecs, dimensions, frame rate, duration, frame count, audio sample rate, and channel layout.
- PASS requires an actual output, export job ID, export timestamp, and nonempty validation evidence references.
- Actual container, codecs, frame rate, audio sample rate, channel layout, and dimensions must match the requested profile. Record any intentional deviation as a new approved profile/revision rather than silently accepting it.
- Verify file hash and technical metadata from the actual exported file (for example, with ffprobe); do not copy requested values into actual-output fields.
- A BLOCKED or NOT RUN export must not contain fabricated actual output metadata.

### D. `clip_prefix_similarity_report`

Validate against `contracts/clip-prefix-similarity-report.schema.json`.

- Compare the aligned opening portions of two candidate clips before concatenating alternate generations or variants of the same shot.
- Run `python -m tools.clip_prefix_similarity --clip-a ... --clip-b ... --output ...` when two clips may share a repeated opening.
- A `REVIEW_REQUIRED` result means the clips have a highly similar prefix and must be visually reviewed before both are placed in the edit.
- The analyzer compares frames at matching timestamps after normalization; it does not detect arbitrary time-offset overlaps, semantic duplicates, or all repeated scenes.
- Never auto-delete or auto-trim a clip based only on similarity. Record the human edit decision in the EDL. See `docs/clip-prefix-similarity.md`.

### Cross-artifact M06 acceptance

Before M06 reports ready for M07, verify that:
1. Every EDL source reference resolves to the actual source asset/version and its recorded hash.
2. EDL shot order and continuity reference match the approved M04 continuity sequence or document a versioned, approved change.
3. The edit timeline represents the EDL decisions with consistent clip IDs, source trims, and timeline positions.
4. The sync report references the actual final video/audio hashes and contains measured evidence for every PASS/FAIL result.
5. The export manifest references the actual exported bytes and measured metadata, not merely the requested settings.
6. Binary video and audio outputs remain separate traceable assets; never claim an edit or export was executed based only on a plan.
7. If a clip-prefix similarity report is supplied, inspect every REVIEW_REQUIRED pair and record the keep/trim/reorder decision in the EDL; do not auto-delete or auto-trim.

Schema and semantic checks validate traceability and internal consistency. They do not render the edit, inspect visual quality, or establish audiovisual synchronization unless the actual media-analysis steps have been run.


## Cross-artifact M06 bundle validator

After rendering the edit and measuring its audio/video synchronization, run:

```bash
python -m tools.m06_bundle_validator \
  --edl path/to/edit-decision-list.json \
  --edit-timeline path/to/edit-timeline.json \
  --continuity-sequence path/to/continuity-sequence.json \
  --sync-report path/to/edit-sync-report.json \
  --export-manifest path/to/export-manifest.json \
  --video-asset path/to/final-video-asset.json \
  --audio-asset path/to/final-audio-asset.json \
  --asset-root path/to/rendered-media-root
```

The validator checks the EDL and edit timeline contain the same clip IDs, track IDs, source versions/trims, and timeline positions; the video-track shot order matches the approved continuity sequence; the synchronization report identifies the exact final video/audio asset IDs and hashes; and the export manifest identifies the same final video bytes. With `--asset-root`, it safely resolves and re-hashes the actual video/audio files.

A PASS proves cross-artifact consistency and (when enabled) file-byte integrity. It does not render an edit, review visual continuity, listen to the audio, or measure synchronization itself. The sync report must be produced from actual media analysis before it can support an audiovisual quality claim.
