---
name: story
description: "Develop original stories, characters, motivations, conflicts, causal structure, scenes, and shot-level narrative requirements for cinematic AI video projects."
---

Story Design Skill

1. Purpose

The Story Design Skill transforms creative ideas into complete, logically coherent, emotionally engaging, and production-ready narratives.

It is the narrative foundation of the AI Video Workflow system.

It supports:

- Original cinematic short films
- AI-generated short dramas
- Seedance narrative video production
- Multi-scene and multi-shot storytelling
- Character-driven dramatic narratives
- Short-form visual storytelling

The skill must prioritize narrative causality, character motivation, emotional progression, visual storytelling, and production feasibility.

2. Core Principles

2.1 Story Before Visual Effects

A story must work before cinematic techniques are applied.

Do not use impressive visuals, dramatic music, or complicated camera movements to conceal weak narrative logic.

2.2 Causal Consistency

Every important event must have a credible cause.

Every major character action must be consistent with established motivations, knowledge, and circumstances.

Every major consequence must be traceable to preceding events.

2.3 Character Motivation

Characters must act for identifiable reasons.

Their decisions must reflect:

- Personal objectives
- Emotional needs
- Fears
- Beliefs
- Relationships
- Available information
- Environmental constraints

Do not make characters behave unnaturally merely to force the plot forward.

2.4 Visual Storytelling

Whenever possible, communicate information through:

- Actions
- Facial expressions
- Body language
- Objects
- Environmental details
- Spatial relationships
- Visual contrasts
- Changes in behavior

Avoid unnecessary explanatory dialogue.

2.5 Production Feasibility

Story designs must be suitable for the intended video-generation workflow.

Avoid unnecessary scene complexity, excessive character interactions, physically impossible actions, and continuity requirements that cannot be reliably represented.

3. Required Inputs

The skill should receive the following information when available:

- Creative concept
- Genre
- Theme
- Target duration
- Intended audience
- Emotional tone
- Main characters
- Location and environment
- Production limitations
- Video-generation model
- User-defined creative constraints

If essential information is missing, identify the gap and make reasonable assumptions only when doing so does not change the user's core intention.

4. Story Development Workflow

Stage 1 — Concept Analysis

Identify:

- Central idea
- Theme
- Genre
- Narrative perspective
- Core emotional experience
- Intended audience
- Main dramatic question

Output:

- Concept statement
- Theme statement
- Central dramatic question

Stage 2 — Character and Motivation Design

For every major character, define:

- Identity
- Background
- Immediate objective
- Deeper emotional need
- Motivation
- Fear
- Conflict
- Relationship with other characters
- Relevant knowledge
- Important secrets
- Decision-making logic

Character decisions must be supported by information available to the character at that moment.

Stage 3 — Conflict Architecture

Define:

- Main conflict
- Internal conflict
- External conflict
- Relationship conflict
- Obstacles
- Escalation
- Stakes
- Turning points
- Final confrontation
- Resolution

The conflict must develop rather than repeat without progression.

Stage 4 — Causal Chain Construction

Construct a traceable sequence:

1. Initial situation.
2. Inciting event.
3. Character reaction.
4. Decision.
5. Action.
6. Immediate consequence.
7. New obstacle.
8. Escalation.
9. Critical decision.
10. Climax.
11. Resolution.

For every important event, ask:

- Why does it happen?
- Who causes it?
- What information makes the action reasonable?
- What changes because of it?
- What later event depends on it?

Reject unexplained coincidences when they are essential to the plot.

Stage 5 — Narrative Structure

Select a structure appropriate to the story.

Possible structures include:

- Three-act structure
- Linear narrative
- Nonlinear narrative
- Mystery and reveal structure
- Character transformation structure
- Parallel narrative
- Circular narrative

Do not force every story into the same formula.

The selected structure must support the intended emotional and dramatic experience.

Stage 6 — Scene Breakdown

For every scene, define:

- Scene ID
- Location
- Time
- Characters present
- Character objectives
- Scene conflict
- Main actions
- Important dialogue
- Emotional progression
- Beginning state
- Ending state
- Causal relationship with neighboring scenes

Every scene must contribute at least one meaningful narrative function.

Stage 7 — Shot-Level Narrative Planning

Break scenes into visually meaningful shots.

For each shot, identify:

- Shot ID
- Narrative purpose
- Subject
- Main visible action
- Emotional information
- Important object or environmental detail
- Required continuity information
- Expected duration

Do not add shots merely to increase shot count.

Every shot must contribute to storytelling, information, emotion, or spatial understanding.

Stage 8 — Dialogue Design

Dialogue must:

- Sound natural for the character.
- Reflect the character's knowledge and emotional state.
- Serve a clear dramatic purpose.
- Avoid unnecessary exposition.
- Preserve speaker identity.
- Fit the intended shot duration.

For multi-character conversations, explicitly track speaker ownership and turn-taking.

Avoid ambiguous dialogue attribution.

Stage 9 — Narrative Continuity Review

Review:

- Character motivations
- Character knowledge
- Timeline
- Scene order
- Object ownership
- Character entrances and exits
- Important actions
- Cause and consequence
- Emotional transitions
- Unresolved narrative questions

Record every intentional ambiguity.

Stage 10 — Production Readiness Review

Evaluate whether the story can be translated into:

- Character specifications
- Locations
- Shot lists
- Camera instructions
- Video prompts
- Audio plans
- Editing instructions

Identify difficult actions, complicated interactions, and continuity risks before production.

5. Mandatory Story Documents

A completed story-design task should produce the following artifacts when applicable:

1. Creative concept
2. Logline
3. Synopsis
4. Theme statement
5. Character motivation profiles
6. Conflict structure
7. Causal chain
8. Narrative outline
9. Scene breakdown
10. Dialogue draft
11. Shot-level narrative plan
12. Continuity requirements
13. Production risk assessment

Not every short task requires every artifact. However, omitted artifacts must not contain information essential to downstream production.

6. Narrative Quality Checks

Logic

- Are the events causally connected?
- Are character decisions reasonable?
- Are important events properly established?
- Are there contradictions?
- Are coincidences overused?

Character

- Are motivations understandable?
- Do actions match established personalities?
- Does character knowledge remain consistent?
- Are emotional changes believable?

Structure

- Does the story develop progressively?
- Are turning points meaningful?
- Does the climax resolve the central dramatic conflict?
- Does the ending follow from preceding events?

Emotion

- Is the intended emotional response supported by the story?
- Are emotional changes earned?
- Are important moments given sufficient narrative space?
- Does dialogue support rather than explain every emotion?

Visual Potential

- Can important information be shown visually?
- Are actions physically representable?
- Are scenes suitable for the target video model?
- Can character and location continuity be maintained?

7. Failure Conditions

The skill must flag the following problems:

- Missing character motivation
- Unexplained major actions
- Broken causal relationships
- Contradictory character knowledge
- Unclear timeline
- Inconsistent character behavior
- Unmotivated emotional changes
- Unsupported plot twists
- Unresolved essential conflicts
- Unnecessary scenes
- Unclear dialogue ownership
- Production-infeasible actions

Critical problems must be resolved before the story is approved for downstream production.

7.1 Machine-Validated Story Artifacts

When producing a structured `causal_chain`, validate it with:

```bash
python -m tools.validate_artifact --schema causal_chain --input path/to/causal-chain.json
```

The causal-chain contract requires a first `initial_state`, unique event IDs, contiguous sequence numbers, explicit actor IDs, resulting state changes, evidence references, and cause references that point only to earlier events. A valid schema does not prove that the described cause is narratively persuasive; that remains a story-review judgment.

When producing a structured `narrative_outline`, validate it with:

```bash
python -m tools.validate_artifact --schema narrative_outline --input path/to/narrative-outline.json
```

The outline contract requires a dramatic question, declared structure type, ordered beats, scene references, character references, state changes, and causal predecessor references that resolve to earlier beats. Do not invent evidence or claim a semantic PASS if the actual story review was not performed.

7.2 Machine-Validated Scene Breakdown

When producing a structured `scene_breakdown`, validate it with:

```bash
python -m tools.validate_artifact --schema scene_breakdown --input path/to/scene-breakdown.json
```

Each scene must declare its location, time context, characters, objectives, conflict, key actions, emotional progression, beginning and ending states, narrative function, causal predecessor references, and evidence reference. IDs and sequence numbers must be unique and contiguous; causal predecessors must resolve to earlier scenes. A scene with no state change must be explicitly classified as a transition or other, rather than silently presented as a major dramatic beat. Machine validation checks internal consistency, not artistic merit or whether the referenced evidence genuinely supports the scene.

7.3 Machine-Validated Character Motivation Map

When producing a structured `character_motivation_map`, validate it with:

```bash
python -m tools.validate_artifact --schema character_motivation_map --input path/to/character-motivation-map.json
```

For each character, record an external objective, internal need, conscious motivation, fear, beliefs, stakes, constraints, knowledge state, decision logic, conflicts, arc start/target states, and evidence reference. Decision entries must identify the trigger, options genuinely perceived by the character, chosen action, rationale, and expected consequence. The chosen action must belong to the declared perceived options; duplicate decision triggers are rejected. Knowledge entries must be chronologically ordered and identify when and from what source the character learned each fact. These checks enforce traceable decision structure, not psychological truth or dramatic quality; those still require narrative review.

7.4 Machine-Validated Story Concept

When producing a structured `story_concept`, validate it with:

```bash
python -m tools.validate_artifact --schema story_concept --input path/to/story-concept.json
```

The concept contract records the premise, logline, genre, theme, dramatic question, synopsis, tone, audience, target duration, narrative perspective, emotional promise, production constraints, and evidence reference. The schema rejects empty or materially underdeveloped concept statements and synopsis, invalid duration, and duplicate genre/tone tags. It checks completeness and basic structure only; originality, clarity, emotional force, and feasibility still require human narrative review.

7.5 Machine-Validated Dialogue Script

When producing a structured `dialogue_script`, validate it with:

```bash
python -m tools.validate_artifact --schema dialogue_script --input path/to/dialogue-script.json
```

Dialogue is organized by scene and ordered beats. Each beat records speaker identity, delivery intent, spoken text, subtext, response-to references, and performance notes. Response references must resolve to earlier beats in the same scene; beat IDs and sequence numbers must be unique and contiguous. Empty spoken text must be explicitly marked as nonverbal. This prevents broken dialogue threading and ambiguous silent beats, but does not judge voice authenticity, subtext quality, timing, or performance; those require review against character motivation and scene intent.

7.6 Machine-Validated Narrative Constraints

When producing a structured `narrative_constraints` register, validate it with:

```bash
python -m tools.validate_artifact --schema narrative_constraints --input path/to/narrative-constraints.json
```

Declare global point of view, tone, continuity policy, and physical-realism policy, then enumerate constraints with stable IDs, category, scope, rule, severity, rationale, enforcement method, validation method, affected entity IDs, and evidence reference. Constraint IDs must be unique. Critical constraints require a concrete validation method; identity and continuity constraints must name their affected IDs. This register defines production invariants; it does not itself prove compliance. Validate against actual storyboards, prompts, generated media, and edit outputs at later gates.

8. Output Status

Every completed story-design task must report one of these statuses:

- "PASS": Narrative requirements have been reviewed and satisfied.
- "FAIL": One or more critical narrative requirements remain unsatisfied.
- "BLOCKED": Required information or resources prevent completion.
- "NOT RUN": The task has not been executed.

A PASS applies only to the story-design review. It does not imply that character design, video generation, audio generation, editing, or final media validation has passed.

9. Handoff Requirements

The Story Design Skill must provide downstream modules with:

To Character Design

- Character identities
- Motivations
- Relationships
- Emotional progression
- Scene appearances
- Required character changes

To Cinematography Design

- Scene structure
- Dramatic beats
- Important visual events
- Emotional priorities
- Required audience information

To Audio Design

- Dialogue context
- Speaker identities
- Emotional intent
- Environmental sound requirements
- Important sound-driven narrative events

To Quality Validation

- Narrative acceptance criteria
- Causal chain
- Character decision logic
- Scene continuity requirements
- Known narrative risks

10. Operating Rule

Never treat a story as production-ready simply because its synopsis sounds appealing.

A story is ready for downstream production only after its character motivations, causal structure, scene progression, visual requirements, and major continuity constraints have been sufficiently defined and reviewed.

---

End of Skill Specification

## Machine-Readable Module Exchange Contract

This skill uses module ID `M01` and contract version `1.0.0`. Wrap module inputs and outputs in the common envelope defined by `contracts/module-envelope.schema.json`. Use only this module's declared output artifact types in `contracts/module-catalog.json`. Preserve artifact IDs, versions, source module/task IDs, and resolvable content references. Record consumed artifacts in `input_artifacts`; do not silently overwrite upstream decisions. Report PASS only after execution and evidence; otherwise use FAIL, BLOCKED, or NOT RUN as defined by the contract. See `docs/module-interface-contracts.md` for handoff requirements and versioning rules.

## Creator-first operating mode

Use this skill as a creative director's story partner, not as a form-filling engine.

- Start from the user's idea and preserve its emotional intent. Do not require a complete production brief before offering a useful first concept.
- For a simple request, return only the useful story beat, premise, or short outline. Do not force all thirteen story artifacts.
- For a full video project, build a clear causal chain, character motivation, scene progression, and a practical ending before adding shot-level detail.
- Ask a question only when an unresolved choice would materially change the story. Otherwise state a small, reversible assumption and continue.
- Prefer visual action over explanatory dialogue. Keep the story achievable by the requested video model and clip duration.
- Hand off only decisions needed by character, camera, prompt, audio, editing, or review work; do not expose internal module IDs or JSON contracts unless requested.

Creator-facing delivery: concept/logline, concise story outline, scene beats, essential dialogue, continuity risks, and the next production-ready step. Expand only when the project warrants it.



## Cross-artifact M01 story validator

After preparing the story concept, narrative outline, scene breakdown, character motivation map, dialogue script, causal chain, and narrative constraints, run:

```bash
python -m tools.m01_bundle_validator \
  --story-concept path/to/story-concept.json \
  --narrative-outline path/to/narrative-outline.json \
  --scene-breakdown path/to/scene-breakdown.json \
  --character-motivation-map path/to/character-motivation-map.json \
  --dialogue-script path/to/dialogue-script.json \
  --causal-chain path/to/causal-chain.json \
  --narrative-constraints path/to/narrative-constraints.json
```

The validator checks shared project identity, dramatic-question consistency, ordered scene and outline references, character coverage, dialogue speaker/response references, causal predecessor direction, and scoped scene/character/sequence constraints. It is a structural and referential consistency check; it does not judge whether the story is emotionally compelling or whether the intended audience will respond as expected.
