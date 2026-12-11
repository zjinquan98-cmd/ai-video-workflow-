# Kling Video Model Adapter

**Scope:** Creator-facing prompt adaptation for Kling AI, with Kling 4.0 as the current primary route and Kling 4.0 Flash as a constrained fast-draft route.

**Evidence checked:** 2026-12-11. This is a documentation-backed capability profile, not proof that the user's account exposes every control or that a generated result will obey the prompt.

## 1. Route lock: identify the exact interface first

Never treat these routes as interchangeable:

| Route | Target identifier | What this document can establish |
|---|---|---|
| Consumer app | Kling 4.0 / Kling 4.0 Flash | Official user-guide capability description; actual account controls remain to be checked in the live UI |
| Developer API | `kling-4.0` / `kling-4.0-flash` | Official API endpoints and request constraints |
| Older or other model versions | Exact version required | Do not inherit 4.0 limits or syntax |

For every production task, record provider, exact model name, interface, visible version, task mode, and date checked. If the UI does not reveal the model version, set `model_version_status=unknown`; do not silently label it verified.

Official references:
- [Kling 4.0 User Guide](https://kling.ai/quickstart/kling-4-model-user-guide?lang=en) — published 2026-11-04.
- [Kling 4.0 Video User Manual](https://kling.ai/document-api/api/usage-guide/kling-4-0).
- [Kling 4.0 Omni Video API](https://kling.ai/document-api/api/video/4-0).
- [Kling API Updates](https://kling.ai/document-api/updates/api).

## 2. Kling 4.0 capability profile

The official Kling 4.0 user guide and API manual describe the following capabilities. Consumer-app availability can vary by account, region, rollout, and subscription; confirm the actual UI before treating a control as available.

| Capability | Documented 4.0 profile | Adapter consequence |
|---|---|---|
| Text-to-video | Supported | Use Omni Reference with text-only input in the app, or the text-to-video API route |
| Image-to-video | Supported | Use Keyframes for image-only temporal anchors; use Omni Reference when additional reference types are needed |
| First / last / middle keyframes | Up to 10 image keyframes | Describe the transition between each visual node; do not assume the model invents the correct intermediate action |
| Omni Reference | Images, videos, elements, and voice profiles; up to 15 combined reference assets | Assign a unique role and explicit preserve/change scope to every reference |
| Multi-shot | Supported; guide describes multi-shot as enabled by default for long-form generation | State shot order, duration, cuts, screen direction, and camera intent explicitly |
| Duration | 3–30 seconds, in one-second increments | Check that shot/action durations sum to the requested total |
| Resolution | 720p / 1080p / 4K | Treat the actual account selector as authoritative |
| HDR | Documented for 1080p and 4K | Verify the live setting and output metadata; do not infer HDR from a prompt |
| Aspect ratio | User guide: 21:9, 16:9, 1:1, 9:16, Auto | API update dated 2026-11-14 additionally lists 4:3 and 3:4 for text-to-video and Omni endpoints; do not assume app availability |
| Audio | Native audio, stereo two-channel output; voice-profile reference only | Specify dialogue, language, voice role, ambience, effects, and music in the prompt. The guide says background-music and sound-effect files cannot be uploaded as audio inputs; inspect the rendered audio |
| Languages | Chinese, English, Japanese, Korean, Spanish, Portuguese, German, French, Hindi, and additional dialect/accent support | Write dialogue in the intended language; verify pronunciation, speaker assignment, and lip sync in the output |
| Text rendering | Multilingual text, emojis, and logos documented | Treat exact text and layout as a visual acceptance item, not a guarantee |

### 2.1 Reference limits

The official 4.0 guide documents:
- Up to 10 reference images.
- Up to 5 reference videos, with a combined video duration no greater than 30 seconds.
- Up to 7 elements, including up to 3 video elements.
- Up to 3 voice profiles.
- Up to 15 reference assets total across images, videos, elements, and voice profiles.
- Video editing supports up to 5 video clips including one primary video; each clip is 3–30 seconds and the combined duration is no greater than 30 seconds.

These are route-level documentation limits, not a promise that every account UI exposes every combination. Validate the actual upload panel and task mode before preparing a production asset pack.

### 2.2 Two entry points: do not mix them

**Omni Reference**
- Use when combining images, videos, elements, voice profiles, or a text-only concept.
- In the consumer app, assets are automatically numbered in upload order (for example `@Image1`, `@Video1`).
- In the API, assign unique custom IDs and reference them as `@id`.
- State what each asset controls and what it must not contribute. Example: a video may control choreography and camera timing but must not donate its performer identity, wardrobe, or location.

**Keyframes**
- Use when specific visual states must anchor points on the timeline.
- Up to 10 image nodes are documented, including first, middle, and last frames.
- The standalone Keyframes entry point accepts images only; it does not accept the additional Omni Reference asset types.
- Describe the physical transition between every pair of keyframes.

The two entry points cannot be combined in one task. If the task needs both precise keyframe images and video/voice/element references, use Omni Reference and describe the temporal anchors there, subject to the actual route's supported inputs.

### 2.3 Kling 4.0 Flash

The official guide describes Flash as a faster, lower-cost route with:
- 3–20 second output.
- 720p maximum resolution.
- 8-bit SDR.
- Text-to-video, image-to-video, and Omni Reference.

The guide explicitly lists first/last-frame and multi-keyframe input as unsupported for Flash. Do not route a keyframe-critical, 1080p/4K, or HDR delivery to Flash.

### 2.5 Pre-upload reference asset preflight

Before uploading a reference pack to a supported route, save the exact route's validated compatibility report and an asset manifest, then run:

```bash
python -m tools.model_route_preflight \
  --compatibility-report path/to/model-compatibility-report.json \
  --asset-manifest path/to/reference-assets.json
```

The manifest is a JSON object with an `assets` array; each item has a unique `asset_id`, an `asset_type`, and video assets also have `duration_seconds`. The CLI validates the compatibility report against its JSON Schema, then applies route-specific limits. It exits 0 only on PASS, 1 when the pack is BLOCKED, and 2 for unreadable or invalid JSON input. The Python function is also available for integration. The preflight fails closed when route identity or quota evidence is missing, unverified, or not supported.

For Kling 4.0, the report should explicitly carry verified capabilities and units for:
- `reference_asset_count_limit`: 15 `assets per task`.
- `video_reference_count_limit`: 5 `video clips per task`, counting reference videos, video elements, and editing clips together.
- `video_reference_duration_limit`: 30 `seconds per task`.
- `voice_profile_reference`: 3 `voice profiles per task`.

The manifest uses asset types `image`, `video`, `element`, `video_element`, `video_edit_clip`, `voice_profile`, `background_music`, and `sound_effect`. The preflight requires verified support for the asset's corresponding route capability (image-to-video, reference-to-video, reference roles, video editing, or voice-profile reference); it rejects unsupported music/effect uploads, duplicate asset IDs, missing video durations, and exceeded quotas. It validates supplied metadata only; it does not upload files or confirm live UI acceptance.

### 2.4 Video extension status

The Kling 4.0 User Guide labels repeated video extension (up to two minutes) **Coming soon**. Until a live account UI or updated official documentation confirms release, mark video extension as **BLOCKED / not verified for this route**. Do not design a production workflow that depends on this capability.

### Mixed-mode packages

A package whose top-level `generation_mode` is `mixed` must declare a concrete task mode on every shot. It must contain at least two distinct per-shot modes, and the compatibility report must contain exactly one verified `SUPPORTED` capability record for each mode used. A single-mode package may optionally repeat its mode on individual shots, but a shot-level mode may not contradict the package-level mode. This prevents mixed packages from bypassing mode-specific route checks.

## 3. Prompt compilation rules

1. **Lock route and mode.** Identify Kling 4.0 vs Flash, consumer app vs API, and Omni Reference vs Keyframes.
2. **Preserve canonical intent.** Keep the approved story, character, camera, lighting, physical action, and audio design in a model-independent canonical prompt before adaptation.
3. **Map every reference.** Give each asset one primary role: identity, wardrobe, location, composition, action, camera path, voice, or sound. State both inheritance and exclusions.
4. **Write observable actions.** Prefer visible movement, contact, state change, and result over abstract emotional labels.
5. **Use explicit temporal structure.** For multi-shot work, number the shots, define each shot's duration and transition, and ensure the total equals the target duration. For a continuous take, explicitly state one continuous shot and no cuts; check the actual Multi-Shot control.
6. **Anchor critical states.** Use keyframes only when the selected route supports them. For each node, describe what changes between the previous and next state.
7. **Separate audio layers.** Identify speaker, exact dialogue, language/accent, voice profile, ambience, Foley, sound effects, and music. Kling 4.0's consumer guide allows voice-profile references but does not allow uploading background-music or sound-effect files as audio inputs; describe those sounds in the prompt. Do not claim lip sync is correct until the output is inspected.
8. **Use positive constraints first.** The official guide recommends concrete descriptive instructions and warns that excessive negative instructions can increase errors. Use exclusions only for important failure risks (for example, unwanted subtitles or background music).
9. **Keep settings outside the prompt.** Duration, resolution, aspect ratio, and reference assets should be recorded as task settings when the UI/API exposes them. Do not bury a required output setting in prose and assume it was applied.
10. **Record adaptation decisions.** If a requested capability is unsupported or unknown, simplify, split the workflow, post-produce, or block; never silently change the creative intent.

### Compatibility report status gate

The M04 `model_compatibility_report` must assess the exact provider/model/interface/version route. Derive its overall status from required capability evidence:

- `BLOCKED`: at least one required capability is verified UNSUPPORTED.
- `UNKNOWN`: verification has not been performed; the exact model version or interface is not verified; or any required capability is UNKNOWN or lacks verified evidence.
- `READY_WITH_ADAPTATIONS`: no required capability is blocked or unknown, and at least one explicit adaptation is needed. Every required CONDITIONAL capability needs a declared adaptation that preserves intent.
- `READY`: every required capability is verified SUPPORTED and no adaptation is required.

Every adaptation must reference a declared requirement ID. Do not allow an unrelated adaptation to conceal an unknown required capability, and do not label an unverified unsupported claim as a verified blocker.

## 4. Interface-specific prompt limits

Do not merge UI and API limits into one universal number.

- Consumer-app user guide: prompt length is described as up to 8,000 tokens. The actual input counter in the user's UI is authoritative.
- API Omni guide: English-only text up to 26,000 characters; non-English-only text up to 11,000 characters; mixed text must satisfy `English_chars / 26000 + non_English_chars / 11000 <= 1`.
- API routes documented by Kling 4.0: `/text-to-video/kling-4.0`, `/image-to-video/kling-4.0`, and `/omni-video/kling-4.0`.

API request fields and custom asset IDs are not copy-paste syntax for the consumer app. Conversely, app upload-order labels are not a substitute for API asset IDs.

## 5. Creator-facing delivery format

For a Chinese-language creator request, deliver:
1. One copy-ready Chinese prompt, structured around scene, character, action timeline, camera, lighting, audio, and continuity.
2. Separate task settings: model, mode, duration, aspect ratio, resolution, keyframes, and reference assets.
3. A compact asset-role map for Omni Reference.
4. Only the critical route caveats (for example, Flash cannot accept keyframes).
5. A verification note identifying anything that still requires live UI confirmation.

Do not force API JSON, internal schemas, or a full production worksheet into a normal prompt request unless the user asks for those artifacts.

## 6. Acceptance boundary

A route profile or prompt-specification PASS does not prove that Kling generated the requested result. Record actual generation status separately:
- PASS only after the task was submitted to the named route and the returned video/audio was inspected against the stated criteria.
- FAIL only after an executed check failed.
- BLOCKED when the route, feature, input, or account entitlement prevents execution.
- NOT RUN when no generation or media inspection occurred.

Current adapter status: **documentation-backed, static-review only**. Kling 4.0/Flash real generation, live account UI verification, and rendered-media regression cases remain **NOT RUN**.
