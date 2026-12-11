# Seedance Model Adapter

> Scope: creator-facing prompt adaptation for Seedance 2.5 and compatible Seedance workflows.
> Verification policy: platform availability, model version, UI controls, and API parameters can differ. This document records prompt-design guidance, not a guarantee that every interface exposes every capability.

## 1. Operating principle

Keep the creative specification model-independent, then compile it into the task structure Seedance expects. Do not force one universal prompt template onto text-to-video, image-to-video, reference-to-video, editing, and extension tasks.

The deliverable is normally a copy-ready Chinese prompt. Internal planning tables, asset manifests, and JSON are optional production aids, not mandatory output.

## 2. Select the task mode first

### Text-to-video (T2V)
Use when the user supplies an idea but no visual anchor.

Prompt emphasis:
1. Main subject and immediately readable action.
2. Location and spatial context.
3. Action progression and rhythm.
4. Visual medium, lighting, and atmosphere.
5. Camera framing and movement.
6. Sound and dialogue, if requested.
7. Global continuity constraints.

Do not spend the opening of a short prompt on decorative backstory. Establish the subject and visible event early.

### Image-to-video (I2V)
Use when a supplied image defines the starting visual.

Treat the image as the authority for visible identity, composition, wardrobe, objects, and environment unless the user requests a change. Do not waste prompt space re-describing every visible pixel.

Describe what changes over time:
- Subject motion and micro-expression.
- Hair, fabric, liquid, foliage, weather, and other environmental motion.
- Foreground, subject plane, and background motion.
- Camera movement or an explicitly locked camera.
- What must remain visually unchanged.

If the desired result is subtle animation, keep the main subject motion small and deliberate. Do not add unrelated events.

### Reference-to-video (R2V)
Use when uploaded images, videos, or audio provide specific creative references.

Always map each asset by upload order and assign it a narrow role:
- identity / appearance;
- wardrobe or product details;
- location / art direction;
- action / choreography;
- camera path / framing;
- voice / dialogue;
- music / rhythm / sound texture.

State both what to inherit and what must not be inherited. Example: a video may control action timing and camera movement, but not the source performer's identity, clothing, or location.

When references conflict, declare a priority order. Do not leave the model to guess which asset wins.

### Editing an existing video
State the requested edit operation explicitly: add, remove, replace, modify, or change a specified element. Identify what must remain untouched, including original action, timing, composition, audio, and identity where applicable.

Do not describe an edit as a wholly new generation if the user's intent is to preserve the source video.

### Video extension
Specify whether to continue forward or backward, where the continuation begins, and the exact narrative/physical state at the join. Preserve camera direction, motion speed, character state, prop ownership, lighting, ambience, and audio continuity unless the user requests a change.

Avoid restarting the story or repeating the final action of the source clip.

### First-frame / last-frame workflows
When a first and/or last frame is supplied, explicitly describe the transition path between them. Do not assume the model will invent a physically plausible intermediate action without guidance. Keep the two endpoint images compatible in subject, geometry, and aspect ratio.

## 3. Recommended Seedance prompt architecture

Use this as a flexible structure, not a rigid form:

1. **Asset mapping** — only when references are supplied; identify each asset and its role.
2. **One-sentence creative brief** — subject + location + event + visual language + camera intention.
3. **Action timeline or shot order** — describe observable actions, camera behavior, dialogue, and sound in sequence.
4. **Global constraints** — identity, wardrobe, prop state, scene geometry, style, camera, lighting, audio, aspect ratio, and exclusions that must persist.

For a simple I2V animation, a short paragraph may be better than four labeled sections. For a complex multi-reference production, explicit labels reduce ambiguity.

## 4. Timeline and action writing

Use timestamps when timing, dialogue, choreography, or continuity materially matters. Do not timecode every trivial movement by default.

For each important action, make the physical progression legible:
- initial body/object state;
- preparation or approach;
- contact or force application;
- visible movement and reaction;
- release, recovery, or final state.

For a multi-stage action, make the ending state of one phase compatible with the next phase's starting state. Ensure the total timeline fits the requested duration.

Prefer concrete action verbs and spatial relationships over abstract emotional labels. Express emotion through observable behavior when appropriate: gaze, breath, hesitation, posture, hand tension, speech rhythm, and timing.

## 5. Camera instructions

Specify only the camera controls that matter to the shot:
- initial framing and camera height;
- viewing direction and subject relationship;
- static / handheld / pan / tilt / tracking / push-in / pull-back / orbit;
- direction, path, speed, and duration for important movement;
- final framing or focus target.

Do not stack multiple incompatible camera moves. If a move is difficult to express reliably, simplify it to one dominant movement and preserve the narrative intent.

For handheld documentary or early-2000s consumer-DV style when requested, describe the behavior rather than relying on the label alone:
- human-operated handheld sway and small irregular corrections;
- occasional imperfect framing and natural reframing;
- plausible consumer autofocus and exposure adjustment;
- available-light color and modest consumer-camera image texture;
- candid, unposed timing and ordinary human movement;
- no automatic glossy commercial lighting or gimbal-perfect motion unless requested.

These characteristics are a style option, not a default that overrides the user's chosen look.

## 6. Character, prop, and spatial continuity

Separate:
- stable identity: face, hair, body proportions, distinctive features, voice identity;
- temporary state: expression, posture, clothing condition, dirt/wetness, injury, emotion;
- prop state: owner, hand occupancy, position, orientation, condition;
- spatial state: screen side, distance, facing direction, path, entrance/exit;
- camera state: axis, screen direction, framing, movement, focus.

For a one-shot clip with no meaningful interaction, keep this compact. For repeated characters, handoffs, or multi-shot stories, explicitly track state changes.

## 7. Sound and dialogue

If sound is requested, distinguish:
- dialogue and speaker;
- voice identity and delivery;
- ambience;
- action-synchronized Foley;
- designed sound effects;
- music.

Use exact dialogue text when supplied. Tie key sound events to visible causes. Avoid assigning the same line to multiple characters ambiguously.

Do not promise exact lip synchronization, stable voice identity, isolated stems, or precise audio mixing merely because the prompt requests them. Those outcomes require inspection of the generated result and may depend on the generation interface and model version.

If the user requests silent video, explicitly state the intended audio behavior in the form supported by the target workflow; do not add music or dialogue as an unrequested embellishment.

## 8. Model-version and interface safeguards

### 8.1 BytePlus ModelArk Seedance 2.5 route-specific constraints

The official BytePlus ModelArk documentation updated 2026-12-10 adds constraints that must not be generalized to every Seedance host or consumer app:

- **Real-person face references:** Seedance 2.5 series on ModelArk does not support directly uploading reference images or reference videos containing real human faces. Do not promise identity locking from those assets on this route. The documentation points to separate portrait-video solutions; verify their availability and rules before suggesting them.
- **Omni-reference quotas:** ModelArk documents up to 30 reference images, 10 reference videos, and 10 audio clips for Seedance 2.5; Seedance 2.5 Flash is limited to 10 images, 5 videos, and 5 audio clips. These are API-route limits, not guaranteed consumer-app limits.
- **Video inputs:** non-editing reference videos are 2–30 seconds each; editing videos are 4–30 seconds each; total input-video duration is capped at 30 seconds.
- **Audio inputs:** WAV/MP3, 2–30 seconds per clip, total duration no greater than 30 seconds; up to 10 clips on 2.5 and 5 on Flash.
- **First-frame / first-and-last-frame tasks:** set the ratio to adaptive on the API route. The output aspect ratio follows the first frame; mismatched first/last aspect ratios can stretch the last frame.
- **Video editing:** the API route requires an editing intent and a reference video; use adaptive ratio and duration `-1`. The reference video must be 4–30 seconds.
- **Video extension:** use adaptive ratio and an explicit continuation/extend intent with a reference video. Do not assume extension behaves like ordinary semantic reference-to-video.
- **Draft mode:** supported on Seedance 2.5, not Seedance 2.5 Flash. It creates a 480p preview before a final render. The final-render task must use the same model; resolution is required and must be 1080p or 4K. The draft task ID expires after 14 days for tasks created on or after 2026-10-28 10:00 UTC+8 (older draft IDs retain the seven-day validity period).

These constraints are specific to BytePlus ModelArk documentation. Before applying them to Dreamina or another host's consumer UI, inspect that interface and use its own visible controls. A prompt cannot override an input restriction or a route-level parameter lock.

Official documentation:
- BytePlus ModelArk Seedance 2.5 series tutorial: https://docs.byteplus.com/en/docs/modelark/seedance-2-5
- BytePlus ModelArk Seedance 2.5 prompt guide: https://docs.byteplus.com/en/docs/modelark/seedance-2-5-prompt-guide

Before using any other model-specific limits or parameters:
1. Identify the exact model/version from the user's interface or supplied documentation.
2. Distinguish the Seedance model from the hosting platform's wrapper and UI.
3. Verify duration, aspect ratio, resolution, reference asset limits, audio options, and generation mode against current documentation for that exact version.
4. Do not invent command-line flags, API fields, reference tokens, or hidden controls.
5. If the exact version or interface is unknown, write a capability-neutral prompt and state which settings the user should select manually only when necessary.

Official documentation consulted:
- BytePlus Seedance 2.5 prompt guide: https://docs.byteplus.com/en/docs/modelark/seedance-2-5-prompt-guide
- ByteDance Seed Team introduction to Seedance 2.5: https://seed.bytedance.com/en/blog/one-take-creation-flexible-referencing-introducing-seedance-2-5

The official BytePlus guide describes multimodal reference roles, editing triggers, extension triggers, and differing reference limits across Seedance 2.5 variants. Those limits must be checked against the exact variant and current interface before being repeated to a user.

## 9. Prompt length and complexity control

Use the smallest prompt that fully expresses the intended result.

- Simple one-shot: concise subject, action, environment, camera, style, and sound.
- Image animation: preserve source image; describe layered motion and camera behavior.
- Reference fusion: asset map, priority, preserve/transform rules, and sequence.
- Multi-shot story: causal beats, shot order, continuity states, and timecodes where needed.
- Edit/extend: explicit operation, source elements to preserve, and join/transition state.

Do not confuse length with precision. Remove repeated adjectives, duplicate prohibitions, and irrelevant production metadata.

## 10. Creator-facing output

Default output:
1. Copy-ready Chinese Seedance prompt.
2. Reference-asset mapping, if files were supplied.
3. Essential continuity locks, only when useful.
4. A short note about any model/interface limitation that is verified or materially uncertain.

Do not expose internal JSON, schemas, module IDs, or engineering reports unless asked.

## 11. Review checklist

Before delivery, check:
- Is the correct task mode selected?
- Are reference assets assigned explicit roles and priorities?
- Is the main subject/action clear near the beginning?
- Are the actions observable, physically plausible, and temporally ordered?
- Are camera instructions compatible and executable in principle?
- Are identity, props, and spatial continuity protected where needed?
- Are dialogue and sound attributed and timed sensibly?
- Does the prompt fit the requested duration?
- Are model-specific claims verified rather than guessed?
- Is the final prompt copy-ready and free of internal scaffolding?

A prompt passing this checklist is a specification review only. It does not prove that Seedance generated the intended result.
