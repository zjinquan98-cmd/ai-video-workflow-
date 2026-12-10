---
name: video-prompt
description: "Convert approved stories, character designs, cinematography, continuity, and audio requirements into precise, timecoded, model-ready AI video generation prompts."
---

Video Prompt Engineering Skill

1. Purpose

This skill converts approved story, character, spatial, cinematography, and audio specifications into executable video-generation prompts.

A video prompt is an engineering specification for a generative model, not merely descriptive prose.

The prompt must communicate:

- What happens.
- Who performs each action.
- Where each character and object is located.
- When each action begins and ends.
- How the camera captures the action.
- How lighting and physical interactions behave.
- What audio accompanies the visual events.
- Which continuity conditions must remain unchanged.

The objective is to maximize generation controllability, narrative fidelity, visual consistency, and production readiness.

A detailed prompt is not automatically a valid prompt. Contradictory, ambiguous, physically impossible, or temporally inconsistent instructions must be identified before delivery.

2. Core Principles

2.1 Narrative before visual decoration

Preserve the approved narrative and causal relationships before adding visual complexity.

Every significant action must have a narrative purpose or a clear physical motivation.

Do not sacrifice story clarity for cinematic effects.

2.2 Specificity over vague language

Replace ambiguous descriptions with observable instructions.

For example:

- Weak: The camera moves naturally.

- Strong: The camera tracks backward at walking speed, maintaining a medium shot while the subject advances toward the doorway.

- Weak: The character looks surprised.

- Strong: The character stops speaking, raises their eyebrows, briefly widens their eyes, and turns their gaze toward the sound source.

2.3 One instruction must not contradict another

Check consistency across:

- Character identity and appearance.
- Wardrobe and accessories.
- Prop ownership and physical state.
- Character positions and movement.
- Camera position and movement.
- Lighting direction and continuity.
- Timeline and action duration.
- Dialogue and speaker attribution.
- Sound and visible events.

2.4 Physical plausibility

Actions must respect spatial relationships, gravity, inertia, contact, balance, and object permanence.

Do not describe an action without accounting for its starting state and resulting state when those states matter to continuity.

2.5 Separate design from verified execution

A prompt can pass specification review without the generated video passing production review.

Never claim that a model successfully reproduced a camera movement, character identity, sound, or physical action without inspecting the actual output.

3. Required Inputs

Before prompt compilation, collect and inspect the following inputs.

Input| Required information
Story specification| Narrative purpose, causal sequence, approved events
Scene specification| Location, environment, time, atmosphere
Shot specification| Shot ID, duration, intended visual result
Character profiles| Stable identity and appearance
Costume states| Clothing, accessories, changes
Prop states| Ownership, position, condition
Spatial layout| Coordinates or explicit relative positions
Cinematography| Shot size, angle, lens, movement, composition
Lighting| Sources, direction, quality, exposure
Audio specification| Dialogue, ambience, effects, music
Model constraints| Supported duration, aspect ratio, audio and camera capabilities
Output requirements| Duration, resolution, frame rate, aspect ratio

3.1 Missing input handling

Classify missing information:

- Critical: prevents correct execution. Mark BLOCKED or request clarification.
- Important: affects continuity or quality. Record the uncertainty and resolve it before final approval.
- Optional: can be omitted without compromising the intended result.

Do not silently invent critical story events, character identities, dialogue, or essential physical actions.

If a production-safe assumption is necessary, label it explicitly.

4. Prompt Compilation Workflow

Follow this sequence:

1. Understand the generation task.
2. Confirm narrative intent.
3. Break the scene into shots or action phases.
4. Establish the timeline.
5. Lock character identity.
6. Lock wardrobe and prop states.
7. Define spatial relationships and movement paths.
8. Specify camera position, lens, composition, and movement.
9. Specify lighting and exposure.
10. Define physical interactions.
11. Assign dialogue and audio events.
12. Define continuity constraints.
13. Add negative constraints.
14. Adapt the prompt to the target model.
15. Run prompt validation.
16. Deliver the final prompt and traceability information.

Later steps must not silently override approved decisions made earlier.

5. Timeline Engineering

5.1 Global timeline

Every prompt must define:

- Total generation duration.
- Timeline start and end.
- Shot or action-phase boundaries.
- Important action start and completion times.
- Camera movement start and stop times.
- Dialogue timing.
- Required pauses and holds.

All timestamps must use a consistent format.

Recommended format:

"00:00.0–00:03.0"

5.2 Timeline consistency

Verify that:

- No action extends beyond the available duration.
- Sequential actions occur in the correct order.
- Simultaneous actions are explicitly identified.
- Intentional pauses are represented.
- Camera movement has defined start and end conditions.
- The total timeline matches the requested duration.

Unintentional gaps, overlapping instructions, and impossible action durations must be flagged.

5.3 Action phases

Break complex movements into observable phases.

Example:

- 00:00–00:02: Character stands beside the table.
- 00:02–00:04: Character reaches toward the cup.
- 00:04–00:05: Fingers make contact with the handle.
- 00:05–00:07: Character lifts the cup.
- 00:07–00:09: Character brings the cup toward their mouth.

Each phase must preserve the previous phase's resulting state.

6. Single-Shot Prompt Structure

Use the following structure as the default compilation template.

6.1 Generation metadata

- Duration.
- Aspect ratio.
- Resolution, if supported.
- Frame rate, if supported.
- Target model and version.
- Generation mode.

6.2 Visual style

Specify:

- Realism level.
- Image texture.
- Color treatment.
- Contrast.
- Depth of field.
- Intended visual medium.
- Documentary or staged presentation.
- Any approved stylistic references.

Do not combine incompatible visual styles without an explicit creative reason.

6.3 Scene and environment

Specify:

- Location.
- Interior or exterior.
- Time of day.
- Weather.
- Background elements.
- Environmental movement.
- Foreground and background relationships.
- Relevant architectural features.

6.4 Character identity

Separate stable identity from temporary scene state.

Stable identity includes:

- Facial structure.
- Hair.
- Body proportions.
- Distinguishing features.
- Identity reference.

Scene-specific state includes:

- Expression.
- Posture.
- Position.
- Clothing condition.
- Current action.
- Emotional behavior.

Do not unnecessarily rewrite stable identity descriptions differently across shots.

6.5 Wardrobe and props

For every important character and object, specify:

- Initial state.
- Physical location.
- Ownership or possession.
- Interaction.
- Changes during the shot.
- Final state.

If an object is transferred between characters, define who holds it before and after the transfer.

6.6 Blocking and action

Define:

- Starting position.
- Facing direction.
- Movement direction.
- Movement speed.
- Interaction target.
- Contact sequence.
- Ending position.
- Final posture.

Actions must be assigned to the correct character.

6.7 Camera specification

Define:

- Camera position.
- Shot size.
- Camera height.
- Viewing angle.
- Lens or focal-length intention.
- Composition.
- Focus target.
- Depth of field.
- Camera movement.
- Movement direction.
- Movement speed.
- Start and end position.
- Stabilization characteristics.

Avoid undefined instructions such as "cinematic camera movement" when a specific trajectory is required.

6.8 Lighting

Specify:

- Primary light source.
- Secondary light sources.
- Direction.
- Color temperature, when known.
- Hard or soft quality.
- Shadow behavior.
- Exposure intention.
- Environmental changes.

Lighting instructions must remain consistent with the physical environment.

6.9 Physical interactions

Describe important interactions explicitly:

- Hand-to-object contact.
- Object lifting and release.
- Foot-to-ground contact.
- Body weight transfer.
- Door opening and closing.
- Sitting and standing.
- Collision and impact.
- Liquid movement.
- Fabric and hair movement.

6.10 Audio

Specify:

- Dialogue.
- Speaker identity.
- Dialogue timing.
- Delivery and emotional tone.
- Ambient sound.
- Foley.
- Music.
- Important sound synchronization points.

6.11 Continuity constraints

List the conditions that must remain unchanged throughout the shot.

Examples:

- Same character identity.
- Same clothing.
- Correct prop ownership.
- Consistent room layout.
- Consistent screen direction.
- No unexplained object disappearance.
- No sudden changes in lighting.

6.12 Negative constraints

Use negative constraints to prevent specific known failure modes.

Examples:

- No additional characters.
- No unexplained costume changes.
- No duplicate objects.
- No identity changes.
- No unintended camera cuts.
- No incorrect dialogue attribution.

Negative constraints supplement precise positive instructions. They cannot compensate for an unclear action description.

7. Multi-Shot Prompt Engineering

Every shot must have a unique identifier.

Recommended structure:

- Scene ID.
- Shot ID.
- Shot duration.
- Narrative purpose.
- Starting continuity state.
- Character blocking.
- Action timeline.
- Camera specification.
- Lighting.
- Audio.
- Ending continuity state.
- Connection to the next shot.

7.1 Shot transitions

Specify the transition:

- Hard cut.
- Match cut.
- Action match.
- Dissolve.
- Fade.
- Continuous camera movement.
- Other explicitly defined transition.

Do not assume the model will infer an intended edit.

7.2 Screen direction

Track:

- Character movement direction.
- Camera viewing direction.
- Screen-left and screen-right relationships.
- Eyeline direction.
- Position relative to other characters.
- Direction of entrances and exits.

7.3 Axis continuity

When dialogue or spatial continuity requires it, establish the 180-degree axis.

Record:

- Axis location.
- Character positions.
- Camera side.
- Allowed camera crossing.
- Any intentional axis reversal.

An intentional axis crossing must be designed and described, not introduced accidentally.

7.4 Cross-shot state inheritance

The ending state of one shot becomes the starting state of the next unless an explicitly defined transition changes it.

Check:

- Character location.
- Body orientation.
- Facial expression.
- Wardrobe condition.
- Prop position.
- Hand occupancy.
- Environmental state.
- Lighting.
- Sound continuity.

8. Character and Identity Consistency

Character descriptions must have a stable canonical source.

Use:

- Character ID.
- Identity reference.
- Stable appearance description.
- Costume ID.
- Current scene state.
- Current action state.

Do not modify stable facial or body features merely to make a shot description more visually interesting.

When reference images are available, identify which image controls identity, clothing, or environment.

Do not claim reference-image consistency has been verified until the generated media has been inspected.

9. Spatial and Physical Consistency

9.1 Position tracking

For important characters and objects, track:

- Starting position.
- Movement path.
- Ending position.
- Orientation.
- Distance from other elements.

Relative coordinates may be used when exact measurements are unavailable.

Example:

"Character A starts on the left side of the table, walks behind the chair, and stops beside the window."

9.2 Object permanence

An object must not:

- Disappear without explanation.
- Change hands without a transfer.
- Change shape unexpectedly.
- Change location without movement.
- Appear in two places simultaneously.

9.3 Motion continuity

Check:

- Acceleration and deceleration.
- Balance.
- Inertia.
- Gravity.
- Contact.
- Weight transfer.
- Collision.
- Recovery after movement.

9.4 Interaction sequence

For important interactions, describe the sequence:

1. Approach.
2. Reach.
3. Contact.
4. Apply force.
5. Complete movement.
6. Release or maintain contact.
7. Establish the resulting state.

10. Cinematography Translation

Translate cinematography specifications into explicit model instructions.

Do not replace approved camera design with generic visual adjectives.

Every important camera movement should define:

- Starting position.
- Ending position.
- Direction.
- Trajectory.
- Speed.
- Duration.
- Subject relationship.
- Framing behavior.

Examples:

- Static tripod shot with no camera movement.
- Slow dolly forward toward the subject.
- Lateral tracking movement parallel to the character.
- Controlled pan following the character's movement.
- Fixed camera with the subject moving through the frame.

Camera movements must be physically compatible with the scene layout.

Do not combine conflicting movements without explaining their sequence or coordination.

11. Audio Prompt Engineering

11.1 Dialogue attribution

Every dialogue line must identify:

- Speaker ID.
- Exact dialogue text.
- Start time.
- End time or expected duration.
- Delivery style.
- Emotional intention.

Never rely on ambiguous descriptions such as "the person speaks."

11.2 Sound design

Separate audio into:

- Dialogue.
- Room tone.
- Environmental ambience.
- Foley.
- Specific sound effects.
- Music.

11.3 Audio synchronization

Important sounds must correspond to visible actions.

Examples:

- Footsteps align with foot contact.
- Door sounds align with door movement.
- Object impacts align with contact.
- Dialogue aligns with the correct speaker's speaking action.

11.4 Model capability limitations

Determine whether the target model supports:

- Native audio generation.
- Speech generation.
- Multiple speakers.
- Accurate lip synchronization.
- Environmental sound.
- Music.

Do not assume these capabilities exist.

If audio generation is unsupported or unreliable, separate video and audio production into distinct stages and define synchronization requirements for later editing.

12. Model-Specific Adaptation

Maintain a separation between:

1. Universal prompt specification.
2. Model-specific prompt adapter.

The universal specification defines the intended result independently of a particular generator.

The adapter translates that specification into the target model's supported:

- Prompt syntax.
- Duration limits.
- Aspect ratios.
- Reference-image inputs.
- Camera controls.
- Audio controls.
- Generation parameters.

Do not invent undocumented model parameters or claim support without evidence.

When model capability is unknown, record it as UNKNOWN and mark affected requirements as unresolved.

A model-specific optimization must never silently change the approved story or continuity design.

13. Prompt Linting and Validation

Run a structured review before releasing a prompt.

13.1 Structural checks

- Required sections exist.
- Duration is defined.
- Aspect ratio is defined when required.
- Shot identifiers are unique.
- Characters are correctly identified.
- Important props are tracked.
- Timeline boundaries are valid.

13.2 Conflict checks

Detect:

- Contradictory character positions.
- Conflicting wardrobe descriptions.
- Conflicting prop ownership.
- Incompatible camera movements.
- Contradictory lighting instructions.
- Overlapping impossible actions.
- Conflicting dialogue assignments.
- Inconsistent screen direction.

13.3 Ambiguity checks

Flag:

- Unspecified speaker.
- Unclear action target.
- Undefined movement direction.
- Unclear camera trajectory.
- Unspecified object ownership.
- Ambiguous time references.
- Undefined transition behavior.

13.4 Physical feasibility checks

Check:

- Reachability.
- Contact order.
- Gravity.
- Balance.
- Movement distance.
- Action duration.
- Object interaction.
- Camera accessibility.

13.5 Generation feasibility checks

Determine whether:

- Requested duration is supported.
- Required references are available.
- Requested camera controls exist.
- Audio requirements are supported.
- Instructions exceed known model constraints.

13.6 Validation outcome

Use these statuses:

- PASS: The prompt specification passes all applicable checks.
- FAIL: One or more confirmed specification defects remain.
- BLOCKED: Required information or model capability is missing.
- NOT RUN: Validation has not been performed.

Record each issue with:

- Issue ID.
- Severity.
- Affected shot.
- Description.
- Recommended correction.
- Resolution status.

14. Standard Output Format

Every completed prompt engineering task should deliver:

A. Production summary

- Project ID.
- Scene ID.
- Shot IDs.
- Target model.
- Total duration.
- Aspect ratio.
- Intended output.

B. Complete executable prompt

Provide the full prompt in the required language and format.

Do not replace the final prompt with a summary or incomplete fragments.

C. Structured shot specification

Provide machine-readable or consistently structured shot information when the workflow requires downstream processing.

D. Continuity constraints

List critical conditions that must remain stable.

E. Audio specification

Provide dialogue and sound requirements separately when necessary.

F. Known risks

Identify:

- Model limitations.
- Difficult actions.
- High-risk continuity requirements.
- Uncertain instructions.

G. Unresolved issues

List missing inputs, assumptions, and blocked requirements.

H. Validation report

Include the status and evidence for each applicable check.

15. Failure Conditions

The prompt must not be released as production-ready if it contains:

- Missing essential narrative information.
- Unidentified speakers.
- Contradictory actions.
- Unresolved critical continuity conflicts.
- Impossible physical interactions.
- Incompatible camera instructions.
- Invalid timeline boundaries.
- Unsupported model requirements presented as confirmed capabilities.
- Missing critical reference assets.

A prompt that passes textual validation may still produce an unsuccessful video.

Generation quality must be assessed separately.

16. Handoff Requirements

To Audio Engineering

Provide:

- Dialogue text.
- Speaker IDs.
- Timing.
- Emotional delivery.
- Ambient sound.
- Foley requirements.
- Music requirements.
- Synchronization points.

To Editing

Provide:

- Shot IDs.
- Shot order.
- Shot durations.
- Transition instructions.
- Continuity relationships.
- Audio synchronization requirements.
- Intended pacing.

To Validation

Provide:

- Final prompt.
- Original approved specifications.
- Character references.
- Shot specifications.
- Continuity constraints.
- Expected output characteristics.
- Known risks.
- Generation metadata.

The validation module must compare actual generated media against the approved specifications.

17. Traceability and Version Control

Every production prompt must be traceable.

Recommended fields:

- "project_id"
- "scene_id"
- "shot_id"
- "prompt_id"
- "prompt_version"
- "source_story_version"
- "character_profile_version"
- "cinematography_version"
- "audio_spec_version"
- "target_model"
- "model_version"
- "generation_parameters"
- "reference_asset_ids"
- "output_asset_id"
- "validation_status"
- "created_at"

When a source specification changes, identify which prompts must be recompiled.

Do not overwrite historical prompts without preserving version history.

18. Quality Gates

A prompt is ready for generation only when:

1. Narrative intent is preserved.
2. All essential characters are identified.
3. Important props and states are defined.
4. Spatial blocking is coherent.
5. Timeline is valid.
6. Camera instructions are executable or clearly marked as model-dependent.
7. Lighting instructions are consistent.
8. Physical interactions are plausible.
9. Audio requirements are attributed and timed.
10. Continuity constraints are explicit.
11. Model limitations are documented.
12. Prompt linting has been completed.

A PASS at this stage means the prompt specification is ready for generation. It does not mean the generated media has passed validation.

19. Final Operating Rule

The purpose of prompt engineering is not to maximize prompt length.

The purpose is to minimize ambiguity while preserving the approved creative intent.

Prioritize:

1. Narrative correctness.
2. Character consistency.
3. Spatial continuity.
4. Physical plausibility.
5. Temporal accuracy.
6. Camera execution.
7. Lighting consistency.
8. Audio synchronization.
9. Model compatibility.
10. Traceable validation.

When requirements conflict, identify the conflict and resolve it before generation.

Never disguise uncertainty as precision, never treat an untested prompt as a successful generation, and never mark unverified results as PASS.

## Mandatory Cross-shot Continuity Assembly

Before finalizing a prompt package, consume both upstream typed artifacts:

- M02 `character_continuity_sequence`: ordered character/prop states and event records.
- M03 `shot_spatial_sequence`: ordered shot specs and spatial contexts.

Require exact equality of `project_id` and `shot_order`; do not reorder, silently drop, or infer missing shots. Use the deterministic merger to assemble a `cross_shot_continuity_sequence` conforming to `contracts/continuity-sequence.schema.json`:

```bash
python -m tools.merge_continuity_sequence \
  --character-input path/to/character-continuity-sequence.json \
  --spatial-input path/to/shot-spatial-sequence.json \
  --output path/to/cross-shot-continuity-sequence.json
```

The merger requires identical project IDs and exact shot order, validates both source schemas, validates every shot spec and continuity transition, writes atomically, and re-reads the persisted output. Then run the strict acceptance gate:

```bash
python -m tools.continuity_engine --input path/to/cross-shot-continuity-sequence.json --require-complete
```

If validation returns FAIL or INCOMPLETE, stop the handoff and repair the source artifact or documented transition. The combined sequence is a declared M04 output and is required by M06 and M07. This structured gate does not prove generated frames visually match the prompt.

## Machine-Readable Module Exchange Contract

This skill uses module ID `M04` and contract version `1.0.0`. Wrap module inputs and outputs in the common envelope defined by `contracts/module-envelope.schema.json`. Use only this module's declared output artifact types in `contracts/module-catalog.json`. Preserve artifact IDs, versions, source module/task IDs, and resolvable content references. Record consumed artifacts in `input_artifacts`; do not silently overwrite upstream decisions. Report PASS only after execution and evidence; otherwise use FAIL, BLOCKED, or NOT RUN as defined by the contract. See `docs/module-interface-contracts.md` for handoff requirements and versioning rules.


## Per-shot generation manifest (required queue handoff)

In addition to the prompt package and cross-shot continuity sequence, M04 must emit exactly one `video_generation_requests` artifact conforming to `contracts/video-generation-manifest.schema.json`. It contains one entry per ordered shot. Every entry must include the final canonical prompt, target platform, shot ID, and all eight explicit continuity fields: character identity/state, wardrobe/accessories, prop ownership/state, spatial blocking/screen direction, camera/lens/movement, lighting/exposure, audio/synchronization, and mandatory continuity constraints. Do not replace these fields with a generic sentence such as “preserve continuity”; carry the actual shot-specific values from the approved M02/M03/M05 artifacts. Missing critical context blocks the artifact rather than being invented.

Compile only a persisted, SHA-256-verified M04 PASS artifact:

```bash
python -m tools.shot_request_builder \\
  --m04-envelope runs/<workflow>/<m04-task>/module-envelope.json \\
  --m05-envelope runs/<workflow>/<m05-task>/module-envelope.json \\
  --output runs/<workflow>/video-generation-requests.json

python -m tools.video_task_queue create \\
  --requests runs/<workflow>/video-generation-requests.json \\
  --queue runs/<workflow>/video-queue.json
```

The compiler rejects non-M04 or non-PASS envelopes, missing/duplicate manifest artifacts, missing or hash-mismatched payloads, duplicate/unsafe shot IDs, incomplete continuity context, and provider options that fail the normalized request schema. It verifies the M05 `shot_audio_context` artifact and exact one-to-one shot-ID match, then merges the approved per-shot audio/synchronization plan and cue IDs into each provider-facing prompt while retaining the structured `continuity_context` object and `audio_cue_ids` in the queued request. It never calls a provider. Live submission remains a separate, explicit worker action and is disabled unless the operator supplies the live-submit opt-in.


## Kling 4.0 model profile and prompt adapter

Use this profile when `target_platform` is `kling` (consumer website/app) or `kling_api` (official developer API). These are different execution routes: the consumer-app route is a manual handoff; the API route requires its own API key and resource balance. Do not assume the user's web/app plan grants API access.

### Model capability constraints

- Kling 4.0 supports single-generation durations from 3 to 30 seconds.
- Kling 4.0 Flash supports 3 to 20 seconds, 720p only, and SDR only.
- Kling 4.0 supports 720p, 1080p, and 4K. HDR is available only at 1080p and 4K and may incur an additional per-second charge.
- Supported 4.0 aspect ratios include 21:9, 16:9, 9:16, 1:1, 4:3, 3:4, and adaptive.
- Image-to-video derives the output aspect ratio from the first input image; do not send an aspect-ratio override to the dedicated image-to-video API.
- Kling 4.0 supports up to 10 keyframe images and up to 15 combined Omni reference assets. The documented limits include up to 10 images, up to 5 videos, up to 7 elements (including up to 3 video elements), and up to 3 voice profiles; combined asset counts and video-duration limits still apply.
- Kling 4.0 output audio is stereo. Audio input is for voice profiles; do not treat arbitrary music or sound-effect files as supported Omni audio uploads. Describe music, ambience, dialogue, and sound effects in the prompt unless the active UI explicitly exposes another supported workflow.
- The consumer interface and developer API can have different prompt-length validation. The current API documentation specifies the mixed-language character formula `E / 26000 + N / 11000 <= 1`; the user manual describes an 8,000-token prompt limit. Validate against the actual interface being used; do not transfer API limits blindly to the consumer app.

### Kling prompt organization

For Kling 4.0, retain the approved production specification and arrange it in a model-readable order:

1. **Reference-role mapping:** identify each `@ImageN`, `@VideoN`, element, or voice profile and state exactly which attributes it controls (identity, wardrobe, location, composition, motion, camera path, or voice). Explicitly state what must not be copied from each reference.
2. **Overall scene and texture:** location, time, atmosphere, realism, image texture, lighting, and visual medium.
3. **Camera language:** shot size, angle, lens intention, camera position, movement trajectory, speed, stabilization, and focus target.
4. **Sequence of events:** chronological, observable actions with timecodes; include starting state, contact/interaction, movement, pauses, and final state.
5. **Audio:** exact dialogue and speaker, delivery, language/accent if needed, ambience, music, foley, and sound effects; align salient sounds to visible actions.
6. **Continuity and exclusions:** stable identity, wardrobe, prop ownership, spatial layout, screen direction, physical plausibility, and specific negative constraints.

Use keyframes only when they materially constrain important visual states. Do not invent support for a keyframe count, reference type, camera control, or editing function that the selected model/UI does not expose.

### Adaptation rules

- Keep the canonical prompt as the authoritative source. If a platform-specific version must be shortened, produce a separate adapted copy and preserve the canonical text unchanged.
- Prioritize causal action, character identity, spatial blocking, camera trajectory, lighting, and audio synchronization over decorative adjectives.
- Do not flatten a carefully timed continuous shot into a multi-shot storyboard unless the creative brief explicitly asks for cuts or the selected Kling mode requires that structure.
- When using multiple references, give each reference one clear role and define its scope. Avoid contradictory instructions such as asking one image to control both the environment and a different character's identity.
- If a requested setting is unavailable in the current model/UI, mark it UNSUPPORTED or UNKNOWN and ask before substituting. Never silently downgrade 4K to 1080p, HDR to SDR, native audio to off, or a keyframed workflow to a single first frame.
- Before consumer-app generation, verify the visible model, duration, resolution, aspect ratio, audio mode, reference controls, and displayed credit impact. Do not submit if cost is unknown or not approved.
- After generation, inspect the downloaded media. A prompt passing validation is not proof of character consistency, motion continuity, A/V sync, or overall video quality.

Official references:
- Kling 4.0 video user manual: https://kling.ai/document-api/api/usage-guide/kling-4-0
- Kling 4.0 API text-to-video: https://kling.ai/document-api/api/video/4-0/text-to-video
- Kling 4.0 API Omni reference: https://kling.ai/document-api/api/video/4-0
