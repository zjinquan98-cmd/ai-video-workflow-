# Muse Video Generation and Media Acceptance Record

**Record date:** 2026-12-10  
**Scope:** Account-level generation test, quota-pool observation, downloaded MP4 acceptance workflow.  
**Evidence class:** User-provided execution report and shared download URLs. The URLs are sensitive bearer-style links and must not be copied into public repository history.

## 1. Test result: generation and quota pool

| Check | Result | Evidence / limitation |
|---|---|---|
| Runtime type | PASS — Secure VM (standard Secure VM) | User's live environment report; not Confidential VM. |
| Subscription | No subscription | User's live account report. |
| Weekly free allowance before generation | 100% used | User's account UI report. |
| Additional Tokens before generation | 999M remaining | User stated this balance came from inviting friends; UI rounds balance to M; exact integer unavailable. |
| Generation after free allowance exhausted | PASS | User reports a real video-generation task completed. |
| Additional Tokens after generation | 997M remaining | UI rounds balance to M; approximate displayed decrease is 2M. |
| Cash purchase / top-up / subscription | None | User confirms no payment or purchase. |
| Original generated duration | 10.000 seconds | User's generation tool report. |
| Edited delivery duration | 5 seconds | User reports a 5-second edited version; exact in/out points have not been measured. |
| 5-second delivery format | NOT VERIFIED | Earlier technical values have no independently verified ffprobe artifact in this repository; measure the actual MP4 before recording codec, dimensions, frame rate, or audio details. |
| Visual content description | Morning valley with a train | User-provided description; pending frame inspection. |

**Conclusion:** This live account test establishes that the tested Muse account was able to generate a video after the weekly free allowance had reached 100%, while its displayed Additional Tokens balance changed from 999M to 997M. This is direct evidence for this account and this test only. Because the UI rounds the balance, the exact token debit is **UNKNOWN**; “about 2M” is an observation, not a price quote. Do not extrapolate a fixed cost per second or per clip.

The test used existing account balance only. No purchase, subscription, recharge, or cash payment was made.

## 2. Evidence and access boundaries

The user supplied two temporary Muse shared-download URLs in the conversation:
- 5-second edited MP4: `quota-test-2026-12-10-5s.mp4`
- 10-second original MP4: `media-generation-quota-test-2026-12-10-0-15fa29ea-610d-4138-a813-2d3d2bce735f.mp4`

The actual URLs are intentionally omitted from this repository document because anyone possessing them can access the files. The user stated that both links expire at **2026-12-12 16:53 Asia/Shanghai**.

The URLs have been received, but this record does **not** claim that the files have been downloaded, decoded, watched, or independently inspected. The Muse VM workspace paths are not paths in the ChatGPT runtime. A shared URL is not equivalent to an accessible local file.

## 3. Status ledger

| Acceptance item | Status | Required next evidence |
|---|---|---|
| Secure VM runtime | VERIFIED | Existing user live report. |
| Weekly allowance exhausted | VERIFIED | Existing user account report. |
| Additional Tokens usable for this video generation | VERIFIED for this account/test | Before/after account UI report plus successful generation. |
| Approximate balance change | OBSERVED (~2M) | Exact debit unavailable because balance display is rounded. |
| Real 10-second source generated | VERIFIED by user report | Original MP4 file and independent media probe. |
| 5-second edited deliverable exists | VERIFIED by user report | Edited MP4 file and independent media probe. |
| Actual file download in reviewer environment | NOT VERIFIED | File bytes available to the QC environment. |
| Codec/container/stream metadata | NOT VERIFIED independently | ffprobe JSON from each actual file. |
| Frame-level visual quality | NOT VERIFIED | Extracted frames and reviewer observations. |
| Motion / temporal continuity | NOT VERIFIED | Full playback of the 10-second source and 5-second edit. |
| Audio integrity and A/V sync | NOT VERIFIED | Audio stream probe, listening review, and sync check. |
| Final media acceptance | PENDING | All applicable checks below completed. |

## 4. Media QC protocol

Run these checks against both original files, without re-encoding the evidence copy.

### 4.1 File integrity and technical probe

For each file:
1. Confirm the file is non-empty and can be fully decoded.
2. Record SHA-256, byte size, container, duration, video codec/profile, pixel dimensions, pixel format, frame rate (nominal and average), frame count, audio codec, sample rate, channel count, and stream start times.
3. Confirm the 5-second edit is approximately 5 seconds and the original is approximately 10 seconds. Record measured values rather than relying on filenames or UI labels.
4. Check for truncated streams, decode errors, corrupt frames, unexpected variable frame rate, missing audio, clipping, and unintended black/silent tails.
5. Preserve the original bytes. Any normalized/transcoded review copy must be stored separately and linked to the original SHA-256.

Suggested commands:

```bash
ffprobe -v error -show_format -show_streams -count_frames -of json input.mp4 > input.ffprobe.json
ffmpeg -v error -i input.mp4 -f null -
sha256sum input.mp4
```

### 4.2 Visual review

Review the full video at normal speed, then inspect representative frames:
- Beginning, approximately 25%, midpoint, approximately 75%, and end.
- Additional frames around any apparent motion discontinuity, scene change, object deformation, flicker, or exposure jump.
- For the 5-second edit, inspect the first and last frames specifically for abrupt cut artifacts.
- For the 10-second original, inspect the complete temporal progression and whether the train, valley, background, and camera motion remain coherent.

Record:
- Subject identity and geometry stability.
- Train track/train motion plausibility, direction, speed, and contact with the scene.
- Camera motion smoothness and whether apparent motion is caused by camera movement or object movement.
- Temporal flicker, morphing, duplicated or disappearing objects, texture crawl, edge warping, and frame-to-frame instability.
- Composition, horizon stability, exposure, white balance, detail retention, compression artifacts, and unintended text/watermarks.
- Whether the scene matches the intended prompt, not merely whether it looks attractive.

### 4.3 Audio review

If an audio stream exists:
- Listen to the full original and edited files.
- Check for intelligible/appropriate ambience, abrupt starts/stops, clicks, clipping, distortion, duplicated or synthetic artifacts, and unintended speech/music.
- Measure audio/video start offsets and inspect synchronization throughout the clip.
- Confirm the 5-second edit does not leave an unnatural audio tail or cut a salient sound abruptly.

Do not mark audio PASS merely because an AAC stream exists.

### 4.4 Verdict vocabulary

Use only:
- **PASS** — required evidence exists and the criterion was actually checked.
- **FAIL** — an observed defect violates the criterion.
- **REVIEW_REQUIRED** — evidence exists but human judgment is still needed.
- **NOT_VERIFIED** — evidence is unavailable or the check was not performed.
- **NOT_APPLICABLE** — the criterion genuinely does not apply (for example, A/V sync when no audio stream exists).

A successful provider generation task is not a media QC PASS. A valid MP4 container is not a visual quality PASS. A user-reported parameter is not an independent technical probe.

## 5. No-cost and privacy constraints

- Use only the existing account balance if any further generation test is explicitly authorized.
- Do not buy tokens, start a subscription, recharge, or incur cash charges without separate explicit user approval.
- Do not repeat generation merely to inspect existing outputs.
- Treat the shared links as confidential bearer links. Do not paste them into public GitHub issues, commits, logs, or public artifacts.
- Do not request or store account passwords, browser cookies, session tokens, or other login secrets.
- Prefer downloading the two existing files before their stated expiry; do not ask the user to regenerate them.

## 6. Next execution sequence

1. Retrieve the two existing MP4s from the user-provided temporary shared links while valid, into a private review workspace.
2. Run file integrity, ffprobe, full decode, and SHA-256 checks on both.
3. Extract review frames and inspect both clips at normal speed.
4. Perform audio and synchronization checks where an audio stream exists.
5. Update the status ledger with measured values, concrete observations, and PASS/FAIL/REVIEW_REQUIRED/NOT_VERIFIED outcomes.
6. Only after review, decide whether a follow-up generation experiment is needed. No new generation is required for the current acceptance task.

**Current final status:** Muse quota-path test = **PASS** for this account/test. Media technical QC = **NOT_VERIFIED**. Visual/audio quality acceptance = **PENDING**.
