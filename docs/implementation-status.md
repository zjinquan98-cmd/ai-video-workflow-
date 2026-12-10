# Repository Implementation Status

**Repository:** `zjinquan98-cmd/ai-video-workflow-`  
**Branch:** `main`  
**Latest completed full CI run:** [Run #816](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48576967573) — PASS (446 unit/artifact tests, 10 FFmpeg integration tests, continuity scale stress test PASS in 1.205 seconds).  
**CI-tested commit:** `e66f5c0150583e4b84036a8eb0c8848c80e918e6`  
**Scope:** unit/artifact validation, a seven-module M01–M07 orchestration test using an explicitly synthetic adapter, real local FFmpeg integration fixtures, and continuity scale stress test. No live provider submission or user-media visual review occurred.

## Implemented

### Video-platform adapters and normalized router (initial)
- `contracts/video-generation-request.schema.json` and `tools/video_generation_router.py` provide one typed request format and dispatch to Jimeng Visual or Ark Seedance. Muse and LibTV explicitly return `MANUAL_HANDOFF`; unsupported platform options are rejected rather than silently ignored. Router output records the canonical request SHA-256.
- The normalized provider router remains a separate guarded worker stage. The workflow runner now has an optional `--build-video-queue` stage that compiles verified M04 visual prompts plus M05 per-shot audio context into a local queue; it does not submit provider jobs.
- `adapters/jimeng_visual.py` targets the direct 即梦 Visual API through the official Volcengine Python SDK: AK/SK credential configuration, text-to-video, first-frame JPEG/PNG input, task query, bounded polling, HTTPS download, streaming SHA-256, and redacted configuration. It is separate from Ark authentication. Direct submission now fails closed unless an explicit `allow_live_submit=True` authorization is propagated from the router/worker; its standalone CLI requires `--allow-live-submit`. No stale model request key is assumed: `JIMENG_VIDEO_REQ_KEY` must be explicitly configured from the account's currently enabled console product because the official 3.0 Pro product page is marked 下线中. A local config check does not validate entitlement or model lifecycle.
- `adapters/volcengine_video.py` targets the separate Ark Seedance asynchronous task API using Bearer API-key auth: text prompt submission, task query, bounded polling, HTTPS download, streaming SHA-256, and redacted diagnostics. Standalone submission now requires `--allow-live-submit`; the adapter, normalized router, and queue worker enforce explicit paid-submit authorization in layers.
- Downloaders do not forward platform credentials to media URLs; they stream with a 500 MiB cap and refuse overwrite.
- `tests/unit/test_jimeng_visual_adapter.py` injects a fake official SDK service; `tests/unit/test_volcengine_video_adapter.py` uses local HTTP fixtures and mocked media download. These are protocol/logic tests only, not live platform calls or actual video generation.
- Optional official SDK dependency and configuration are documented in `requirements-video.txt`, `.env.example`, and `docs/provider-setup.md`. Exact account entitlement, current model lifecycle confirmation, retry/backoff, workflow-runner integration, and live smoke tests remain outstanding.
- `tools/platform_handoff_bundle.py` validates a mixed-platform request list and atomically compiles per-platform Muse/LibTV handoff Markdown plus a direct 即梦/Ark request file, with a manifest containing request/output hashes, byte sizes, and platform counts. It refuses duplicate shot identities, mixed projects, symlink input, and existing output directories. It does not call any provider or spend credits; direct-provider submission remains a separate explicitly opted-in operation.
- `tools/libtv_handoff.py` compiles normalized LibTV shot requests into a copy-ready Agent Plugin handoff with explicit plugin-installation, OAuth/account, capability/status, model-control, reference-access, downloadable-output, and per-shot credit preflight. It preserves canonical prompts, structured continuity/audio context, and request hashes; it never installs/authorizes the plugin, accesses LibTV, submits jobs, or spends credits. `tests/unit/test_libtv_handoff.py` covers request validation, safe output handling, and preflight content. This is a local compiler test, not a live LibTV plugin test.
- Muse (`https://muse.ai/`) is user-confirmed and uses an explicit agent handoff in this repository. **Account-level generation capability is VERIFIED by the user's 2026-12-10 live test:** after the weekly free allowance showed 100% used, the account successfully generated a 10-second source clip and a 5-second edited delivery clip using the Additional Tokens balance. The user stated the starting 999M balance came from inviting friends, not a purchase. The UI showed 999M before and 997M after; because the display is rounded, the exact token deduction is UNKNOWN and no per-video fixed cost is inferred. The user has now supplied two MP4 uploads in chat (`12449.mp4` and `12450.mp4`). They have not yet been ingested into the repository media archive or independently decoded/visually inspected by the acceptance runner; their technical, visual, and audio acceptance remains NOT VERIFIED. Public API availability is a separate question: the current official Model API catalog does not list a public Muse Video generation endpoint, so no direct API adapter is claimed. `tools/muse_handoff.py` compiles normalized per-shot Muse requests into a copy-ready Markdown package with capability preflight, Secure VM/Confidential VM distinction, explicit quota-pool diagnosis, credit-approval guard, canonical prompts, reference locators, continuity/audio context, per-shot hashes, and completion evidence requirements. It does not access Muse or submit generation. Archived Muse/LibTV and direct-provider outputs now receive a separate metadata-only per-shot acceptance report (`shot-acceptance.json`) for requested aspect ratio, minimum resolution, requested audio-stream presence, and measured duration. The report is registered in the M07 module catalog as a typed evidence artifact. M07 release gate now requires start/midpoint/end extracted frame evidence for every ordered shot, plus one identity-matched, hash-verified media acceptance report per shot. It rejects missing frame coverage, extra shot IDs, malformed IDs, missing or unsafe archive paths, and hash mismatches. Missing acceptance reports are BLOCKED, identity/hash mismatches are FAIL, and review-required shots prevent release PASS. Omitting the archive directory leaves this check NOT RUN. This report is not visual or narrative acceptance. LibTV official Agent Plugin is documented but not installed or authorized in this repository.


### Workflow foundation
- The per-shot task queue serializes state transitions with an exclusive lock file and uses an expected-state compare when claiming PENDING → SUBMITTING. Concurrent workers cannot both claim the same shot. Lock contention fails closed; a stale lock is never auto-deleted because an ambiguous provider submission must be reconciled before retry.

- Provider-neutral external module executor: `tools/module_executor.py`.
- Catalog-driven multi-module orchestrator: `tools/workflow_runner.py`.
  - Includes a no-network `--dry-run` preflight that checks all required producer modules appear earlier in the plan.
  - The complete seven-module plan example passes dependency-order preflight.
  - Optional `--build-video-queue` compiles the M04 `video_generation_requests` artifact and M05 `shot_audio_context` artifact after both modules PASS; both payload hashes and exact ordered shot IDs are checked. It writes a local queue and sidecar report without network calls.
  - Runs ordered task plans and resolves required upstream producer tasks from the module catalog.
  - Calls `WorkflowEngine.check_handoff` for each required producer-consumer edge.
  - Passes persisted upstream artifact files into downstream module requests.
  - Stops the workflow when a producer is not PASS or required artifacts are missing; writes per-task status and a workflow run report.
  - Loads canonical skill instructions and declared input artifact contents.
  - Invokes a configured external adapter using an explicit argv array (no shell).
  - Validates returned envelope identity, module output types, input provenance, module version, and PASS evidence.
  - Persists structured output payloads, rewrites content references, computes SHA-256 hashes, and writes an execution record.
  - Protects existing output directories and does not store adapter environment variables or credentials.
  - Includes `adapters/openai_compatible_chat.py` for OpenAI-compatible Chat Completions endpoints, a placeholder-only `.env.example`, `.gitignore` protection, and a redacted `--check-config` command. CI verifies JSON-mode requests, bearer auth, optional OpenRouter attribution headers, and safe config display through a local HTTP mock; no live provider credentials or requests have been used.
- Provider-neutral external module executor: `tools/module_executor.py`.
  - Loads the canonical skill instructions and declared input artifact contents.
  - Invokes a configured external adapter using an explicit argv array (no shell).
  - Validates returned envelope identity, module output types, input provenance, and PASS evidence.
  - Persists structured output payloads, rewrites content references, computes SHA-256 hashes, and writes an execution record.
  - Protects existing output directories and never stores adapter environment variables or credentials.
  - Provider adapter code is implemented, but no real provider credentials or live requests have been configured or executed.
- Seven canonical skill specifications and seven byte-for-byte synchronized `.agents/skills/` project copies.
- Versioned module exchange envelope, seven-module catalog, typed artifact outputs, and handoff rules.
- Executable artifact validator: `tools/validate_artifact.py`.
- Executable catalog-driven workflow router: `tools/workflow_engine.py`.
- Domain contracts for shot specs, character/prop state, audio cues, edit timelines, ordered continuity sequences, spatial sequences, media evidence, external module execution requests, and workflow run plans/reports.


- `tools/video_task_worker.py` dispatches guarded direct provider requests, polls asynchronous tasks, downloads media, archives the original bytes, and only marks a task SUCCEEDED when a real archived file exists. Its `complete-manual` command also probes and archives an actual Muse/LibTV result file before closing a manual handoff, without inventing a provider task ID.

- `tools/video_task_worker.py complete-manual-batch` imports multiple actual Muse/LibTV result files from a task-ID mapping manifest. It preflights all entries, enforces media-root containment and rejects symlinks, duplicate task/file mappings, unknown or non-manual tasks; then archives/probes each file and creates per-shot metadata acceptance. Partial runtime failures are reported per shot without discarding prior imports. The command makes no provider calls and does not create provider task IDs. Contract/example: `contracts/manual-media-import-manifest.schema.json`, `examples/manual-media-import-manifest.example.json`. This is tested with mocked media archive/probe functions; actual user videos still require real FFmpeg/ffprobe and visual/release review.

### M04/M05 per-shot queue handoff
- `contracts/video-generation-manifest.schema.json` defines one canonical prompt and platform per shot, with required character, wardrobe, prop, spatial, camera, lighting, audio, and continuity context.
- M04 declares `video_generation_requests` and passes it to M05 through the catalog handoff.
- `contracts/shot-audio-context.schema.json` requires M05 to return one sound/synchronization plan for each exact M04 shot ID and order, with cue IDs.
- `tools/shot_request_builder.py` verifies M04/M05 PASS envelopes, artifact SHA-256 values, project identity, exact ordered shot coverage, schema validity, and safe paths. It merges the M05 audio plan into the provider-facing prompt while preserving structured continuity metadata.
- `tools/workflow_runner.py --build-video-queue` performs this local-only queue stage after the configured module run. It never submits paid jobs; provider submission remains separately guarded by `tools/video_task_worker.py`.

### Cross-shot continuity
- `tools/continuity_engine.py` validates character identity/state lineage, event-backed costume/accessory/physical/action/scene/position changes, prop ownership/transfers/state/location/presence, axis crossings, screen direction, eyelines, anchors, camera paths, action-cut blocking, lighting, and lens changes.
- `tools/merge_continuity_sequence.py` merges M02 character/prop data with M03 spatial shot data, requires matching project IDs and exact ordered shot coverage, validates before writing, persists atomically, and validates the persisted output.
- M02 -> M03 -> M04 -> M06/M07 typed continuity flow is registered in the module catalog.

### Actual media evidence and inspection
- The M07 release gate requires the approved M06 edit timeline and frame sample plan, the original reviewer-authored assessment input, and per-shot archive evidence. It rebuilds the sample plan and reviewer report at release time and verifies frame files on disk; omitted provenance inputs are NOT RUN and prevent PASS.
- `tools/frame_sample_plan_builder.py` builds a deterministic three-point-per-clip visual review plan from the approved M06 edit timeline, converting seconds/milliseconds/frame timebases and requiring explicit safe `shot_id` values on video clips.
- `tools/release_gate.py` rebuilds the frame plan from the supplied M06 edit timeline and compares the approved plan plus every extracted sample's ID, shot ID, purpose, and timestamp. Missing timeline/plan is NOT RUN and prevents release PASS; malformed inputs are BLOCKED; mismatches are FAIL. The generated plan is registered as an M07 artifact and feeds the actual-video frame sampler; it does not inspect image semantics. The canonical editing and validation skills, plus their `.agents/skills/` discovery copies, now require every M06 video clip to carry the authoritative M04 `shot_id`, generate three review samples per clip, and block M07 release when any ordered shot lacks start/midpoint/end frame evidence.
- `tools/media_hash.py` provides streaming SHA-256 identity for source media.
- `tools/media_frame_sampler.py` extracts reviewer-selected frames from actual video with ffmpeg, probes dimensions, hashes image bytes, and writes a validated evidence manifest bound to the source video's SHA-256.
- `tools/release_gate.py` re-verifies every extracted frame image at release time: safe in-directory non-symlink path, unique sample/image identity, byte size, SHA-256, actual JPEG/MJPEG codec, full FFmpeg decode with `-xerror`, decoded pixel dimensions, sample-count consistency, and timestamp inside source duration. Corrupt/non-JPEG/undecodable evidence BLOCKS release; hash or decoded-dimension mismatches FAIL. `tools.media_frame_sampler.probe_frame` is shared by extraction and release-time verification. CI includes real ffprobe/FFmpeg tests for a generated JPEG and rejection of non-JPEG bytes.
- `tools/visual_review_assistant_pack.py` compiles a frame-evidence/continuity-context packet for a multimodal vision model. It validates the frame manifest, canonical continuity sequence, project identity, sample-to-shot membership, safe regular frame files, file sizes, and SHA-256; binds each frame to approved character/prop states, shot specs, camera-side/eyeline/screen-direction context, and planned events. Its candidate response format permits only observations, evidence details, confidence, and mandatory human confirmation; it explicitly excludes PASS/FAIL/release decisions. This is a packet compiler only: no vision model is called, no image is uploaded, and no human review input is authored. Human findings still flow through `tools/visual_review_validator.py` and M07.

- `adapters/openai_compatible_vision_review.py` explicitly submits the packet's actual JPEG frames as base64 `image_url` content to a configured OpenAI-compatible vision-capable Chat Completions endpoint. Submission requires `--submit`; it rechecks in-directory regular files, JPEG decode, dimensions, sizes, and SHA-256; caps each request at 8 frames, 4 MiB per frame, and 20 MiB total; validates the model's candidate-only JSON against the packet schema and rejects out-of-packet sample IDs/categories. It does not create human decisions or release verdicts. Unit tests use a local HTTP mock; an integration test creates a real JPEG with FFmpeg, verifies it with ffprobe/FFmpeg, and transmits it only to a local mock endpoint. No live model, credentials, external image upload, or billing has been tested.
- `tools/vision_review_batch.py` partitions large evidence packets into bounded batches (≤8 frames, ≤4 MiB/frame, ≤20 MiB/batch), prevalidates and stages every JPEG before any submission, checkpoints per-batch packet/image hashes, attempts, provider response IDs/model/usage, and candidate hashes, resumes without resending successful batches, and combines only complete successful candidate outputs, then automatically runs exact-deduplication/evidence indexing, generates an intentionally incomplete human decision worksheet template, and checkpoints all output hashes in the run manifest. An exclusive sibling lock prevents concurrent workers from submitting the same workspace; a crash leaves the lock for manual reconciliation. It records `SUBMITTING` before network I/O; exceptions/crashes are treated as ambiguous `UNKNOWN` and are never automatically retried. Retrying one FAILED/UNKNOWN batch requires an explicit batch ID plus duplicate-charge acknowledgement. This does not guarantee provider idempotency or reconcile invoices; human confirmation and M07 remain required.
- `tools/visual_review_candidate_aggregate.py` validates model candidates against the packet schema, removes only exact normalized duplicates, preserves the canonical candidate-response shape for the human-confirmation compiler, and writes a separate evidence index linking findings to sample/shot/time/purpose. It flags multiple distinct findings for one frame/category, same-frame finding-plus-unobservable conflicts, and a narrow heuristic set of opposing state markers across frames in one shot. Flags are triage hints only—not semantic verdicts or reviewer statuses. The human reviewer still decides every retained finding and all eight frame categories.
- `tools/vision_review_batch.py` now optionally accepts the exact `--manifest` used to compile its source packet. Before any image transmission, it validates the full frame-manifest contract, packet/manifest identity, and SHA-256 binding; mismatch blocks all provider calls. After all vision batches succeed and candidate aggregation/template generation complete, it automatically builds the offline `human-review-workspace.html` for packets up to 200 frames. The HTML SHA-256 is recorded in the batch run manifest and rechecked on resume; tampering or manifest drift blocks reuse. A completed READY workspace remains READY during non-submitting resume. Without a manifest it explicitly reports `NOT_GENERATED_MANIFEST_REQUIRED`; above 200 frames it reports `NOT_GENERATED_FRAME_LIMIT`. This does not change the mandatory human-confirmation, visual-review validator, or M07 gates.
- `tools/visual_review_html.py` builds a self-contained offline browser worksheet from the review packet, deduplicated candidates, and frame manifest. It verifies packet/manifest identity, manifest hash, each JPEG's SHA-256/size/full decode/dimensions, and enforces frame/per-image/total-image caps before embedding evidence. Reviewers can inspect evidence and complete all candidate dispositions, unobservable acknowledgements, and eight per-frame category assessments. Version-1 resumable drafts support valid newline-terminated JSON export/import, best-effort browser-local autosave, and an independently registered `visual_review_draft` JSON Schema contract that permits partial states without conflating them with final human decisions; the browser-local storage key also includes the candidate-file SHA-256 so distinct candidate sets do not share an autosave slot. Imports are bound to project/video identity plus packet, frame-manifest, and candidate SHA-256 values, and reject mismatches or malformed/incomplete structures before restoring. Documentation now distinguishes portable JSON drafts from best-effort browser-local recovery. Drafts remain partial working state and cannot satisfy human confirmation or M07. The page makes no network requests, makes no release decision, and refuses output overwrite. Mobile worksheet support adds a <=640px single-column layout, 44px minimum touch targets, 16px form controls, section/per-frame quick navigation, reduced-motion handling, and a confirmation plus temporary button lock before final human-decision export; these are source-level safeguards, not a verified Android-device test. Added `docs/android-visual-review-manual-acceptance.md` with 13 explicit Android browser cases, including screen-reader control-name checks, environment/evidence capture fields, and a strict PASS/FAIL/NOT RUN rule; device execution remains NOT RUN until a real device report is recorded. The worksheet now assigns explicit accessible names to per-category status selectors and notes fields, groups each category for assistive technology, and labels candidate disposition/notes controls. These are source-level accessibility improvements; TalkBack and real-device behavior remain NOT VERIFIED. Importing a draft over any existing reviewer input now requires a separate overwrite confirmation; a rejected import or cancelled overwrite leaves the current form untouched. CI run #501 passed with 302 unit tests, 7 integration tests, and the 200-shot synthetic continuity stress test (1.869 seconds). Follow-up CI run #503 also passed after adding sticky-header scroll offsets to the mobile quick-jump targets: 302 unit tests, 7 integration tests, and the 200-shot synthetic continuity stress test (1.438 seconds). The final human-decision export must still pass `visual_review_human_confirm` and M07 provenance validation. CI run #496 passed after adding the standalone draft schema and regression tests: 302 unit tests, 7 integration tests, and the 200-shot synthetic continuity stress test (1.093 seconds). This CI does not constitute an actual Android browser/device test.
- `tools/media_acceptance_pipeline.py` now composes edit-timeline validation, continuity-sequence validation, objective FFmpeg technical QC, deterministic frame sampling, hash-bound frame evidence, an evidence-linked packet, an offline manual-review HTML worksheet, and a no-provider vision-review workspace. It always reports `READY_FOR_HUMAN_REVIEW`, never an overall quality PASS; it makes no provider call, sends no media, and makes no release decision. The integration suite exercises the generated worksheet's synthetic human-decision handoff through the real compiler and visual-review validator. `docs/media-acceptance-pipeline.md` documents the subsequent measured-sync and authoritative M07 release-gate handoff. Synthetic fixture results validate software wiring only, not human judgment or production-media quality.
- `tools/visual_review_human_confirm.py` generates an intentionally invalid human decision worksheet with explicit `REQUIRES_*` sentinels, then compiles a completed worksheet plus AI candidate output into the existing `visual-review-input.json` contract. It verifies packet/manifest identity and hashes, re-hashes actual frame bytes at confirmation time, requires a human disposition for every AI finding and unobservable item, requires all eight explicit category statuses for every frame, and enforces confirmed→FAIL and needs-recheck/unobservable→BLOCKED or NOT RUN. AI candidate text never supplies reviewer status. No model call or release approval occurs.
- `tools/visual_review_validator.py` binds reviewer-authored assessments to exact frame hashes, re-hashes on-disk evidence, requires one assessment per frame, and blocks PASS if any category is FAIL, BLOCKED, or NOT RUN.
- `tools/release_gate.py` also re-runs `tools.visual_review_validator` against the original reviewer-authored input (`--visual-review-input`) and current frame manifest, then compares the regenerated report to the submitted report. Missing provenance input is NOT RUN and prevents release PASS; invalid input is BLOCKED; report/input disagreement is FAIL.
- Visual review categories: character identity, wardrobe, prop continuity, screen direction, eyeline, spatial continuity, lighting continuity, and camera continuity.
- `tools/media_sync_analyzer.py` uses ffprobe/ffmpeg to extract the actual audio track, measures sustained RMS onset, and computes signed audio-minus-reviewer-visual-event offsets against declared tolerance. Reports include the source video's SHA-256.
- `tools/media_qc_analyzer.py` runs FFmpeg blackdetect, freezedetect, silencedetect, and volumedetect on actual media; reports are bound to project ID, asset ID, and source-video SHA-256. Detected intervals produce REVIEW_REQUIRED rather than automatic defects because black, freeze, and silence may be intentional.
- `tools/release_gate.py` aggregates structured continuity, visual review, measured A/V onset, technical QC, and source-media identity. It produces PASS only when every required check passes and returns REVIEW_REQUIRED for unresolved technical QC intervals. It requires matching source-video SHA-256 across frame, sync, and QC evidence, and verifies the visual review references the exact frame manifest. It fails closed when the check list is empty or contains unknown statuses, and rejects symlinked evidence inputs.
- M07 catalog outputs include `media_frame_evidence`, `visual_review_report`, `media_sync_report`, `media_technical_qc_report`, and `release_gate_report`.

### Evidence contracts
- Frame plans and manifests: `contracts/frame-sample-plan.schema.json`, `contracts/media-frame-evidence.schema.json`.
- Human visual review: `contracts/visual-review-input.schema.json`, `contracts/visual-review-report.schema.json`, `contracts/visual-review-human-decisions.schema.json`.
- Audio synchronization: `contracts/sync-marker-set.schema.json`, `contracts/media-sync-report.schema.json`.
- Technical media QC: `contracts/media-technical-qc-report.schema.json`.
- Release aggregation: `contracts/release-gate-report.schema.json`.
- Runnable examples: `examples/frame-sample-plan.example.json`, `examples/sync-marker-set.example.json`, `examples/module-execution-request.example.json`, `examples/workflow-run-plan.example.json`, `examples/full-production-workflow-plan.example.json`, and M02/M03 continuity examples.

## Executed verification

- Latest offline human-review workspace CI: PASS — 297 unit tests, 7 FFmpeg/ffprobe integration tests (including real JPEG generation, decode, hash verification, and byte-exact HTML embedding), 200-shot continuity stress test 1.177 seconds. [Run #472](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48494120105), code commit `c4f4f04d2bd7fc9d606dc78d2ca08f751ebdc376`.

| Check | Result | Evidence |
|---|---|---|
| Seven skill copies synchronized | PASS | Run #350 |
| Module catalog, schemas, and typed handoffs | PASS | Run #283 |
| Continuity engine, merger, and routing tests | PASS | Run #283 |
| Media sync, frame sampler, technical QC, visual review, release-gate, and external module adapter tests | PASS | Run #283 |
| Complete unit suite | PASS — 308 tests | [Run #541](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48515501083) |
| ffmpeg/ffprobe integration suite | PASS — 9 tests, including media acceptance preparation and synthetic human-review compiler/validator handoff | [Run #541](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48515501083) |
| Integration coverage | PASS — real synthetic FFmpeg/FFprobe archive and per-shot acceptance; M07 PASS/REVIEW_REQUIRED and tamper-induced FAIL paths; plus six-frame packet → local mock vision endpoint → batch aggregation/HTML → human disposition → validator → full ten-check M07 PASS pipeline | [Run #511](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48502346217) |
| Continuity scale test | PASS — 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events in 1.639 seconds | [Run #541](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48515501083) |

**Important test boundary:** the media integration suite generates a synthetic MP4 and runs real ffprobe/ffmpeg against it. The per-shot acceptance report is generated from the archived media's actual probed metadata. The M07 test then changes reviewer input, archived media bytes, and frame bytes separately and confirms the gate fails closed. The visual-review integration suite additionally executes the candidate-only model protocol against a local mock endpoint, completes a human-confirmed review, and feeds the resulting validator report into a complete synthetic M07 release gate with all ten checks PASS; it validates wiring and safeguards, not model judgment quality. This verifies the tested software/provenance paths only; it does not constitute acceptance of a user-produced or live AI-generated video. The continuity scale test uses synthetic structured JSON.

## Partially implemented

| Capability | Current scope | Remaining work |
|---|---|---|
| External module execution | Provider-neutral executor, OpenAI-compatible adapter, ordered multi-module runner, catalog handoffs, and local mock tests | Actual AI provider credentials, billing, live model execution, and Codex runtime integration remain NOT RUN |

| Capability | Current scope | Remaining work |
|---|---|---|
| A/V synchronization | Actual audio onset measured against reviewer-authored visual timestamps using configurable RMS threshold | Automatic visual event detection, dialogue recognition, phoneme alignment, lip-sync measurement, long-form drift analysis |
| Visual continuity review | Real frames extracted and SHA-256 bound to human review records; release gate checks completeness and provenance | Automated vision-based semantic review; reviewer judgment is not machine-verified |
| Technical media QC | Actual black/freeze/silence interval detection and sample-level volume metrics | True-peak, integrated loudness compliance, codec artifact/perceptual quality checks |
| Release aggregation | Evidence identity, continuity, visual review, sync, and technical QC are combined into a single gate | Actual production video run and human disposition of intentional QC findings |

## Not implemented or not run

| Capability | Status |
|---|---|
| Runtime discovery and invocation of skills in an actual Codex project | NOT RUN |
| AI/model-backed execution of the seven creative modules | NOT IMPLEMENTED |
| Automatic retrieval and persistence of live M02/M03/model outputs | NOT IMPLEMENTED |
| Live module-to-module integration using actual creative outputs | NOT RUN |
| Video generation/rendering and audio mixing/export pipeline | NOT IMPLEMENTED |
| Automated semantic inspection of identity, wardrobe, props, eyelines, screen direction, and camera continuity | NOT IMPLEMENTED |
| Automated speech/phoneme/lip-sync analysis | NOT IMPLEMENTED |
| End-to-end generated-media acceptance using a real production video | NOT RUN |

## Video-platform integration status

A platform integration strategy is documented in [video-platform-integration.md](video-platform-integration.md).

| Platform | Current verified route | Repository status |
|---|---|---|
| Muse (`https://muse.ai/`) | User-confirmed platform URL; manual agent handoff only, no direct API verified in this repository | MANUAL HANDOFF / NOT CONNECTED |
| 即梦 | Direct official Volcengine Visual SDK adapter plus separate Ark Seedance adapter | ADAPTER IMPLEMENTED / LIVE AUTH NOT RUN |
| LibTV | Official LibTV Agent Plugin installation and account-authorization flow | DOCUMENTED / NOT INSTALLED OR AUTHORIZED |

No platform has been live-authenticated from this repository. No real video generation has been run. Third-party account-automation bridges are excluded unless separately reviewed and explicitly approved.

## Run locally

Install Python dependency and ffmpeg/ffprobe:

```bash
python -m pip install -r requirements-dev.txt
# Install ffmpeg separately and ensure ffmpeg + ffprobe are on PATH.
```

Run automated checks:

```bash
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/integration -v
python tests/stress/test_continuity_scale.py
```

The final evidence-aggregated gate requires:
- M04 complete continuity sequence.
- M07 frame evidence manifest and matching human visual review report.
- M07 measured media sync report.
- M07 technical media QC report.
- The same video file and SHA-256 across all media evidence.

See `docs/release-gate.md` for the complete command and status interpretation.

## Final acceptance boundary

Frame extraction proves which frame bytes were captured. The visual review validator proves the supplied review covers those exact bytes and categories; it does not prove the reviewer's judgment is correct. Audio onset analysis measures the extracted waveform against reviewer timestamps, not visual timing automatically. Technical QC detects measurable intervals but does not decide whether they are editorially intentional. A release-gate PASS on synthetic fixtures validates the aggregator logic, not a production video's quality.


### Latest review-source and Android checklist follow-up
- The user reconfirmed the compilation order: the first work is the 10-second Muse source, followed by the 5-second edited version. `docs/external-video-review-source.md` records that order as user-provided editorial metadata; exact encoded cut timing remains NOT VERIFIED until media timestamps/frames are inspected.
- The Android manual acceptance result template now includes the MOB-13 TalkBack/screen-reader case. It remains NOT RUN because no physical-device test evidence is available.
- Documentation-only commits: `ce8431dd79b007adac85db1e3644a5dd0930f5d6` and `d704be2e74c349ce196eb86d36ed7d67700a2470`. GitHub Actions returned no workflow runs for either docs-only commit; the latest verified code CI remains Run #543.

### Latest mobile worksheet accessibility update
- `tools/visual_review_html.py` now exposes explicit accessible names for each per-frame category status selector and notes field, groups category controls with an accessible label, and labels AI-candidate/unobservable decision and notes controls.
- `tests/unit/test_visual_review_html.py` asserts these accessible-name hooks are present in generated worksheet HTML.
- Verified CI run #543 completed successfully for code commit `7a4ccdbf7a5f20c5bd7c9d5c36c9a029274a1edc`: unit tests, integration tests, and continuity scale stress test all passed.
- Android manual acceptance worksheet expanded to 13 cases. MOB-13 (TalkBack/screen-reader labels) remains NOT RUN; no physical Android browser test is claimed.
- Documentation-only follow-up commit: `167d8a07d48906bb654c378969cbadaae076aaab`.

## Platform handoff capability preflight (2026-12-10)

The platform bundle compiler now fails before writing artifacts when a request contains options that the current direct adapter cannot honor:
- Jimeng Visual: `duration_seconds`, `resolution`, and `generate_audio` are rejected; `reference_assets` are rejected (only `first_frame_path` is currently wired); prompts above 800 characters are rejected.
- Volcengine Ark: `first_frame_path` and `reference_assets` are rejected until reference upload is implemented.
- Muse and LibTV remain manual agent handoffs; their canonical prompts and declared continuity/audio/reference context remain in their handoff artifacts.

This preflight mirrors known local adapter/router constraints; it is not a live provider capability or entitlement check. No provider submission or credit use occurs during bundle compilation.

Verification:
- Code: `tools/platform_handoff_bundle.py`, commit `741859e31384f9c5f310737408b91b61172c4983`.
- Unit tests: `tests/unit/test_platform_handoff_bundle.py`, commit `1b3477617ccef37221ffc1132b90ef998a991a3f`.
- Documentation: `docs/video-platform-integration.md`, commit `28afc82cde5f7adc47792eba1b8b6ceeaa08d1bb`.
- Latest validation commit: `1b3477617ccef37221ffc1132b90ef998a991a3f`; GitHub Actions run #548 completed SUCCESS: 312 unit tests, 9 integration tests, and continuity stress test (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; 1.161 seconds).
- Two earlier CI attempts exposed incomplete test fixtures (missing shot IDs); those fixtures were corrected before the successful run. No failing test is represented as passing.

## Versioned media assets and verified derivative lineage (2026-12-10)

A shot archive can now retain an original and one or more separately identified derivatives without overwriting the canonical source:
- The default `asset_id=source` preserves the established `<project>/<shot>/source.mp4` path used by the release-gate handoff.
- Additional versions are stored under `<project>/<shot>/assets/<asset-id>/`, each with an independent media manifest and SHA-256.
- Derivatives declare `parent_asset_id`; the archiver validates the parent manifest, verifies project/shot/asset identity, hashes the parent's actual archived bytes, and requires the hash to match the manifest before accepting the child.
- The manifest records `asset_role`, `parent_asset_id`, and `parent_asset_sha256`, and is checked against `contracts/media-archive-manifest.schema.json`.
- Example workflow: archive the 10-second original as `source`, then archive the edited 5-second cut as `asset_id=cut-5s`, `asset_role=derivative`, `parent_asset_id=source`. This establishes byte-level identity and declared lineage; actual trim boundaries still require measured media/timeline review.

Verification:
- Latest code commit: `d49d71c9b00a8a16e78e9322393bcab10b2bd17c`.
- Latest test commit: `65a06898e0d3044122d61943ccebde14d8d4e885`.
- GitHub Actions run #557 completed SUCCESS: 317 unit tests, 9 integration tests, and continuity stress test (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; 1.815 seconds).
- Run #553 initially exposed missing test imports; fixed in the subsequent commit. Run #557 validates the final code and tests.
- No real Muse/LibTV video was archived in this repository run; this is software-level validation using test fixtures, not a real-media acceptance result.

## M06 timeline-to-source asset provenance (2026-12-10)

Implemented:
- Archive manifests now carry an explicit `asset_version` in addition to `asset_id`; `tools.media_archive --asset-version` writes it.
- New `tools.timeline_asset_provenance` verifies every video clip's project/shot/asset/version identity against the archive, recomputes file size and SHA-256, probes actual media duration, and checks source trim bounds plus source/timeline duration mapping.
- `tools.media_acceptance_pipeline --asset-archive-root` runs this check before creating the offline review workspace and writes `timeline-asset-provenance-report.json`.
- `tools.release_gate --asset-archive-dir` adds a mandatory provenance check. If omitted it is NOT RUN and the overall release cannot PASS; mismatches/tampered bytes are BLOCKED.
- The current M06 schema has no playback-speed field. Therefore source duration must equal timeline clip duration within 1 ms; unsupported speed changes are rejected rather than inferred.

Test coverage added for exact identity/version, tampered bytes, wrong shot/version, out-of-bounds trims, frame-based timebase conversion, symlink/path traversal rejection, and end-to-end offline acceptance using two archived source assets.

Verification:
- Latest code/test commit: `f3fe252e16c88404253be54a5ebf87e385a77b7d` (followed by documentation-only updates).
- GitHub Actions run #576 completed SUCCESS: 330 unit tests, 9 integration tests, and continuity stress test (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; 1.559 seconds).
- The integration release tests now pass `--asset-archive-dir` for both clean and review-required paths; per-shot acceptance reports remain at the canonical shot root while individual media versions remain under `assets/<asset_id>/`.
- Earlier runs exposed two test-integration issues (tamper fixture changed file size before reaching hash verification; acceptance report was written inside the asset-version subdirectory instead of the canonical shot root). Both fixtures were corrected before run #576; no failed run is marked successful.
- CI validates synthetic media and archive fixtures. It does not verify the user's real Muse video or confirm visual trim content.
## Final render provenance receipt (2026-12-10)

Implemented:
- New `tools/render_provenance.py` creates a post-render receipt only after verifying every M06 video source reference against the archive and probing the final MP4.
- Receipt binds the final file name, byte size, SHA-256 and measured duration; exact timeline file SHA-256 plus full timeline snapshot; renderer name/version (operator-declared); and per-clip source asset ID/version/SHA-256/source interval.
- The receipt rejects a final duration that differs from the timeline's final video endpoint by more than 50 ms.
- M07 release gate accepts `--render-receipt`, rechecks final MP4 hash/size/duration, timeline snapshot/hash, and all current source asset hashes. Missing receipt is NOT RUN and prevents PASS; stale or mismatched evidence is BLOCKED.
- Unit coverage exercises valid receipt, replaced final video, modified timeline, modified source bytes, duration mismatch, and missing/insufficient release evidence. FFmpeg integration fixtures exercise receipt creation and release-time revalidation.

Evidence boundary:
- Receipt is a post-render operator record, not a signed renderer-native execution log. It binds bytes and declarations but cannot independently prove the renderer consumed the declared timeline or that the output pixels/audio realize each edit, transition or cue.
- CI uses synthetic local FFmpeg fixtures only. No real Muse/LibTV production render was generated or visually inspected by this change.
- No provider submission, credit spend, purchase, subscription, or external video generation was performed.

### Post-render delivery conformance hardening (2026-12-10)
- Render receipt creation now requires the approved M06 timeline to declare container, video codec, resolution, and frame rate. It probes the final file and checks those values; optional declared audio codec, sample rate, and channel count are checked as well.
- Receipt contract now requires a PASS delivery-validation record. Release-time verification repeats the comparison against the current final MP4 and approved timeline profile.
- Added negative tests for codec, resolution, audio-stream, and missing-profile mismatches.
- GitHub Actions run #598 completed SUCCESS on code commit `420824f9f8fc1a9271cddc6b51ff9f455f7b9bbc`: 341 unit tests, 9 integration tests, and the continuity scale stress test all passed. The stress fixture covered 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events in 1.418 seconds.
- The follow-up integration fix passed all three release-gate scenarios (clean PASS, review-required, and clean rerun). Earlier failures are retained as failed runs and are not represented as passing.

The approved M06 timeline must include a `delivery` profile declaring at least container, video codec, resolution, and frame rate. The receipt probes the final MP4 and checks these fields against actual ffprobe metadata; optional declared audio codec, sample rate, and channel count are also enforced. Missing or mismatched delivery specifications block receipt creation.

### Paired source-to-render frame evidence (2026-12-10)
- Added `tools/source_render_frame_compare.py` to extract deterministic source/final pairs at 5%, 50%, and 95% of each M06 video clip. Source and output timestamps are independently mapped from source and timeline intervals.
- Each pair records clip/shot/asset/version identity, source asset SHA-256, source/render timestamps, and independent JPEG hashes, byte sizes, and decoded dimensions. The manifest also binds the exact timeline and final MP4 hashes.
- Generates a self-contained offline HTML side-by-side worksheet. Integrated it into `media_acceptance_pipeline` when the source archive is provided; otherwise the stage is explicitly NOT RUN.
- Added a JSON Schema contract, validator registration, unit tests for timestamp mapping/tamper detection/unsafe IDs, and an FFmpeg integration assertion for six pairs across two clips.
- The comparison does not automatically score similarity or prove transitions/motion/audio/edit semantics. Human visual review remains required.
- Verified in GitHub Actions run #625: 352 unit tests, 9 FFmpeg integration tests, and continuity scale stress test passed. The stress fixture covered 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events in 1.994 seconds.
### Release-time paired source/render evidence revalidation (2026-12-10)

- Added deterministic revalidation to `tools/source_render_frame_compare.py`: it checks every stored source/final JPEG's path, size, SHA-256 and decoded dimensions; checks the side-by-side HTML artifact's SHA-256 and size; then rebuilds all pairs from the current final MP4, M06 timeline and hash-verified source archive in a temporary directory and compares the complete regenerated manifest.
- Integrated the check into M07 as `source_render_frame_comparison` via `--source-render-comparison`. Missing evidence is NOT RUN; unsafe, stale, tampered or non-reproducible evidence is BLOCKED.
- Release check PASS means the evidence can be reproduced byte-for-byte from current inputs. It does not assert visual similarity or edit correctness; human review remains required for creative judgement.
- Expanded unit tests for successful rebuild and tampered JPEG/HTML rejection; FFmpeg integration fixtures now generate paired evidence and submit it to M07.
- GitHub Actions run #625 completed SUCCESS on code commit `cabcaf3505748cf1d2abe8c0daef5a856473190b`: 352 unit tests, 9 FFmpeg integration tests, and the continuity scale stress test passed. The stress fixture covered 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events in 1.852 seconds.
- Earlier runs #619–#624 exposed test-expectation and missing-integration-argument issues; the failures were corrected and are retained as failed runs. Run #625 is the successful verification of the corrected implementation.
- No real Muse/LibTV final render was generated or inspected.
### Temporal motion and cut-boundary quality review (2026-12-10)

- Added `tools/temporal_review.py` with hash-bound evidence generation, human review validation, and release-time deterministic regeneration.
- Per clip, the worksheet includes five summary frames at 10/30/50/70/90 percent; it also samples the timeline at a default 0.5-second interval and densifies adjacent cut boundaries with 0.1-second samples across a 0.5-second window on either side. A configurable 5,000-frame default ceiling prevents unexpectedly huge review workspaces; the tool fails closed rather than truncating.
- Added six explicit human quality categories per clip: motion coherence, physical plausibility, temporal stability, anatomy/geometry stability, prompt adherence and style fidelity. Every FAIL/BLOCKED/NOT RUN requires notes. AI output is not involved and no automated visual-quality verdict is claimed.
- M07 now accepts the temporal manifest, human-authored review input and validated report, rebuilds the current temporal frame evidence, checks every image/HTML artifact, and regenerates the review report before accepting the check.
- Added schemas, unit tests, and FFmpeg integration fixtures. Verified by GitHub Actions run #663: 362 unit tests, 9 FFmpeg integration tests, and the continuity scale stress test passed. Fixtures are synthetic and do not constitute a real Muse video review.

### Dense temporal motion and cut-boundary review (2026-12-10)
- Extended the existing canonical `tools.temporal_review` workflow rather than creating a parallel review system. It retains the five summary frames per clip and adds default 0.5-second motion samples throughout each video clip.
- For adjacent hard cuts on the same track, adds a 0.5-second window on either side at 0.1-second intervals (up to 11 frames per cut). Gaps, overlaps and transitions are not silently treated as hard cuts.
- The temporal manifest now binds each dense frame to video/timeline/source archive identity, clip/shot/track, render/source timestamps, purpose, optional cut-boundary ID, JPEG SHA-256, byte size and decoded dimensions. The offline HTML presents ordered motion and cut-boundary sequences.
- Human review validation and M07 release-time verification check the dense frame bytes and deterministically rebuild the complete manifest using its recorded sampling profile. The default frame cap is 5,000; exceeding it blocks rather than silently dropping evidence.
- Integrated the temporal evidence builder into `media_acceptance_pipeline` when a source archive is supplied. It creates `temporal-review/temporal-review-manifest.json` and `temporal-review/temporal-review.html`; it does not create human judgments.
- This is still sampled evidence, not frame-by-frame motion analysis. It cannot independently judge motion coherence, physical plausibility, camera movement, transition quality, prompt adherence or audio. Human playback and review remain mandatory.
- Verified by GitHub Actions run #663: 362 unit tests, 9 FFmpeg integration tests, and the continuity scale stress test passed. The M07 integration path revalidated temporal evidence on clean and review-required release paths. Fixtures are synthetic and do not constitute a real Muse video review.



### Muse quota-evidence reconciliation and handoff regression (2026-12-10)

- Updated `tools/muse_handoff.py` to include the user-reported live account test: 10-second generation succeeded while weekly free quota showed 100% used; Additional Tokens UI changed from 999M to 997M; user reported no purchase or cash payment.
- The handoff explicitly limits this evidence to the one account/test. Exact token debit, per-video price, current balance and future availability remain UNKNOWN; it requires fresh UI preflight and explicit approval before any potentially credit-consuming action.
- Updated `tests/unit/test_muse_handoff.py` to assert the corrected evidence and uncertainty boundaries.
- CI run #678 passed on `91917a779ea8a81d3e8498f00a3eced3a799cbf7`: 364 unit/artifact tests, 9 FFmpeg integration tests, and continuity scale stress test PASS.
- This verifies the handoff compiler and its regression test only. It does not access Muse, submit a generation, inspect the user's MP4 bytes, or complete visual/audio acceptance.

## Stage 7 — integration verification progress (2026-12-10)

- Added `test_full_seven_module_workflow_routes_all_handoffs` in `tests/unit/test_workflow_runner.py`.
- The test executes the complete M01–M07 ordered plan through an explicitly synthetic adapter, verifies seven PASS envelopes and execution records, checks persisted artifact files, and confirms M07 receives upstream artifacts from M01–M06 (22 required references).
- CI #680 passed: 365 unit/artifact tests, 9 FFmpeg integration tests, and continuity scale stress test PASS.
- This closes the automated orchestration/contract integration test gap only. It does not establish that live AI agents authored the artifacts, that any provider generated media, or that a finished video passed visual/audio review.
- Stage 7 remains OPEN pending live creative execution where authorized, actual media import/render provenance, and final media acceptance evidence.


### Stage 7 — final delivery gate: full-duration human audio listening evidence (2026-12-10)

- Added `contracts/audio-review-input.schema.json` and `contracts/audio-review-report.schema.json`, plus the `examples/audio-review-input.example.json` checklist template.
- Added `tools/audio_review_validator.py`. It probes the final media with ffprobe, requires an audio stream, binds the review to the exact final MP4 filename and SHA-256, checks the full-playback duration against the probed video duration (100 ms tolerance), and validates ten listening categories: dialogue accuracy, speaker attribution, intelligibility/pronunciation, voice consistency, Foley/effects, ambience continuity, music balance, clipping/distortion/noise, channel integrity, and perceived A/V sync.
- M07 now includes the `audio_listening_review` check. It revalidates the original reviewer input and compares the submitted report against a freshly generated report for the current final video. Missing evidence is NOT RUN; stale hash, mismatched project/asset identity, or report disagreement prevents release PASS; any failed listening category propagates FAIL. Both the input and validated report are required.
- The current validator supports the first audio stream (ordinal 0). It verifies evidence binding and checklist completeness, not reviewer identity, honesty, or the correctness of subjective judgments. It does not replace measured A/V onset, stream integrity, loudness/clipping analysis, or direct playback.
- Updated both release-gate integration fixtures to include explicitly synthetic audio-review inputs. These fixtures prove gate wiring only and are not real human listening evidence.
- CI #692 passed on `c5d56f5ed765422592a3dea79da3cc34965c087a`: 374 unit/artifact tests, 9 FFmpeg integration tests, and continuity scale stress test PASS. The run is [here](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48542147468).
- Added a regression assertion that omitting either half of the audio-review evidence pair leaves the aggregate release status NOT RUN. CI #693 exposed a temporary-directory variable typo in that new test; it was corrected without weakening the assertion. Follow-up CI #694 passed on `06dcca8a0b678564a20979b49b1de172bd4c30a2`: 374 unit/artifact tests, 9 FFmpeg integration tests, and continuity scale stress test PASS. [Run #694](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48543313210).
- This closes an automated gate-coverage gap only. Actual final-video human listening and visual review remain NOT VERIFIED; Stage 7 remains OPEN.

## Stage 6 — platform workflow acceptance status (2026-12-10)

The repository-side handoff, routing, and import mechanisms are implemented and covered by local tests. Live platform acceptance is deliberately tracked separately:

| Platform | Repository-side evidence | Live platform evidence | Gate |
|---|---|---|---|
| Muse | Copy-ready handoff compiler, current quota-evidence preflight, manual media import and archive/lineage path; CI #678 covers the handoff regression. | User-reported 10-second generation and 5-second cut on 2026-12-10; exact token debit unknown. MP4 bytes were not independently retrieved or reviewed here. | PARTIAL — account capability demonstrated once; current availability and media acceptance NOT VERIFIED. |
| 即梦 Visual / Ark | Official-SDK/API adapters, request normalization, task polling/download paths, explicit paid-submit guards, compatibility rejection tests. | No live account/model call; current product entitlement and model request key not confirmed. | PARTIAL — adapter logic tested with mocks; live call NOT RUN. |
| LibTV | Copy-ready official Agent Plugin handoff, plugin/OAuth/capability preflight, manual import path. | Plugin not installed/authorized in this repository's runtime; no live plugin action. | PARTIAL — handoff compiler tested; live connection and generation NOT VERIFIED. |

### Stage 6 exit gates still open

1. Confirm each target account's currently enabled model and visible controls using its own authorized UI/plugin.
2. For any potentially billable generation, obtain an explicit user approval after showing the current estimated credit/cost impact. No generation is to be submitted merely as a connectivity test.
3. Import the actual resulting media bytes into the workflow, run ffprobe/FFmpeg metadata and integrity checks, and complete the required human visual/audio review. User-supplied URLs that cannot be retrieved do not count as media inspection.
4. Preserve actual task IDs, platform-reported settings, source/derivative lineage, and per-shot evidence; never infer these from a handoff package.

Stage 7 final integration remains downstream of these gates. Automated CI success proves repository behavior against test fixtures; it does not close live-platform, real-media, or human-review gates.

### Stage 7 — M07 audio evidence delivery-interface closure (2026-12-10)

- Found and corrected a documentation-to-execution mismatch: the M07 validation skill's authoritative release-gate command omitted `--audio-review-input` and `--audio-review-report`, even though the release gate requires both for an audio-listening PASS. Updated the canonical skill, its `.agents` mirror, the media-acceptance pipeline command, and the full-production workflow example. The skill now runs `tools.audio_review_validator` first and passes both evidence paths to `tools.release_gate`.
- Registered `audio_review_input` alongside `audio_review_report` in the module artifact schema registry. Added `source_module_id: "EXTERNAL"` for input artifact references in the workflow-plan, module-execution-request, and module-envelope input-reference contracts. Produced output artifacts remain restricted to M01–M07, so external reviewer evidence cannot be misrepresented as a module-produced output.
- Documented that a reviewer-authored M07 audio checklist is an external input artifact with a repository-relative `content_ref`; the module executor loads the file and computes its SHA-256 before passing it to the configured adapter.
- Added regression coverage for the audio input/report schema registry, the two required M07 CLI arguments in both skill copies, external-only input provenance, and the full synthetic M01–M07 runner passing an external `audio_review_input` to M07 with its content hash preserved. The same test confirms `audio_review_report` remains a declared M07 output.
- CI #699 passed on `6215459b5d38dbc32057f00066b90f8f08fbcd4f`: 375 unit/artifact tests, 9 FFmpeg integration tests, and continuity scale stress test PASS. Final interface hardening CI #713 passed on `c610302f5b6ea9b389cc2383e26e5e1033883c16`: 376 unit/artifact tests, 9 FFmpeg integration tests, and continuity scale stress test PASS. [Run #713](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48546403718).
- Interim CI failures were retained and diagnosed: #695 caught the brief interval before the canonical skill and `.agents` copy were synchronized; #708–#711 caught the first external-source regression assertion, which was corrected by excluding EXTERNAL from the set of upstream production modules. The final #713 run passed with the correction; no test was removed or weakened.
- Scope boundary: the M01–M07 transport test uses a synthetic external JSON fixture and a synthetic adapter. It verifies file loading, provenance, hash propagation, and declared artifact routing only. It does not prove a human listened to a real final video, that M07 executed the real release-gate CLI, or that any real AI provider generated media. Real-media visual/audio acceptance remains NOT VERIFIED; Stage 7 remains OPEN.

### Stage 7 — M07 PASS-claim evidence enforcement (2026-12-10)

- Closed the Envelope-only PASS gap in `tools/module_executor.py`: an M07 task can no longer be recorded as PASS solely because its adapter returns a schema-valid PASS envelope. The executor now requires exactly one `release_gate_report` and one `audio_review_report` output payload and validates both against their registered schemas.
- The release report must identify the current project and exact same video identity declared by the external `audio_review_input` (project ID, video asset ID, filename, and SHA-256). It must contain the exact 15 required release check IDs once each, with every check PASS and aggregate report status PASS. Missing, duplicate, extra, non-PASS, or internally inconsistent checks are rejected.
- The audio report must be PASS, contain no failed assessments, show all ten listening categories as fully PASS, and bind `review_input_sha256` to the SHA-256 of the exact external audio-review input bytes loaded by the executor. Contradictory category counts, missing evidence, or mismatched media identity are rejected.
- Added regression tests for a valid complete synthetic M07 report, missing release report, incomplete/non-PASS release checks, mismatched media/input hashes, and contradictory audio category counts. Updated the seven-module synthetic adapter fixture to emit schema-valid, internally consistent M07 report payloads tied to the fixture's workflow project ID.
- Final CI #720 passed on `2c2887ec1b9e691984e2b17bb6cfbb01bd203a5b`: 381 unit/artifact tests, 9 FFmpeg integration tests, and continuity scale stress test PASS (1.198 seconds). [Run #720](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48549366599).
- Interim CI failures #714–#719 were retained and diagnosed. The first runs correctly exposed that the old synthetic M07 adapter fixture did not provide the newly mandatory release/audio report payloads; the updated fixture then exposed a project-ID mismatch, which was corrected by binding its reviewer input to the workflow plan's project ID. The final #720 run passed; no gate condition or assertion was removed or weakened.
- Trust boundary: this is independent executor-side schema, completeness, identity, and hash-consistency enforcement. It is **not** cryptographic proof that the external adapter actually invoked `tools.release_gate`, nor proof that the reviewer truly listened to the media. A malicious or defective adapter could still fabricate a fully self-consistent report. A stronger guarantee requires a trusted in-process release-gate execution path or signed attestation from a separately trusted reviewer/executor. Real-media visual/audio acceptance remains NOT VERIFIED; Stage 7 remains OPEN.

### Stage 7 — M06 final-video handoff identity and byte-integrity contract (2026-12-10)

- Found a prerequisite gap while preparing trusted M07 gate execution: the catalog declared `edited_video` and `export_manifest`, but neither had a registered payload schema or a mandatory, machine-readable binding to the actual final MP4 bytes. The executor therefore had no authoritative way to resolve the exact final video from the M06 handoff.
- Added `contracts/edited-video.schema.json` and `contracts/export-manifest.schema.json`, registered both in `contracts/module-catalog.json`, and added both to the `tools/validate_artifact.py` schema registry.
- Added executor-side M06 PASS enforcement. Exactly one `edited_video` and one `export_manifest` must be present; both payloads must pass their schemas; project/video identity, filename, media type, byte size, and SHA-256 must agree; the export manifest must reference the exact edited-video artifact ID. The executor resolves the MP4 path relative to the repository workspace, rejects absolute paths, parent traversal, backslashes, symlink traversal, missing files, and workspace escapes, then recomputes byte size and SHA-256 before accepting M06 PASS.
- Updated the canonical editing skill and its `.agents` mirror, module-interface documentation, contract registry tests, module-executor tests, and the synthetic M01–M07 workflow fixture. The fixture uses deliberately synthetic, non-playable bytes; it tests path confinement, identity binding, schema enforcement, and hash verification only. It does not test real MP4 decoding or video quality.
- CI #734 passed on `ef54f83ec813205d8b10c64f9a39a449912b91d0`: 385 unit/artifact tests, 9 FFmpeg integration tests, and continuity scale stress test PASS (1.972 seconds). [Run #734](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48552256296).
- Interim failures were retained and corrected: #724–#727 exposed the missing M06 synthetic render fixture and incomplete validator schema registration; #730–#733 exposed the required canonical/.agents skill mirror synchronization and a test expectation that needed to match the stricter path-traversal rejection. The final #734 run passed without removing or weakening assertions.
- Scope boundary: M06 PASS now proves the executor found the declared MP4 file inside the workspace and verified its current bytes against both M06 artifacts. It does not prove the file is decodable, that its export profile is accurate, or that it is visually/audio acceptable. M07 trusted in-process release-gate execution remains NOT VERIFIED; Stage 7 remains OPEN.


### Stage 7 — trusted M07 in-process release-gate execution and upstream provenance (2026-12-10)

- The M06 media handoff contract above enabled a trusted M07 execution path in `tools/module_executor.py`. For an M07 PASS claim, the executor requires one EXTERNAL `release_gate_execution_manifest`, resolves all evidence paths within the repository workspace, rejects path traversal and symlink traversal, checks the manifest's project/video identity against the hash-verified M06 MP4, and verifies that the on-disk evidence JSON matches the M07 output payloads.
- The executor calls `tools.release_gate.build_release_report()` itself and replaces the adapter-supplied `release_gate_report` payload with that independently generated report. A non-PASS trusted result rejects the M07 PASS claim. The adapter can no longer obtain release PASS merely by fabricating the 15-check report structure.
- Further source-provenance review found that the first implementation only excluded EXTERNAL for production inputs; it did not require the exact producer. Tightened the trust boundary: `edited_video`, `export_manifest`, and `edit_timeline` must originate from M06; `cross_shot_continuity_sequence` must originate from M04; `audio_review_input` and the execution manifest must originate from EXTERNAL.
- Added a parameterized regression test that mutates each of those five source-module declarations and confirms the trusted gate rejects the input before calling the release gate.
- Follow-up validation: CI #756 passed on `8b21a9ef8b9e55b88d9b2b0a200b1b8aca995eee` after correcting one M07 evidence-tamper test assertion to accept the executor's earlier SHA-256 mismatch rejection. The run completed 391 unit/artifact tests, 9 FFmpeg integration tests, and the synthetic continuity scale stress test (1.207 seconds). This validates the provenance-hardening commits in the tested mainline snapshot. It does not inspect user-supplied MP4 files or establish human visual/audio acceptance.
- Scope boundary: the trusted-gate unit test patches `build_release_report` to verify that the executor invokes it and discards the adapter claim; its test video bytes are deliberately non-playable. This proves wiring and fail-closed behavior, not an end-to-end PASS on a real MP4 or proof of real human visual/audio review. Real-media acceptance and live Muse/即梦/LibTV production remain NOT VERIFIED; Stage 7 remains OPEN.


### Stage 7 — M06 real-MP4 export evidence builder

- Added `tools/m06_export_evidence.py` and `docs/m06-export-evidence.md`. The builder probes an actual MP4 and emits schema-validated `edited_video` and `export_manifest` payloads with matching project/video identity, filename, workspace-relative path, byte size, SHA-256, container, codecs, dimensions, frame rate, and duration.
- The builder rejects files outside the declared workspace, symlink traversal, non-MP4 input, missing/invalid media metadata, and media bytes that change during measurement. Both output paths are preflighted to avoid partial evidence creation due to a pre-existing output.
- Added eight unit tests and a real FFmpeg integration test that creates a one-second MP4, probes it, and validates both M06 payloads. CI #764 passed on `12e9d6e39395ee3ff13b9bc5ce8bac79afeeff4a`: 399 unit/artifact tests, 10 FFmpeg integration tests, and continuity scale stress test PASS (1.216 seconds).
- Scope boundary: this tool creates the M06 metadata handoff only. It does not create an edit timeline, source archive/derivative lineage, sync report, or human review. The M06 executor remains the independent authority that rechecks the file path, size, and hash. This synthetic FFmpeg integration fixture validates tool behavior, not the user's Muse files or production-video quality.



### Stage 7 — media archive and release-path symlink hardening (2026-12-10)

- Hardened `tools/media_archive.py` so archive writes reject symlink traversal through source-file parent directories, the archive root/project/shot hierarchy, and derivative `assets` directories. The archive now binds ffprobe metadata and copied bytes to a stable source-file signature (device, inode, size, mtime_ns, ctime_ns) before probing, after probing, during copy, and after copy.
- Hardened `tools/release_gate.py` per-shot acceptance so the acceptance root and archived-media path reject symlink traversal through intermediate directories, including symlinks that resolve back inside the archive root. The media file must remain lexically and physically confined to the project archive and match its declared SHA-256.
- Hardened `tools/timeline_asset_provenance.py` to reject symlink traversal through the archive root, project/shot/assets hierarchy, manifest path, and media path. This closes the case where an intermediate directory symlink pointed to another location still inside the archive root.
- Added regression coverage for source-parent symlinks, archive project/assets symlinks, internal symlink targets in per-shot acceptance, symlinked acceptance roots, and timeline asset paths through internal symlink directories.
- CI #773 passed on `82566945a42edf86665f0afada92f19879a90447`: 404 unit/artifact tests, 10 FFmpeg integration tests, continuity scale stress test PASS (1.973 seconds). [Run #773](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48560902952).
- CI #774 passed on `37e8e27a02e85ac7d788213b575a04d0e6a17551`: 405 unit/artifact tests, 10 FFmpeg integration tests, continuity scale stress test PASS (1.975 seconds). [Run #774](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48561032989).
- CI #775 passed on `bf0d37ac797ea66fb7c9b03e78ef4b477049c7bc`: 405 unit/artifact tests, 10 FFmpeg integration tests, continuity scale stress test PASS (1.953 seconds). [Run #775](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48561211876).
- Final combined CI #776 passed on `429d9ce082818f9332d8331161aa6281526c6145`: 406 unit/artifact tests, 10 FFmpeg integration tests, continuity scale stress test PASS (2.004 seconds). [Run #776](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48561256850).
- Interim CI #769–#772 exposed a missing `os` import in the new release-gate path helper; the import was added, and subsequent complete runs passed. No test was removed or weakened.
- Scope boundary: these changes harden file/path integrity and metadata-to-byte consistency. They do not constitute visual/audio review of user-provided Muse videos, live platform verification, or a real-media M07 release PASS. Those acceptance gates remain open.


### Stage 7 — manual media import concurrency and recovery (2026-12-10)

- Added a task-scoped inter-process lock around both single-file manual completion and multi-asset manual completion. The lock spans archive/reuse, source acceptance report creation, and the queue transition to SUCCEEDED, so two workers cannot archive the same task concurrently or race the task's terminal transition.
- Added test_concurrent_manual_completion_archives_only_once, which starts two workers against the same manual-handoff task and verifies exactly one archive operation succeeds while the other observes the terminal task state.
- Reviewed multi-asset batch recovery semantics. If the source asset is archived but a later derivative archive is interrupted, the task remains MANUAL_HANDOFF; a subsequent import can verify/reuse the existing source asset and continue with the derivative rather than silently marking the task complete or requiring the source to be overwritten.
- Added test_manual_batch_resumes_after_partial_asset_archive_failure to exercise that interruption/retry path. This test uses a controlled archive stub for the failure boundary; actual archive byte/hash/manifest behavior remains covered separately by the FFmpeg-backed integration suite.
- CI #781 passed on 7255f0d49193df5ef3097938fdaac999800ca633; CI #782 passed on b92f2706f9e819603f68ecc225fc5349af85a363. Both include unit/artifact, 10 FFmpeg integration, and continuity scale stress checks.
- CI #783 passed on 76a7c786e43a5afebbfbafac0620d9b374f8f2fa; CI #784 passed on 998c99ddc489c8442e8d78b3bb9d83c61d9bedd3.
- CI #785 passed on 5f6257502341346e296e5ba54671847b7516b3ff: 410 unit/artifact tests, 10 FFmpeg integration tests, continuity stress PASS (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; 1.030 seconds).
- CI #786 passed on 8cbf4270f9a1d07cfa3891769b1fa000c30f841d: 411 unit/artifact tests, 10 FFmpeg integration tests, same continuity stress fixture PASS (1.046 seconds).
- CI #787 exposed an error in the new test fixture: the simulated derivative interruption was triggered on every retry, rather than only once. The fixture was corrected to interrupt only the first derivative attempt. CI #787 is recorded as FAIL; no test failure is represented as passing.
- CI #788 passed on `9f1a74702929e2d469abcbd7e4e2728c7856c427`: 412 unit/artifact tests, 10 FFmpeg integration tests (101.300 seconds), and continuity stress PASS (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; 2.002 seconds).
- CI #789 and #790 failed while introducing orphan-video recovery because the new manifest writer emitted a literal backslash-n instead of a newline; the parent-manifest JSON parser correctly rejected the malformed file. The writer was corrected, and #791 passed with 414 unit/artifact tests, 10 FFmpeg integration tests, and continuity stress PASS (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; 1.973 seconds).
- Added orphan-video recovery in `tools/media_archive.py`: if the video exists but its manifest is absent, the archive code verifies that the orphan is a regular non-symlink file, that the destination contains no other unknown entries, and that its size and SHA-256 exactly match the current incoming source before writing a new manifest. Mismatched orphan bytes are rejected. Added matching-recovery and tampered-orphan regression tests.
- The recovery path was then wired through `_archive_or_reuse_manual_asset`; otherwise the worker's earlier preflight would have rejected the orphan before the archive code could recover it. Added a worker-level regression test.
- CI #792 passed on `18794f9a7d1ef95bc4842a5caddd44c8c10556a9`: 414 unit/artifact tests, 10 FFmpeg integration tests, continuity stress PASS (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; 1.414 seconds).
- CI #793 passed on `6c8ac2058bc03dad17c5880d0c78bae0bae6f457`: 415 unit/artifact tests, 10 FFmpeg integration tests, same continuity stress fixture PASS (1.974 seconds).
- Added an end-to-end multi-asset recovery test: the real archive function writes the source video, the test removes its manifest to simulate interruption at the video-commit/manifest-commit boundary, and a second complete batch import recovers the source manifest, archives the derivative, and transitions the queue to SUCCEEDED. CI #794 passed on `3f836300219d379f3416a117255bc8359e955bda`: 416 unit/artifact tests, 10 FFmpeg integration tests (74.773 seconds), and continuity stress PASS (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; 1.009 seconds).
- Muse handoff evidence was corrected to preserve the account-specific test boundary: the starting 999M Additional Tokens came from invite rewards; the user reported a successful 10-second generation and a 5-second edit while weekly free quota showed 100% used, with the displayed balance changing 999M→997M and no cash purchase. Exact debit remains UNKNOWN. CI #795 passed on `b1e7fe949d2f8cb5519bada43d9db101307272ab` and #796 passed on `3928b3b3338b3c2df6602cc28ad89567479e5798`; each ran 416 unit/artifact tests, 10 FFmpeg integration tests, and the 200-shot continuity stress fixture (1.920s and 1.429s respectively).
- Release-gate path hardening checks every path component for the six required evidence inputs and the optional provenance inputs (timeline, frame plan, render receipt, archive root, visual/audio/temporal review inputs and reports). Regression tests cover symlinked parent directories and symlinked source archive roots. CI #797 passed with 417 unit/artifact tests, 10 FFmpeg integration tests and continuity stress PASS (1.207s); #798 passed with 417 tests and stress PASS (1.205s); #799 passed with 417 tests and stress PASS (1.210s); #800 passed with 418 tests and stress PASS (1.205s); #801 passed with 418 tests and stress PASS (1.210s); #802 passed with 418 tests and stress PASS (1.068s). Each run also completed all 10 FFmpeg integration tests.
- Added an end-to-end derivative crash-window recovery test. It invokes the real archive function to write the source manifest and derivative video, removes the derivative manifest to model interruption between derivative-video commit and manifest commit, then retries the full batch. The retry recovers the derivative manifest, verifies the parent source SHA-256 lineage, and reaches SUCCEEDED only after both assets are present. CI #803 passed on `5217de3610ca6b1721c39713d2f48c26fbd69651`: 419 unit/artifact tests, 10 FFmpeg integration tests (84.721 seconds), and continuity stress PASS (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; 1.797 seconds).
- Scope boundary: these checks validate queue/worker serialization and recoverable archive orchestration. They do not inspect or accept the user's MP4 files, verify Muse UI/credits, or constitute a real-media M07 PASS.

- Orphan-video crash-window recovery is implemented and covered by matching-hash, tampered-byte rejection, worker-level, and full multi-asset retry tests; see the #791–#794 evidence above.


### Stage 7 — video task queue symlink-path hardening (2026-12-10)

- Hardened `tools/video_task_queue.py` to reject queue and lock paths whose own path or any parent component is a symbolic link. The lock file is opened with `O_NOFOLLOW` where supported; cleanup checks the lock file's device/inode identity before unlinking so a replaced lock file is not removed accidentally.
- Queue reads, writes, and creation perform the path checks; writes recheck after parent-directory creation. This is layered symlink protection, not a claim that every possible concurrent directory-replacement TOCTOU race is eliminated.
- Added regression tests for a symlinked queue parent, symlinked queue file, and symlinked lock file; the lock test verifies the external target remains unchanged and the symlink remains present.
- CI #805 passed on `5501f0f96deefe38bbd168af7fb47ffcbdb2f170`: 421 unit/artifact tests, 10 FFmpeg integration tests (71.014 seconds), and continuity stress PASS (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; 1.212 seconds). [Run #805](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48572643527).
- Scope boundary: these tests validate the repository's synthetic/local queue and media fixtures. They do not inspect the user's uploaded MP4s, verify live Muse/即梦/LibTV behavior, or establish human visual/audio acceptance. Real-media M07 acceptance remains NOT VERIFIED; Stage 7 remains OPEN.


### Stage 6 — Kling 4.0 official API adapter (initial integration)

- Added `adapters/kling_video.py` for the official Kling Singapore API: Kling 4.0 text-to-video, first-frame image-to-video using Base64 input, asynchronous task query/wait, HTTPS result download, SHA-256, billing/usage preservation, and redacted local configuration checks.
- Added normalized `kling_api` platform routing and queue-worker dispatch/poll integration, plus a separate `kling` consumer website/app manual-handoff route that can archive manually downloaded results. Live submission requires explicit opt-in at the adapter, router, and queue-worker layers. The adapter maps duration, aspect ratio for text-to-video, 720p/1080p/4K, native audio, and SDR/HDR settings; unsupported options are rejected. Image-to-video derives aspect ratio from its first frame. Kling 4.0 Flash is constrained to 720p SDR and at most 20 seconds.
- Initial API scope excludes Kling Omni multi-reference assets, voice/element management, reference videos, and video editing. The consumer-app route remains a manual handoff and does not claim automated UI access. First-frame images are limited to JPEG/PNG up to 30 MiB.
- Added local-mock tests for auth, request payloads, Base64 image input, task polling, billing fields, download hashing, and prevention of API-key forwarding to media hosts. Router/worker tests cover live-submit opt-in.
- Official API access requires a separate Kling developer API key and sufficient API resource balance. Consumer-app entitlement does not prove API access. No key has been configured, no live task submitted, and no credits purchased or consumed.
- Official docs reviewed: Kling 4.0 text-to-video, Omni API, authentication, and developer quick start. Pricing depends on model/settings/input/output duration; HDR may add a per-second fee. Verify current account pricing before every live request.
- CI #807 passed on `33ef981445858d251b90ae6a52e6ae660b12ccb0`: 422 unit/artifact tests, 10 FFmpeg integration tests, continuity stress PASS (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; 1.971 seconds). [Run #807](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48573726474).
- Scope boundary: these are mocked API protocol tests, not live Kling account validation or paid generation. Real provider access and real-media visual/audio acceptance remain NOT VERIFIED.


- Interim Kling validation note: CI #811 failed in the new Flash-capability test because the fixture combined `720p + HDR`, which correctly triggers the general Kling HDR rule (HDR requires 1080p/4K) before the Flash-specific SDR-only rule. The test fixture is corrected to use `1080p + HDR`, isolating the Flash-specific restriction. No production assertion is being weakened. [Run #811](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48575393630).


- Extended the unified platform bundle compiler with separate `kling` consumer-app handoff and `kling_api` direct-request outputs. The Kling app handoff preserves canonical prompts and reference locators and requires UI model/settings/credit preflight; the API route performs compatibility preflight and rejects unsupported Omni inputs, invalid durations, and image-to-video aspect-ratio overrides.


- Kling integration test diagnostics: #811–#814 were interim FAIL runs caused by test-fixture/model-validation precedence mismatches while separating the consumer-app `kling` route from the optional `kling_api` route. The fixes aligned the API polling fixture with `kling_api`, updated the expected manual-handoff error text, and removed a redundant Flash-HDR subtest that was intercepted by the earlier general HDR-resolution guard. The production guards remain in place. Final CI #815 passed with 441 unit/artifact tests, 10 FFmpeg integration tests, and continuity stress PASS (1.205 seconds). [Run #815](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48576569909).


- CI #816 passed on `e66f5c0150583e4b84036a8eb0c8848c80e918e6`: 446 unit/artifact tests, 10 FFmpeg integration tests (64.979 seconds), and continuity stress PASS (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; 1.205 seconds). This run includes the Kling consumer-app handoff compiler, Kling API bundle preflight, and the corresponding regression tests. [Run #816](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48576967573).
