# Production Acceptance Runbook

This runbook separates repository/CI verification from real-device, live-provider, and production-media acceptance. A successful CI run is never evidence that a live provider generated a video or that a real Android browser passed.

## 1. Acceptance states

Use only these states:
- PASS: the named test was executed and its evidence was inspected.
- FAIL: the test was executed and a required condition failed.
- BLOCKED: execution was attempted but a prerequisite or safety check prevented it.
- NOT RUN: no execution evidence exists.
- REVIEW REQUIRED: technical checks passed but a qualified human decision is still required.

Never convert NOT RUN to PASS based on source inspection, unit tests, mock endpoints, screenshots of source code, or assumptions.

## 2. Safety and privacy preflight

Before any live provider request:
1. Confirm the exact provider, account, workspace, model/product name, endpoint, and current entitlement in that provider's own console.
2. Confirm current pricing, credit balance, expected cost, output retention, and data handling for uploaded prompts and reference media.
3. Use a dedicated least-privilege API key where supported. Store secrets only in local environment variables or the approved secret store; never commit keys, cookies, session tokens, or .env files.
4. Confirm that the selected model supports the requested task, including image input for visual review.
5. Review every reference image/video for consent, rights, personal data, and confidential content.
6. Keep paid submission disabled until the operator explicitly approves the exact request and cost.
7. Record provider response IDs and usage metadata, but never record secret values.

If any item is unknown, stop and mark the live test BLOCKED or NOT RUN.

## 3. Android visual-review worksheet acceptance

Run the 12 cases in android-visual-review-manual-acceptance.md on a real Android device and the actual browser intended for use.

Record device manufacturer/model and Android version; browser name and exact version; worksheet build identifier and viewport dimensions; result, observation, and evidence filename for each MOB-01 through MOB-12 case; and overall result/tester/date.

Test the actual generated offline worksheet, not a source preview. Exercise file import/export using real device storage and the browser's download/file-picker flows. Do not mark any case PASS unless it was performed on the device. A failed case blocks mobile acceptance; an unexecuted case remains NOT RUN.

## 4. Live vision-model smoke test

This test is optional and incurs provider data-transfer/privacy and potentially billing consequences.

1. Build a small review packet from a non-sensitive, rights-cleared sample with no more than 2 frames.
2. Verify the packet and frame hashes locally; inspect the exact images and continuity context that would be transmitted.
3. Run the adapter check-config mode first. This validates local configuration only; it does not prove entitlement, model capability, or connectivity.
4. Confirm that the configured endpoint is trusted and the selected model accepts image input.
5. Obtain explicit operator approval for this exact live request, the images to be uploaded, and any expected cost.
6. Only then invoke the documented submit flow. Do not put credentials on the command line or in logs.
7. Preserve the provider response metadata and candidate output. Inspect whether every cited sample ID exists in the packet and whether each observation is actually supported by the image.
8. Complete all human dispositions and all required per-frame category assessments using the existing human-confirmation compiler. AI output must never fill human decisions or release statuses.
9. Run the visual-review validator and the M07 release gate against the original reviewer-authored input and verified frame manifest.

A successful API response proves only that a request was accepted and returned a response. It does not prove visual correctness, human approval, or release readiness.

## 5. Real generated-video pilot

Use one short, low-risk pilot shot before attempting a multi-shot production.

For each platform, record platform and exact product/model name shown in the account UI; account entitlement and region availability checked at test time; prompt package hash and reference asset hashes; operator approval and estimated/actual credit usage; submission timestamp and provider task/job ID; final output file, dimensions, frame rate, duration, aspect ratio, and audio-stream metadata; download/retrieval evidence and provider-side warnings; per-shot acceptance report, extracted start/midpoint/end frames, and human review outcome.

Do not treat a handoff bundle, plugin installation guide, API adapter, or local mock as a live integration. For manual-handoff platforms, the operator must perform the handoff in the provider UI and return the actual output and task evidence.

### Platform-specific gates

- 即梦 / Volcengine: confirm the exact currently active product and request key in the account console. Do not assume a retired or preview product remains available. Keep paid submission opt-in disabled until the operator authorizes the exact request.
- Ark / Seedance: confirm current model entitlement, endpoint compatibility, image/video reference support, regional availability, pricing, and task retrieval behavior before live submission.
- Muse: treat Muse Video generation as unavailable until the user's account UI exposes the actual generation capability and a real test output is obtained. General Muse availability or a handoff page is not evidence of video-generation access.
- LibTV: confirm the official Agent Plugin is installed and OAuth-authorized in the intended agent runtime, then verify an actual task submission and downloadable output. A copy-ready handoff package is not a connected plugin.

## 6. Final release decision

A production pilot may be marked PASS only when all required per-shot media acceptance reports, start/midpoint/end frame evidence, complete human visual-review input, validator report, and M07 provenance checks are present and consistent.

Any missing provider evidence, missing frame, hash mismatch, incomplete human assessment, or NOT RUN mandatory check prevents a final PASS. Keep the project at REVIEW REQUIRED, BLOCKED, or NOT RUN as appropriate.

## 7. Evidence folder convention

Keep evidence under the project's archive and follow the repository's existing archive contracts. Do not commit generated customer media, private reference assets, API responses containing personal data, or provider secrets to the public repository. Commit only sanitized test reports and documentation when appropriate.