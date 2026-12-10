# Muse Account Capability Evidence and Recovery Plan

**Evidence snapshot:** 2026-12-10 16:29 CST  
**Scope:** read-only account/environment preflight supplied by the user. No video was generated, no credits were purchased, no task was submitted, and no account settings were changed.

## Verified historical capability

- The active environment was reported as **Secure VM** (formerly Standard VM), not Confidential VM.
- The account had successfully generated multiple videos on 2026-12-08 while not subscribed.
- The report verified real MP4 media in the working `imagine_media` directory (13 MP4 files were present at inspection time). This confirms that the account had previously received downloadable video outputs; the report does not establish that all 13 files came from the same generation session.
- Sampled output metadata included MP4 container, H.264 video, AAC audio, 1280×720, and 24 fps.
- Text-to-video was previously used successfully. A requested 16:9 output was observed as 1280×720.
- The report also verified that the current conversation environment exposed a video-generation tool at the time of that inspection. This repository does not itself have access to that tool or the user's Secure VM.

## Current state and unknowns

- Weekly free allowance: **100% used** at the time of inspection.
- Reported reset: **Dec 15, 2026 at 12:53 AM CST**. Treat this as the account UI's reported reset, not a guarantee that the quota has since reset.
- Additional tokens: **999M remaining / 0% used** was displayed.
- **Unknown:** whether Additional tokens are eligible to pay for Muse Video generation. Do not treat a general token balance as video credits without explicit UI evidence.
- **Unknown:** whether a new generation would be accepted at the time of the report.
- **Unknown:** exact per-video cost, whether the account has a no-cost video preflight, and whether a task can be prepared without consuming quota.
- Public API status is separate: no public Muse Video generation endpoint is verified in this repository. This does not negate the observed consumer-agent generation history.

## Recovery procedure (no spend unless explicitly approved)

1. Reopen the same Muse account and confirm the active environment is still Secure VM.
2. Inspect the account's video-generation panel and record the exact model/feature name.
3. Record the weekly free allowance, remaining amount, and reset date/time/timezone.
4. Inspect Additional tokens separately. Only mark them video-eligible if the account UI or official account documentation explicitly says video generation can consume them.
5. Check whether the interface shows an estimated cost for one video before submission. Do not click Generate to discover the price.
6. If the weekly allowance is exhausted and Additional tokens are not explicitly video-eligible, classify the account as **BLOCKED_FOR_QUOTA** and wait for the displayed reset. Do not purchase tokens or change plans automatically.
7. Once a usable quota pool and exact cost are visible, present the estimate to the user and obtain approval for that specific generation before submitting.
8. After an approved generation, preserve the original MP4, capture its task/result evidence, inspect metadata, and run the existing media archive, frame evidence, technical QC, human visual review, and M07 release gate.

## Evidence labels

- **VERIFIED:** historical video generation succeeded on 2026-12-08; downloadable MP4 output existed.
- **VERIFIED:** Secure VM was reported at the 2026-12-10 16:29 CST inspection.
- **VERIFIED:** weekly free allowance displayed 100% used; Additional tokens displayed 999M remaining.
- **UNKNOWN:** Additional tokens can be used for video generation.
- **UNKNOWN:** current generation can be submitted without consuming credits.
- **NOT RUN:** new video generation after the read-only preflight.
- **NOT RUN:** live public API submission/retrieval.

This evidence records account observations, not a guarantee of present-day service availability.
