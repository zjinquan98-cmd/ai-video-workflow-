# Seedance Prompt Regression Pack

Worked integrated example: [Creative Pressure Test 01 — The Kitchen Light](creative-pressure-test-01-kitchen-light.md). This is a prompt-specification/static-review artifact; generated-media checks remain NOT RUN.

> Status: prompt-specification fixtures created; no Seedance generation or rendered-media inspection has been performed.
> A fixture is not a model test result.

## Case S01 — Text-to-video, natural consumer-DV one-take

**Purpose:** Test whether the compiler preserves a candid early-2000s home-video aesthetic, simple causal action, plausible camera behavior, and layered sound without turning the result into polished commercial cinematography.

**Input intent:** An adult comes home in the evening, sets down a grocery bag, notices the kitchen light is still on, and quietly turns it off. A single continuous shot, natural and unposed.

**Expected prompt properties**
- Establish subject, location, and visible action early.
- One continuous shot; no invented montage or cut.
- Handheld camera with small operator corrections, imperfect but readable framing, plausible consumer autofocus/exposure response.
- Available practical lighting; no artificial glossy key light.
- Grocery bag remains in the subject's hand until set down; hand is free before reaching for the switch.
- Light turns off only after the hand reaches and presses the switch.
- Sound cues correspond to footsteps, bag contact, switch click, and room ambience.
- No invented dialogue or music.

**Failure conditions:** object teleportation, switch toggled before contact, camera changes into gimbal/dolly movement, sudden cinematic relighting, extra characters, unexplained cut, or sound without a visible/credible cause.

## Case S02 — Image-to-video, preserve the source image

**Purpose:** Test whether the compiler animates a supplied still without redesigning the character, wardrobe, composition, or art medium.

**Input intent:** Animate a supplied portrait of a person standing beside a rain-streaked window. Preserve identity and framing. The person takes a quiet breath, shifts their gaze toward the rain, and lightly touches the window frame.

**Expected prompt properties**
- Treat the uploaded image as visual authority.
- Describe only motion and changes not already obvious in the image.
- Keep facial identity, hair, clothing, room layout, and image style stable.
- Use restrained eye movement, breathing, hand movement, and rain motion.
- Camera remains locked unless the user requests otherwise.

**Failure conditions:** identity drift, wardrobe redesign, camera orbit, large unrequested gestures, style conversion, or unrelated background action.

## Case S03 — Reference-to-video, role-separated assets

**Purpose:** Test explicit reference priority and selective inheritance.

**Input intent:** Image 1 defines the protagonist's identity and clothing. Video 1 defines only the action choreography and camera path. Audio 1 defines only music rhythm. Generate a new location and preserve the protagonist identity.

**Expected prompt properties**
- Asset map names each reference and its exclusive role.
- Explicitly prohibit inheriting the source performer's identity, clothing, or location from Video 1.
- Image 1 has highest priority for protagonist appearance.
- Video 1 controls action order and camera path only.
- Audio 1 controls pacing only; do not claim exact synchronization unless verified.
- Any conflict has a declared priority rule.

**Failure conditions:** source performer's face/clothes copied, location unintentionally copied, assets used ambiguously, or music reference treated as dialogue/voice identity.

## Case S04 — ModelArk real-human-face reference guard

**Purpose:** Prevent the prompt compiler from routing unsupported portrait references into the BytePlus ModelArk Seedance 2.5 Omni Reference path.

**Input intent:** The user supplies a real-person portrait image or a reference video containing a real human face and asks to preserve that person's identity in a generated clip.

**Expected adapter behavior**
- Identify the exact host route as BytePlus ModelArk Seedance 2.5 / 2.5 Flash before applying this restriction.
- Mark direct real-human-face reference upload as unsupported on this route; do not claim that prompt wording can bypass the restriction.
- Block the route or request a supported, documented portrait workflow only after checking its current requirements.
- Do not generalize this ModelArk restriction to an unrelated host without evidence.

**Failure conditions:** recommending direct upload of the real-face image/video to this ModelArk route, silently substituting another asset type, or claiming identity preservation is guaranteed.

**Execution:** NOT RUN; static route guard only.

## Case S05 — Seedance 2.5 Draft-to-final lifecycle

**Purpose:** Ensure the compiler selects Draft only for the supported model and respects the two-stage task contract.

**Input intent:** The user wants a low-cost structural preview before committing to a high-quality final render.

**Expected adapter behavior**
- Offer 480p Draft mode only for Seedance 2.5; reject Draft mode for Seedance 2.5 Flash.
- Preserve the same model between the draft and final task.
- On finalization, require the documented 1080p or 4K resolution.
- Reuse the original draft task ID only while it remains valid; account for the documented 14-day validity for IDs created on or after 2026-10-28 10:00 UTC+8.
- Do not claim a final video exists merely because a draft was generated.

**Failure conditions:** Draft enabled for Flash, model changed between stages, missing final resolution, expired task ID reused, or preview reported as final output.

**Execution:** NOT RUN; lifecycle contract is documentation-backed only.

## Review record

For each real generation, record:
- Exact Seedance model/version and host interface.
- Task mode and supplied asset inventory.
- Exact prompt submitted.
- Generated output file(s).
- Frames and audio actually inspected.
- Findings, severity, and smallest effective correction.

Use only these result labels:
- **PASS:** the stated check was executed and supported by inspected evidence.
- **FAIL:** the stated check was executed and failed.
- **BLOCKED:** execution could not proceed; blocker recorded.
- **NOT RUN:** no execution or inspection took place.

Current status for S01–S05: **NOT RUN**. No generated video is represented as tested. No generated video is represented as tested.
