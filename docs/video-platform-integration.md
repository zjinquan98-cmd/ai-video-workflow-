# Video Platform Integration Strategy

## Purpose

This project targets three user-facing video creation platforms: Muse, Jimeng (即梦), and LibTV. The workflow must preserve one canonical production plan while using platform-specific adapters only where an authorized, documented integration exists.

This document distinguishes:
- **Official API**: documented by the platform owner and intended for programmatic use.
- **Official agent plugin**: platform-published plugin/skill that an authorized agent can install and use.
- **Manual handoff**: prompts and assets are prepared by this workflow, then the user submits them in the platform UI.
- **Third-party bridge**: an external service automates or proxies a platform. This is not an official platform API and requires separate security and terms review.

## Integration status (research snapshot: 2026-12-10)

| Platform | Verified route | Status in this repository | Important boundary |
|---|---|---|---|
| Muse Video (assumed Meta Muse app/model) | Meta's public announcement describes Muse Video as a preview and says it is coming to creators and Meta AI. Meta Model API documentation lists text/reasoning, image, transcription and segmentation models, but no video-generation endpoint. | **Manual handoff only; no official video API adapter** | Do not invent an endpoint, claim a live integration, or ask users to give account passwords to an unofficial bridge. Re-check Meta's official docs before implementing an API adapter. |
| 即梦 | Official Volcengine Ark task API exposes asynchronous submit/query; documented endpoint is `/contents/generations/tasks`. | **Initial Ark adapter implemented with local HTTP contract tests; live account/model call NOT RUN** | Product/model access, account enablement, credentials, request signing, model-specific parameters and task polling must be implemented against the exact selected model documentation. |
| LibTV | LibTV publishes an official Agent Plugin installation flow through its marketplace: add `https://github.com/liblib-ai/marketplace.git`, install `libtv@libtv`, then authorize a LibTV account in a new task. | **Official plugin route documented; not installed or authenticated by this repository** | Plugin installation is an agent-environment action, not a generic REST endpoint. The user must authorize the account. Do not claim it is connected until a real plugin call succeeds. |

## Platform references

- Meta announcement: https://ai.meta.com/blog/introducing-muse-image-and-muse-video-msl
- Meta Model API model catalog: https://dev.meta.ai/docs/models
- Meta Model API: https://dev.meta.ai/products/meta-model-api
- 即梦 / Volcengine product overview: https://docs.volcengine.com/docs/jimeng-ai/product-overview?lang=zh
- 即梦 Video 3.0 Pro interface documentation: https://docs.volcengine.com/docs/jimeng-ai/jimeng-ai-video-generation-30-pro-interface-documentation-sp?lang=zh
- Volcengine video generation task API (Ark): https://docs.volcengine.com/docs/ark/create-video-generation-task-api?lang=zh&redirect=1
- LibTV official Agent Plugin instructions: https://www.liblib.tv/plugin

## Canonical adapter contract

A platform adapter should consume a platform-neutral shot-generation request and return a normalized task record. It must not rewrite or silently truncate the canonical prompt.

Minimum normalized request fields:
- `project_id`, `shot_id`, `prompt`
- `duration_seconds`, `aspect_ratio`, `resolution`
- `generation_mode` (text-to-video, first-frame-to-video, first-and-last-frame, reference-guided)
- `reference_assets` (typed references with content hash and accessible locator)
- `audio_policy` (native audio, silent video, or separately generated audio)
- `seed` and platform-specific options when supported

Minimum normalized response fields:
- `platform`, `provider_task_id`, `status` (SUBMITTED, QUEUED, RUNNING, SUCCEEDED, FAILED, BLOCKED, UNKNOWN)
- `submitted_at`, `last_checked_at`
- `result_assets` with media type, locator, dimensions/duration when available, and SHA-256 after download
- `provider_metadata` with non-secret model/version/request identifiers
- `warnings` for unsupported options, prompt transformations, and missing evidence

## Safety and correctness requirements

1. Never store API keys, cookies, session tokens, or passwords in Git, workflow artifacts, logs, or prompts.
2. Never automate consumer account login by collecting a user's password. Prefer official APIs or official agent plugins with their own authorization flow.
3. Never label a platform as connected based only on documentation or configuration presence. Require a successful authenticated call.
4. Treat UI-only/manual generation as a manual handoff, not an automated generation test.
5. Preserve the canonical prompt and record any platform-specific adaptation as a separate derived prompt with a hash and explanation.
6. Validate actual downloaded media with ffprobe/FFmpeg and existing media QC tools. A successful task submission is not a successful media QC result.
7. Platform limits vary by model and can change. Validate duration, frame, image, aspect-ratio, and resolution constraints against the selected model's current official documentation at runtime or before release.

## Implementation sequence

1. Keep the current OpenAI-compatible text adapter for structured planning tasks only; it is not a video renderer.
2. Extend the initial Volcengine Ark adapter after selecting the exact model and confirming account access. Current implementation supports API-key auth, text prompt submission, task status normalization, HTTPS media download and redacted errors; reference-image upload, polling orchestration, retry/backoff and live smoke test remain pending.
3. Provide LibTV setup documentation and a plugin capability check for a compatible Codex/agent runtime. Do not emulate its private API.
4. For Muse, generate a clean manual handoff package (prompt, references, shot metadata, continuity constraints) until Meta publishes a supported video-generation API or an explicitly approved official integration.
5. Normalize downloaded outputs into the existing media evidence, synchronization, QC and release-gate pipeline.

## Acceptance gates

An adapter is not considered integrated until all of the following are true:
- Official or explicitly user-approved integration route is identified.
- Credentials are provided through a local secret mechanism and never committed.
- Unit tests cover request construction, validation, redaction, retry behavior and error mapping.
- A live authenticated smoke test is completed with the user's authorization.
- At least one real generated media asset is downloaded and inspected.
- The resulting media passes the repository's technical QC and evidence requirements, or is explicitly marked REVIEW_REQUIRED / NOT RUN.

Until then, platform status remains **DOCUMENTED / NOT CONNECTED**.
