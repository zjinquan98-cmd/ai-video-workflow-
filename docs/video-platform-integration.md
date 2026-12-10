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
| Meta Muse (`https://muse.ai/`; user-confirmed) | Meta's personal AI agent with a dedicated Secure VM and browser. Meta announced Muse's Japan availability on October 23, 2026 across iOS, Android, and muse.ai. Meta separately announced Muse Video as a native-audio video model preview on July 7, 2026. The current official Model API catalog does not list a public Muse Video generation endpoint. Meta Help Center says image/video generation is not yet available inside **Confidential VM**; that limitation must not be generalized to standard Secure VM. The user supplied a real account-level test on 2026-12-10: after the weekly free allowance reached 100%, a 10-second video generation still succeeded; the UI's Additional Tokens display moved from 999M to 997M, and the user also produced a 5-second cut. The UI rounds to millions, so exact token consumption is UNKNOWN. The user reported the 5-second output as 1280×720, 24fps, H.264 + AAC. | **Account-level generation using Additional Tokens VERIFIED for one 2026-12-10 test; exact token consumption UNKNOWN; current balance/availability UNKNOWN; public API NOT VERIFIED; agent handoff implemented** | This is scoped to the user's account and this one test, not a platform-wide guarantee or a fixed per-video cost. Do not infer account incapability from the API catalog. The test did not involve purchase, top-up or subscription. Never request passwords, cookies, or session tokens. |
| 即梦 | Official Volcengine Visual API uses `CVSync2AsyncSubmitTask` / `CVSync2AsyncGetResult` and the official Python SDK with AK/SK signing. The separate Ark Seedance task API uses Bearer API-key auth. | **Direct Visual SDK adapter and separate Ark adapter implemented with local tests; live account/model call NOT RUN. The 3.0 Pro product-introduction page is currently marked 下线中; the adapter no longer assumes its old request key and requires an explicit currently enabled key plus explicit paid-submit opt-in.** | Product/model access and account enablement must be confirmed. The direct adapter delegates AK/SK signing to the official SDK and implements the asynchronous task query/poll flow; model-specific parameters still require validation against the enabled product. |
| LibTV | LibTV publishes an official Agent Plugin installation flow through its marketplace: add `https://github.com/liblib-ai/marketplace.git`, install `libtv@libtv`, then authorize a LibTV account in a new task. | **Official plugin route documented; not installed or authenticated by this repository** | Plugin installation is an agent-environment action, not a generic REST endpoint. The user must authorize the account. Do not claim it is connected until a real plugin call succeeds. |

## Platform references

- Meta Muse personal agent and capabilities: https://ai.meta.com/muse/
- Meta Japan launch announcement for Muse (October 23, 2026): https://about.fb.com/ja/news/2026/10/muse-personal-ai-agent-launches-in-japan/
- Muse product site and Secure VM description: https://muse.ai/
- Meta Help Center, Confidential VM feature availability (image/video generation currently unavailable in Confidential VM): https://www.meta.com/help/superintelligence/947796291517569/
- Meta announcement introducing Muse personal agent (September 8, 2026): https://about.fb.com/news/2026/09/introducing-muse-personal-ai-agent/
- Meta Model API overview (separate developer surface): https://dev.meta.ai/docs/overview
- Meta Muse Video preview announcement (July 7, 2026; stated availability as coming soon at publication): https://ai.meta.com/blog/introducing-muse-image-muse-video-msl

- 即梦 / Volcengine product overview: https://docs.volcengine.com/docs/jimeng-ai/product-overview?lang=zh
- 即梦 Video 3.0 Pro interface documentation: https://docs.volcengine.com/docs/jimeng-ai/jimeng-ai-video-generation-30-pro-interface-documentation-sp?lang=zh
- Official Volcengine Python SDK submit example: https://github.com/volcengine/volc-sdk-python/blob/main/volcengine/example/visual/cv_sync2async_submit_task.py
- Volcengine video generation task API (Ark): https://docs.volcengine.com/docs/ark/create-video-generation-task-api?lang=zh&redirect=1
- LibTV official Agent Plugin instructions: https://www.liblib.tv/plugin

## Normalized request router

`contracts/video-generation-request.schema.json` defines the shared request envelope. `tools/video_generation_router.py` dispatches supported requests to the direct Jimeng Visual adapter or Ark Seedance adapter. Muse and LibTV produce an explicit `MANUAL_HANDOFF` record rather than a fake provider task. Unsupported options are rejected rather than silently discarded. Example command:

```bash
python -m tools.video_generation_router --request examples/video-generation-request.example.json --output runs/video-task.json
```

The router currently accepts only the Jimeng first-frame path via `first_frame_path`; generic reference assets and Ark image upload are blocked until the upload paths are implemented. The router records the request hash and normalized adapter response, but it is not yet wired into `workflow_runner.py`.

## Meta Muse copy-ready handoff compiler

The normalized M04/M05 shot requests can be compiled into one Markdown task package for the user's confirmed Meta Muse agent. This is a handoff artifact, not a Muse API adapter:

```bash
python -m tools.muse_handoff \
  --requests runs/project-001/video-generation-requests.json \
  --output runs/project-001/muse-video-handoff.md
```

The compiler accepts one Muse request object or a non-empty array of Muse requests from one project. It validates every request against the normalized request schema, rejects duplicate shot IDs and mixed projects, preserves canonical prompts and structured continuity/audio context, records a request SHA-256 per shot, and includes reference-asset locators. It does not upload files: Muse must confirm whether each reference is accessible and ask the user to upload it if not.

The handoff instructs Muse to check the active VM type and account-level video-generation availability before acting. It distinguishes Confidential VM from standard Secure VM, requires explicit user approval before any credit-consuming action, and requires real submission/download evidence. The compiler itself does not access Muse, submit generation, spend credits, or establish that Muse Video is enabled.

## LibTV Agent Plugin copy-ready handoff compiler

Compile the normalized M04/M05 per-shot requests into a LibTV-specific execution package:

```bash
python -m tools.libtv_handoff \\
  --requests runs/project-001/video-generation-requests.json \\
  --output runs/project-001/libtv-video-handoff.md
```

The compiler accepts one LibTV request or a non-empty array for one project. It validates each request against the normalized schema, rejects mixed platforms/projects and duplicate shots, preserves canonical prompts verbatim, includes per-shot request SHA-256 values, reference locators, continuity/audio context, and completion evidence requirements. It does not install or invoke the plugin, access LibTV, upload assets, submit jobs, or spend credits.

The handoff requires the authorized agent runtime to verify that the official `libtv@libtv` plugin is installed and enabled, that its own OAuth authorization reports the intended account connected, and that a harmless capability/status operation succeeds. It then requires model-specific control/asset/output capability discovery and a per-shot credit estimate. Missing plugin, failed authorization, unsupported controls, inaccessible references, or unknown cost must be reported as blockers rather than guessed. Explicit user approval is required before any credit-consuming submission. The package never requests passwords, cookies, tokens, or undocumented private endpoints.

## Unified multi-platform handoff bundle

For a mixed-platform M04/M05 request list, compile all per-shot outputs in one command:

```bash
python -m tools.platform_handoff_bundle \\
  --requests runs/project-001/video-generation-requests.json \\
  --output-dir runs/project-001/platform-handoff
```

The compiler validates every normalized request, enforces one project and unique project/shot IDs, then splits the list into `muse-handoff.md`, `libtv-handoff.md`, and/or `direct-provider-requests.json` as applicable. `handoff-manifest.json` records per-platform counts, per-request SHA-256 values, output hashes/byte sizes, and explicitly records that no provider submission or credit spend occurred. The output directory must not already exist; artifacts are staged and renamed into place only after successful compilation. Direct-provider requests are prepared only; they are not submitted. Paid 即梦/Ark submission still requires the separate explicit worker command and live-submit opt-in.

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

## Batch import of actual Muse/LibTV video results

After the user downloads generated files from Muse or LibTV, map each file to its exact queue task ID in a manifest. Put the files under one local media directory, then run:

```bash
python -m tools.video_task_worker complete-manual-batch \
  --queue runs/project-001/video-queue.json \
  --manifest examples/manual-media-import-manifest.example.json \
  --media-root runs/project-001/incoming-videos \
  --archive-root runs/archive
```

The manifest contract is `contracts/manual-media-import-manifest.schema.json`. It supports both the legacy single-file entry (`task_id` plus `video_file`) and a multi-asset entry (`task_id` plus an ordered `assets` array). The multi-asset form is intended for a generated source plus edited derivatives from the same shot. Example:

```json
{
  "schema_version": "1.0.0",
  "entries": [{
    "task_id": "project-001::shot-001",
    "assets": [
      {"video_file": "shot-001-source-10s.mp4", "asset_id": "source", "asset_version": "1", "asset_role": "source"},
      {"video_file": "shot-001-cut-5s.mp4", "asset_id": "cut-5s", "asset_version": "1", "asset_role": "derivative", "parent_asset_id": "source"}
    ]
  }]
}
```

The importer preflights the complete mapping before archiving: every task must exist and be a Muse/LibTV `MANUAL_HANDOFF`, task IDs and files must be unique, paths must remain under the media root without symlinks, every multi-asset entry must contain exactly one first-position source, and each derivative must reference an earlier or already archived parent. The source and derivative receive separate asset IDs, manifests and SHA-256 values; the derivative manifest records the parent's SHA-256. Existing matching assets can be reused on retry, but conflicting bytes or metadata block the import.

The generation task is marked `SUCCEEDED` once all its assets are archived. Request metadata acceptance is evaluated against the source asset only; derivative/render assets are explicitly `NOT RUN` for that generation-task acceptance and must be evaluated against their actual edit timeline and media QC. A runtime failure on one task does not discard prior successful imports; the command reports `PARTIAL` and exits nonzero if any item fails. Queue `SUCCEEDED` does not mean the derivative passed visual/narrative review or the final M07 release gate. This import path makes no provider API calls and creates no provider task IDs.

## Queue concurrency and paid-dispatch safety

Queue state transitions use an exclusive sibling lock file and an expected-state check when claiming a PENDING task as SUBMITTING. Concurrent workers cannot both claim the same shot. Lock acquisition fails closed rather than waiting or silently breaking an existing lock. If a process crashes and leaves a `.lock` file, inspect the queue state and provider console first; remove the stale lock only after reconciling whether a provider task was created. Never retry an ambiguous submission.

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
2. Use `adapters/jimeng_visual.py` for the direct 即梦 Visual API route (official SDK AK/SK signing; text-to-video and first-frame image input) and `adapters/volcengine_video.py` for the separate Ark Seedance route (Bearer API key). Both have local fixtures; neither has been live-authenticated. Confirm the enabled `req_key` / model entitlement before a paid smoke test.
3. Provide LibTV setup documentation and a plugin capability check for a compatible Codex/agent runtime. Do not emulate its private API.
4. For Meta Muse, generate a structured agent-handoff package (canonical prompt, references, shot metadata, continuity constraints, expected output location, and verification checklist). The user has confirmed this exact product. Ask the user's Muse agent to inspect whether video generation is enabled in that account and whether the active environment is standard Secure VM or Confidential VM before attempting a shot. Meta's July 2026 announcement previews Muse Video with native audio but does not publish an external generation API. Meta Help Center explicitly lists image/video generation as unavailable in Confidential VM; do not extrapolate that limitation to standard Secure VM. Keep agent/UI execution distinct from API submission: do not claim a task was submitted or completed until the user supplies an actual result or an authorized tool reports it. Implement a direct adapter only after official API schema, entitlement, and media retrieval are verified.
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


## Per-shot task queue and retry safety

`tools/video_task_queue.py` is a persistent JSON state ledger for one or more shot requests. It is intentionally separate from provider submission: creating or inspecting a queue never makes a network request or incurs generation cost.

Create a queue from a JSON array of normalized requests:

```bash
python -m tools.video_task_queue create \
  --requests examples/video-generation-requests.example.json \
  --queue runs/project-001/video-queue.json \
  --max-attempts 2
python -m tools.video_task_queue show --queue runs/project-001/video-queue.json
```

Task states are explicit: `PENDING -> SUBMITTING -> SUBMITTED -> RUNNING -> SUCCEEDED`, with `MANUAL_HANDOFF` for Muse/LibTV and `FAILED` for errors. A task cannot become `SUBMITTED` without a provider task ID, or `SUCCEEDED` without a result path. Muse/LibTV handoff is not provider submission.

Retry policy is deliberately conservative. Only a failure positively known to have occurred before provider submission may be marked retryable. Retrying requires the explicit `--confirm-no-provider-task` flag and is bounded by `max_attempts`. A timeout or connection loss after a submission may have reached the provider is ambiguous and must not be blindly retried, because that can create duplicate paid generations.

The queue is a persistent state ledger, not a continuously running background service. The explicit `tools/video_task_worker.py` CLI can dispatch one queued task, poll an existing 即梦/Ark provider task, download and archive a completed result, and complete a Muse/LibTV manual handoff from an actual local video file. Queue creation/show/retry operations themselves do not submit jobs. All live paid submissions remain opt-in and per-task.


## Generated media archive

After a platform returns a real downloadable video, save it locally and archive the original bytes before analysis:

```bash
python -m tools.media_archive \
  --video runs/downloads/shot-001.mp4 \
  --archive-root runs/media-archive \
  --project-id project-001 \
  --shot-id shot-001 \
  --platform muse
```

The archive keeps the source media unchanged (no re-encoding), probes its actual streams with ffprobe, calculates SHA-256 while copying, and writes `media-manifest.json` with platform/task provenance, byte size, hash, and stream metadata. It rejects unsafe identifiers, symlink sources, unsupported extensions, empty/oversized files, and overwrites. The archive is local evidence; it does not prove that a provider generated the file unless the source and provider task provenance are genuine.

Only after the archived media exists should the queue task be marked `SUCCEEDED`, using the actual video file path as `--result-path`. The queue now checks that this path resolves to an existing regular file. Then run the existing frame sampler, technical QC, visual review, A/V sync checks, and release gate against that same archived asset.


## Guarded queue dispatch worker

The queue worker dispatches one shot at a time and persists the dispatch record path:

```bash
# Muse and LibTV: prepare the handoff package; no video provider API call.
python -m tools.video_task_worker dispatch \
  --queue runs/project-001/video-queue.json \
  --task-id project-001::shot-001 \
  --output-dir runs/project-001/dispatch

# 即梦 / Ark: paid provider submission is blocked unless explicitly opted in.
python -m tools.video_task_worker dispatch \
  --queue runs/project-001/video-queue.json \
  --task-id project-001::shot-002 \
  --output-dir runs/project-001/dispatch \
  --allow-live-submit
```

The worker never enables live submission by default. Muse/LibTV dispatch moves the queue item to `MANUAL_HANDOFF`; direct providers move it to `SUBMITTED` only when the adapter returns a real provider task ID. A transport exception after a possible submission is marked non-retryable for manual reconciliation to prevent duplicate paid jobs. Polling and media retrieval are supported by the separate `poll` command for existing 即梦/Ark tasks; `SUBMITTED` is not `SUCCEEDED`. Muse/LibTV remain manual handoffs and must be completed with `complete-manual` after the actual result file is downloaded.


Poll a submitted direct-provider task and archive the returned media when it is ready:

```bash
python -m tools.video_task_worker poll \
  --queue runs/project-001/video-queue.json \
  --task-id project-001::shot-002 \
  --download-dir runs/project-001/downloads \
  --archive-root runs/media-archive
```

Polling queries an existing provider task; it does not submit a new generation. On provider success, the worker downloads the HTTPS media URL, archives the original file, probes its streams, computes SHA-256, and only then marks the queue item `SUCCEEDED`. A queued/running provider task remains non-terminal. Muse/LibTV remain external-agent handoffs and are completed by attaching the actual resulting file path through the queue's explicit transition command.


## M04-to-queue compilation (continuity-preserving)

M04 now declares one additional artifact type, `video_generation_requests`, using `contracts/video-generation-manifest.schema.json`. Each shot must carry a canonical prompt and explicit character identity/state, wardrobe/accessories, prop ownership/state, spatial blocking, camera/lens/movement, lighting/exposure, audio/synchronization, and continuity constraints. The manifest is not an unstructured prompt list: its schema rejects missing fields and unknown keys.

After the M04 module has actually executed and written its output envelope and artifact payload, compile it into the queue's normalized request array:

```bash
python -m tools.shot_request_builder \\
  --m04-envelope runs/<workflow>/<m04-task>/module-envelope.json \\
  --m05-envelope runs/<workflow>/<m05-task>/module-envelope.json \\
  --output runs/<workflow>/video-generation-requests.json

python -m tools.video_task_queue create \\
  --requests runs/<workflow>/video-generation-requests.json \\
  --queue runs/<workflow>/video-queue.json
```

The compiler requires both M04 and M05 `PASS` envelopes, exactly one declared visual manifest and one M05 `shot_audio_context` artifact, payloads contained within their respective task output directories, and matching artifact SHA-256 values. It validates every shot and all eight visual continuity fields, requires the M05 shot-ID set to match exactly, merges approved per-shot sound/synchronization notes and cue IDs, adds the combined contract to the provider-facing prompt, and retains the structured context in the request record. This compilation is local-only: it does not submit paid jobs. The queue worker still requires explicit live-submit authorization for direct 即梦/Ark API calls. The workflow runner can optionally chain this local-only builder with `--build-video-queue`; it still does not dispatch provider jobs. Provider dispatch remains a separate explicit worker command.


The M04-to-M05 catalog handoff now passes the exact `video_generation_requests` shot set into M05. M05 must return a matching `shot_audio_context` artifact; missing or extra shot IDs block queue creation.

The workflow runner can perform this local-only queue stage after the configured M01–M07 module sequence:

```bash
python -m tools.workflow_runner \\
  --plan examples/full-production-workflow-plan.example.json \\
  --adapter-command examples/openai-compatible-adapter-command.example.json \\
  --output-root runs/project-001 \\
  --build-video-queue
```

When M04 and M05 have both returned PASS, the runner writes `video-generation-requests.json`, `video-queue.json`, and `video-queue-build-report.json` under the workflow output root. If either producer is blocked or the manifest/audio shot sets disagree, the sidecar report is BLOCKED and no provider job is submitted. This flag never enables paid generation; direct provider dispatch still needs the separate worker opt-in.




## M07 shot-linked visual evidence and release gate

After M06 has produced the final edit timeline and the actual rendered video exists, every video clip in the timeline must carry the authoritative M04 `shot_id`. Generate a review plan with three points per clip (near start, midpoint, near end):

```bash
python -m tools.frame_sample_plan_builder \
  --timeline runs/project-001/edit-timeline.json \
  --video-asset-id final-video-001 \
  --output runs/project-001/frame-sample-plan.json

python -m tools.media_frame_sampler \
  --video runs/project-001/rendered-video.mp4 \
  --plan runs/project-001/frame-sample-plan.json \
  --output-dir runs/project-001/frame-evidence
```

M07's release gate now requires every ordered shot to have extracted `shot_start`, `shot_midpoint`, and `shot_end` evidence, plus a hash-verified `shot-acceptance.json` under the project archive directory. Missing shot frames or reports prevent release PASS. A reviewer must still assess the actual extracted images; frame extraction and hashes do not perform visual recognition.

The final gate command includes:

```bash
python -m tools.release_gate \
  --video runs/project-001/rendered-video.mp4 \
  --continuity-sequence runs/project-001/cross-shot-continuity-sequence.json \
  --frame-manifest runs/project-001/frame-evidence/frame-evidence-manifest.json \
  --edit-timeline path/to/edit-timeline.json \
  --frame-sample-plan path/to/frame-sample-plan.json \
  --visual-review-report runs/project-001/visual-review-report.json \
  --visual-review-input path/to/visual-review-input.json \
  --media-sync-report runs/project-001/media-sync-report.json \
  --technical-qc-report runs/project-001/media-technical-qc-report.json \
  --shot-acceptance-dir runs/media-archive/PROJECT_ID \
  --output runs/project-001/release-gate-report.json
```

## Manual Muse/LibTV result completion

After you have generated and downloaded the actual video in Muse or LibTV, close the manual handoff through the worker rather than editing queue JSON by hand:

```bash
python -m tools.video_task_worker complete-manual \\
  --queue runs/project-001/video-queue.json \\
  --task-id project-001::shot-001 \\
  --video runs/downloads/muse-shot-001.mp4 \\
  --archive-root runs/media-archive
```

This command accepts only a queue item already in `MANUAL_HANDOFF` for Muse or LibTV. It probes the supplied file with ffprobe, archives the original bytes without re-encoding, computes SHA-256, writes the media manifest, and only then marks the queue item `SUCCEEDED`. It does not invent a provider task ID or make an API call. If the file is not a valid probeable video or the archive step fails, the queue item remains in manual handoff for reconciliation.


## Jimeng model lifecycle and paid-submit safety

No default request key is assumed. The official 3.0 Pro product-introduction page is marked 下线中 as checked on 2026-12-10. Set the exact currently enabled request key from the user's Volcengine console; local configuration checks do not verify entitlement. Paid submission requires explicit opt-in at both the adapter and router/worker boundaries.


## Direct provider submission guard

Both direct 即梦 Visual and Ark adapter `submit` commands require `--allow-live-submit`. The normalized router also defaults to refusing direct provider submission, and the queue worker requires its own `--allow-live-submit` option before it passes authorization to the router. Adapter-level guards remain in place as defense in depth. These flags authorize a potentially billable submission; they do not verify account entitlement, model lifecycle, or price. Verify those in the provider console first. Status polling and media downloads do not require the paid-submit flag.


## Muse live-access triage update (2026-12-10)

This section records a research update and separates official product facts from account-level or community observations.

### Verified official behavior

- Muse provides a browser inside the Muse chat that both the user and agent can control. The official help page documents website tasks, browser observation, taking control, stopping a task, and approval prompts for important actions: https://www.meta.com/help/superintelligence/2124746764949121/
- Muse's general availability and feature availability are not identical: Meta says Muse and its website are not available everywhere and some features may be unavailable in a user's area: https://www.meta.com/help/superintelligence/2188553592054114/
- Meta's token help page says additional tokens are usable only for eligible Muse AI features; it does not enumerate every feature or explicitly guarantee video eligibility. The help page lists purchased and promotional Muse tokens as non-expiring, while the Muse Supplemental Terms reserve the possibility that promotional credits expire when an expiry period is stated in the account or applicable terms. Neither source explicitly classifies referral rewards: https://www.meta.com/help/subscriptions/28153473374286914/ and https://storage.googleapis.com/transparency_hub_documents/6abc011e56e47901b7f1b5db/supplemental_terms_of_service/1795222841.pdf
- Image and video generation are explicitly listed as unavailable inside Confidential VM. This limitation must not be generalized to standard Secure VM: https://www.meta.com/help/superintelligence/947796291517569/

### Non-official evidence; do not treat as a guarantee

- A December 2026 user report describes video generation continuing after the weekly free allowance reached 100%, with the Additional Tokens balance decreasing; the author reports approximately 2.2 million tokens per generated clip. This is one user's observation, not a Meta-published rate card or a guaranteed per-video price: https://note.com/hachi_ainote/n/n1951d61da305
- A separate user report says referral rewards appeared in Additional Tokens, separately from the weekly allowance, and displayed no expiry. This is an account-screen observation, not an official statement that every referral balance is eligible for every feature: https://note.com/yami2ki/n/ndd34e051e203
- A third-party issue report documents a 403 `video_not_available` region error in one Muse media-generation environment. This is not an official Meta incident report and does not establish the current availability of any particular account: https://fix.mimxo.com/fix/54

### Diagnostic decision tree

1. Confirm the active VM is standard Secure VM, not Confidential VM.
2. Ask Muse to inspect the actual video-generation control/skill in the current account and report the exact error text if unavailable.
3. Distinguish an explicit region/feature error (for example, `video_not_available` / HTTP 403) from a quota/rate-limit response (for example, HTTP 429). Do not label a region block as exhausted credits, or a quota block as regional unavailability.
4. Inspect the Additional Tokens balance before and after any explicitly authorized single test. Record the exact delta shown by the account UI; do not infer a fixed cost from community reports.
5. A generation test may use only existing account credits when the user has authorized that use. Never subscribe, purchase additional tokens, or incur cash charges without separate explicit approval.
6. Preserve the real UI/task evidence and downloaded media. A successful preflight is not a submitted job; a submitted job is not a downloaded MP4; a downloaded MP4 is not yet a QC PASS.

### Current project status

- Muse Secure VM/browser capability: OFFICIALLY DOCUMENTED.
- Historical user-account MP4 generation (2026-12-08): VERIFIED by the user's account report.
- Current video feature availability in this account: NOT VERIFIED.
- Referral Additional Tokens eligibility for video: SUPPORTED BY LIMITED COMMUNITY OBSERVATION, NOT OFFICIALLY CONFIRMED.
- Public Muse Video generation API: NOT VERIFIED.
- ChatGPT-side direct access to the user's Muse browser/VM: NOT AVAILABLE in this runtime.

## Platform capability preflight in bundle compilation

The unified handoff compiler now rejects known unsupported direct-provider fields before writing any bundle artifacts:

- **Jimeng Visual:** rejects `duration_seconds`, `resolution`, and `generate_audio` because the current adapter does not expose those controls; rejects `reference_assets` because only `first_frame_path` is currently wired; rejects prompts longer than the adapter's current 800-character limit.
- **Volcengine Ark:** rejects `first_frame_path` and `reference_assets` because reference-asset upload is not implemented in the current adapter.
- **Muse / LibTV:** remain instruction-only handoffs; their declared prompt, continuity context, audio cue IDs, and reference locators are retained in the handoff document.

This is a fail-closed compatibility check, not a live provider capability query. It does not prove current account entitlement, model availability, pricing, or asset accessibility. The router retains its own defensive checks at dispatch time. No provider call or credit use occurs during bundle compilation.

