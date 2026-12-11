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
