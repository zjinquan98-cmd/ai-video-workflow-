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
- No real image generation, video generation, paid-model calls, or provider submissions are performed by this version.
- Provider IDs, account permissions, entitlements, availability, quotas, and prices remain UNVERIFIED.

## Four capability groups

1. **Project/episode style mounting:** resolve project style first, then episode-level aesthetic overrides. Protected continuity fields in both project-level and episode-level styles are rejected by the local hard check; the frozen original continuity and shot-logic checks remain the final guardrail.
2. **Dialogue-aware shot timing:** estimate dialogue character count and read duration first, including punctuation, breath, and emotional pauses. Then calculate total shot duration by adding head handle, tail handle, emotional reaction, and environmental silence. Do not compress these holds merely to fit spoken text.
3. **Storyboard canvas governance:** group/collapse by episode, scene, and shot group; keep `active_candidate` separate from `history_versions`; use stable character, scene, and keyframe anchor IDs; align and sort nodes by `storyboard_order`. The only node states are `pending_confirm`, `flagged_hold`, `approved`, and `retry_needed`.
4. **Risk pre-screening:** after drafting the storyboard, pre-screen configurable sensitive terms, prohibited-generation terms, and visual-breakdown terms. Create rewrite drafts, identify affected nodes, explain timing/style impact, and propose alternatives before presenting the risk notice. The order is **draft first, notify second, execute only after explicit confirmation**. A `flagged_hold` node cannot be dispatched.


## Risk-screening and report-trust limits

- Risk screening is a configurable literal substring scan over string-typed dialogue and visual-prompt text, plus the active candidate data. Historical `history_versions` are retained as provenance and are not screened as dispatch candidates; when an active candidate declares `parent_version_id`, it must reference an existing historical version; if a historical version is restored or promoted to active, run Phase A again before any Phase B confirmation. Matching applies Unicode NFKC compatibility normalization, removes invisible Unicode format controls, and uses case folding before comparison. Configured terms that become empty or whitespace-only after normalization are rejected. It is not a semantic classifier, moderation service, homoglyph detector, or guarantee that unsafe material will be detected.
- An empty list in a risk category disables literal matching for that category. Projects must supply and maintain their own reviewed terms; a clean result means only that no configured term matched.
- Phase A embeds the validated model-routing configuration and its SHA-256 digest alongside the source/config snapshot. Phase B recomputes Phase A from all three embedded inputs, reloads the current routing file, and rejects dispatch if its validated content differs from the audited snapshot; route changes therefore require a fresh Phase A audit. This detects internal report/plan tampering and stale routing configuration, but it does **not** authenticate the report's author, prove the source's provenance, or establish that the embedded policy is independently approved. SHA-256 is an integrity digest, not a digital signature.
- Treat audit files and their configuration as project-controlled inputs. If a deployment needs trusted-policy enforcement or author authentication, it must add an independently trusted policy/signing mechanism; this local-only version does not claim to provide one.

## Two-phase confirmation gate

- **Phase A:** audit, draft, risk notice, and proposal only. It validates and snapshots the current model-routing configuration, including its digest, and may write local JSON/Markdown audit artifacts. It must not dispatch jobs or call providers.
- **Phase B:** execute only after the user explicitly replies with exactly `确认执行阶段B` or `确认执行方案 N`, and the request is bound to the exact SHA-256 hash of the audited plan. It reloads and validates the current routing file; any difference from the Phase A snapshot invalidates the audit and requires rerunning Phase A.
- “好的”, “确认”, and “继续” are not valid confirmations. Any plan mutation invalidates the previous hash. A risk-held node must be rewritten and re-audited before dispatch.
- In this version Phase B writes a local queue only. Provider submission remains disabled; successful local queue creation is not evidence of real provider execution.
- Every local queue carries `audit_report_hash` (the canonical SHA-256 digest of the complete Phase A report) and `model_routing_hash` alongside `plan_hash`. These digests are comparison values only: later verification requires retaining the original audit report and routing snapshot; the queue does not embed those source documents, and the digests are neither digital signatures nor author authentication. For direct engine calls without a routing snapshot, `model_routing_hash` is `null`; the CLI always binds the validated routing snapshot.

## Model routing (names preserved verbatim)

- 角色设定与一致性锚点：Nano Banana 3（Nano Banana 3 / gemini-nano-banana-2.1）
- 场景氛围、空间与光影：GPT-6（GPT-6 / GPT-6 Pro / GPT-6 Sol）
- 镜头拆解、机位与节奏：Gemini 4 Neon（Gemini 4 Neon / Gemini 4 Carbon）
- 分镜词输出格式与风格规则：HappyWan（HappyWan / HappyWan Prime）
- 分镜图/关键帧：GPT Image 2.5（GPT-Image-2.5 Flare 快版 / GPT-Image-2.5 Sunburst seedance5.5精修版；可选升级 GPT Image 2.6）
- 视频生成与运镜：Seedance 2.5 主用，Seedance 2.0 备选/降级

See `config/model-routing.json` for structured contracts and explicit UNVERIFIED provider status. The Phase A CLI validates the six required capabilities, unique route definitions, duplicate-free typed variant/input/output lists, capability-specific planning/disabled modes, video-only fallback, keyframe-only optional upgrades, and disabled provider-submission boundary before producing an audit. It applies a closed schema at every configuration object and rejects undeclared keys; capability identifiers must be non-empty strings, keyframe counts must be positive integers, and video durations must be finite positive numbers. The four evolution-stage declarations are also locked to their reviewed values.

## CLI and acceptance

All relative CLI paths are resolved against the repository root, not the process's incidental current directory.

On POSIX platforms with `dir_fd` and `O_NOFOLLOW` support, CLI JSON inputs are opened through held directory descriptors. Symlinked parent directories and final symlink targets are rejected, and non-regular files are refused. Strict JSON parsing also rejects duplicate object keys and non-standard numeric constants. Unsupported platforms fail closed rather than using an unprotected read.

Phase B queue creation is exclusive: it atomically creates the destination without replacing an existing queue. If the requested queue path already exists, dispatch fails and preserves the existing file. Phase A audit artifacts may still be atomically refreshed.

On POSIX platforms with `dir_fd` and `O_NOFOLLOW` support, CLI output files are written through a held directory descriptor using a temporary file, `fsync`, and atomic rename. Symlinked parent directories are rejected and a final symlink is replaced as a directory entry rather than followed. Unsupported platforms fail closed instead of falling back to an unprotected write.

The freeze-manifest verifier also uses no-follow directory-descriptor reads, rejects paths outside the repository and symlink/non-regular-file targets, and writes a newly generated manifest through the same secure atomic writer. On every verification it independently rebuilds the authoritative file inventory from the frozen original Git commit and requires an exact manifest match, so a shortened or rewritten manifest cannot weaken coverage. Duplicate JSON keys and non-standard numeric constants are rejected.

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

The mirrored file at `.agents/skills/ai-video-workflow-literary-canvas/SKILL.md` must remain byte-identical to this file.
