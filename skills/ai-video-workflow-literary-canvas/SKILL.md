---
name: ai-video-workflow-literary-canvas
description: "Isolated literary visual style, dialogue-aware timing, storyboard-canvas governance, risk pre-screening, and hash-bound local dispatch."
---

# AI Video Workflow — Literary Canvas

This additive Skill preserves the frozen original workflow. It does not replace or modify the original continuity engine, axis rules, camera geometry, prop-state lineage, shot structure, or shot-logic validation. Those checks remain authoritative, read-only, and are the final continuity guardrail.

## Hard boundaries

- Frozen original commit: 21953b70a26c57596e32c225f4042f9758269b19.
- All work is additive and isolated to this Skill, its mirrored discovery file, and its independent acceptance outputs.
- Style profiles may change aesthetic language, emotional register, texture, palette, lighting mood, and prose cadence only. They must never change axis, camera position/path, lens, screen direction, eyeline, blocking, prop identity/ownership/state/location, character identity, or shot order.
- No real image generation, video generation, or paid-model calls are performed by default. Provider submission exists only through the gated Krea adapter (`tools/krea_adapter.py`) with an injected, already-authorized transport, and only after audit PASS, no `flagged_hold`, the exact confirmation phrase bound to the plan hash, and a user-approved credits cap.
- Krea model IDs/schemas for Nano Banana, GPT Image, HappyWan, and Seedance routes are CATALOG_VERIFIED (connected Krea catalog, 2026-12-13, read-only) -- not LIVE_TESTED. Account permissions, entitlements, quotas, and credit prices remain UNVERIFIED. A user-approved minimal live test on 2026-12-13 was blocked at preflight for all four Krea routes (402 plan_required, Basic plan required); nothing was submitted, no credits spent, so no route is LIVE_TESTED. GPT-6 and Gemini 4 Neon routes have no connected provider and stay UNVERIFIED.
- Phase B remains local-queue-only. CI must never inject a confirmation phrase, generate a Phase B queue, or upload a queue artifact.
- Namespace: `ai_video_workflow_literary_canvas`; environment-variable prefix: `AVW_LC_`; output root: `runs/literary-canvas/`.
- Stage 1 actually imports and calls the frozen original `tools.continuity_engine.ContinuityEngine` read-only. A storyboard must provide `continuity_sequence` with complete states, shot specs, and shot contexts. Missing or partial structured coverage fails closed and blocks local dispatch.

## Four capability groups

1. **Style Skill registry and layered mounting (Stage 2):** style Skills declare ID, version, scope, colour/lighting, negative space, emotional register, prompt template, forbidden expressions, and conflict policy. Mounts resolve project < episode < scene < shot group < shot; an inline override beats a mounted Skill at the same layer only, never a higher layer. Every resolved field carries provenance (source Skill, layer, what it overrode). Protected continuity fields and alias spellings are rejected recursively at every layer; timing-shaped style keys and forbidden expressions are downgraded with a recorded conflict, so hard validation and readable dialogue timing always win.
2. **Dialogue-aware shot timing:** dialogue and narration are timed separately at a default 130 spoken units/minute within the 120-140 planning range. Punctuation contributes pauses only and is not double-counted as speech. Silent shots use action scale, gaze shift, emotional pause, and environmental rhythm. Overlong speech receives an exact-concatenation split suggestion without changing story order.
3. **Storyboard canvas governance (Stage 2):** stable episode/scene/shot-group tree with only the focus group expanded by default; approved nodes collapse in one action without losing focus or expansion. `active_candidate` promotion moves the old version into `history_versions` without loss and invalidates prior confirmation. Character, scene, and keyframe anchors use stable IDs; downstream references carry anchor ID plus delta and are validated for uniqueness, orphan/cycle/cross-episode references. The only node states are `pending_confirm`, `flagged_hold`, `approved`, and `retry_needed`, with a guarded transition table: `flagged_hold` leaves only after rewrite and re-audit, and modifying an `approved` node returns it to `pending_confirm`/`retry_needed`. Storyboard order gaps, duplicates, and cross-group interleaving are reported; the Phase B queue must mirror node IDs, order, and dispatchable states.
4. **Risk pre-screening:** the default sensitive, prohibited-generation, and visual-breakdown rule sets are non-empty and structured by rule ID, severity, match type, rewrite strategy, replacement, alternative direction, and human-confirmation requirement. Nested dialogue, narration, prompt, style, keyframe, and candidate fields are scanned. Node-specific rewrite drafts, affected nodes, timing/style impact, and alternatives are created before the risk notice. High-severity risks cannot be allowlisted. The order is **draft first, notify second, execute only after explicit confirmation**. A `flagged_hold` node cannot be dispatched.

## Two-phase confirmation gate

- **Phase A:** audit, draft, risk notice, and proposal only. It may write local JSON/Markdown audit artifacts. It must not dispatch jobs or call providers.
- **Phase B:** execute only after the user explicitly replies with exactly `确认执行阶段B` or `确认执行方案 N`, and the request is bound to the exact SHA-256 hash of the audited plan.
- “好的”, “确认”, and “继续” are not valid confirmations. Any plan mutation invalidates the previous hash. A risk-held node must be rewritten and re-audited before dispatch.
## Kling 4.0 paid-submission gate (separate from Krea)

- The frozen original `adapters/kling_video.py`, `tools/video_generation_router.py`, and `tools/video_task_worker.py` are not modified by this gate. The old direct CLI / worker `--allow-live-submit` path remains a separate legacy opt-in and can bypass this Literary Canvas gate; never use that path for Literary Canvas paid execution.
- New Literary Canvas Kling execution must go only through `tools/kling_paid_gate.py`. It re-runs the Phase A/Phase B audit, requires the exact approved `active_candidate.visual_prompt`, and requires both the Phase B confirmation and a separate exact `确认提交Kling 4.0` confirmation bound to a paid-approval digest.
- The tariff snapshot is dated 2026-12-13 and uses the official published no-video-input unit rates: Kling 4.0 720p 1.0 unit/s, 1080p 1.5 units/s, 4K 3.5 units/s; HDR adds 0.3 units/s at 1080p and 0.5 units/s at 4K. The estimate is in provider units, not USD. Both `settings.duration` and `settings.resolution` must be explicit; omitting duration lets Kling infer it from prompt text or default to 10 seconds, invalidating a precomputed estimate. The gate supports text-to-video and one still first frame only; video-reference billing, extra reference images, and multi-keyframe inputs are not supported. First-frame files must be PNG/JPEG, at most 30 MiB, at least 300×300 pixels, and have a 2:5–5:2 aspect ratio; the gate validates these constraints before submission. Text-only requests use `/text-to-video/kling-4.0`; keyframe-only requests with one first frame use the dedicated `/image-to-video/kling-4.0` endpoint. For that keyframe-only endpoint, output aspect ratio is inherited from the first frame and `settings.aspect_ratio` is rejected. The Omni endpoint is reserved for requests combining keyframes with other reference assets, which this gate does not currently support. The gate does not expose audio-mode overrides; the API default audio behavior remains in effect, and the published tariff has no separate audio line item. Sources: https://kling.ai/document-api/pricing/base/video; https://kling.ai/document-api/api/usage-guide/kling-4-0.
- Before submission the gate queries `GET /account/costs` for an online resource package applicable to Kling 4.0. The provider documents that remaining-quantity statistics may be delayed by 12 hours, so this is only a coarse package preflight, not a real-time balance guarantee. A fresh (maximum 15-minute) user attestation of the eligible Kling 4.0 video resource package's displayed available units (not cash balance) is also required; the plan cap cannot exceed the attested balance or the monthly account cap. The ledger also sums all local reservations created since that balance-attestation timestamp across plans, so reusing one snapshot cannot reset the balance allowance. Accounts relying only on cash balance rather than an applicable video resource package are currently blocked (fail-closed); that balance path has not been integrated. No account balance or entitlement is inferred from the API key alone. Source: https://kling.ai/document-api/api/assets/account-usage.
- The gate uses a private, dirfd/no-follow, cross-process locked account ledger. Live submit/status/download operations require POSIX dirfd, `O_NOFOLLOW`, and `flock` support (Linux/macOS/WSL2); native Windows fails closed. Plan and monthly account unit caps are reserved before submission. A deterministic `external_task_id` is sent and can be queried; the provider documents it as a unique account-scoped custom task ID, not as an idempotency guarantee. The local ledger prevents duplicate local submissions; unknown outcomes are reconciled by external ID and never blindly retried. The read-only `status` command polls existing tasks and records provider status, output URL, usage, and final billing evidence; it never submits or retries. The separate `download` command requires a recorded `succeeded` task, sends no Kling API key to the media host, validates HTTPS redirects/public IP destinations, downloads with a 500 MiB cap, verifies MP4/MOV media using `ffprobe` through the already-open file descriptor, and create-only publishes the file plus a SHA-256/provenance sidecar. It rejects symlinked output directories and never overwrites an existing video or sidecar. Publication uses a per-output directory lock and a create-only, fsynced transaction journal. It links and directory-syncs the provenance sidecar before exposing the MP4. On the next download attempt, recovery validates the journal schema, ownership/mode, exact filenames, and SHA-256 values before cleaning only transaction-owned temporary files or a matching sidecar-only orphan; a complete matching pair is preserved. Malformed journals, symlinks, hash mismatches, and video-only states fail closed without deleting unknown files. This is crash-recoverable two-file publication, not a single atomic operation across both filenames. Ordinary publication errors attempt to roll back the sidecar if the video link cannot be completed; if rollback itself fails, the transaction journal is retained so the next download can validate and recover the orphan safely. Recovery opens candidate journal and asset files nonblocking before checking their type, so FIFO targets cannot stall it. The quality and release gates use the same nonblocking, no-follow open rule for media and provenance sidecars, rejecting FIFO substitutions instead of hanging. If a provider result URL expires, run read-only `status` again to refresh the task output URL, then retry the local download; never resubmit the generation task.
- The offline `prepare` command needs no API key. Only explicit `submit` / `reconcile` / `status` commands construct the authenticated transport; they read `KLING_API_KEY` from the environment and require `KLING_VIDEO_MODEL=kling-4.0` (the optional API base URL defaults to the official endpoint). Never put the API key in audit, request, approval, or ledger files.
- CI uses fake transports only. It does not read a real API key, query an account, submit a task, or spend units. The new gate is not globally enforced against legacy direct calls; that boundary is deliberate to preserve the frozen original workflow.
- Operator sequence (the prepare command is offline; submit is the only command that can create a paid task):

```bash
# kling-options.json must explicitly include duration and resolution, e.g. {"duration": 10, "resolution": "1080p"}.
python skills/ai-video-workflow-literary-canvas/tools/kling_paid_gate_cli.py prepare \
  --audit runs/literary-canvas/PROJECT/audit.json --shot-id S1 \
  --options-json kling-options.json \
  --plan-budget-cap-units 100 --account-budget-cap-units 500 \
  --account-units-attested 500 \
  --account-attestation-timestamp "2026-12-13T09:00:00Z" \
  > kling-paid-approval.json

# Inspect the estimate and approval digest; then run only after explicit human approval.
python skills/ai-video-workflow-literary-canvas/tools/kling_paid_gate_cli.py submit \
  --audit runs/literary-canvas/PROJECT/audit.json \
  --request kling-paid-approval.json --shot-id S1 --plan-hash PLAN_SHA256 \
  --phase-b-confirmation "确认执行阶段B" \
  --provider-confirmation "确认提交Kling 4.0" \
  --approval-hash APPROVAL_SHA256 \
  --plan-budget-cap-units 100 --account-budget-cap-units 500 \
  --account-units-attested 500 \
  --account-attestation-timestamp "2026-12-13T09:00:00Z" \
  --budget-period 2026-12

# Read-only status/billing poll; this never resubmits.
python skills/ai-video-workflow-literary-canvas/tools/kling_paid_gate_cli.py status \
  --idempotency-key EXTERNAL_TASK_ID_SHA256

# After status records "succeeded", download and verify the result locally.
# Kling result URLs are temporary (official documentation: 30-day retention).
python skills/ai-video-workflow-literary-canvas/tools/kling_paid_gate_cli.py download \
  --idempotency-key EXTERNAL_TASK_ID_SHA256 \
  --output runs/literary-canvas/kling-assets/shot-S001.mp4
# Creates shot-S001.mp4 and shot-S001.mp4.asset.json; requires ffprobe.

# Offline quality gate: validates SHA-256/provenance, actual duration, resolution,
# frame rate, audio-stream policy, audio/video stream-duration alignment, black intervals, frozen frames, and audio silence.
# Exit 0 = PASS, 3 = media-quality FAIL, 2 = invalid input/tooling/security error.
python skills/ai-video-workflow-literary-canvas/tools/kling_paid_gate_cli.py quality \
  --idempotency-key IDEMPOTENCY_KEY \
  --input runs/literary-canvas/kling-assets/shot-S001.mp4 \
  --request runs/literary-canvas/approved/shot-S001-request.json \
  --report runs/literary-canvas/quality/shot-S001-quality.json \
  --expected-width 1920 --expected-height 1080 \
  --expected-fps 24 --audio-policy required

# The request file is the complete JSON emitted by "prepare". The quality gate
# verifies its canonical request digest against the protected succeeded-task
# ledger, then derives expected duration, resolution tier and (when explicit)
# aspect ratio from those approved settings. Explicit width/height/fps values
# add stricter checks; they cannot override the approved request.
# The probe classifies CFR/VFR from presentation-timestamp intervals;
# avg_frame_rate is measured average cadence and r_frame_rate is nominal/base
# metadata. If --expected-fps is supplied, VFR fails the exact-FPS check.
# Video duration must come from the video stream or duration_ts × time_base;
# container duration is never used as a substitute. Invalid/missing timing fails closed.
# The content scanner currently accepts at most one audio stream because
# every audio track must be analyzed; multi-track assets fail closed rather
# than allowing an unchecked track. Open-ended silence uses audio-stream duration.
#
# The report is create-only, SHA-256-bound into the protected local ledger.
# Exit 0 = technical PASS; exit 3 = media-quality FAIL; exit 2 = invalid
# input/tooling/security error. A new report path is required for each run.
# The command is offline: it does not read KLING_API_KEY, query account
# endpoints, poll tasks, or submit paid generation jobs.

# After a person watches the complete clip, fill the review template with
# the report's media_sha256 and ledger identity values. Every review category
# must PASS; NOT_APPLICABLE requires a reason.
cp skills/ai-video-workflow-literary-canvas/examples/kling-human-review.template.json \
  runs/literary-canvas/quality/shot-S001-review.json
# Edit the copied JSON: reviewer, timestamp, media SHA-256, exact quality-report file SHA-256, task/plan/shot/approval
# identifiers, category verdicts, N/A reasons, and review notes. This is the unsigned review input.

# Sign locally with the reviewer's private Ed25519 PEM, held outside the repository.
# The signing tool requires the private key to be outside the repository, owned by the current user, a regular file with no group/other permission bits (normally `chmod 600`), and without additional hard links. It reads the key through dirfd/no-follow file access, caps it at 16 KiB, never prints or stores it, and creates a new output file with mode 0600. POSIX dirfd/no-follow support is required; unsupported hosts fail closed.
python skills/ai-video-workflow-literary-canvas/tools/sign_kling_review.py \
  --review-record runs/literary-canvas/quality/shot-S001-review.json \
  --private-key /secure/offline/reviewer-ed25519-private.pem \
  --key-id REGISTERED_REVIEWER_KEY_ID \
  --output runs/literary-canvas/quality/shot-S001-review.signed.json

# TRUST_STORE_PATH and TRUST_STORE_SHA256 must be provisioned independently.
# Obtain the lowercase SHA-256 fingerprint through a trusted out-of-band channel;
# never accept a trust-store file's self-reported fingerprint as its own trust anchor.
python skills/ai-video-workflow-literary-canvas/tools/kling_paid_gate_cli.py release \
  --idempotency-key IDEMPOTENCY_KEY \
  --quality-report runs/literary-canvas/quality/shot-S001-quality.json \
  --review-record runs/literary-canvas/quality/shot-S001-review.signed.json \
  --trust-store TRUST_STORE_PATH \
  --trust-store-sha256 TRUST_STORE_SHA256 \
  --confirmation "确认人工审片通过并允许交付"

# release verifies the Ed25519 signature, registered reviewer binding, key validity/revocation,
# and externally pinned trust-store bytes before persisting ACCEPTED_FOR_DELIVERY.
# It re-hashes the report and media, re-checks the sidecar against the succeeded-task ledger,
# and does not upload or publish. Technical PASS alone never sets ACCEPTED_FOR_DELIVERY.
# Technical PASS alone never sets ACCEPTED_FOR_DELIVERY.
```



## Ed25519 reviewer identity trust-store operations

The release verifier accepts only this exact trust-store shape (UTF-8 JSON; no duplicate object keys). It validates the schema of every registry entry and rejects duplicate `key_id` values anywhere in the registry, including entries unrelated to the current review:

```json
{
  "schema_version": 1,
  "algorithm": "Ed25519",
  "keys": [
    {
      "key_id": "reviewer-2026-01",
      "reviewer": "reviewer-001",
      "public_key_pem": "-----BEGIN PUBLIC KEY-----\\n...\\n-----END PUBLIC KEY-----\\n",
      "not_before_utc": "2026-01-01T00:00:00Z",
      "not_after_utc": "2027-01-01T00:00:00Z",
      "revoked_at_utc": null
    }
  ]
}
```

- Enrollment is an administrative identity-proofing step outside this repository: verify the reviewer through an independent channel, receive their Ed25519 public key through that channel, assign a unique `key_id`, and publish the trust-store bytes and SHA-256 fingerprint through separately authenticated channels. A trust-store file cannot authenticate its own fingerprint.
- Keep the private key only with the reviewer in an appropriately protected local/offline key store. Never put private keys in Git, issue/PR comments, CI variables, logs, or generated artifacts. The repository provides a signer, not key custody, identity proofing, hardware-backed storage, or a key-generation ceremony.
- For routine rotation, enroll a new `key_id` and public key, publish the revised trust-store bytes, and distribute the new SHA-256 pin out-of-band before using the new key. Do not silently replace the public key under an existing `key_id`.
- Current verifier policy is intentionally fail-closed: a key must be valid at verification time and must not have any `revoked_at_utc` value. The signed `reviewed_at_utc` must also be a timezone-aware timestamp that is not in the future and falls within that key's registered validity interval. Therefore an expired or revoked key cannot authorize a new release, and revocation also blocks release of records signed earlier by that key. The reviewer's timestamp is self-asserted inside the signed payload, not an independently trusted timestamp; this consistency check does not prove when the signature was actually created. This is not a historical signature-archive verifier; historical audit/revocation semantics are not yet implemented.
- The signature proves that the private key corresponding to the pinned public key signed the canonical review payload. It does not, by itself, prove the operator's civil identity, that the review was performed honestly, or that the key was not shared. Those assurances depend on the external enrollment and key-custody process.
- No production trust store, reviewer identity, or private key is supplied by this Skill. Until an operator completes independent enrollment and provisions the trust-store pin, signed reviews remain non-releasable.


- Phase B writes a local queue. Provider submission is a separate gated step through the Krea adapter (confirmation + plan hash + credits cap + idempotency ledger; unknown outcomes are resolved via get_job, never blind-retried). Successful local queue creation is not evidence of real provider execution.
- The Phase A report embeds the exact source, project config, and validated model-routing snapshot. Phase B requires the current routing config, rejects snapshot drift, and recomputes the entire Phase A report from those embedded inputs before accepting the plan hash.
- The local queue records both the complete audit-report SHA-256 and model-routing SHA-256. These hashes detect content drift; they are not digital signatures and do not authenticate an author or approval source.
- Phase B writes use exclusive, atomic local output. Input JSON rejects duplicate keys and non-standard numeric constants; symlinked parent/final paths and non-regular input files are rejected.

## Model routing (names preserved verbatim)

- 角色设定与一致性锚点：Nano Banana 3（Nano Banana 3 / gemini-nano-banana-2.1）
- 场景氛围、空间与光影：GPT-6（GPT-6 / GPT-6 Pro / GPT-6 Sol）
- 镜头拆解、机位与节奏：Gemini 4 Neon（Gemini 4 Neon / Gemini 4 Carbon）
- 分镜词输出格式与风格规则：HappyWan（HappyWan / HappyWan Prime）
- 分镜图/关键帧：GPT Image 2.5（GPT-Image-2.5 Flare 快版 / GPT-Image-2.5 Sunburst seedance5.5精修版；可选升级 GPT Image 2.6）
- 视频生成与运镜：Seedance 2.5 主用，Seedance 2.0 备选/降级

Each route declares primary model, variants, an ordered degradation chain (listed variants first for non-video stages, Seedance 2.0 for video, always ending in manual handoff or pause), input/output contracts, defaults, failure handling, and human handoff. The full main-branch schema is validated with exact-key checks at every level; missing/unknown fields, duplicate capabilities, empty fallback, invented model names, changed execution defaults, and provider bindings that differ from the exact catalog-verified map are rejected (config cannot self-claim LIVE_TESTED, live connection, or submit enablement). HappyWan on Krea is a video model, not a text/style model; the prompt_style route records that purpose mismatch instead of hiding it. See `config/model-routing.json` for structured contracts and per-route verification status.

## CLI and acceptance

All relative CLI paths are resolved against the repository root, not the process's incidental current directory. JSON inputs are read with POSIX directory descriptors and no-follow semantics, duplicate object keys and non-standard constants are rejected, and output files are written atomically without following symlinked parents or destinations. Freeze-manifest reads apply the same no-follow and repository-boundary rules.

Phase A, from any working directory:

```bash
python skills/ai-video-workflow-literary-canvas/tools/cli.py audit --input skills/ai-video-workflow-literary-canvas/examples/storyboard.json --output-dir runs/literary-canvas/demo
```

Phase B, only after explicit approval and binding the exact audit hash:

```bash
python skills/ai-video-workflow-literary-canvas/tools/cli.py dispatch --audit runs/literary-canvas/demo/audit.json --confirmation "确认执行阶段B" --plan-hash HASH
```

Tests, from the repository root:

```bash
python -m unittest discover -s skills/ai-video-workflow-literary-canvas/tests -v
```

Stage 3 acceptance is behaviour-based: `tests/test_stage3.py` exercises the
confirmation gate (exact phrase + plan SHA-256, ambiguous phrases rejected,
`flagged_hold`/hard-validation failures block dispatch), freeze-manifest
tamper resistance (verification recomputes from the frozen commit object),
routing degradation without invented models, and the shipped examples
(normal, risk-hit, silent-shot, hard-validation-failure, style-conflict,
state-transition). Krea model IDs/schemas are CATALOG_VERIFIED;
account access, credit pricing, refusal rules, and live generation
stay UNVERIFIED until an approved live test job is recorded.

Literal risk matching normalizes Unicode compatibility forms, case, and invisible formatting controls while retaining source offsets for safe rewrite drafts. Regex rules remain explicit regex rules and are not silently rewritten.

The mirrored file at `.agents/skills/ai-video-workflow-literary-canvas/SKILL.md` must remain byte-identical to this file.
