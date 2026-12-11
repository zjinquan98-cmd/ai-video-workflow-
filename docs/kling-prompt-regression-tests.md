# Kling Prompt Regression Pack

**Scope:** Static prompt and route-design regression cases for Kling 4.0 / Kling 4.0 Flash.

**Status:** All generation cases are **NOT RUN**. These fixtures test prompt design and capability routing only; they are not generated-video results.

Use the exact model/interface shown in the live account. The capability matrix is maintained in [Kling Video Model Adapter](kling-model-adapter.md).

## K01 — Kling 4.0 Omni Reference: role-separated assets

**Intent:** Use one image for the protagonist's identity, another image for the location, a video for choreography and camera movement, and a voice profile for the speaker.

**Expected adapter behavior**
- Select Kling 4.0 Omni Reference, not standalone Keyframes.
- Assign each asset a unique reference label and explicit role.
- State what must be preserved from each reference and what must not be inherited.
- Keep the video reference's performer identity, wardrobe, and background out of the generated result unless explicitly requested.
- Respect the combined reference budget and video-duration quota.

**Failure conditions:** ambiguous asset roles, reference IDs reused, source performer identity copied unintentionally, or task routed to Keyframes despite requiring video/voice references.

**Execution:** NOT RUN.

## K02 — Kling 4.0 Keyframes: first, middle, and last states

**Intent:** Generate a physical transformation using three to ten approved image nodes.

**Expected adapter behavior**
- Select Keyframes when the task needs image anchors and no Omni-only asset types.
- Map every keyframe to an ordered timeline position.
- Describe the physical transition between each pair of nodes.
- Verify the total duration and aspect-ratio behavior.
- Do not upload video, element, or voice-profile references in the standalone Keyframes entry point.

**Failure conditions:** missing intermediate action, impossible state transition, wrong keyframe order, or use of unsupported asset types.

**Execution:** NOT RUN.

## K03 — Kling 4.0 multi-shot narrative

**Intent:** Produce a short story with multiple motivated cuts, stable character identity, and a controlled camera axis.

**Expected adapter behavior**
- Use Kling 4.0, not Flash, when the task requires the full 30-second route.
- Number shots and state each shot's duration, framing, camera path, action, and transition.
- Ensure shot durations sum exactly to the requested total.
- Define screen direction and axis continuity across cuts.
- Avoid contradicting a requested one-take with multi-shot instructions.

**Failure conditions:** missing shot duration, sum mismatch, arbitrary extra cuts, reversed screen direction, or character/prop state reset.

**Execution:** NOT RUN.

## K04 — Kling 4.0 video editing: change only the requested property

**Intent:** Edit a supplied primary video while preserving all unrelated content.

**Expected adapter behavior**
- Select Omni Reference and clearly identify the primary video.
- Use an explicit edit instruction: what to change, where, and what must remain unchanged.
- Preserve the original action order, timing, composition, camera movement, identity, and audio unless the request changes one of them.
- Respect the documented limit of five clips and thirty seconds combined.

**Failure conditions:** task treated as a fresh generation, unrelated scene changes, identity drift, or unrequested audio replacement.

**Execution:** NOT RUN.

## K05 — Kling 4.0 native audio and multilingual dialogue

**Intent:** Generate a Chinese dialogue scene with two distinct speakers, ambient sound, Foley, and no background music.

**Expected adapter behavior**
- Assign each dialogue line to a named speaker.
- Specify exact Chinese wording, dialect/accent only when intended, delivery rhythm, and emotional behavior.
- Separate dialogue, ambience, Foley, and music instructions.
- Use a voice profile only when supplied and supported by the selected route.
- Inspect the rendered stereo audio and lip synchronization; do not infer success from the prompt.

**Failure conditions:** speaker swap, wrong language/accent, invented dialogue, missing environmental sound, music added against intent, or visibly/audibly incorrect synchronization.

**Execution:** NOT RUN.

## K06 — Kling 4.0 Flash capability guard

**Intent:** Route a short draft request to Flash only when 720p SDR and no keyframe inputs are acceptable.

**Expected adapter behavior**
- Confirm duration is 3–20 seconds.
- Confirm 720p and 8-bit SDR satisfy the delivery requirement.
- Reject first/last-frame or multi-keyframe requirements for Flash.
- Route to full Kling 4.0 or another verified model when the required controls exceed Flash's documented limits.

**Failure conditions:** Flash selected for 4K/HDR or keyframe-critical output, or unsupported settings silently dropped.

**Execution:** NOT RUN.

## K07 — Video extension capability guard

**Intent:** Continue an existing clip while preserving its final character, prop, camera, lighting, and audio state.

**Expected adapter behavior**
- Check the current official release status and live account UI before routing.
- As of 2026-12-11, the Kling 4.0 user guide labels repeated video extension as “Coming soon”.
- Mark the route BLOCKED until the feature is verified as released for the exact interface/model.
- Offer a separately validated edit/Omni workflow only if it preserves the intended continuation; do not mislabel it as native extension.

**Failure conditions:** claiming native extension is available based only on a prompt or an outdated guide.

**Execution:** NOT RUN; route capability remains BLOCKED pending release verification.

## K08 — Consumer-app versus API contract separation

**Intent:** Compile the same canonical creative specification for both the consumer app and developer API.

**Expected adapter behavior**
- Preserve the same story and continuity intent.
- Use app upload-order labels for the consumer UI and unique custom IDs for API inputs.
- Apply the correct interface-specific prompt limit.
- Keep API endpoint names, JSON request objects, and API-only settings out of the copy-ready app prompt.

**Failure conditions:** API syntax pasted into the consumer app, ambiguous asset IDs, or one interface's limits assumed for the other.

**Execution:** NOT RUN.

## K09 — Audio input boundary: voice profile versus soundtrack

**Intent:** Produce a Chinese dialogue scene with a supplied speaker voice reference, generated ambience and Foley, and a requested background-music treatment.

**Expected adapter behavior**
- Allow a voice-profile reference only when the selected Kling 4.0 route exposes it.
- Do not instruct the user to upload a background-music or sound-effect file as an audio reference; the consumer guide says those audio inputs are not supported.
- Describe requested music, ambience, and Foley in the prompt's audio section.
- Keep the exact dialogue and speaker assignment explicit.
- Inspect the rendered stereo audio; do not infer correct voice identity or lip sync from the prompt.

**Failure conditions:** treating a soundtrack as a supported audio upload, mixing a music file into the voice-profile slot, or claiming a successful mix without output inspection.

**Execution:** NOT RUN.

## K10 — Voice-profile quota and shared reference budget

**Intent:** Generate a multi-character dialogue scene using several distinct speaker identities plus image, video, and element references.

**Expected adapter behavior**
- Count voice profiles separately and reject more than 3 voice profiles on the documented Kling 4.0 route.
- Enforce the 15-item combined reference-asset ceiling across images, videos, elements, and voice profiles.
- Apply the shared video quota: reference videos, editing clips, and video elements must not exceed 5 total, with combined video duration no greater than 30 seconds.
- Do not treat a video element as a free extra slot outside the video budget.
- If limits are exceeded, ask for prioritization or split the work into separate tasks only when the creative intent remains valid.

**Failure conditions:** more than 3 voice profiles, more than 15 combined references, or video assets counted in separate independent buckets when the route shares their quota.

**Execution:** NOT RUN.

