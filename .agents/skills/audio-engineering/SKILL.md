---
name: audio-engineering
description: "Design and validate dialogue, character voice consistency, ambience, Foley, sound effects, music, audio-video synchronization, mixing, and audio delivery for AI video projects."
---

Audio Engineering Skill

1. Purpose

This skill designs, generates, integrates, and validates audio for AI-generated video productions.

It converts approved narrative, scene, character, video-prompt, and editing specifications into a structured audio production plan.

The objective is to achieve:

- Accurate dialogue attribution.
- Consistent character voices.
- Natural speech timing and delivery.
- Convincing environmental ambience.
- Physically synchronized Foley.
- Controlled sound effects.
- Appropriate music and emotional progression.
- Reliable audio-video synchronization.
- Consistent loudness and technical quality.

Audio is part of the narrative and physical world, not an independent decorative layer.

Every important sound must have a defined source, timing, spatial relationship, and narrative purpose.

## Mandatory upstream readiness gate

Before starting structured M05 work, run:

```bash
python -m tools.workflow_engine check-readiness \
  --producer-envelope path/to/M01-envelope.json \
  --producer-envelope path/to/M02-envelope.json \
  --producer-envelope path/to/M04-envelope.json \
  --consumer M05 --verify-content
```

M05 requires story/dialogue constraints, character voice identity, and M04 timed visual instructions before structured audio design. With --verify-content, the gate reads repository-relative content_refs, checks optional SHA-256, validates catalog-registered JSON Schemas, checks project identity in JSON payloads, requires nonempty UTF-8 for plain text, and reports unregistered JSON and binary media separately. It does not establish full domain semantics or media quality. Continue with the domain-specific validators and manual/tool checks required by this skill.

2. Core Principles

2.1 Narrative-driven sound

Every audio element must support at least one of the following:

- Narrative information.
- Character behavior.
- Environmental realism.
- Emotional progression.
- Physical action.
- Scene continuity.

Do not add sound merely to make a scene feel busier.

2.2 Sound-source consistency

Every important sound must have an identifiable source.

A sound must not appear without a plausible cause unless it is intentionally designed as subjective sound, music, or a narrative effect.

2.3 Dialogue clarity

Dialogue must be intelligible and correctly attributed.

A speaker's voice, timing, emotional delivery, and position must remain consistent with the approved character and scene specifications.

2.4 Temporal accuracy

Sound must correspond to the correct visual event.

Footsteps, impacts, object handling, door movement, lip movement, and other synchronized events must be checked against the actual video timeline.

2.5 Separate design from verification

A sound design specification is not proof that the generated or mixed audio is correct.

Actual audio must be listened to and inspected before being marked as verified.

3. Required Inputs

Before audio production, inspect:

Input| Required information
Story| Narrative intent and emotional progression
Scene| Location, time, environment
Character profiles| Character IDs and voice identity requirements
Dialogue| Exact approved dialogue and speaker attribution
Video prompts| Actions, shot timing, visible sound sources
Shot specifications| Shot boundaries and camera perspective
Audio requirements| Ambience, Foley, effects, music
Editing plan| Shot order, transitions, final timeline
Model capabilities| Supported speech, audio, and synchronization features
Delivery requirements| Format, sample rate, channels, loudness targets

If essential dialogue, speaker identity, or synchronization information is missing, mark the task BLOCKED or request clarification.

Do not invent dialogue or silently change approved wording.

4. Audio Architecture

Organize audio into independent layers.

4.1 Dialogue

Includes:

- Main character dialogue.
- Secondary character dialogue.
- Narration.
- Voice-over.
- Background conversations, when explicitly required.

4.2 Character vocal performance

Includes:

- Breathing.
- Sighs.
- Laughter.
- Crying.
- Gasps.
- Non-verbal reactions.
- Other intentional vocalizations.

4.3 Environmental ambience

Includes:

- Room tone.
- Wind.
- Rain.
- Traffic.
- Household noise.
- Outdoor atmosphere.
- Mechanical background noise.
- Crowd ambience.

4.4 Foley

Includes:

- Footsteps.
- Clothing movement.
- Hand contact.
- Object handling.
- Furniture movement.
- Door operation.
- Surface contact.
- Other physical interactions.

4.5 Sound effects

Includes:

- Distinctive action sounds.
- Impacts.
- Mechanical events.
- Environmental events.
- Designed transitions.
- Intentional cinematic effects.

4.6 Music

Includes:

- Opening atmosphere.
- Emotional development.
- Narrative transitions.
- Tension.
- Resolution.
- Ending.

Keep each layer identifiable and independently controllable wherever the production workflow permits.

5. Dialogue Engineering

5.1 Dialogue source of truth

The approved screenplay or dialogue specification is the authoritative source.

Record:

- Dialogue ID.
- Character ID.
- Exact text.
- Language.
- Start time.
- Expected duration.
- Emotional intention.
- Delivery style.
- Scene and shot association.

Do not silently paraphrase, shorten, expand, or reorder dialogue.

5.2 Speaker attribution

Every line must have one explicitly identified speaker.

For overlapping speech, identify each speaker and the intended overlap.

Do not rely on ambiguous labels such as "the person says."

5.3 Voice identity

Maintain a stable voice profile for each recurring character.

Voice attributes may include:

- Perceived vocal age.
- Pitch range.
- Timbre.
- Accent.
- Language.
- Speaking rhythm.
- Articulation.
- Vocal texture.
- Character-specific delivery habits.

These attributes must be grounded in the approved character design.

Do not randomly change voice characteristics between shots.

5.4 Emotional delivery

Specify emotion through observable vocal performance.

Examples:

- Quiet, restrained speech.
- Hesitant delivery with short pauses.
- Rapid speech under pressure.
- Soft-spoken reassurance.
- Emotionally strained but controlled delivery.

Avoid contradictory directions such as "calm and shouting" unless the intended change within the line is clearly defined.

5.5 Dialogue timing

Estimate dialogue duration using the actual wording and intended speaking speed.

Check:

- Whether the line fits the shot.
- Whether pauses are intentional.
- Whether another character interrupts.
- Whether the speaker's visible action supports the dialogue.
- Whether the line crosses a shot boundary.

Do not compress dialogue unnaturally merely to fit a visual timeline.

If the dialogue does not fit, revise the timing or shot design through an approved change.

6. Character Voice Consistency

Create a canonical voice profile for each recurring character.

Recommended fields:

- "character_id"
- "voice_id"
- "language"
- "accent"
- "pitch_profile"
- "timbre"
- "speaking_rate"
- "articulation"
- "vocal_texture"
- "delivery_reference"
- "reference_asset_id"
- "version"

When multiple audio-generation tools are used, document how voice identity is preserved across tools.

If a tool cannot maintain a consistent voice, record the limitation rather than claiming consistency.

7. Foley and Physical Synchronization

7.1 Foley event specification

Every important Foley event should include:

- Event ID.
- Sound source.
- Character or object ID.
- Action.
- Contact surface.
- Start time.
- End time.
- Intensity.
- Spatial position.
- Synchronization reference.

7.2 Footsteps

Check:

- Visible foot contact.
- Step frequency.
- Walking or running speed.
- Surface material.
- Footwear.
- Character movement direction.
- Distance and acoustic environment.

Footstep sounds must not continue after the character has stopped unless another source is established.

7.3 Object handling

Match sounds to the physical sequence.

For example:

1. Hand approaches object.
2. Contact occurs.
3. Object is grasped.
4. Object moves.
5. Object contacts another surface.
6. Object is released.

The audio must reflect the actual contact sequence.

7.4 Doors and furniture

Synchronize:

- Handle operation.
- Initial movement.
- Mechanical movement.
- Contact with frame or stop.
- Final settling.

Do not place a door impact before the visible door reaches its stopping position.

7.5 Physical plausibility

Foley intensity and character must correspond to the physical action.

A light touch should not sound like a heavy impact.

A small object should not produce an implausibly massive sound unless intentionally stylized.

8. Environmental Sound Design

8.1 Environment profile

Define:

- Location type.
- Indoor or outdoor environment.
- Room dimensions, when relevant.
- Surface materials.
- Ambient sound sources.
- Background activity.
- Acoustic character.

8.2 Acoustic properties

Consider:

- Reverberation.
- Reflection.
- Absorption.
- Distance attenuation.
- Occlusion.
- Stereo placement.
- Environmental noise floor.

Sound should reflect the physical environment.

A small room, open street, hallway, and large hall must not automatically share the same acoustic character.

8.3 Ambience continuity

Maintain consistent environmental sound across continuous shots.

Changes in ambience must have a cause, such as:

- Moving to another location.
- Opening a window.
- Entering a different room.
- A weather change.
- A change in camera or microphone perspective.

Do not introduce unexplained changes in background noise.

9. Music Engineering

9.1 Narrative function

Define the purpose of each music cue.

Possible functions:

- Establish atmosphere.
- Support emotional development.
- Build tension.
- Create contrast.
- Mark a transition.
- Provide resolution.

Music must not obscure important dialogue or physical sound.

9.2 Music cue specification

Record:

- Cue ID.
- Start time.
- End time.
- Intended mood.
- Instrumentation.
- Energy level.
- Tempo intention.
- Transition behavior.
- Relationship to dialogue.
- Fade or ending behavior.

9.3 Music continuity

Check:

- Consistency across adjacent shots.
- Smooth entry and exit.
- No unexplained restart.
- No unintended abrupt changes.
- No masking of important dialogue.

9.4 Copyright and asset provenance

Record the source and licensing status of music assets.

Do not assume that a generated or externally sourced music asset is automatically cleared for every intended use.

10. Audio-Video Synchronization

10.1 Synchronization references

Use the final video timeline as the synchronization reference.

For every important event, record:

- Visual event timestamp.
- Audio event timestamp.
- Expected synchronization relationship.
- Measured offset, when available.
- Acceptance tolerance.
- Verification status.

10.2 Lip synchronization

Check:

- Correct speaker.
- Mouth movement during speech.
- Speech start alignment.
- Speech end alignment.
- Pauses.
- Turn-taking.
- Overlapping dialogue.

Do not assume that correct dialogue audio guarantees correct lip synchronization.

10.3 Action synchronization

Check:

- Footstep contact.
- Object impact.
- Door contact.
- Hand-to-object interaction.
- Vehicle movement.
- Other visible physical events.

10.4 Timing offset

Use:

"sync_offset = audio_event_time - visual_event_time"

Record the measured offset and compare it with the project's defined acceptance tolerance.

Do not claim a numerical synchronization result without measurement.

10.5 Shot boundaries

Check whether audio:

- Ends at the cut.
- Continues across the cut.
- Begins before the next shot.
- Is intentionally bridged across scenes.

Use audio bridges only when supported by the editing plan.

11. Audio Generation Strategy

11.1 Native audio generation

Use native audio generation when the target model supports the required output and quality.

Verify:

- Dialogue accuracy.
- Speaker identity.
- Audio quality.
- Timing.
- Synchronization.
- Background noise.
- Unwanted artifacts.

11.2 Separate audio production

Use separate audio generation or recording when:

- Native audio is unsupported.
- Dialogue control is insufficient.
- Voice consistency is unreliable.
- Foley requires precise timing.
- Music needs independent editing.
- Audio quality requires dedicated processing.

11.3 Modular production

Prefer independently controllable audio assets for important elements.

This allows:

- Dialogue replacement.
- Voice correction.
- Foley adjustment.
- Music changes.
- Independent mixing.
- Synchronization correction.

11.4 Generation traceability

Record:

- Audio asset ID.
- Source model or recording method.
- Model version.
- Prompt or script version.
- Generation parameters.
- Reference voice asset.
- Output format.
- Creation timestamp.

12. Mixing and Technical Quality

12.1 Mixing priorities

Recommended priority:

1. Dialogue intelligibility.
2. Important narrative sounds.
3. Physical action and Foley.
4. Environmental ambience.
5. Music.
6. Secondary decorative effects.

Adjust this order when the creative design explicitly requires a different priority.

12.2 Level management

Check:

- Peak level.
- Integrated loudness, when required.
- Loudness range, when required.
- Clipping.
- Distortion.
- Excessive compression.
- Unwanted silence.
- Background noise.

Use delivery specifications appropriate to the distribution platform.

Do not invent universal loudness targets when the project has not defined its delivery standard.

12.3 Frequency and spatial quality

Check:

- Dialogue intelligibility.
- Excessive low-frequency energy.
- Harsh high-frequency content.
- Masking.
- Stereo balance.
- Mono compatibility.
- Channel consistency.

12.4 File integrity

Verify:

- File readability.
- Duration.
- Sample rate.
- Bit depth, when applicable.
- Channel count.
- Encoding.
- Missing or corrupted segments.

13. Audio Validation

13.1 Listening review

Listen to the actual output.

Check:

- Dialogue correctness.
- Speaker attribution.
- Pronunciation.
- Voice consistency.
- Unwanted artifacts.
- Foley realism.
- Ambient continuity.
- Music balance.
- Audio-video synchronization.

13.2 Measurement review

When tools are available, measure:

- Duration.
- Sample rate.
- Peak level.
- Loudness.
- Clipping.
- Silence.
- Audio offset.
- Channel integrity.

Clearly distinguish measured results from subjective listening judgments.

13.3 Status definitions

Use:

- PASS: All applicable audio requirements have been verified.
- FAIL: A confirmed audio defect violates an acceptance requirement.
- BLOCKED: Required audio, reference, specification, or measurement capability is unavailable.
- NOT RUN: The test has not been executed.

A written audio plan is not evidence of a successful audio render.

A successful render is not evidence of correct synchronization until synchronization has been checked.

14. Failure Conditions

Flag failures including:

- Wrong speaker attribution.
- Missing or altered dialogue.
- Unintelligible speech.
- Unstable character voice.
- Unnatural dialogue timing.
- Incorrect lip synchronization.
- Missing important Foley.
- Foley without a visible or plausible source.
- Incorrect sound timing.
- Unexplained ambience changes.
- Music masking dialogue.
- Clipping or severe distortion.
- Corrupted or incomplete audio files.
- Incorrect channel configuration.

Every failure must identify its affected asset and timeline location.

15. Standard Output Format

Every completed audio engineering task must provide:

A. Production summary

- Project ID.
- Scene ID.
- Shot IDs.
- Total duration.
- Audio generation method.
- Delivery requirements.

B. Dialogue specification

A complete list of dialogue lines with speaker IDs, text, timing, and delivery requirements.

C. Voice profiles

Canonical voice profiles and reference assets.

D. Sound event sheet

A chronological list of ambience, Foley, and sound effects.

E. Music cue sheet

Music assets, cue boundaries, transitions, and narrative purpose.

F. Synchronization report

Expected events, measured offsets, tolerance, and verification status.

G. Technical report

Audio format, loudness, peak levels, channel integrity, and other applicable measurements.

H. Known risks and unresolved issues

Clearly identify unverified or unsupported requirements.

I. Validation result

Provide PASS, FAIL, BLOCKED, or NOT RUN with supporting evidence.

16. Handoff Requirements

To Video Prompt Engineering

Provide:

- Dialogue requirements.
- Speaker identity.
- Vocal performance.
- Audio timing.
- Visible sound-source requirements.
- Lip synchronization constraints.

To Editing

Provide:

- Dialogue tracks.
- Foley tracks.
- Ambience tracks.
- Music tracks.
- Sound effect tracks.
- Synchronization markers.
- Transition instructions.
- Mixing notes.

To Final Validation

Provide:

- Final video.
- Final audio.
- Separate audio stems when available.
- Dialogue specification.
- Synchronization event sheet.
- Technical measurements.
- Acceptance criteria.
- Asset provenance.

17. Traceability and Version Control

Maintain:

- "project_id"
- "scene_id"
- "shot_id"
- "audio_asset_id"
- "audio_asset_version"
- "dialogue_version"
- "voice_profile_version"
- "sound_design_version"
- "music_asset_id"
- "audio_model"
- "audio_model_version"
- "generation_parameters"
- "sample_rate"
- "bit_depth"
- "channel_count"
- "duration"
- "output_file"
- "sync_validation_status"
- "technical_validation_status"

When dialogue or video timing changes, identify all affected audio assets and synchronization tests.

Preserve previous versions for rollback and comparison.

18. Quality Gates

Audio is ready for final integration only when:

1. Dialogue matches the approved script.
2. Speakers are correctly attributed.
3. Voice identity is consistent.
4. Important vocal performances are acceptable.
5. Foley matches physical actions.
6. Environmental ambience is coherent.
7. Music supports the narrative.
8. Important sound events are synchronized.
9. Audio files pass integrity checks.
10. Mixing meets the project delivery requirements.
11. Known limitations are documented.
12. Validation evidence is recorded.

19. Final Operating Rule

Audio must be treated as a synchronized narrative and physical system.

Prioritize:

1. Dialogue accuracy.
2. Speaker identity.
3. Vocal performance.
4. Physical sound synchronization.
5. Environmental realism.
6. Music and emotional progression.
7. Mixing quality.
8. Technical integrity.
9. Traceability.
10. Verified acceptance.

Never mark audio as PASS based only on a prompt, a generation plan, or an assumed result. Verify the actual audio and its relationship to the final video.

## Machine-Readable Module Exchange Contract

This skill uses module ID `M05` and contract version `1.0.0`. Wrap module inputs and outputs in the common envelope defined by `contracts/module-envelope.schema.json`. Use only this module's declared output artifact types in `contracts/module-catalog.json`. Preserve artifact IDs, versions, source module/task IDs, and resolvable content references. Record consumed artifacts in `input_artifacts`; do not silently overwrite upstream decisions. Report PASS only after execution and evidence; otherwise use FAIL, BLOCKED, or NOT RUN as defined by the contract. See `docs/module-interface-contracts.md` for handoff requirements and versioning rules.


11. Measured Media Synchronization Gate

For a rendered video with an audio stream, first perform frame-by-frame review and author a marker set that records the visual event timestamp, cue ID, expected offset, tolerance, RMS threshold, and search window. The visual timestamp is a reviewer annotation, not a value inferred by the analyzer.

Validate the marker set and run the media analyzer:

```bash
python -m tools.validate_artifact --schema sync_marker_set --input examples/sync-marker-set.example.json
python -m tools.media_sync_analyzer \
  --video path/to/rendered-video.mp4 \
  --markers path/to/reviewed-sync-markers.json \
  --output path/to/media-sync-report.json
python -m tools.validate_artifact --schema media_sync_report --input path/to/media-sync-report.json
```

The analyzer uses ffprobe to inspect streams, ffmpeg to extract mono 16-bit PCM audio, and a configurable sustained RMS threshold to measure each audio onset. It computes `audio_onset - reviewer_visual_event_time`, compares the result with the declared expected offset/tolerance, and records the threshold and method.

This is an actual audio-track measurement when run against a real rendered file. It does not infer the visual event, recognize dialogue, align phonemes, or prove lip synchronization. Lip-sync still requires frame-level review or a dedicated audiovisual speech-alignment system. If ffmpeg/ffprobe or a valid audio stream is unavailable, record the check as BLOCKED rather than PASS.

## Creator-first operating mode

Design sound as part of the scene, but keep the creator's deliverable practical.

- Begin with the requested output: native model audio prompt, dialogue/voice plan, sound-cue list, or post-production sound plan. Do not force a full mix specification for a prompt-only request.
- Attribute every line to a named character and preserve approved wording. Define language, delivery, pace, pauses, and emotional change only as needed.
- Tie important Foley to visible contact and physical sequence; keep ambience consistent across continuous shots and transitions.
- Separate dialogue, vocalizations, ambience, Foley, designed effects, and music so conflicts can be identified and layers can be adjusted.
- If the video model's audio support is unknown, do not promise native dialogue, stable voice identity, stereo control, or exact synchronization. Offer a prompt-level plan and label what requires external generation/editing.
- Distinguish intended timing from measured synchronization. Only report measured offsets after analyzing the actual rendered media against reviewed visual event timestamps.

Creator-facing delivery: concise audio direction with speaker ownership, cue timing, ambience, key Foley, music intention, and explicit limitations where the target tool cannot guarantee the result.

## Conditional handoff for native-audio prompt generation

M05 normally consumes M04's timed shot instructions and generation constraints, then provides the approved `audio_cue_sheet` to M06 for post-production. When the selected video model is verified to generate the required native audio and the user intends to use that mode, M05 may also hand the approved dialogue_track_plan and audio_cue_sheet back to M04 through the conditional M05 → M04 catalog edge.

The returned dialogue track plan must preserve M01's exact approved dialogue wording and source beat IDs and M02's speaker/voice identity; the cue sheet carries the corresponding sound-event timing and synchronization intent. M05 owns performance direction, audio cue design, source attribution, timing, and synchronization intent; it does not rewrite story dialogue or character identity. Mark each cue's timing as intended, not measured, unless actual media analysis has occurred. M04 decides which cue details are compatible with the verified generator and creates a new version of the prompt package. Do not require this loop for external voice generation, Foley, music, mixing, or other post-produced audio.


## Typed M05 payload contracts: dialogue tracks and mix specification

M05 now emits dedicated machine-readable contracts for `dialogue_track_plan` and `audio_mix_spec`. Validate them with `tools.validate_artifact`; a cue sheet remains a separate chronological event artifact and a rendered audio file remains a binary asset.

### A. `dialogue_track_plan`

Validate against `contracts/dialogue-track-plan.schema.json`.

- Preserve the approved M01 dialogue script as the source of truth. Every line carries its source beat ID and exact approved text; do not paraphrase, reorder, or silently omit dialogue.
- Identify each track, track type, speaker ID, stable voice ID, and voice-profile reference. Use separate tracks for dialogue, narration, voice-over, background dialogue, and vocalizations when they need independent control.
- Declare one timebase for the plan. Frame-based timing requires a positive frame rate and integer frame boundaries.
- Every line has a unique line ID, source beat ID, explicit start/end, delivery intent, pace, intensity, and a nonverbal flag. Empty text is valid only when explicitly marked nonverbal.
- Keep line intervals positive and ordered within each track. Overlapping speech is allowed only when intentionally designed; give simultaneous lines a shared `overlap_group` and review them as a deliberate performance, not an accidental timing collision.
- Record shot associations and pronunciation/pause notes when they materially affect performance. Do not invent numeric timing from words alone: label estimates as planned timing until checked against the actual edit.

### B. `audio_mix_spec`

Validate against `contracts/audio-mix-spec.schema.json`.

- Give each independently controllable stem a unique ID, category, source asset IDs, bus assignment, gain, pan, and default mute state.
- Keep dialogue, vocalizations, Foley, effects, ambience, and music independently addressable when the source workflow permits. Do not collapse them into an opaque single mix if separate stems are available.
- Every declared stem must be routed exactly once through the declared master bus. Pan is normalized from -1 (left) to +1 (right); frame-based automation uses integer frame positions and requires a frame rate.
- Processing entries identify the processor, purpose, enabled state, and parameters. Processing intent is not evidence that the processor was actually applied.
- Delivery must explicitly declare container, codec, sample rate, bit depth, and channel layout. Loudness and true-peak targets are optional project requirements, not universal defaults; only set them when the distribution specification supplies them.
- Distinguish target settings from measured results. A mix specification does not establish actual integrated loudness, true peak, clipping, duration, or channel integrity. Those require analysis of the rendered file and a linked measurement report.
- Version revisions, preserve source asset provenance, and identify superseded plans rather than overwriting an approved mix.

### Cross-artifact audio gate

Before M05 reports its structured plan complete, check that:
1. Every dialogue line traces to an approved M01 dialogue beat and retains exact text and speaker attribution.
2. Speaker and voice IDs resolve to approved M02 voice identity specifications.
3. Dialogue, Foley, ambience, music, and effect cues align with M04's timed shot/action instructions and declared generation mode.
4. Cue timing is explicitly intended or measured; never mark intended timing as measured synchronization.
5. Audio asset IDs used by mix stems resolve to real assets with source, version, format, and content hash.
6. Every mix stem is routed once, delivery constraints match the project, and any loudness/peak claims are supported by a measurement report.

Schema and semantic validation check the plan's structure and routing. They do not render audio, verify a voice model, listen to a mix, or prove lip synchronization. Actual media checks must run against the rendered audio and final video.


## Cross-artifact M05 bundle validator

After preparing the dialogue plan, approved script, voice identity, timed shots, cue events, synchronization references, mix specification, and audio asset manifest, run:

```bash
python -m tools.m05_bundle_validator \
  --dialogue-plan path/to/dialogue-track-plan.json \
  --dialogue-script path/to/dialogue-script.json \
  --dialogue-script-ref path/to/dialogue-script-artifact-ref.json \
  --voice-identity path/to/voice-identity-spec.json \
  --timed-shots path/to/timed-shot-instruction.json \
  --audio-cues path/to/audio-cues.json \
  --sync-references path/to/sync-references.json \
  --mix-spec path/to/audio-mix-spec.json \
  --audio-assets path/to/audio-asset-manifest.json
```

The validator checks shared project identity, exact approved script text and speaker attribution, voice ID/character ownership, shot references, dialogue cue-to-line coverage and timing, sync-reference cue/visual-event references, and mix-stem audio asset references. It also prevents a design-stage M05 bundle from claiming measured synchronization. A PASS establishes structured cross-artifact consistency only; it does not generate audio, listen to a track, or measure synchronization against rendered media.
