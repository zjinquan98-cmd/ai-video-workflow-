# Provider Setup

## OpenAI

Set the base URL to `https://api.openai.com/v1`, select a model available to your API project, and provide the key through `AI_VIDEO_API_KEY` in the local environment.

## OpenRouter

Set the base URL to `https://openrouter.ai/api/v1`, use an API key created by OpenRouter, and set `AI_VIDEO_MODEL` to the exact `provider/model` slug shown in its model catalog. OpenRouter documents an OpenAI-compatible Chat Completions endpoint and optional `HTTP-Referer` / `X-Title` headers. See [OpenRouter setup guide](https://openrouter.ai/blog/tutorials/any-coding-agent/).

## Configure safely

1. Copy `.env.example` to `.env`.
2. Replace the API key and model placeholder locally.
3. Ensure `.env` remains ignored by Git.
4. Load the variables into the environment used to run the adapter.
5. Run `python -m adapters.openai_compatible_chat --check-config`.

The check reports the API base host, model, and whether a key is present. It redacts the key and does not make a network request or validate that the key works. Never paste the key into GitHub files or ChatGPT messages.

## Run one module

Create a module execution request and command file, then run `tools.module_executor`. The provider adapter calls Chat Completions with JSON mode. OpenAI's current API docs recommend Responses for new OpenAI-native projects; this Chat Completions adapter is retained for broad OpenAI-compatible gateway support. See [OpenAI Chat Completions API](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) and [Structured Outputs / JSON mode](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat).

CI uses a local HTTP mock. No live provider request or billing is part of repository CI.

## Volcengine Ark Seedance video generation (separate API route)

This is a separate video-generation adapter; it does not use the OpenAI-compatible text-model settings above. It targets the official Ark asynchronous task API, not the consumer 即梦 website or mobile app.

Set these variables in your local `.env` or process environment:

```dotenv
VOLCENGINE_ARK_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
VOLCENGINE_ARK_API_KEY=your-local-ark-api-key
VOLCENGINE_VIDEO_MODEL=your-enabled-model-id-or-endpoint-id
VOLCENGINE_TIMEOUT_SECONDS=60
```

Check configuration without a network request (this does not validate entitlement):

```bash
python -m adapters.volcengine_video check-config
```

Submit a prompt from a UTF-8 text file:

```bash
python -m adapters.volcengine_video submit --prompt-file prompt.txt --options-json video-options.json --allow-live-submit
```

Example `video-options.json` (only include parameters supported by the selected model):

```json
{
  "ratio": "16:9",
  "duration": 5,
  "resolution": "720p",
  "generate_audio": true
}
```

Query the asynchronous task:

```bash
python -m adapters.volcengine_video status --task-id YOUR_TASK_ID
# Or wait locally for a terminal state (default maximum wait: 15 minutes):
python -m adapters.volcengine_video wait --task-id YOUR_TASK_ID --poll-interval 10 --max-wait 900
```

When the normalized status is `SUCCEEDED` and the provider response contains an HTTPS `video_url`, download it promptly:

```bash
python -m adapters.volcengine_video download --video-url "https://..." --output runs/video.mp4
```

Direct `submit` also requires `--allow-live-submit`; the normalized router and queue worker independently enforce the same explicit authorization. Without that flag, the adapter refuses to contact the paid generation endpoint.

The provider's generated media URL is time-limited (the official task query documentation currently states 24 hours for video URLs). The downloader does not forward the Ark API bearer token to the media host, streams the response with a 500 MiB safety limit, and calculates SHA-256. Run ffprobe/FFmpeg media QC after download.

**Important:** CI uses a local HTTP fixture only. It does not call Ark, spend credits, prove model access, or generate a real video. The exact model ID and account entitlement must be confirmed in the Ark console. The current adapter does not yet upload reference images, orchestrate polling, implement retry/backoff, or connect directly to the seven-module workflow runner.

## Kling AI official video API (Kling 4.0)

The `kling` platform value is the consumer Kling website/app manual handoff; it does not call an API. The unified handoff compiler emits a copy-ready `kling-handoff.md` while preserving every canonical shot prompt. The `kling_api` platform value described below targets the official developer API. The developer platform uses an API key in the `Authorization: Bearer ...` header and the Singapore endpoint for servers outside mainland China.

1. Sign in at [kling.ai/dev](https://kling.ai/dev).
2. Confirm API access and sufficient video resource balance. API resource packages/balance are billed separately; do not assume ordinary app credits or a subscription cover API calls.
3. Create an API key in [Developer Console → API Keys](https://kling.ai/dev/api-key). The key is displayed once; keep it only in your local environment.
4. Configure `.env`:

```dotenv
KLING_API_BASE_URL=https://api-singapore.klingai.com
KLING_API_KEY=your-kling-api-key
KLING_VIDEO_MODEL=kling-4.0
KLING_TIMEOUT_SECONDS=60
```

Check local configuration without a network request:

```bash
python -m adapters.kling_video check-config
```

The initial `kling_api` adapter supports Kling 4.0 text-to-video and first-frame image-to-video, task polling, and result download. Use `kling` instead when generating manually in the consumer website/app and importing the downloaded result through the existing manual-media workflow. It maps duration, aspect ratio (text-to-video only), resolution, native-audio toggle, and SDR/HDR settings. First-frame input is sent as Base64; only JPEG/PNG files up to 30 MiB are accepted. For image-to-video, Kling derives the output aspect ratio from the first image; the adapter rejects an explicit aspect-ratio override rather than silently ignoring it. Kling 4.0 Flash is restricted to 720p SDR and a maximum 20-second duration. Kling Omni multi-reference assets, voice/element management, reference videos, and video editing are not yet connected to the normalized adapter.

Example local submission (this command makes a real, potentially billable API call):

```bash
python -m adapters.kling_video submit --prompt-file prompt.txt --options-json kling-options.json --allow-live-submit
```

Example options:

```json
{"duration":10,"resolution":"1080p","aspect_ratio":"16:9","generate_audio":true,"dynamic_range":"sdr"}
```

Use `--first-frame first.png` for image-to-video. The `--allow-live-submit` flag is mandatory; the router and queue worker independently enforce the same opt-in. HDR may incur an additional per-second fee. The adapter does not estimate or promise a price; check live account pricing before each submission.

Query and wait:

```bash
python -m adapters.kling_video status --task-id YOUR_TASK_ID
python -m adapters.kling_video wait --task-id YOUR_TASK_ID --poll-interval 10 --max-wait 900
```

Kling result URLs are hotlink-protected and retained for a limited period (the current 4.0 documentation states 30 days); download completed output promptly:

```bash
python -m adapters.kling_video download --video-url "https://..." --output runs/kling.mp4
```

The downloader never forwards the API key to the media host, enforces a 500 MiB cap, and calculates SHA-256. The queue worker then archives and probes the downloaded file. Metadata acceptance is not human visual/audio review.

CI uses local HTTP mocks only. It does not validate a real API key, entitlement, balance, pricing, or live generation and does not spend credits.

Official references: [Kling API quick start](https://kling.ai/document-api/guides/get-started/quick-start), [authentication](https://kling.ai/document-api/apiReference/commonInfo), [Kling 4.0 text-to-video](https://kling.ai/document-api/api/video/4-0/text-to-video), [Kling 4.0 Omni](https://kling.ai/document-api/api/video/4-0), and [Kling 4.0 user manual and model limits](https://kling.ai/document-api/api/usage-guide/kling-4-0).

## Direct 即梦 Visual API (official AK/SK SDK route)

This is the direct 即梦 Visual API integration, separate from the Ark Bearer-token Seedance adapter. It uses the official Volcengine Python SDK to perform request signing; do not put an Ark API key in these settings.

Install the optional SDK dependency:

```bash
python -m pip install -r requirements-video.txt
```

Configure local environment variables (never commit real values):

```dotenv
VOLCENGINE_ACCESS_KEY=your-access-key
VOLCENGINE_SECRET_KEY=your-secret-key
JIMENG_VIDEO_REQ_KEY=your-exact-currently-enabled-req-key
```

Check configuration without making a network request:

```bash
python -m adapters.jimeng_visual check-config
```

Submit text-to-video:

```bash
python -m adapters.jimeng_visual submit --prompt-file prompt.txt --aspect-ratio 16:9 --allow-live-submit
```

Submit first-frame image-to-video (JPEG or PNG, maximum 4.7 MiB):

```bash
python -m adapters.jimeng_visual submit --prompt-file prompt.txt --image first-frame.png --aspect-ratio 16:9
```

Query or wait for the asynchronous result:

```bash
python -m adapters.jimeng_visual status --task-id YOUR_TASK_ID
python -m adapters.jimeng_visual wait --task-id YOUR_TASK_ID --poll-interval 10 --max-wait 900
```

Download the returned HTTPS video URL:

```bash
python -m adapters.jimeng_visual download --video-url "https://..." --output runs/jimeng.mp4
```

There is no default request key. You must set `JIMENG_VIDEO_REQ_KEY` to the exact service identifier currently enabled for your account in the Volcengine console. Do not copy a model key from an old example: as checked on 2026-12-10, the official 即梦视频 3.0 Pro product-introduction page is marked **下线中** even though an interface document remains accessible. The adapter therefore refuses to assume `jimeng_ti2v_v30_pro` is available. `check-config` validates local configuration only; it cannot verify model entitlement or lifecycle. The direct adapter and normalized router now both require an explicit live-submit opt-in; the CLI uses `--allow-live-submit`, and the queue worker uses its separate `--allow-live-submit` flag. Before any paid call, verify the exact active product, model request key, account entitlement, current console price and estimated cost. The integration tests inject a fake official-SDK service; they do not sign a live request or generate media.

Official references: [即梦视频 3.0 Pro product introduction (currently marked 下线中)](https://docs.volcengine.com/docs/jimeng-ai/jimeng-ai-video-generation-30-pro-product-introduction?lang=zh), [即梦视频 3.0 Pro interface](https://docs.volcengine.com/docs/jimeng-ai/jimeng-ai-video-generation-30-pro-interface-documentation-sp?lang=zh), [official Volcengine Python SDK example](https://github.com/volcengine/volc-sdk-python/blob/main/volcengine/example/visual/cv_sync2async_submit_task.py).

## LibTV official Codex Agent Plugin

LibTV's official marketplace currently documents this Codex installation flow:

```bash
codex plugin marketplace add https://github.com/liblib-ai/marketplace.git --ref main
codex plugin add libtv@libtv
```

Then create a new Codex task and complete the LibTV OAuth authorization flow in the plugin connection manager. Each user authorizes their own LibTV account. Do not paste LibTV passwords, cookies, or OAuth tokens into this repository.

This repository does not install plugins into a user's Codex runtime and cannot complete the OAuth step from GitHub. Until a real LibTV tool call succeeds in the authorized agent runtime, the router emits `MANUAL_HANDOFF`, not a claimed connected task.

## Meta Muse personal-agent handoff (muse.ai)

The user's confirmed Muse product is Meta Muse at https://muse.ai/. This is a personal AI agent with an authorized browser/secure VM, not a conventional video-generation API endpoint. The repository therefore prepares a structured handoff for the user to give to their Muse agent; it does not log in to Muse, control the user's Secure VM, or submit a provider task.

**Account-specific evidence (2026-12-10):** the user supplied a read-only preflight report stating that this account successfully generated multiple videos on 2026-12-08 and that real MP4 outputs were present in the working media directory. A later live account test on 2026-12-10 succeeded in generating a 10-second source while the weekly free allowance still showed 100% used; the Additional Tokens display changed from 999M to 997M. The user reported no purchase, recharge, subscription, or cash payment. This verifies Additional Tokens use for that account/test only. Because the UI rounds to millions, exact debit and per-video price remain unknown; do not infer a fixed rate or assume the same result for another model/duration. Current balance and future availability remain unknown. Do not conflate the lack of a public Muse Video generation API with lack of consumer-agent video capability.

Recommended handoff contents:
- The exact canonical shot prompt, without silent shortening or rewriting.
- Reference assets and their filenames/hashes, with a clear instruction about which asset is the first frame versus a style/identity reference.
- Shot ID, duration, aspect ratio, audio requirements, continuity constraints, and expected output filename.
- A request for Muse to report the actual generation result, any UI limitations or approvals required, and the resulting downloadable media location.
- A post-generation checklist: confirm the file is a playable video, preserve the original output, record metadata, then run ffprobe/FFmpeg QC and the repository release gate.

Do not provide Muse passwords, cookies, session tokens, or one-time codes to this repository or paste them into prompts. Approve sensitive browser actions only in Muse's own permission flow. A handoff package is not evidence that Muse submitted or completed a generation.

Meta's consumer Muse agent and Meta Model API are separate surfaces. The Model API documentation describes model inference and tool-calling capabilities; it does not by itself establish an API for controlling a user's personal Muse agent or its Secure VM. Meta previewed a separate Muse Video model in July 2026, but the announcement located for this integration snapshot described it as coming soon. Do not implement or advertise a direct Muse Video adapter until current official availability, API schema, access entitlement, and media retrieval flow are verified.

Official references: [Meta Muse agent](https://ai.meta.com/muse/), [Meta Model API](https://dev.meta.ai/docs/overview), [Muse Video announcement](https://ai.meta.com/blog/introducing-muse-image-muse-video-msl).

## Multimodal AI visual-review assistant (explicit image transmission)

The optional vision adapter reuses `AI_VIDEO_API_BASE_URL`, `AI_VIDEO_API_KEY`, `AI_VIDEO_MODEL`, and `AI_VIDEO_TIMEOUT_SECONDS`. Configure a model that explicitly supports image input on the selected OpenAI-compatible endpoint. A text-only model is not sufficient.

Check the redacted configuration without network access:

```bash
python -m adapters.openai_compatible_vision_review --check-config
```

After compiling the visual-review packet and obtaining the exact frame images beside it, explicitly submit them:

```bash
python -m adapters.openai_compatible_vision_review \\
  --packet runs/archive/PROJECT/video/visual-review-assistant-packet.json \\
  --output runs/archive/PROJECT/video/vision-candidate-findings.json \\
  --submit
```

**Privacy and cost boundary:** `--submit` is mandatory. When invoked, the adapter transmits the actual JPEG frame bytes (as base64 image data) and the associated continuity context to the configured provider endpoint. The endpoint may be OpenAI, OpenRouter, or another compatible service selected in local environment configuration. Do not use an endpoint unless you trust its data handling and understand its billing. CI uses only a local HTTP mock and never sends frames to a live provider.

Before transmission, the adapter re-checks safe in-directory filenames, non-symlink status, file size, SHA-256, actual JPEG decoding, and decoded dimensions. One request is limited to 8 frames, 4 MiB per frame, and 20 MiB total image bytes. If the selected model does not support vision, the provider may reject the request; configuration checks do not prove model capability or account entitlement.

The response is schema-checked candidate findings only. It cannot issue PASS/FAIL or approve release. Use the human-confirmation worksheet and existing visual-review validator afterward. The adapter does not modify the human review input and does not bypass M07.
