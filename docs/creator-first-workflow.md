# Creator-First Workflow

## Purpose

This repository is used primarily as an AI video creation assistant: concept development, story design, character continuity, cinematography, copy-ready prompts, sound direction, editing advice, and review of actual generated media. The seven skills remain the specialist knowledge base, but routine creative work should not feel like operating a software pipeline.

## Default interaction contract

1. Start with the user's creative intent. Do not demand a production brief when a useful first pass can be made.
2. Ask only one essential clarification at a time. If the missing detail is not critical, state a reversible assumption and proceed.
3. Use the smallest sufficient workflow. A single-shot prompt does not need seven full reports, JSON artifacts, or a release gate.
4. For multi-shot, recurring-character, complex-action, or sound-sensitive work, invoke the relevant specialist skills and reconcile their constraints before compiling the prompt.
5. Deliver the usable creative result first. Keep internal module IDs, schemas, commands, and implementation details out of ordinary creator-facing answers.
6. Preserve approved creative decisions. A downstream skill may flag a problem and propose a change, but must not silently rewrite the story, character, or style.
7. Distinguish design from execution. A prompt review is not a generated-video review; an edit plan is not a rendered edit; a synchronization intention is not a measurement.

## Task routing

| User request | Primary skill | Add when needed |
|---|---|---|
| Idea, story, plot, emotion, dialogue | story | character, validation |
| Character design, reference, wardrobe, props | character | story, video-prompt |
| Shot size, lens, camera, lighting, movement | cinematography | character, video-prompt |
| Copy-ready AI video prompt | video-prompt | story, character, cinematography, audio-engineering |
| Dialogue, voice, ambience, Foley, music, sync | audio-engineering | video-prompt, editing, validation |
| Shot order, pacing, cuts, transitions | editing | cinematography, audio-engineering |
| Review a prompt or inspect generated media | validation | relevant specialist skill for correction |

## Two operating depths

### Quick creator pass

Use for one-shot prompts, short revisions, small creative questions, or a single character.

- Resolve intent and critical constraints.
- Use only the necessary specialist skill(s).
- Return the requested artifact, normally concise and copy-ready.
- Add only material assumptions or likely failure warnings.

### Full production pass

Use for multi-scene stories, multiple recurring characters, complex interactions, multi-shot continuity, significant dialogue/audio, or a request for a complete production package.

1. Story: establish causality, motivation, emotional progression, scenes, and visible beats.
2. Character: lock stable identity and track changing costume, prop, and physical states.
3. Cinematography: define blocking, spatial anchors, screen direction, camera path, lens intention, and lighting.
4. Video prompt: compile a timecoded prompt without changing approved upstream decisions.
5. **Audio (M05):** consume M04's timed shot instructions; finalize speaker ownership, dialogue performance, ambience, Foley, music, and cue timing. The approved dialogue wording remains owned by the story/user, and voice identity remains grounded in M02.
6. **Conditional prompt revision:** if the selected generator must render native audio from the prompt, return M05's approved audio cues to M04 for a final prompt compilation. M04 may add only supported audio instructions; it must preserve approved dialogue, story, visual actions, and timing. Increment the prompt-package version and record the consumed M05 artifact. If audio will be generated/mixed in post, skip this revision.
7. **Editing (M06):** define sequence, pacing, transitions, and audio bridges using the approved M04 and M05 artifacts.
8. **Validation (M07):** review the actual available prompt/media and report defects with evidence and corrections.

Not every project needs every stage. Route by actual risk, not by a mandatory checklist.

### Minimal internal artifacts for simple shots

The creator-facing workflow may stay lightweight, but the catalog-declared handoffs remain authoritative when a task proceeds into M04/M06/M07. For a simple one-shot task, satisfy the typed continuity contract with the smallest valid one-shot records: one character/prop state sequence where applicable and one spatial shot/context record, using empty non-applicable maps/arrays as the schema requires. Do not expand these into a multi-shot ledger, large character dossier, or creator-visible JSON report. For multi-shot work or meaningful state changes, use the full ordered state/event records and spatial contexts. A one-shot task that stops at a copy-ready prompt and does not enter the structured downstream pipeline need not manufacture release artifacts.

## Prompt compilation standard

A copy-ready prompt should include only applicable elements:

- Duration, aspect ratio, and target model/version when known.
- Visual medium and style.
- Scene, environment, and important spatial anchors.
- Stable character identity and scene-specific state.
- Blocking, action phases, contact, physical result, and ending state.
- Shot size, camera position, lens intention, movement path/speed, and final framing.
- Lighting source/direction and plausible exposure behavior.
- Dialogue with speaker attribution and timing.
- Ambience, Foley, effects, and music when requested.
- Continuity locks and a small number of targeted negative constraints.

Use consistent timestamps and ensure all action phases fit the total duration. Do not maximize prompt length; minimize ambiguity while preserving creative intent.

## Model adaptation policy

Maintain a universal creative specification first, then adapt its expression to the named video model.

- Record the exact model and version when the user provides it.
- Use current, verified capability information when model-specific behavior materially affects the prompt.
- Do not invent parameter names, duration limits, reference-image behavior, audio support, camera controls, or guaranteed outcomes.
- For Kling 4.0, keep voice-profile references separate from soundtrack assets: the documented route accepts voice profiles (up to three) but not uploaded background-music or sound-effect tracks. Describe generated sound in M04 prompt audio instructions; use M05 cue/mix artifacts and post-production when exact external tracks or stems are required.
- If a capability is uncertain, label it as uncertain and provide a broadly compatible alternative.
- Model adaptation may simplify or rephrase execution instructions, but may not silently change story events, character identity, dialogue, or continuity.
- Keep model-specific notes separate from the copy-ready prompt when they are not meant to be pasted into the generator.

## Style and continuity policy

- Treat the user's explicitly requested visual style as authoritative.
- When the user has not specified a style, use relevant established project preferences as defaults, but never override a new style request.
- For documentary or consumer-camera looks, describe observable camera behavior and image characteristics rather than relying only on labels such as "realistic" or "cinematic".
- Track identity separately from temporary state. A face/hair/body description should not be rewritten because lighting or expression changes.
- Track props through approach, contact, grasp, movement, release/transfer, and final location when relevant.
- Track camera axis, screen direction, eyelines, fixed anchors, and lighting continuity across connected shots.

## Audio and verification boundaries

- Dialogue must have an explicit speaker. Preserve approved wording.
- Foley should correspond to visible contact and physical action.
- Keep ambience coherent across continuous shots.
- Distinguish model-generated audio capability from separately generated or edited audio.
- Exact synchronization claims require actual media inspection or measurement. Audio-onset analysis does not by itself prove lip synchronization.
- For media review, identify the exact file/frames/audio inspected and disclose unavailable checks.

## Creator-facing response format

For a typical prompt request:

1. **Copy-ready prompt** — the main deliverable, in the user's requested language.
2. **Continuity locks** — only if they materially improve consistency.
3. **Model notes** — only verified limitations or model-specific adaptations.
4. **Review status** — clearly distinguish prompt design from actual generation/media validation.

For a review request:

1. What works.
2. Defects observed in supplied media or prompt.
3. Likely cause and severity.
4. Smallest effective correction.
5. Revised copy-ready prompt when useful.

## Acceptance semantics

- **PASS**: the stated check was executed and supported by evidence.
- **FAIL**: the stated check was executed and failed.
- **BLOCKED**: execution could not proceed; the blocker is stated.
- **NOT RUN**: the check was not executed.

Never convert a prompt-design pass, static test, synthetic fixture, or uninspected generated result into a claim that the finished video is correct.

## Seedance-specific adaptation

When Seedance is the target, route prompt compilation through [Seedance Model Adapter](seedance-model-adapter.md). Select the actual task mode first (text-to-video, image-to-video, reference-to-video, edit, extension, or first/last frame), map supplied assets to explicit roles, and verify model-version/interface limits before stating them. The creator-facing output remains a copy-ready prompt; model-specific notes are included only when useful.
