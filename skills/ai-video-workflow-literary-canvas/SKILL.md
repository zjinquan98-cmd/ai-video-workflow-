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
- No real image generation, video generation, or paid-model calls are performed by default. Provider submission exists only through the gated Krea adapter (`tools/krea_adapter.py`) with a trusted transport that supports preflight quotes. Before generation, the transport must verify account authorization and current price, return a model-bound quote ID and unexpired quote, and accept that quote ID on submission. Missing or unverified authorization/pricing fails closed. Submission also requires audit PASS, no `flagged_hold`, the exact Phase B phrase bound to the plan hash, and a second exact provider confirmation (`确认提交Krea`) bound to a digest of the complete request, shot ID, estimated credits, and aggregate credits cap. The provider prompt must exactly match a prompt field in that shot's audited candidate. A durable per-plan ledger under `runs/literary-canvas/provider-ledger/` uses no-follow file access and cross-process locking; duplicate or unresolved submissions cannot be retried.
- The frozen original workflow's direct Kling / Volcengine Ark / Jimeng adapters are separate paths with their own `allow_live_submit` opt-in. They do not use this Skill's provider-approval digest, verified-quote gate, or per-plan ledger. Literary Canvas must not invoke those adapters directly or assume this Krea gate protects them; any future paid route through them needs its own approved wrapper.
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
- Phase B writes a local queue only. Provider submission is a separate gated step through the Krea adapter: it revalidates the exact audit and current routing, requires the submitted prompt to exactly match the audited shot candidate, binds the catalog-validated model to the audited capability route, requires a second provider-specific confirmation and a digest over the complete request/shot/budget, requires a verified unexpired preflight quote and passes both quote ID and deterministic idempotency key to the trusted submit transport, and reserves the aggregate plan budget atomically in the canonical per-plan ledger. Unknown outcomes are never blind-retried; if no provider job ID exists, automatic `get_job` resolution is impossible and human review is required. Successful local queue creation is not evidence of real provider execution.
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
