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

Before beginning structured M04 work, run the aggregate readiness gate with both upstream envelopes:

```bash
python -m tools.workflow_engine check-readiness \
  --producer-envelope path/to/M02-envelope.json \
  --producer-envelope path/to/M03-envelope.json \
  --consumer M04 --verify-content
```

Do not begin structured prompt compilation if readiness is BLOCKED. A PASS verifies upstream envelope status and required artifact types only; it does not replace validation of the actual continuity-sequence payloads or prove media quality.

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

## Creator-first operating mode

This is the primary creator-facing compiler. Its default output is a complete, copy-ready prompt in the user's requested language (Chinese by default when the user is communicating in Chinese), not a report about how the prompt was constructed.

- Preserve the user's concept and approved story. Do not silently add plot events, dialogue, characters, visual styles, or actions.
- Use a right-sized workflow: a simple single-shot request gets a concise prompt; a multi-shot or continuity-sensitive request gets the full story, character, blocking, camera, lighting, physical-action, timeline, audio, and continuity treatment.
- Organize timecoded actions so every phase has a clear starting state, observable action, contact/result where relevant, and ending state. Durations must add up to the requested clip length.
- Lock recurring character identity separately from changing costume, prop, expression, and physical state. Track who holds each object and where it ends up.
- Describe camera position and movement concretely. Keep movement physically feasible and consistent with screen direction, eyelines, and spatial anchors.
- Include sound only when supported by the request or creative intent. Attribute dialogue to a specific speaker; align important Foley with visible contact/action. Do not claim lip-sync or audio synchronization is guaranteed by prompt wording.
- Adapt wording to the named model and its documented/current capabilities when known. Separate universal creative intent from model-specific syntax or limitations. If model/version is unknown, avoid invented capability claims and provide a broadly compatible prompt.
- Use negative constraints selectively for likely failure modes; avoid bloating the prompt with repetitive prohibitions. Prompt length is not a quality metric.
- Default style preference when the user has not specified another look: Chinese, naturalistic and physically grounded imagery; for an early-2000s consumer-DV look, specify plausible handheld micro-jitter, imperfect autofocus/exposure, available-light color, consumer-camera texture, and unposed behavior. Treat this as a selectable style, never override a different requested aesthetic.
- Deliver the prompt first. Put brief assumptions or critical warnings after it. Include internal schemas, module IDs, command lines, or artifact envelopes only when the user explicitly requests engineering output.

- For a one-shot task that enters the structured downstream pipeline, use the minimum valid one-shot M02/M03 records and corresponding one-shot combined sequence; do not manufacture a multi-shot ledger. If the user only wants a copy-ready prompt and no structured M06/M07 handoff is being performed, keep the task prompt-only and do not manufacture release artifacts.

Creator-facing delivery order: (1) copy-ready prompt, (2) only essential continuity/audio notes, (3) model-specific caveats if verified. A prompt-design PASS does not mean the generated video passed review.

## Kling model adapter

When the target is Kling, identify the exact version and interface before adapting the prompt. Use the maintained [Kling Video Model Adapter](../../docs/kling-model-adapter.md) and [Kling Prompt Regression Pack](../../docs/kling-prompt-regression-tests.md).

For Kling 4.0, distinguish Omni Reference from standalone Keyframes: Omni Reference is for mixed image/video/element/voice assets, while Keyframes is image-only and supports up to ten timeline nodes. Do not mix the two entry points. Treat Kling 4.0 Flash as a constrained 720p SDR route; do not route keyframe-critical or 4K/HDR work to Flash. Video extension remains BLOCKED until the exact interface is verified to have released it.

Keep consumer-app prompt syntax and developer-API request syntax separate. A documentation-backed capability is not proof of the user's account access or generated-media quality. All Kling generation regression cases remain NOT RUN until actual outputs are submitted and inspected. Before preparing a reference pack, run `python -m tools.model_route_preflight --compatibility-report <report.json> --asset-manifest <manifest.json>`; the CLI validates the compatibility report schema, requires verified route support for each asset type, and enforces voice-profile quota, combined reference quota, and shared video count/duration limits.

## Seedance model adapter

When the target is Seedance, do not treat all generation tasks as one prompt mode. First identify whether the user is doing text-to-video, image-to-video, reference-to-video, editing, extension, or a first/last-frame workflow. Assign every supplied reference asset a clear role and priority, then compile a prompt appropriate to that mode.

Use the detailed, maintained guidance in [Seedance Model Adapter](../../docs/seedance-model-adapter.md). It covers task-specific prompt structures, asset-role mapping, preserve/transform rules, timecoded action design, camera and audio instructions, version/interface safeguards, and creator-facing output.

Default to a copy-ready Chinese prompt for Chinese-language users. Use the shortest structure that preserves the creative intent; do not force full engineering artifacts into ordinary prompt requests. Never invent Seedance version limits or UI/API parameters, and never claim a prompt has passed generated-media validation without inspecting the actual output.

## Audio-stage coordination and final prompt revision

M04 is responsible for the visual/action timeline and the initial timed prompt package. It may carry only dialogue wording and sound intent already supplied or approved by the user/story source; do not invent final mix design or claim audio-engineering approval.

M05 consumes M04's `timed_shot_instruction` and `generation_constraints`, together with M01's dialogue/story constraints and M02's voice identity, to produce the authoritative `audio_cue_sheet`. If the target workflow uses post-produced audio, M04 remains unchanged and M05 hands its cues to M06.

If the target video generator is explicitly selected to generate native audio from the prompt, M05 may return its approved `audio_cue_sheet` to M04 through the conditional catalog handoff. M04 then performs a controlled final prompt revision: incorporate only the cues that the exact model/interface supports, preserve approved dialogue wording, speaker identity, visual actions, shot timing, and story decisions, increment the `video_prompt_package` version, and list the M05 cue-sheet artifact in `input_artifacts`. Do not paste post-production mix instructions into a native-generation prompt. If the model's native-audio capability is unknown or unsupported, do not run this revision; mark the native-audio requirement UNKNOWN/BLOCKED as appropriate and use the post-production route.

This is a deliberate M04 → M05 → M04 revision loop for native-audio projects, not permission for M05 to overwrite M04 or for M04 to rewrite M01/M02 decisions. If the approved cue sheet changes after final compilation, issue another versioned M04 revision and retain the prior artifacts for traceability.


## Typed M04 payload contracts: prompt, timing, constraints and compatibility

M04 must emit four independently typed artifacts. A prose-only prompt may still be delivered to a creator, but it does not satisfy a structured M04 handoff.

### A. `video_prompt_package`

Validate against `contracts/video-prompt-package.schema.json`.

- Keep the universal creative intent separate from provider-specific wording. The universal intent records narrative purpose, visual style, scene intent, what must remain unchanged, and what is intentionally transformed.
- Identify the exact provider, model ID, interface route (consumer app, developer API, web app, or unknown), model version, and whether that version is verified, user-declared, or unknown.
- Identify the generation mode explicitly: text-to-video, image-to-video, reference-to-video, video editing, extension, first/last-frame, or mixed.
- Give every shot a stable ID and contiguous sequence number. Preserve a canonical prompt before adapter-specific rewriting; record adapter notes rather than silently replacing the approved intent.
- When character counts are recorded, calculate them from the exact canonical/provider prompt string being submitted. Never estimate a provider limit from a different interface or model version.
- Reference every consumed upstream artifact with its artifact ID, type, version, and actual SHA-256. Do not invent hashes or source references.
- A revision must retain the previous package, increment its version, identify the superseded package, and state the reason. A downstream audio revision must cite the approved M05 cue-sheet artifact.

### B. `timed_shot_instruction`

Validate against `contracts/timed-shot-instruction.schema.json`.

- Declare one timebase for the entire sequence: seconds or frames. Frame-based timelines must declare a positive frame rate.
- Shot sequence numbers start at 1 and are contiguous. Shot intervals must be positive, ordered, non-overlapping, and remain within total duration.
- Break complex actions into observable phases. Each phase identifies its actor(s), start/end, action, and resulting state. Record a physical contact or trigger where relevant.
- Phase intervals must be positive, ordered, and contained within their parent shot. Intentional simultaneous actions must be described as such in the prompt; do not encode accidental overlap as concurrency.
- Camera movement has its own start/end interval and start/end framing, contained within the shot. If the camera is static, say so explicitly and keep its interval aligned to the shot.
- The final shot boundary must agree with the requested clip duration. Do not force artificial cuts into a continuous single-shot prompt; a one-shot task is one shot with multiple action phases.

### C. `generation_constraints`

Validate against `contracts/generation-constraints.schema.json`.

- Declare the complete shot ID set. Each constraint identifies its category, hard/soft severity, affected shot IDs, exact requirement, enforcement method, and failure behavior.
- Hard constraints cannot be downgraded to warning-only behavior. If a required capability or continuity condition cannot be preserved, block submission or choose an explicitly approved fallback route.
- Use retry only for recoverable stochastic failures; use fallback_route only when a concrete fallback instruction exists. Do not describe a prompt-level prohibition as proof that the generated result will obey it.
- Separate generation-time constraints from post-generation inspection criteria. Actual identity, frame continuity, lip-sync, and audio sync require inspection of rendered media.

### D. `model_compatibility_report`

Validate against `contracts/model-compatibility-report.schema.json`.

- Assess the exact provider + model + interface + version route. A consumer-app capability does not establish API capability, and one model version does not establish another version's capability.
- Evaluate each required capability separately, including generation mode, reference asset roles, duration, aspect ratio, resolution, camera controls, prompt limits, native audio, speech, multiple speakers, and lip-sync when relevant.
- Use only SUPPORTED, UNSUPPORTED, CONDITIONAL, or UNKNOWN. SUPPORTED requires verified evidence references. CONDITIONAL requires explicit conditions. User reports and static repository notes are not provider verification.
- Unknown capability remains UNKNOWN; never infer support from marketing language, a different route, or an undocumented UI control.
- READY requires every required capability to be evidence-backed SUPPORTED. A required unsupported capability blocks the route. If a requirement is unknown, the report cannot be READY.
- Record adaptations explicitly: simplify, split into video/audio stages, post-produce, omit only with approval, or block. State whether the adaptation preserves the user's intent.
- Record the verification scope and timestamp. A static compatibility audit is not a live account test or a generation test.

### Cross-artifact consistency gate

Before M04 reports PASS, verify that:
1. Every shot ID and sequence is identical across the prompt package and timed-shot instructions.
2. Every generation constraint references only declared shot IDs.
3. The compatibility report targets the same provider/model/interface/version as the prompt package.
4. Every required feature used by the prompt is supported by verified evidence or has an explicit, intent-preserving adaptation.
5. Timeline boundaries, action phases, camera intervals, and requested total duration agree.
6. Upstream M02 identity/prop states and M03 camera/lighting/spatial decisions are preserved; any approved change is recorded with its source and rationale.

JSON Schema validation and semantic linting establish artifact consistency only. They do not prove that a provider accepts the prompt, follows the instructions, or produces acceptable media.


### Executable cross-artifact acceptance gate

After the four JSON payloads have each passed their individual schema and semantic checks, run the cross-artifact gate before declaring structured M04 PASS:

```bash
python -m tools.m04_bundle_validator \
  --prompt-package path/to/video-prompt-package.json \
  --timed-instructions path/to/timed-shot-instruction.json \
  --generation-constraints path/to/generation-constraints.json \
  --compatibility-report path/to/model-compatibility-report.json
```

The gate requires one shared project ID; identical ordered shot IDs across prompt and timed instructions; exact shot-set equality in generation constraints; identical provider/model/interface/version identity across all route-bearing artifacts; a compatibility-report reference matching the supplied report; all required M02/M03 source artifact references with SHA-256 values; verified support for the selected generation mode; and a READY or READY_WITH_ADAPTATIONS compatibility result. If a verified character-based prompt limit is declared, every shot must provide its exact provider prompt character count and remain within that limit.

A failed gate blocks the structured M04 handoff. Do not bypass it by changing a status label. The gate validates declared artifacts and evidence references; it does not independently fetch provider documentation, verify hashes against remote source files, submit a generation request, or inspect generated media.


For downstream readiness, always run `check-readiness --verify-content` with the actual M04 producer envelope. When M04 is among the supplied producers, the workflow engine automatically requires all four JSON payloads and executes the cross-artifact bundle gate. A missing payload, schema error, route mismatch, shot-set mismatch, unsupported generation mode, or unresolved compatibility state blocks the downstream handoff. Do not rely on envelope artifact-type presence alone.


### Exact upstream prompt-source provenance

For every M04 prompt package, populate `source_artifact_refs` from the actual M02/M03 records in the envelope's `input_artifacts`. Each reference must preserve the exact upstream `artifact_id`, `artifact_type`, and `version`, plus the SHA-256 of the referenced file bytes. Do not invent IDs, copy a hash from a different version, or declare a source that is not present in the task inputs. The content-verification gate checks these references against the supplied files and blocks missing, stale, or altered inputs. This verifies provenance, not provider generation or rendered-media quality.
