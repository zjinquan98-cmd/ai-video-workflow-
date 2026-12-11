# M04 Route-Specific Prompt Compiler

## Purpose and evidence boundary

`tools.m04_prompt_compiler` converts the validated M04 package, timed shot instructions, generation constraints, and compatibility report into provider-structured prompt text. It preserves the canonical shot prompt and composes it with validated narrative intent, action phases, camera timing, start/end states, and shot-applicable hard constraints.

The compiler currently has two deterministic text-layout profiles:

- **Kling 4.0**: subject/scene/event first, then shot action, time segments, camera, visual style, and continuity constraints. This follows the official Kling 4.0 prompt guidance.
- **Seedance 2.5**: asset mapping (when supplied), creative summary, shot/timeline, action progression, camera, and continuity. This follows the official Seedance 2.5 prompt guide.

Official references:
- Kling 4.0 Video User Manual: https://kling.ai/document-api/api/usage-guide/kling-4-0
- Kling 4.0 Video Prompt Guide: https://kling.ai/document-api/api/usage-guide/kling-4-0-prompt-guide
- BytePlus ModelArk Seedance 2.5 Prompt Guide: https://docs.byteplus.com/en/docs/modelark/seedance-2-5-prompt-guide

This is a **prompt text compiler**, not an API request adapter. It does not create provider JSON, upload references, call a model, or inspect generated media. Provider-specific request serialization and live generation remain NOT IMPLEMENTED / NOT RUN.

## Route lock

The current profiles require an exact, verified model version and an identified interface:

- Kling profile: provider identifies Kling, model ID/version identifies Kling 4.0, interface is `consumer_app` or `developer_api`.
- Seedance profile: model ID/version identifies Seedance 2.5. The developer API profile is restricted to BytePlus ModelArk; the consumer profile requires an identified Dreamina/ByteDance host.

Other models, Flash variants, unknown interfaces, and unrecognized hosts fail closed. They are not silently treated as the closest supported profile.

## Reference assets

A package's `reference_asset_ids` are internal IDs, not provider-facing reference tokens. When a shot uses references, supply `--asset-role-map` JSON keyed by each internal asset ID. Each entry must explicitly provide:

- `provider_reference_token`: exact token visible/assigned in the target interface.
- `role`: the intended reference role.
- `use`: exactly what to inherit from that reference.
- `exclude` (optional): what must not be inherited.

No token, role, or reference purpose is inferred from an ID. The compiler blocks if a referenced asset has no complete mapping. For Kling consumer UI, use the actual upload-order token shown by the UI; for Kling API, use the custom ID used in the request; for Seedance, use the exact asset token/numbering supported by the selected host.

## Audio event handoff

Timed-shot instructions may reference audio events by stable IDs in `audio_event_refs`. These IDs are not descriptive audio instructions. If any are present, pass an `--audio-event-map` JSON object keyed by the exact IDs. Each mapped event requires `kind`, `timing`, and `description`; optional fields are `speaker_id`, `dialogue_text`, `spatial_position`, and `mix_notes`. Missing mappings or incomplete required fields block compilation. This prevents the compiler from inventing dialogue, sound effects, or synchronization.

Example:

```json
{
  "dialogue-01": {
    "kind": "dialogue",
    "timing": "2.0–3.5 seconds",
    "description": "Quiet spoken line synchronized to the character's mouth movement",
    "speaker_id": "character-01",
    "dialogue_text": "我回来了。",
    "spatial_position": "foreground, camera-left",
    "mix_notes": "Keep dialogue intelligible; duck room tone slightly."
  }
}
```

Audio text is preserved as a prompt instruction only. It is not a voice-generation call or a verified lip-sync result.

## Usage

```bash
python -m tools.m04_prompt_compiler \
  --prompt-package artifacts/video-prompt-package.json \
  --timed-instructions artifacts/timed-shot-instruction.json \
  --generation-constraints artifacts/generation-constraints.json \
  --compatibility-report artifacts/model-compatibility-report.json \
  --asset-role-map artifacts/asset-role-map.json \
  --output build/compiled-video-prompt-package.json
```

Omit `--asset-role-map` only when no shot contains reference asset IDs. Omit `--audio-event-map` only when no timed shot references audio events.

The output retains the canonical prompt, adds a provider_prompt and exact Unicode code-point count to every shot, updates adapter_version, and records compiler profile/version plus `provider_submission=NOT_RUN` and `media_acceptance=NOT_RUN`.

## What is not claimed

A successful compile proves that M04 inputs passed the repository's cross-artifact checks and were formatted using the selected static profile. It does not prove the provider accepts every instruction, that the selected UI exposes all settings, or that the generated result preserves identity, action, camera, sound, or continuity.


## Kling 4.0 API task manifest (draft only)

`tools.m04_task_manifest.build_kling_task_manifest` converts one compiled shot into a reviewable Kling 4.0 developer-API request manifest. The first supported task modes are text-to-video and first-frame image-to-video. It requires a matching, verified `developer_api` route and a verified `SUPPORTED` capability record for that exact mode. Duration and resolution must be selected explicitly; optional dynamic range and text-to-video aspect ratio are validated against the current official API documentation. Image-to-video rejects `aspect_ratio` because that endpoint derives output aspect ratio from its first image.

The manifest is not a submission client. It contains no credential, performs no upload or network request, spends no credits, and records `NOT_SUBMITTED`, `NOT_CONFIGURED`, and `NOT_RUN`. Image-to-video requires a provider-accessible HTTPS first-frame URL; the upload workflow is a separate, not-yet-implemented stage. Omni reference, editing, extension, Seedance API payloads, and consumer-app UI automation remain out of scope and fail closed.

Official task references: https://kling.ai/document-api/api/video/4-0/text-to-video and https://kling.ai/document-api/api/usage-guide/kling-4-0.


## Kling 4.0 Omni manifest (draft only)

`tools.m04_omni_manifest.build_kling_omni_manifest` creates a reviewable `/omni-video/kling-4.0` payload draft. It requires a verified `reference_to_video` capability and an explicit mapping from each internal asset reference to a provider reference ID, input type, role, purpose, and already-hosted URL or provider Element/voice ID. The builder adds each `@provider_id` role instruction to the prompt and rejects duplicate IDs, missing roles, unsupported types, missing media metadata, and documented per-type/count/duration limits.

The manifest does not upload media or verify caller-supplied metadata against remote bytes. URLs and Element/voice IDs must already be provider-accessible. Image/video metadata must be independently measured before it is supplied. The result remains `NOT_SUBMITTED`, `asset_upload_status=NOT_RUN`, and `media_acceptance_status=NOT_RUN`. Background music and sound effects are not uploadable Omni audio inputs; only voice profiles are accepted as audio-related reference assets.

Official references: https://kling.ai/document-api/api/video/4-0 and https://kling.ai/document-api/api/usage-guide/kling-4-0.


## Local asset preflight (real file inspection; no upload)

Inspect a local image with `python -m tools.m04_asset_preflight --file ./assets/character.jpg --asset-id character-ref-01 --kind image --output ./build/character-ref-01.preflight.json`; use `--kind video` for an MP4/MOV reference clip. The tool runs FFprobe against the actual file, checks supported format, dimensions, aspect ratio, file size, duration and frame rate, computes SHA-256 from the file bytes, and validates the evidence report against `kling_asset_preflight`.

Supported local inputs are JPG/JPEG/PNG images and MP4/MOV videos. Images require at least 300px per side, 2:5–5:2 aspect ratio and no more than 30MB. Videos require 700–4553px per side, at most 8,294,400 pixels, 2:5–5:2 aspect ratio, 24–60fps, 3–30 seconds and no more than 300MB. Reports explicitly record `provider_upload_status=NOT_RUN` and `provider_accessibility_status=NOT_VERIFIED`. Local preflight is not an upload receipt, remote URL check, or provider acceptance result.

For Kling Omni, video character Elements require an existing Element ID, a declared `element_kind=video_character`, and source footage duration from 3–8 seconds. Video character Elements share the five-clip / 30-second quota with reference videos and base videos. The first-frame image must be the first image in `contents`; the last-frame image must be the last image. `audio=original` requires at least one input video and cannot be combined with voice reference assets.


When a local `kling_asset_preflight` report is supplied on an image/video asset mapping, the Omni builder validates that report, requires its internal asset ID and kind to match, requires metadata to match exactly, and checks the SHA-256 copied into the mapping. It carries the hash, filename, provider URL and explicit local-only verification boundary into the manifest's `asset_evidence` array. This binds the request draft to the inspected source file, but does not prove that the URL serves the same bytes; a provider upload receipt or independent remote-content verification is still required for that.


## Remote asset byte verification (download only; no upload)

After hosting a preflighted file at a public HTTPS URL, verify that the URL serves the exact same bytes:

```bash
python -m tools.m04_asset_delivery \
  --preflight-report ./build/character-ref-01.preflight.json \
  --url 'https://cdn.example.com/character-ref-01.jpg' \
  --output ./build/character-ref-01.delivery.json
```

The verifier performs a full HTTPS GET, pins the resolved public IP for the request, rejects private/reserved DNS destinations, embedded URL credentials, non-443 ports, redirects and non-200 responses, enforces the preflighted byte length, checks the returned Content-Type, and recomputes SHA-256 over the downloaded bytes. It does not upload files. It does not use proxy environment settings. The CDN must serve the correct MIME type and the complete object without redirects.

A successful report means only that the public URL served byte-for-byte identical content at verification time. It explicitly keeps `provider_acceptance_status=NOT_VERIFIED`; it does not prove Kling has ingested or accepted the asset. The URL can later change or expire, so rerun verification before task submission.


Omni asset mappings may include the generated `delivery_report` alongside `preflight_report`. The manifest builder validates the delivery report and binds it to the exact internal asset ID, media kind, request URL, SHA-256, byte length, and MIME type. A URL or hash mismatch blocks manifest construction. If no delivery report is supplied, the asset remains marked `NOT_VERIFIED`; the builder never upgrades an untested URL to verified.


Every Omni manifest now carries an explicit `asset_delivery_status`: `NOT_APPLICABLE` when there are no image/video URL inputs, `NOT_VERIFIED` when even one image/video lacks either local preflight or matching remote-byte evidence, and `VERIFIED_CONTENT_MATCH` only when every such URL is bound to a valid local preflight report and a full-GET SHA-256 delivery report. This status is deliberately separate from `asset_upload_status=NOT_RUN` and `provider_acceptance_status=NOT_VERIFIED`.


## Kling async task lifecycle and result evidence

The official Kling 4.0 task API is asynchronous. After a real create-task response, persist the exact `data.id` (not `request_id`). Query the same task with `GET https://api-singapore.klingai.com/tasks?task_ids=<id>`; the response `data` is an array and must be matched by exact task ID. The documented states are `submitted`, `processing`, `succeeded`, and `failed`. Poll the existing task rather than resubmitting while it is pending. Successful video outputs expose `outputs[].type=video`, provider video ID, URL, and duration. Result URLs are retained for 30 days and should be saved promptly.

`tools.m04_submission_gate.assess_submission_readiness` performs a local fail-closed readiness audit. It never authenticates, submits, or spends credits. The current draft manifests intentionally remain blocked because credentials, explicit live-submission authorization, and provider-side media acceptance are not configured/verified.

`tools.m04_task_result.parse_task_query_response` parses an actual GET /tasks response for one exact task ID. It rejects nonzero API codes, missing/duplicate task matches, unknown states, succeeded tasks without HTTPS video outputs, and outputs attached to pending/failed tasks. Its report keeps technical media QC and visual/continuity review at `NOT_RUN`; provider-reported success alone is not a final acceptance decision.

Official lifecycle reference: https://kling.ai/document-api/api/usage-guide/kling-4-0
Official Omni response/query reference: https://kling.ai/document-api/api/video/4-0


Save the raw task query response and parse it without another network request:

```bash
curl --silent --show-error --request GET \
  "https://api-singapore.klingai.com/tasks?task_ids=${KLING_TASK_ID}" \
  --header "Authorization: Bearer ${KLING_API_KEY}" \
  --header "Content-Type: application/json" \
  --output ./build/kling-task-query.json

python -m tools.m04_task_result \
  --response ./build/kling-task-query.json \
  --task-id "${KLING_TASK_ID}" \
  --output ./build/kling-task-result.json
```

Keep the raw response as immutable evidence. The parser matches the exact provider task ID and never creates or retries a task.


## Downloading a completed Kling video result

After the exact task result report says `task_status=succeeded`, download a selected output and verify the returned file:

```bash
python -m tools.m04_result_download \
  --task-result ./build/kling-task-result.json \
  --output-index 0 \
  --output-video ./build/final-shot.mp4 \
  --report ./build/final-shot.download.json
```

The downloader rejects pending/failed tasks, non-HTTPS or non-public destinations, redirects, non-200 responses, non-MP4 content types, empty downloads, and files without a video stream. It refuses to overwrite an existing output. The resulting report binds the local file name, byte count, SHA-256, provider video ID, task ID, and FFprobe container/duration evidence. The file is then ready to be passed to `tools.media_qc_analyzer`, `tools.media_frame_sampler`, and the existing release gate. Download success is not technical QC or visual acceptance.


## One-command post-download acceptance preparation

After `m04_result_download` creates a real download report, prepare the technical-QC and visual-review evidence package:

```bash
python -m tools.m04_video_acceptance \
  --task-result ./build/kling-task-result.json \
  --download-report ./build/final-shot.download.json \
  --video ./build/final-shot.mp4 \
  --frame-plan ./build/frame-sample-plan.json \
  --project-id "your-project-id" \
  --video-asset-id "your-video-asset-id" \
  --output-dir ./build/final-shot-acceptance
```

The runner verifies the exact Kling task/video output identity, local download path, file size, and SHA-256 before analyzing the bytes. It then creates an FFmpeg technical-QC report and a hash-addressed frame evidence manifest. Its acceptance bundle remains `AWAITING_VISUAL_REVIEW` when technical QC is clean, or `TECHNICAL_REVIEW_REQUIRED` when black/freeze/silence intervals need disposition. Visual review and the final release gate remain `NOT_RUN`; no reviewer judgment is fabricated and no release PASS is possible from this preparation step alone.


The pre-submission gate deliberately keeps the draft manifest immutable (`authentication_status=NOT_CONFIGURED`, `media_acceptance_status=NOT_RUN`, and `submission_status=NOT_SUBMITTED`). Runtime authentication proof is supplied separately to `assess_submission_readiness(..., runtime_evidence=...)`; it must include an auditable HTTPS evidence reference. For Omni, remote-byte integrity must be verified and asset availability must be explicitly `NOT_REQUIRED` or `VERIFIED`. The gate's `READY_FOR_EXPLICIT_USER_AUTHORIZATION` means only that the local preflight conditions are met. `provider_acceptance_status` remains `NOT_RUN` because provider acceptance can only be known after an actual API submission response.


The submission readiness audit also has a local CLI. With no runtime proof it exits with a blocked status and writes a report; it never reads API keys or contacts Kling:

```bash
python -m tools.m04_submission_gate \
  --manifest ./build/kling-task-manifest.json \
  --manifest-type kling_task_manifest \
  --output ./build/kling-submission-gate.json
```

When a verified runtime evidence JSON is available, pass it with `--runtime-evidence`. The evidence file should contain `authentication_status: VERIFIED` and at least one HTTPS `evidence_refs` entry. For Omni, it must additionally state `asset_upload_status: NOT_REQUIRED` or `VERIFIED`; the manifest itself must already have `asset_delivery_status=VERIFIED_CONTENT_MATCH` or `NOT_APPLICABLE`. A READY result is still only permission to request explicit user authorization, not permission for this tool to submit.


## Explicit Kling task submission (not executed by CI)

The optional `tools.m04_submit_task` client uses the current Kling API-Key authentication method (`KLING_API_KEY`, Bearer header), not the legacy AccessKey/SecretKey JWT flow. It accepts only the allowlisted Singapore API host and the exact Kling 4.0 text-to-video, image-to-video, or Omni endpoint matching the manifest type. It requires a schema-valid readiness report whose canonical manifest SHA-256 exactly matches the submitted manifest, plus both explicit flags `--confirm-submit` and `--acknowledge-billing`.

The client performs one POST only, disables redirects, uses TLS verification, limits the response to 1 MiB, never retries, and never logs or stores the API key. A successful HTTP/API response must contain `code=0` and an actual `data.id` to be recorded as ACCEPTED. A timeout, lost connection, malformed response, or server-side 5xx is UNKNOWN; it must be reconciled before any retry because the task may have been created. The report never claims final credit deduction; billing status remains UNKNOWN until independently queried. The CLI is intentionally not invoked in CI and no live task is created by automated tests.

Official references: Kling API-Key authentication at https://kling.ai/document-api/apiReference/commonInfo and Kling 4.0 task creation at https://kling.ai/document-api/api/video/4-0/text-to-video or https://kling.ai/document-api/api/video/4-0.


## Query one existing Kling task

After a task is ACCEPTED, query its exact provider task ID without creating a new task:

```bash
python -m tools.m04_query_task \
  --task-id "$KLING_TASK_ID" \
  --raw-response ./build/kling-task-query.raw.json \
  --output-report ./build/kling-task-result.json
```

The query client uses the same `KLING_API_KEY` Bearer authentication, performs one GET to `/tasks?task_ids=...`, disables redirects, preserves the raw response, and passes it to the exact-ID task parser. It never retries or submits another generation task. A pending result exits with a pending status; query again later using a new raw-response path. A succeeded result is ready for the download and acceptance-preparation stages.


Kling task-query evidence also preserves the provider's optional `usage` and `billing` objects when returned. `outputs[].duration` is the actual video duration; `usage.output_duration` is the billable output duration and is kept separate. The acceptance bundle compares the provider-reported duration, the duration in the download receipt, and a fresh FFprobe measurement of the local file using a 0.25-second tolerance. Any mismatch or unavailable measurement forces `TECHNICAL_REVIEW_REQUIRED`, even if the other technical checks pass.
