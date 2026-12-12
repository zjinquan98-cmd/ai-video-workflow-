---
name: ai-video-workflow-literary-canvas
description: "Isolated literary visual style, dialogue-aware timing, storyboard-canvas governance, risk pre-screening, and hash-bound local dispatch."
---

# AI Video Workflow — Literary Canvas

This additive Skill preserves the frozen original workflow. It does not replace or modify the original continuity engine, axis rules, camera geometry, prop-state lineage, shot structure, or shot-logic validation. Those checks remain authoritative and read-only.

## Hard boundaries

- Frozen original commit: 21953b70a26c57596e32c225f4042f9758269b19.
- Style profiles may change aesthetic language, emotional register, texture, palette, lighting mood, and prose cadence only. They must never change axis, camera position/path, lens, screen direction, eyeline, blocking, prop identity/ownership/state/location, character identity, or shot order.
- No real image generation, video generation, paid-model calls, or provider submissions.
- Provider IDs, account permissions, entitlements, and prices remain UNVERIFIED.

## Workflow

1. Resolve project style followed by episode overrides. Reject protected continuity keys.
2. Draft the storyboard first. Then pre-screen configurable sensitive, prohibited-generation, and visual-breakdown terms. Present rewrite drafts, affected nodes, timing/style impacts, and alternatives before the risk notice.
3. Estimate dialogue read duration using character count, delivery rate, breath/punctuation/emotional pauses. Then add head/tail handles, emotional reaction, and environmental silence. Report estimated count, pause points, recommended read time, and total shot time.
4. Group canvas nodes by episode, scene, and shot group. Keep active_candidate separate from history_versions; use stable character/scene/keyframe anchor IDs; sort by storyboard_order.
5. Node states are limited to pending_confirm, flagged_hold, approved, retry_needed.
6. Phase A only audits and writes JSON/Markdown. It never dispatches.
7. Phase B requires exact phrase 确认执行阶段B or 确认执行方案 N and the exact audited SHA-256. “好的”, “确认”, “继续” are not confirmations. Any plan mutation invalidates the old hash.
8. Phase B writes a local queue only; provider submission is not implemented.

## Model routing (names preserved verbatim)

- 角色设定与一致性锚点：Nano Banana 3（Nano Banana 3 / gemini-nano-banana-2.1）
- 场景氛围、空间与光影：GPT-6（GPT-6 / GPT-6 Pro / GPT-6 Sol）
- 镜头拆解、机位与节奏：Gemini 4 Neon（Gemini 4 Neon / Gemini 4 Carbon）
- 分镜词输出格式与风格规则：HappyWan（HappyWan / HappyWan Prime）
- 分镜图/关键帧：GPT Image 2.5（GPT-Image-2.5 Flare 快版 / GPT-Image-2.5 Sunburst seedance5.5精修版；可选升级 GPT Image 2.6）
- 视频生成与运镜：Seedance 2.5 主用，Seedance 2.0 备选/降级

See config/model-routing.json for structured contracts and explicit UNVERIFIED provider status.

## CLI and acceptance

From repository root: python skills/ai-video-workflow-literary-canvas/tools/cli.py audit --input skills/ai-video-workflow-literary-canvas/examples/storyboard.json --output-dir runs/literary-canvas/demo

Phase B: python -m skills.ai_video_workflow_literary_canvas.tools.cli dispatch --audit runs/literary-canvas/demo/audit.json --confirmation "确认执行阶段B" --plan-hash HASH

Tests: python -m unittest discover -s skills/ai-video-workflow-literary-canvas/tests -v
