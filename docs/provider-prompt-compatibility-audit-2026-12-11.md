# Provider Prompt Compatibility Audit — 2026-12-11

## Purpose and evidence boundary

This is a repository-level, static compatibility audit of the checked-in prompt compiler, handoff builders, request validators, and provider adapters. It is not a live account/UI capability test. No credentials were read, no provider endpoint was contacted, no generation task was submitted, and no credits were spent.

The canonical M04 prompt remains the source of truth. Platform adaptation must be a separate derived representation; it must never overwrite, silently shorten, translate, or reinterpret the canonical prompt. Every adaptation should retain the canonical request SHA-256 and record any platform-specific omission or transformation.

## Compatibility matrix

| Route | Execution mode | Prompt/reference capability evidenced in repository | Important constraints / gaps | Live status |
|---|---|---|---|---|
| Muse (Meta Muse) | Manual agent/browser handoff | `tools/muse_handoff.py` preserves the canonical prompt verbatim, records shot IDs/request hashes, references, continuity/audio context, and asks for capability/cost preflight and downloadable output evidence. | It is a handoff document, not an API adapter. Local reference paths are not proof that Muse can access them. Current UI model, duration, aspect ratio, resolution, audio controls, and cost must be rechecked in the active account UI. | One scoped account generation was recorded in `docs/platform-live-acceptance.md`; current availability and file correspondence are not established by this audit. |
| Kling consumer app (`kling`) | Manual website/app handoff | `tools/kling_handoff.py` preserves canonical prompt and declared references/continuity/audio context; operator must report visible controls and cost. | Consumer UI controls and prompt limits must be checked in the active UI. This route is not the developer API. | No new live test in this audit. |
| Kling developer API (`kling_api`) | Guarded official API adapter | Text-to-video and first-frame image-to-video; task polling and download. Adapter maps duration, resolution, native audio, SDR/HDR; first-frame bytes are Base64 encoded. | API entitlement/resource balance are separate from consumer app. Image-to-video derives aspect ratio from the first image; explicit override rejected. Omni multi-reference, voice/element management, reference videos, and video editing are not connected to the normalized adapter. Live submission requires explicit opt-in. | Local/mock coverage only; no live request. |
| 即梦 Visual (`jimeng_visual`) | Guarded official SDK/API adapter | Text-to-video and first-frame image-to-video through the official Volcengine SDK; asynchronous query/poll/download. | Current request key must be supplied from the account console. The bundle compiler currently rejects `duration_seconds`, `resolution`, and `generate_audio`; it accepts either `first_frame_path` or one `reference_assets` item of kind `first_frame`, but rejects other reference-asset kinds; prompt maximum is 800 characters. Therefore it cannot currently accept the full canonical production specification as-is when those unsupported fields are required. Live submission requires explicit opt-in. | Local fake-SDK tests only; current entitlement/model key and live generation not verified. |
| Volcengine Ark Seedance (`volcengine_ark`) | Guarded official Ark task API | Text prompt submission, asynchronous task query/poll, HTTPS video download. Supports adapter options such as ratio, duration, resolution, generate_audio, seed, and return_last_frame when supported by the selected model. | Current adapter is text-prompt-only: the bundle compiler rejects first-frame and reference assets. Do not conflate this route with the consumer 即梦 website/app or the separate 即梦 Visual SDK adapter. Live submission requires explicit opt-in. | Local/mock coverage only; no live request or model entitlement verification. |
| LibTV | Official agent-plugin handoff | Separate handoff compiler carries prompt and structured context. | Plugin installation, OAuth authorization, capability call, and real output retrieval are not verified here. It is not a direct API adapter in this repository. | Not connected / not run. |

## Required adaptation policy

1. Preserve the exact canonical prompt as immutable source material and compute its SHA-256 before adaptation.
2. Validate the normalized request against the selected route before creating a handoff or queue item.
3. Reject unsupported controls instead of silently dropping them. In particular, do not route reference-image/video requirements to a text-only adapter.
4. If a platform has a prompt-length limit, create a separate adapted prompt, record the original and adapted hashes, and include a concise change log. Do not shorten automatically unless the user has authorized the adaptation.
5. Keep camera, action chronology, identity, wardrobe, prop state, spatial blocking, lighting, and audio/synchronization constraints intact. If a route cannot express a required control, mark that shot BLOCKED or request an explicit creative compromise.
6. Distinguish consumer-app handoff from developer API. Consumer subscription, API entitlement, API resource balance, and provider-specific model access are not interchangeable.
7. Before a live submission, confirm the active model, available controls, current price/credit impact, reference accessibility, and downloadable output path in the actual account UI. Unknown cost or unknown entitlement is a stop condition.
8. After generation, inspect the downloaded media. A valid prompt, handoff, local adapter test, or successful task submission is not evidence of output quality.

## Immediate compatibility findings

- The project has a strong canonical prompt and continuity structure, and the Muse/Kling consumer handoff builders explicitly preserve the prompt.
- The normalized route compiler now loads `contracts/provider-capabilities.json` at runtime and fails closed when a requested control is explicitly unsupported. Manual routes retain canonical prompts and record unknown/UI-dependent capabilities as preflight requirements in the handoff manifest. The manifest records the capability-contract version and SHA-256, making the applied contract auditable. Whole-request SHA-256 and canonical prompt UTF-8 SHA-256 are now recorded as separate values in the bundle manifest, Muse/Kling handoff sheets, and router task records. This permits direct verification of the exact prompt string independently of other request fields. Reference asset kinds are checked against route capabilities instead of being silently discarded.
- The Kling API adapter contains a mixed ASCII/non-ASCII prompt-length guard. Its precise threshold is implemented in repository code, but this audit has not verified it against a current official provider specification; treat it as a local protective guard rather than a confirmed official quota. The direct 即梦 Visual route is materially narrower than the canonical production prompt: duration, resolution, and native-audio controls are not exposed in the current normalized bundle contract; only one first-frame reference asset is supported; other reference-asset kinds are rejected; the current prompt limit is 800 characters.
- Ark Seedance supports more generation options than the current Visual route but does not yet upload reference assets.
- Kling API supports first-frame input but not the full Omni/reference-video/voice/editing feature set in the normalized adapter.
- Muse is a manual handoff route; no public Muse Video generation API is established by this repository.

## Acceptance status

| Gate | Status |
|---|---|
| Static inspection of provider docs, prompt skill, handoff builders, request compiler, and adapters | COMPLETE |
| Route-specific capability and unsupported-input matrix | COMPLETE |
| Runtime enforcement of machine-readable capability contract | PASS — Run #921 |
| Capability contract hash/version and manual-route preflight notes in manifest | PASS — Run #921 |
| Canonical-prompt preservation policy | COMPLETE |
| Live account UI verification for current model/settings/cost | NOT RUN |
| Live provider generation | NOT RUN |
| Real generated output comparison against canonical prompt | NOT RUN |

**Conclusion:** Prompt handoff and local adapter plumbing exist, but the five routes do not have equivalent capabilities. Per-route capability declarations are consumed by the request compiler, and adaptation provenance is recorded in the manifest. Regression tests cover unsupported Ark/Kling/Jimeng inputs, Kling first-frame handling, manual-route prompt preservation, canonical prompt whitespace preservation, and preflight annotations. Historical capability-contract validation passed in Run #921 for `bca91de`. The latest full workflow validation for commit `82f20a6` passed in Run #930, including media-tool setup, import-concurrency regression, all unit/artifact tests, media synchronization integration tests, and continuity scale stress tests. This is repository/CI evidence only; it does not verify live provider availability or real generated output quality. Do not claim cross-platform prompt equivalence until live provider and real-media reviews are complete.
