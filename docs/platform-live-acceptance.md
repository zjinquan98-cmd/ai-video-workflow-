# Live Platform Acceptance Status

Snapshot date: 2026-12-10

This document separates live account observations from repository code/CI evidence. A passing adapter test is not a live platform test.

## Meta Muse

**Account-level generation: VERIFIED for one scoped test.**

User-supplied test record:
- The weekly free allowance had reached 100%.
- A 10.000-second video generation still succeeded.
- The Additional Tokens display changed from 999M to 997M.
- A 5-second cut was also produced from the 10-second source.
- The user reported the 5-second output as 1280×720, 16:9, 24fps, H.264 + AAC.
- No purchase, top-up, subscription or cash payment was made.

Boundaries:
- The UI rounds the Additional Tokens display to millions. Exact token consumption is UNKNOWN; do not infer that this job consumed exactly 2M tokens.
- This proves Additional Tokens could be used for video generation in this account during this test only. It is not a platform-wide guarantee or a fixed per-video price.
- The actual MP4 binaries could not be retrieved by the ChatGPT runtime from the supplied Muse download URLs. The links were not proven invalid; the files simply could not be fetched here.
- The actual frames, exact trim in/out, and 10-second/5-second visual correspondence remain NOT VERIFIED in this workspace.
- Muse handoff is implemented; no public Muse Video generation API is verified.

## 即梦 / Volcengine Visual

**Live authenticated generation: NOT RUN.**

- The direct Visual SDK adapter, request validation, polling and download code have local tests.
- The enabled account/model request key and live entitlement are not verified.
- The adapter requires explicit `--allow-live-submit` authorization before any potentially billable submission.
- No live job, credit spend or paid smoke test was performed.

## LibTV

**Plugin connection and live generation: NOT CONNECTED / NOT RUN.**

- The official LibTV Agent Plugin setup route and copy-ready handoff are documented.
- This repository has not installed/authenticated the plugin or completed a successful capability/status call.
- No live job or credit spend was performed.

## Shared import and acceptance path

Implemented in software and covered by synthetic CI fixtures:
1. Compile normalized per-shot requests into platform-specific handoff bundles.
2. Import actual Muse/LibTV downloaded files by exact task ID using the manual batch importer.
3. Archive each output with media metadata and SHA-256.
4. Bind assets to the M06 timeline and source lineage.
5. Produce technical QC, source/render paired frames, dense temporal samples and offline human-review worksheets.
6. Revalidate evidence in the M07 release gate.

This pipeline is software-verified. The user's real Muse MP4 has not yet passed this workspace's visual/temporal review because the binary could not be retrieved here.

## Cost and authorization boundary

No live provider submission, credit purchase, top-up, subscription, or cash payment may occur without explicit user approval. Unknown provider cost or unsupported input controls are blockers, not defaults. Never request passwords, cookies or session tokens.

## Remaining Stage 6 acceptance

- Muse: inspect the real 10-second source and 5-second cut, verify exact edit interval and actual metadata, then import both assets into the archive.
- 即梦: perform a live authenticated smoke test only after the user confirms the enabled model and explicitly authorizes the potentially billable submission.
- LibTV: verify the official plugin is installed/authenticated and a harmless capability call succeeds before any generation.
- For each platform, download at least one real output, archive it, run technical QC and temporal/human review, and retain the evidence.
