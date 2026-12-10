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

M06 requires both the approved video prompt/timing/continuity package and the audio cue, audio asset, sync reference, and mix specification. With --verify-content, the gate also reads every repository-relative JSON content_ref, checks optional SHA-256 and project identity, and validates catalog-registered JSON Schemas. Unregistered artifact types receive structure-only JSON checks and are explicitly reported as such; this is not a claim of full domain-semantic or media-quality validation. Continue with the domain-specific validators and manual/tool checks required by this skill.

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

