# Repository Implementation Status

**Repository:** `zjinquan98-cmd/ai-video-workflow-`  
**Branch:** `creator-first-refactor` (PR #1 remains Draft; not merged)  
**Latest fully verified code/test CI run:** [Run #2098](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48973131298) — completed successfully on 2026-12-12.  
**Commit tested by Run #2098:** `adc8967180beba38751dca2b5dfebb9ef6c95eb4`  
**Latest direct-binding predecessor:** [Run #2097](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48973019815) passed for commit `921b1dda7bc10d35150dac07d9c74563a198c967`.
**Latest typed evidence schema:** `ca1428c77f49be793e8fbe5747829e7a967cc284`; schema and regression fixtures were introduced and verified in Run #1583; Run #1532 re-ran the complete workflow on the commit identified above.

## Implemented

### Workflow foundation
- Seven canonical skill specifications and seven byte-for-byte synchronized `.agents/skills/` project copies.
- Versioned module exchange envelope, seven-module catalog, typed artifact outputs, and handoff rules.
- Executable artifact validator: `tools/validate_artifact.py`, with consolidated and reachable M07 test-report, defect, evidence-bundle, and release-decision semantic checks; Codex runtime acceptance binds trace identity, invocation status, artifact ownership, discovery records, and handoff content digests.
- Executable catalog-driven workflow router: `tools/workflow_engine.py`.
- Executable model reference asset preflight: `tools/model_route_preflight.py`; validates M04 compatibility-report schema, route identity/evidence, asset-type capability support, and declared asset/video/voice quotas before upload. It does not upload assets or call a provider.
- Cross-artifact acceptance gates for M01–M07, including story-to-character and story-to-shot reconciliation, exact M04 source artifact/hash binding, M05/M06 producer provenance, and M07 release-candidate binding to the actual supplied M06 edited-video bytes.
- Domain contracts for shot specs, character/prop state, audio cues, edit timelines, ordered continuity sequences, spatial sequences, and media evidence.

### Cross-shot continuity
- `tools/continuity_engine.py` validates character identity/state lineage, event-backed costume/accessory/physical/action/scene/position changes, prop ownership/transfers/state/location/presence, axis crossings, screen direction, eyelines, anchors, camera paths, action-cut blocking, lighting, and lens changes.
- `tools/merge_continuity_sequence.py` merges M02 character/prop data with M03 spatial shot data, requires matching project IDs and exact ordered shot coverage, validates before writing, persists atomically, and validates the persisted output.
- M02 -> M03 -> M04 -> M06/M07 typed continuity flow is registered in the module catalog.

### Actual media evidence and inspection
- `tools/media_hash.py` provides streaming SHA-256 identity for source media.
- `tools/m04_submission_gate.py` performs a fail-closed pre-submission audit without authenticating, submitting, or spending credits. `tools/m04_task_result.py` parses a saved official Kling task-query response by exact provider task ID; `tools/m04_result_download.py` downloads only provider-reported successful outputs, pins the resolved public IP, rejects redirects/non-MP4 responses, and binds the local file to SHA-256 and FFprobe evidence.
- `tools/m04_video_acceptance.py` binds task result, download receipt, current local video bytes, FFmpeg technical QC, and extracted frame evidence into a single acceptance-preparation bundle. It stops at `AWAITING_VISUAL_REVIEW` or `TECHNICAL_REVIEW_REQUIRED`; human visual review and final release approval remain separate.

- `tools/media_frame_sampler.py` extracts reviewer-selected frames from actual video with ffmpeg, probes dimensions, hashes image bytes, and writes a validated evidence manifest bound to the source video's SHA-256.
- `model_compatibility_report` now derives one exact readiness status from required capability evidence: verified unsupported requirements block; unknown or unverified required capabilities remain UNKNOWN; conditional requirements need intent-preserving adaptations; adaptations must reference declared requirements.
- `tools/visual_review_validator.py` binds reviewer-authored assessments to exact frame hashes, re-hashes on-disk evidence, requires one assessment per frame, and blocks PASS if any category is FAIL, BLOCKED, or NOT RUN. A category may be marked NOT APPLICABLE only with a nonblank rationale; this status is neutral, and an all-N/A review is BLOCKED rather than a vacuous PASS.
- Visual review categories: character identity, wardrobe, prop continuity, screen direction, eyeline, spatial continuity, lighting continuity, and camera continuity.
- `tools/media_sync_analyzer.py` uses ffprobe/ffmpeg to measure sustained RMS audio onset against reviewer-authored visual timestamps. It supports either the video's embedded audio stream or a separately identified final audio asset with an explicit audio-to-video timeline offset; reports bind video/audio SHA-256, stream start and packet timestamps, time bases, and duration evidence. It can also emit a schema-validated M06 edit-sync report bound to the M05 authoritative synchronization reference set. Expected tolerances retain their M05 units while measured timestamps and offsets are normalized to seconds.
- `tools/render_timeline.py` renders a constrained M06 edit timeline through real FFmpeg: one contiguous video track, hard cuts, hash-verified local video/audio sources, validated source ranges, sample-accurate audio overlays, H.264/AAC MP4 delivery, and FFprobe-measured export manifests plus command/hash evidence. Unsupported transitions, failed explicit continuity review, odd yuv420p dimensions, and unsafe destination collisions fail closed. See `docs/m06-cut-timeline-renderer.md`; synthetic-media integration tests do not establish live-provider quality or full lip-sync.
- `tools/media_qc_analyzer.py` runs FFmpeg blackdetect, freezedetect, silencedetect, and volumedetect on actual media; reports are bound to project ID, asset ID, and source-video SHA-256. Detected intervals produce REVIEW_REQUIRED rather than automatic defects because black, freeze, and silence may be intentional.
- `tools/release_gate.py` aggregates structured continuity, original reviewer input/report, measured A/V onset, technical QC, and source-media identity. It produces PASS only when every required check passes and returns REVIEW_REQUIRED for unresolved technical QC intervals. It requires matching source-video SHA-256 across frame, sync, and QC evidence, and verifies the visual review references the exact frame manifest. It independently reruns the visual-review validator, re-hashes extracted frames, and reconciles reviewer identity, input hash, frame-manifest hash, sample counts, all eight category totals, overall status, and failed-assessment details. For Kling media, it additionally binds the original task result, download receipt, provider output, exact video bytes, probed container, QC/frame-manifest hashes, and provider/download/FFprobe duration agreement.
- M07 catalog outputs include `media_frame_evidence`, `visual_review_report`, `media_sync_report`, `media_technical_qc_report`, and `release_gate_report`.
- `tools/m07_bundle_validator.py` validates the final test report, evidence bundle, release decision, defect records, candidate-asset evidence, and cross-artifact references. With `--evidence-root`, it resolves safe relative paths and re-hashes the actual evidence bytes. APPROVE requires every test and required gate to PASS, with no unresolved CRITICAL/HIGH defects.

### M06 edit diagnostics
- Optional `tools/clip_prefix_similarity.py` compares aligned opening frames from two candidate clips, hashes both inputs, and emits a schema-validated `clip_prefix_similarity_report`. The artifact validator reconciles the reported mean/min/max SSIM, threshold-derived status, and comparison window against both clip durations.
- High-similarity aligned prefixes return REVIEW_REQUIRED so M06 can inspect possible repeated openings before assembling variants.
- This is deliberately advisory: it does not detect arbitrary time-offset overlaps, semantic duplicates, or audio-only duplication, and it never auto-deletes or trims clips.

### Model-specific prompt adaptation
- Seedance model adapter and prompt regression pack separate universal creative intent from model-specific task modes.
- Kling 4.0 / Kling 4.0 Flash adapter and eight-case prompt regression pack document official route capabilities, Omni Reference vs Keyframes, reference budgets, Flash constraints, and the current video-extension release boundary.
- These are documentation-backed prompt specifications only. Live account UI checks and Kling/Seedance generation tests remain NOT RUN.

### Evidence contracts
- Frame plans and manifests: `contracts/frame-sample-plan.schema.json`, `contracts/media-frame-evidence.schema.json`.
- Human visual review: `contracts/visual-review-input.schema.json`, `contracts/visual-review-report.schema.json`.
- Audio synchronization: `contracts/sync-marker-set.schema.json`, `contracts/media-sync-report.schema.json`, and `contracts/edit-sync-report.schema.json`.
- Technical media QC: `contracts/media-technical-qc-report.schema.json`.
- Release aggregation and governance: `contracts/release-gate-report.schema.json`, `contracts/test-report.schema.json`, `contracts/evidence-bundle.schema.json`, `contracts/release-decision.schema.json`, and `contracts/defect-record.schema.json`.
- Runnable examples: `examples/frame-sample-plan.example.json`, `examples/sync-marker-set.example.json`, and M02/M03 continuity examples.

## Executed verification

### Fixture-backed module handoff integration

All seven catalog handoff scenarios INT-001 through INT-007 are executable and pass CI. They write schema-valid fixture payloads to disk, exercise the readiness router and consumer content gates, and test negative cases for missing artifacts, producer spoofing, stale/mismatched hashes, and tampered evidence. These are real file-read/write and validator executions, but they do not invoke the AI creative skills or generate live provider media.


| Check | Result | Evidence |
|---|---|---|
| Seven skill copies synchronized | PASS — 7/7 source/install directories have identical content; K01–K10 layout coverage | [Run #1583](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48751172942) |
| Module catalog, schemas, typed handoffs, skill prerequisite declarations, model-adapter documentation guards, and compatibility-readiness semantics | PASS | [Run #1583](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48751172942) |
| Runtime evidence identity: invocation IDs unique across skills; artifact IDs have one producer owner | PASS — 2 negative regression tests | [Run #1477](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48735079930) |
| Runtime evidence provenance: trace-to-skill identity, artifact-to-producer binding, discovery scan binding, consumed content SHA-256, and handoff JSON payload matching | PASS — 5 additional regression tests; evidence files SHA-256 checked with `--evidence-root` | [Run #1583](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48751172942) |
| Structured runtime evidence payloads: discovery scan JSON, skill invocation JSON, condition-decision trace JSON, and handoff-read JSON are parsed and cross-checked against report metadata; raw runtime output must be retained | PASS — file-payload regression tests; `--evidence-root` required for file verification | [Run #1583](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48751172942) |
| Typed evidence JSON Schema: per-type required fields and event identity are enforced for discovery, invocation/decision, artifact, and handoff evidence | PASS — negative schema regression coverage; existing semantic rejection tests remain schema-valid | [Run #1583](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48751172942) |
| Seedance ModelArk real-face reference and Draft mode constraints | PASS — adapter docs + model capability schema; S04/S05 static regression specs | [Run #1583](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48751172942) |
| Kling audio input capability separation | PASS — voice-profile reference, background-music upload, and sound-effect upload are distinct M04 capabilities; K09/K10 static regression specs | [Run #1583](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48751172942) |
| Kling reference asset preflight CLI | PASS — compatibility-report JSON Schema, verified per-asset capability support, duplicate IDs, video duration, and declared asset quotas; 17 dedicated unit tests including CLI PASS/BLOCKED paths | [Run #1583](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48751172942) |
| Kling async task parsing, secure result download, and post-download acceptance bundle | PASS — task/download identity and byte-hash binding; synthetic FFmpeg/FFprobe integration exercises technical QC plus extracted review frames; live Kling API submission/download remains NOT RUN | [Run #1583](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48751172942) |
| Kling pre-submission gate CLI and evidence semantics | PASS — immutable draft manifest is kept separate from runtime authentication proof; provider acceptance remains NOT_RUN until a real submission response; CLI output is parseable JSON and fail-closed | [Run #1583](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48751172942) |
| Continuity engine, merger, and routing tests | PASS | Run #1583 |
| Media sync, frame sampler, technical QC, visual review, release-gate, and M07 governance unit tests | PASS | Run #1745 |
| Targeted workflow/handoff suite | PASS — 62 tests | [Run #1745](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48790649980) |
| Complete unit/artifact suite | PASS — 569 tests | [Run #1745](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48790649980) |
| Integration suite | PASS — 42 tests, including FFmpeg/FFprobe media-tool tests, M06 external-audio sync, M07 release-gate/Kling acceptance, and M07 governance CLI/evidence-root checks | [Run #1745](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48790649980) |
| Integration coverage | PASS — M01–M07 fixture-backed handoffs, embedded and separate-audio onset alignment, signed offsets, BLOCKED missing/pre-zero events, frame extraction/hash manifest, visual-review hash binding, black/freeze/silence QC, clip-prefix duplicate-opening detection, complete M07 release-gate PASS and evidence-tamper FAIL paths, Kling task/download/container/duration checks, and M07 governance approval plus byte-rehash failure, including content-addressed edited-video/audio candidate assets, unique evidence content paths, exact supplied test-report binding, defect retest cross-reference/status checks, unsupported candidate asset rejection, and Codex runtime invocation trace/report status consistency | [Run #1745](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48790649980) |
| Continuity scale test | PASS — 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 event-backed transitions; synthetic structured data | [Run #1745](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48790649980) |

Detailed evidence: [Acceptance Record — Run 1531](acceptance-record-2026-12-11-run-1531.md).

## Partially implemented

| Capability | Current scope | Remaining work |
|---|---|---|
| A/V synchronization | Actual embedded or separate final-audio onset measured against reviewer-authored visual timestamps, explicit timeline offset, M05 sync references, and seconds-normalized measured offsets | Automatic visual event detection, dialogue recognition, phoneme alignment, lip-sync measurement, long-form drift analysis |
| Visual continuity review | Real frames extracted and SHA-256 bound to human review records; release gate checks completeness and provenance | Automated vision-based semantic review; reviewer judgment is not machine-verified |
| Technical media QC | Actual black/freeze/silence interval detection and sample-level volume metrics | True-peak, integrated loudness compliance, codec artifact/perceptual quality checks |
| Clip-prefix similarity | Aligned opening-frame SSIM comparison with SHA-256-bound inputs and REVIEW_REQUIRED advisory | Arbitrary offset overlap, later repeated segments, semantic and audio-only duplicate detection |
| Release aggregation | Evidence identity, continuity, original-input visual review, sync, technical QC, optional Kling task/download acceptance, and duration/container checks are combined into a single gate; M07 governance validator checks test/evidence/release/defect graph and optional evidence-root byte hashes | Actual production video run and human disposition of intentional QC findings |

## Not implemented or not run

| Capability | Status |
|---|---|
| Runtime discovery and invocation of skills in an actual Codex project | NOT RUN |
| Live Kling 4.0 / 4.0 Flash account verification and generated-media regression | NOT RUN |
| Live Seedance generated-media regression | NOT RUN |
| AI/model-backed execution of the seven creative modules | NOT IMPLEMENTED |
| Automatic retrieval and persistence of live M02/M03/model outputs | NOT IMPLEMENTED |
| Fixture-backed module handoff contract integration | PASS — INT-001 through INT-007 |
| Live module-to-module integration using outputs generated by the actual creative skills | NOT RUN |
| Video generation/rendering and audio mixing/export pipeline | NOT IMPLEMENTED |
| Automated semantic inspection of identity, wardrobe, props, eyelines, screen direction, and camera continuity | NOT IMPLEMENTED |
| Automated speech/phoneme/lip-sync analysis | NOT IMPLEMENTED |
| Full duplicate-media detection across arbitrary offsets and semantic/audio similarity | NOT IMPLEMENTED |
| End-to-end generated-media acceptance using a real production video | NOT RUN |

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
- M07 frame evidence manifest, original reviewer-authored visual review input, and its matching validated report.
- M07 measured media sync report.
- M07 technical media QC report.
- The same video file and SHA-256 across all media evidence.

See `docs/release-gate.md` for the complete command and status interpretation.

## Final acceptance boundary

Frame extraction proves which frame bytes were captured. The release gate independently validates the original reviewer input against those exact bytes and categories and reconciles it with the submitted report; it does not prove the reviewer's judgment is correct. Audio onset analysis measures the extracted waveform against reviewer timestamps, not visual timing automatically. Technical QC detects measurable intervals but does not decide whether they are editorially intentional. A release-gate PASS on synthetic fixtures validates the aggregator logic, not a production video's quality.


## Production intake fixture import — pending real-package execution

- Importer: `tools/import_production_intake_fixtures.py`; generated inventory verifier: `tests/integration/test_full_production_intake_inventory.py`.
- Expected package: 37 records (10 `media_frame_evidence`, 10 `frame_sample_plan`, 8 `kling_asset_preflight`, 9 `media_technical_qc_report`), with SHA-256 and byte-count verification against the supplied import manifest.
- Importer regression coverage exercises exact synthetic 37-entry inventory, payload identity binding, digest tampering, unsafe paths, ZIP symlinks and duplicate members, and rollback after each publication step.
- Run #1863 passed on commit `196475a4c91aa6fb24bf161a346330aa8a1df793`: 62 targeted workflow/handoff tests, 579 unit/artifact tests, 71 FFmpeg/FFprobe integration tests, and the continuity scale stress-test step. [Run #1863](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48860790616)
- **Acceptance boundary:** Run #1863 exercised importer regression tests and generated-verifier behavior against synthetic test data. The external 37-record production archive has not yet been identified and imported in this CI run; its 37 official CLI validations and real cross-record checks remain NOT RUN. Do not interpret the passing synthetic package tests as acceptance of the production package.


### Production intake manifest trust-anchor hardening — Run #1866

- Commit `aedbfc66de4c1c3429aa702ad30b4438acc24f5c` pins the expected production handoff Manifest SHA-256 (`0279ff8a0d817d3a8c94c6069e7676c907204b53c6ee93aa2ae253347291b111`) in the importer. The importer hashes the raw Manifest bytes and rejects a mismatch before JSON parsing; the production CLI path uses this pinned default.
- Commit `e7fafab8e9db05928cfc6473212893469831c3ef` adds a negative regression test proving that an untrusted Manifest digest is rejected. Synthetic fixture tests explicitly pass their generated Manifest digest and do not weaken the production default.
- Run #1866 (ID `48862272504`) completed **SUCCESS** on commit `e7fafab8e9db05928cfc6473212893469831c3ef`. Raw logs confirm 62 targeted workflow/handoff tests, 579 unit/artifact tests, and 72 FFmpeg/FFprobe integration tests passed; the continuity scale stress-test step also passed.
- This run verifies the pinned trust-anchor behavior using synthetic test packages. It does **not** establish that the external 37-record production archive has been identified, imported, or officially validated. Real 37/37 CLI and real cross-record acceptance remain pending.

### Run #1871 — imported Manifest identity pin and symlink-guard regression (2026-12-12)

- Run [#1871](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48863643923) completed **SUCCESS** on commit `8bfcd2950f2d0829f2c10a2f66c70c2215150f17`.
- Raw job logs confirm **62** targeted workflow/handoff tests, **579** unit/artifact tests, and **74** FFmpeg/FFprobe integration tests passed. The continuity scale stress test passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events (synthetic structured data).
- The new generated-verifier Manifest SHA-256 pinning and pre-JSON tampering test passed. The symlink-root ordering regression test now correctly asserts that symlink checks precede the raw-byte Manifest read; it passed.
- Run #1869 failed because the test imported a generated-source placeholder that was not exposed at importer module scope. Run #1870 then exposed a stale test assertion that still expected `MANIFEST.read_text()` after the verifier had switched to `MANIFEST.read_bytes()`. Both failures were retained in the audit trail; the corrections are covered by Run #1871. Neither failure is counted as a pass.
- This run validates importer/verifier code paths and synthetic tests only. The external 37-record production archive remains **not imported**; its 37 official CLI validations and real 10-pair/8-pair cross-record checks remain pending. No live Codex runtime or provider-generated media execution is implied.

PR remains Draft/Open/Unmerged; `main` remains untouched.


### Run #1872 — Manifest trust-anchor regression suite (2026-12-12)

- GitHub Actions [Run #1872](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48863885591) completed **SUCCESS** for the PR head commit `173256087cb0e03ebdf834be77a3a057f107eccf`.
- Raw job logs confirm **62** targeted workflow/handoff tests, **579** unit/artifact tests, and **74** FFmpeg/FFprobe integration tests passed. The continuity scale stress test returned `PASS`: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events (synthetic structured data).
- The generated-verifier Manifest tampering-before-JSON-parse test and symlink-path guard behavior test both passed. Importer transaction rollback and synthetic exact-37-record verifier tests also passed.
- Run #1872 validates repository code and synthetic importer fixtures only. The external production 37-record archive remains **not imported**; 37 official CLI executions and real 10-pair/8-pair cross-record checks remain **NOT RUN**. No live Codex runtime or provider-generated media execution is implied.
- The PR remains Draft/Open/Unmerged; no merge or change to `main` was performed.


### Run #1879 — importer input-path symlink and traversal hardening (2026-12-12)

- Commit `70be3704b0f7608b3997312a78c3ea5e62b23e4e` completed [GitHub Actions Run #1879](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48919456076) with **SUCCESS**.
- Raw job logs confirm **62** targeted workflow/handoff tests, **579** unit/artifact tests, and **76** FFmpeg/FFprobe integration tests passed. The continuity scale stress test returned **PASS** for 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events (synthetic structured data).
- The new importer regression test for symlinked repository, archive, manifest, and parent components plus parent-traversal input paths passed. Generated-verifier fixture/Manifest tampering-before-JSON-parse tests and the synthetic exact-37-record inventory test also passed.
- This run verifies repository code and synthetic test packages only. The external production 37-record archive remains **not imported**; its 37 official CLI executions and real 10-pair/8-pair cross-record comparisons remain **NOT RUN**. No live Codex runtime or provider-generated media execution is implied.
- PR #1 remains Draft/Open/Unmerged; `main` remains untouched.


### Run #1880 — verification of the Run #1879 status documentation (2026-12-12)

- Documentation commit `71e84a63fc6737a74cb95969cf8d721afded6b45` completed [GitHub Actions Run #1880](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48919614808) with **SUCCESS**.
- Raw job logs confirm **579** unit/artifact tests and **76** FFmpeg/FFprobe integration tests passed; the targeted workflow/handoff step and continuity scale stress step both completed successfully. The stress test uses synthetic structured data (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events).
- This run validates the documentation-bearing commit and repeats the importer path-security regression coverage; it does not change the production-intake boundary below. The external 37-record production ZIP remains unimported, and its 37 official CLI validations remain **NOT RUN**.
- PR #1 remains Draft/Open/Unmerged; `main` remains untouched.


### Standalone publisher symlink-ancestor hardening — Run #1883 (2026-12-12)

- Source review found that `import_package()` checked all output ancestors, while the lower-level `publish_staged_outputs()` helper checked only the immediate parent. The helper now applies the component-by-component symlink guard to each complete destination path itself.
- A direct-helper regression test creates a nested symlinked `tests` ancestor and verifies that publication is rejected without writing into the external target.
- HEAD `4b4103c54d4dec6ea0930efa98da1382d41a6343` completed [Run #1883](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48920065990) with **SUCCESS**. Raw logs confirm 62 targeted workflow/handoff tests, 579 unit/artifact tests, 77 FFmpeg/FFprobe integration tests, and continuity scale stress all passed.
- Stress test: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events (synthetic structured data).
- This component guard reduces symlink traversal risk but does not eliminate TOCTOU races between checking and later filesystem operations; no dirfd/`O_NOFOLLOW` protection is claimed.
- The external 37-record production archive remains unimported; official CLI validation of its 37 records and its real cross-record matrix remain NOT RUN.


### Non-regular production intake input rejection — Runs #1885 and #1886

- Commit `ff435684ab597056f4f90d3f2ac03c66165cbbe6` requires the Manifest and archive inputs to be regular files after the existing component-wise symlink/path checks and before reading/parsing. This prevents FIFO and other special-file inputs from entering blocking read paths.
- [Run #1885](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48920658892) completed **SUCCESS**: 62 targeted workflow/handoff tests, 579 unit/artifact tests, 77 FFmpeg/FFprobe integration tests, and continuity scale stress test passed.
- Commit `1fae18477d93e115fd700fc0bcaafb892b9f087d` adds a behavioral regression test using `os.mkfifo` for both Manifest and archive inputs. It asserts the expected `ValueError` for each before any read.
- [Run #1886](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48920662273) completed **SUCCESS**: 62 targeted workflow/handoff tests, 579 unit/artifact tests, 78 FFmpeg/FFprobe integration tests, and continuity scale stress test passed. The new FIFO regression test is explicitly present and passed in the raw integration log.
- The scale test remains synthetic structured-data validation (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events); it is not media or live-module integration.
- This hardening does not eliminate TOCTOU races between path checks and subsequent filesystem operations, and it does not make multi-path publication crash-atomic.
- The external production 37-record archive remains unimported. Its 37 official CLI validations and actual 10 frame-plan/evidence plus 8 preflight/QC cross-record checks remain **NOT RUN**. No live Codex runtime or provider-generated-media validation is implied.

### Documentation-bearing verification — Run #1887

- Commit `f2656286b133070d38e1a6afa55ee5078c294b89` records the non-regular Manifest/archive input guard and its regression coverage; Run #1887 validates this documentation-bearing commit.
- [Run #1887](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48920870173) completed **SUCCESS** on the exact HEAD above. The raw workflow log confirms 62 targeted workflow/handoff tests, 579 unit/artifact tests, and 78 FFmpeg/FFprobe integration tests passed; the continuity scale stress test also passed.
- The 78-test integration log explicitly includes `test_verifier_rejects_non_regular_manifest_and_archive_inputs`, plus the synthetic exact-37-record verifier, archive/Manifest tampering, ZIP symlink/duplicate/path rejection, and staged-publication rollback tests.
- The scale result is synthetic structured-data validation (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events), not media or live-module integration.
- **Production acceptance boundary unchanged:** the external 37-record production archive remains unimported. Its 37 official `validate_artifact` CLI executions and real 10 frame-plan/evidence plus 8 preflight/QC cross-record comparisons remain **NOT RUN**. This run validates repository code and synthetic fixtures only.
- PR #1 remains Draft/Open/Unmerged; `main` remains untouched.

### Run #1888 — full CI verification

- Documentation commit `7c5c62aa8de2f1d54a3dd499b590710b43aab263` completed [Run #1888](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48921607020) with **SUCCESS**.
- Raw job logs confirm **62** workflow/handoff tests, **579** unit/artifact tests, and **78** FFmpeg/FFprobe integration tests passed. The integration log explicitly includes `test_verifier_rejects_non_regular_manifest_and_archive_inputs`, importer rollback/no-overwrite coverage, and synthetic exact-37-record verifier coverage.
- Continuity scale stress test passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events. The log explicitly scopes this as synthetic structured-data testing, not media or live-module integration.
- **Production acceptance boundary unchanged:** the external 37-record production archive remains unimported. The 37 official `validate_artifact` CLI invocations and real 10 frame-plan/evidence plus 8 preflight/QC cross-record comparisons remain **NOT RUN**. Synthetic importer tests do not satisfy these checks.
- PR #1 remains Draft/Open/Unmerged; `main` remains untouched.

### Run #1889 — follow-up documentation CI

- Documentation commit `fd766d87e85e79c512c143addfce17d70b113a7a` completed [Run #1889](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48921787564) with **SUCCESS**.
- Raw job logs confirm **62** workflow/handoff tests, **579** unit/artifact tests, and **78** FFmpeg/FFprobe integration tests passed. The integration log explicitly includes `test_verifier_rejects_non_regular_manifest_and_archive_inputs`, the synthetic exact-37-record verifier, frame-sample semantic checks, preflight/QC measurement drift checks, and importer rollback/no-overwrite coverage.
- Continuity scale stress passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events. The log explicitly scopes this as synthetic structured-data testing, not media or live-module integration.
- **Production acceptance boundary unchanged:** the external production archive remains unimported; 37 official CLI checks and real 10 frame-plan/evidence plus 8 preflight/QC cross-record comparisons remain **NOT RUN**.

### Run #1890 — full repository CI verification

- Commit `954f27fc2678a81e5b461ec10e0698d30ff200bc` completed [Run #1890](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48921972958) with **SUCCESS**.
- Raw job logs confirm **62** workflow/handoff tests, **579** unit/artifact tests, and **78** FFmpeg/FFprobe integration tests passed. The continuity scale stress test passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events.
- The integration log explicitly records passing FIFO/non-regular input rejection, synthetic exact-37-record verifier coverage, frame-sample semantics, preflight/QC measurement-drift checks, and importer rollback/no-overwrite tests.
- The stress test is synthetic structured-data testing, not live media or live-module integration. The external production 37-record package remains unimported; its official CLI checks and real cross-record comparisons remain **NOT RUN**.

### Run #1891 — documentation commit verification

- Commit `5238e6464f68953111d7965bc9d284509105ca4f` completed [Run #1891](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48922433240) with **SUCCESS**.
- Raw job logs confirm **62** workflow/handoff tests, **579** unit/artifact tests, and **78** FFmpeg/FFprobe integration tests passed. Continuity stress passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events.
- Integration logs explicitly include FIFO/non-regular input rejection, synthetic exact-37-record verifier coverage, frame-sample semantic checks, preflight/QC measurement-drift checks, and importer rollback/no-overwrite tests.
- This run validates repository code and synthetic fixtures only. The external 37-record production package remains unimported; its 37 official CLI executions and real cross-record comparisons remain **NOT RUN**.

### Run #1892 — full CI verification

- Commit `d280a3e17399f550630a9ab78d2379df52902767` completed [Run #1892](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48922555188) with **SUCCESS**.
- Raw job logs confirm **62** workflow/handoff tests, **579** unit/artifact tests, and **78** FFmpeg/FFprobe integration tests passed.
- Continuity scale stress returned `PASS`: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; elapsed 1.523 seconds, no errors.
- The stress log explicitly scopes this as synthetic structured-data testing, not media or live-module integration. The external 37-record production package remains unimported; official CLI executions and real cross-record comparisons remain **NOT RUN**.

### Run #1893 — documentation commit CI verification

- Documentation commit `c02516789f64de0858d5d3e11706b7c32334b499` completed [Run #1893](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48922840292) with **SUCCESS**.
- Raw job logs confirm **62** workflow/handoff tests, **579** unit/artifact tests, and **78** FFmpeg/FFprobe integration tests passed.
- Continuity scale stress returned `PASS`: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; elapsed 1.398 seconds, no errors. The log explicitly scopes this as synthetic structured-data testing, not media or live-module integration.
- The external 37-record production package remains unimported; its official CLI validations and real cross-record comparisons remain **NOT RUN**.

### Run #1894 — documentation commit CI verification

- Documentation commit `fbd1cc214f7cfdc94d2d91a6e473b199cf57a030` completed [Run #1894](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48923173827) with **SUCCESS**.
- Raw job logs confirm **62** workflow/handoff tests, **579** unit/artifact tests, and **78** FFmpeg/FFprobe integration tests passed.
- Continuity scale stress returned `PASS`: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; elapsed 1.191 seconds, no errors. The log explicitly scopes this as synthetic structured-data testing, not media or live-module integration.
- The external 37-record production package remains unimported; official CLI validations and real cross-record comparisons remain **NOT RUN**.


### M07 typed continuity evidence and candidate-video binding — Run #1922

- Static review of the new evidence-type gate found that the evidence taxonomy had no explicit type for a structured continuity sequence. The integration fixture used the generic `other` type, which correctly failed the stricter `structured_continuity` gate; relabeling JSON continuity data as an inspection note would have been semantically inaccurate.
- Added `continuity_sequence` to the evidence-bundle schema enum and allowed it as a valid `structured_continuity` gate evidence type. The E2E fixture now records its actual type and binds it to `video-release-v1`.
- A second cross-artifact gap was closed: every required media gate (`source_media_identity`, `structured_continuity`, `visual_review`, `audio_video_sync`, `technical_media_qc`) must cite at least one evidence item whose `source_asset_id` matches a candidate `edited_video` asset. A valid evidence file or matching evidence type alone is no longer enough to pass a gate using evidence from an unrelated video.
- Added regression coverage that changes the referenced evidence to an unrelated asset for each of the five gates and verifies rejection; the structured-continuity test also verifies that generic `other` evidence is rejected while typed `continuity_sequence` evidence passes.
- Intermediate CI failures were retained:
  - [Run #1914](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48927118277) failed the release E2E test because the continuity record still used generic `other`.
  - [Runs #1915–#1917](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48927721542) exposed the same stale integration fixture while the schema, validator, and test updates were being applied.
  - [Run #1918](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48927724918) passed after the typed continuity fixture was corrected, before candidate-video binding was added.
  - [Run #1919](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48927807012) caught a workflow-engine fixture whose visual-review evidence lacked the candidate asset binding.
  - [Runs #1920–#1921](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48927814916) caught two regression-test fixture defects: the test changed only one of multiple evidence items for the continuity gate, and the new typed continuity item lacked its source asset ID.
- The final corrected code and regression fixtures completed [Run #1922](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48927971477) with **SUCCESS** on commit `a4e82d9b05bf99cd87c3773589bc7aeb9e2a100c`: 62 workflow/handoff tests, 589 unit/artifact tests, and 78 FFmpeg/FFprobe integration tests passed. Continuity scale stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.197 seconds, zero errors. Stress scope is synthetic structured data only.
- This run validates repository code and synthetic FFmpeg fixtures; it does not verify the external production ZIP, live Codex skill execution, or provider-generated media quality. The PR remains Draft/Open/Unmerged; `main` is untouched.


### M07 source-identity gate binds to the exact candidate video bytes — Runs #1924–#1925

- A further static review found a subtle evidence-graph gap: the evidence bundle could contain the correct candidate video bytes (satisfying the bundle-level asset/hash check), while the `source_media_identity` gate itself cited a different video record reusing the same `source_asset_id` but carrying a different SHA-256.
- The `source_media_identity` gate now must directly reference a `video` evidence item whose `source_asset_id` and SHA-256 both match one of the release decision's candidate `edited_video` assets. A correct candidate hash elsewhere in the bundle cannot rescue a mismatched gate reference.
- Added a negative regression fixture containing both the correct candidate video evidence and a second, wrong-digest video record with the same asset ID; the gate must reject when it cites only the wrong record.
- [Run #1924](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48928251225) completed **SUCCESS** on the validator change. [Run #1925](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48928283305) completed **SUCCESS** with the regression test included: 62 workflow/handoff tests, 590 unit/artifact tests, and 78 FFmpeg/FFprobe integration tests passed.
- Run #1925 continuity stress passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events in 1.404 seconds with zero errors. This is synthetic structured-data testing only.
- Documentation follow-up commit [Run #1923](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48928189671) also completed **SUCCESS** (documentation-only change; 62/589/78 test stages and synthetic continuity stress passed).
- The production 37-record ZIP, live Codex runtime, and provider-generated media remain unverified. PR remains Draft/Open/Unmerged; `main` remains untouched.


### M07 release evidence references require byte-level verification — Runs #1928 and #1930

- Static review found that `validate_m07_bundle` could return PASS for an `APPROVE` release when callers omitted `--evidence-root`. In that mode the validator checked reference membership and digest syntax, but it did not establish that the referenced files existed or that their bytes matched the declared SHA-256 values.
- The rule is now stricter: whenever a release decision contains any gate `evidence_refs`, the caller must provide `evidence_root`; every referenced evidence file is then checked for safe in-root resolution, existence, and actual SHA-256. This applies to APPROVE, REJECT, and other dispositions that cite evidence. BLOCKED/NOT RUN records with no evidence references can still be represented without pretending bytes were checked.
- Updated the CLI help and PASS scope text to state that byte verification is mandatory whenever release evidence is referenced. Unit fixtures now materialize evidence bytes and calculate matching digests before asserting a valid approval.
- [Run #1927](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48928669545) exposed three success fixtures that had not yet been updated to supply evidence roots; it failed and is retained. [Run #1928](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48928673153) passed after those fixtures were corrected.
- [Run #1929](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48928818525) caught a stale assertion string after the requirement was generalized from APPROVE to all dispositions with evidence references; it failed and is retained. [Run #1930](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48928823768) completed **SUCCESS** on commit `1502f6baadfa964c4e34eda09a2f56e2b2b79557`: 62 workflow/handoff, 591 unit/artifact, and 78 FFmpeg/FFprobe integration tests passed. Continuity stress passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transitions in 1.226 seconds with zero errors (synthetic structured data only).
- This change improves byte-level evidence integrity but does not execute human review, media generation, or provider acceptance. The production 37-record ZIP and live Codex/provider workflows remain unverified. PR remains Draft/Open/Unmerged; `main` remains untouched.


### M07 evidence-root requirement for all cited gate evidence — Run #1931

- Generalized the byte-verification rule from APPROVE-only to every release disposition that contains non-empty gate `evidence_refs`. This prevents REJECT or other evidence-bearing dispositions from citing unverified/missing/tampered bytes either.
- BLOCKED/NOT RUN records with no evidence references remain representable without inventing byte verification. CLI help and validator scope text explicitly describe the rule.
- [Run #1930](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48928823768) passed the expanded APPROVE/REJECT regression. The documentation follow-up [Run #1931](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48928988750) completed **SUCCESS** on `fab9dc5c23a170300bb9cda7b7b089a3575c1b40`: 62 workflow/handoff, 591 unit/artifact, and 78 FFmpeg/FFprobe integration tests passed. Continuity stress passed: 200 shots, 20 characters, 4,000 state records, 12,000 prop snapshots, 140 transitions, 1.557 seconds, zero errors (synthetic structured data only).
- Byte verification proves file existence and digest integrity; it does not prove that the evidence content is truthful or that human/media review occurred. Production ZIP import, live Codex, and provider-generated media remain unverified. PR remains Draft/Open/Unmerged; `main` remains untouched.


### M07 accepted-risk dispositions require a matching approval evidence item — Run #1935

- Static review found that an accepted-risk defect could carry a non-empty `approval_ref` matching `risk_acceptance.approval_id` while no corresponding approval artifact existed in the evidence bundle.
- Added `risk_acceptance` to the evidence-bundle type vocabulary. For every `ACCEPTED_RISK` defect, the release disposition's `approval_ref` must match the defect record's approval ID and identify an evidence-bundle item whose `evidence_type` is exactly `risk_acceptance`. The evidence-root requirement then verifies that item's actual file bytes and SHA-256 like every other cited release evidence item.
- Added regression tests for missing approval evidence and an approval item with the wrong evidence type. The shared workflow-engine fixture also exercises the same accepted-risk path.
- [Run #1932](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48929108521) passed the evidence-root documentation update. [Run #1933](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48929187530) passed the evidence schema change. [Run #1934](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48929191580) correctly caught the workflow-engine fixture's missing approval evidence and failed; it is retained. [Run #1935](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48929196192) completed **SUCCESS** on `8209ad4320ad44753d45f54b8e046405e0710f0f`: 62 workflow/handoff, 592 unit/artifact, and 78 FFmpeg/FFprobe integration tests passed.
- Continuity stress passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transitions in 2.007 seconds with zero errors. This is synthetic structured-data testing only.
- This verifies that an approval evidence item exists and is content-addressed; it does not independently authenticate the approver's identity or validate an external signature. Production ZIP import, live Codex, and provider-generated media remain unverified. PR remains Draft/Open/Unmerged; `main` remains untouched.


### M07 media-report payloads are reconciled with the candidate video — Runs #1943–#1944

- A further cross-file audit found that evidence metadata could correctly identify the candidate asset while the JSON report bytes themselves named a different `video_asset_id`, `video_sha256`, or `project_id`.
- For cited audio/video-sync and technical-QC `measurement_report` evidence, the validator now reads the hash-verified JSON payload and requires its project ID, video asset ID, and video SHA-256 to match the evidence bundle and candidate edited-video record.
- For JSON `media_frame` manifests and `inspection_note` records cited by visual review, the validator checks the embedded project/video identity and, when present, the embedded video SHA-256. The evidence record's `source_asset_id` must also match the candidate.
- Added negative tests for wrong video asset IDs, wrong video digests, and wrong project IDs across sync, QC, and visual-review evidence. Updated workflow-engine, INT-007, and release E2E fixtures to write real JSON payloads with consistent media identity instead of placeholder text.
- Intermediate failures were retained:
  - [Runs #1937–#1940](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48929755121) exposed the old workflow-engine fixture's placeholder evidence text.
  - [Run #1941](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48929831114) caught a missing `json` import in the shared fixture helper.
  - [Run #1942](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48929941854) exposed the remaining INT-007 placeholder evidence.
  - [Run #1943](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48930112788) passed after all workflow-engine and INT-007 payload fixtures were corrected.
- [Run #1944](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48930246770) completed **SUCCESS** on `d58153ba8e59da16b375a779c771430c3ec9cf5d`: 62 workflow/handoff, 593 unit/artifact, and 78 FFmpeg/FFprobe integration tests passed. Continuity stress passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transitions in 1.993 seconds with zero errors (synthetic structured data only).
- This establishes consistency of the referenced JSON evidence payloads with the candidate asset metadata and hashes; it does not authenticate human review or external signatures. Production ZIP import, live Codex, and provider-generated media remain unverified. PR remains Draft/Open/Unmerged; `main` remains untouched.


### M07 media-report identity reconciliation documentation CI — Run #1945

- The documentation follow-up for the media-report payload binding work completed [Run #1945](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48930479535) with **SUCCESS** on `793df56cdfe030352dd00ebc6a38a7e0e9e3f9b7`: 62 workflow/handoff, 593 unit/artifact, and 78 FFmpeg/FFprobe integration tests passed.
- Continuity stress passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events in 1.253 seconds with zero errors. Synthetic structured-data only.
- The latest code-level full pass remains [Run #1944](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48930246770). Production ZIP import, live Codex, and provider-generated media remain unverified.


### M07 accepted-risk approval payloads must match the defect record — Run #1950

- Presence, type, and hash of an approval evidence item were not enough to ensure its contents actually described the approval recorded on the defect. The evidence-bundle schema now requires `risk_acceptance` items to use `application/json`.
- When an accepted-risk disposition is validated with an evidence root, the approval JSON must identify the same project and match the defect's `approval_id`, `approver`, `rationale`, and `approved_at`. The evidence file's SHA-256 is verified before its contents are compared.
- Added a negative test that changes the approver in the JSON, recomputes the file hash (so byte-integrity verification still passes), and confirms that the semantic approval comparison rejects it. The INT-007 fixture now writes a matching approval JSON record.
- [Run #1947](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48930790000) passed the schema rule. [Run #1948](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48930810623) exposed a workflow-engine fixture that had not yet written the approval payload; [Run #1949](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48930833963) exposed the corresponding INT-007 fixture gap. Both failures are retained.
- [Run #1950](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48930849094) completed **SUCCESS** on `18be4472fe7e3aa8d13664abb338d654819d5e0e`: 62 workflow/handoff, 594 unit/artifact, and 78 FFmpeg/FFprobe integration tests passed. Continuity stress passed with 200 shots, 20 characters, 4,000 state records, 12,000 prop snapshots, and 140 transitions in 1.987 seconds with zero errors (synthetic structured data only).
- This verifies consistency of the approval JSON with the defect record and project ID; it does not cryptographically authenticate the approver or validate a digital signature. Production ZIP import, live Codex, and provider-generated media remain unverified.


### Accepted-risk approval payload documentation CI — Run #1951

- The documentation follow-up completed [Run #1951](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48931017413) with **SUCCESS** on `60ece9f95566d3cd087639ba128c7a97364dbd26`: 62 workflow/handoff, 594 unit/artifact, and 78 FFmpeg/FFprobe integration tests passed.
- Continuity stress passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transitions in 1.176 seconds with zero errors. Synthetic structured data only.


### Accepted-risk approvals now have payload, chronology, and expiry checks — Run #1953

- Accepted-risk approval evidence must be a hash-verified JSON object with `application/json` media type. Its `project_id`, `approval_id`, `approver`, `rationale`, and `approved_at` must match the supplied project and defect's `risk_acceptance` record.
- Added a chronology gate: the approval timestamp cannot be later than the release decision timestamp. If an approval has an `expiry`, it must still be valid at the release decision timestamp; an expiry equal to or earlier than the decision time is rejected.
- Added negative tests for a future-dated approval and an approval expired before release.
- Intermediate fixture failures are retained:
  - [Run #1948](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48930810623) exposed a workflow-engine fixture that still wrote placeholder text instead of approval JSON.
  - [Run #1949](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48930833963) exposed the corresponding INT-007 integration fixture.
  - [Run #1950](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48930849094) passed after INT-007's approval evidence fixture was corrected.
- [Run #1953](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48941005457) validated the chronology/expiry validator change on `e64fc4a190f6a5368773c46900903a74a18021f8`: 62 workflow/handoff, 594 unit/artifact, and 78 FFmpeg/FFprobe integration tests passed; the new negative tests were added immediately afterward.
- [Run #1954](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48941025315) validated the complete code-plus-regression-test commit `5405df7f94c792ab1f1feb084d84de5050a85624`: 62 workflow/handoff, 596 unit/artifact, and 78 FFmpeg/FFprobe integration tests passed. Continuity stress passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events in 1.519 seconds with zero errors (synthetic structured data only).
- These checks establish consistency and timing of the supplied approval record; they do not cryptographically authenticate the approver or prove that the approver had delegated authority. Production ZIP import, live Codex, and provider-generated media remain unverified. PR remains Draft/Open/Unmerged; `main` remains untouched.


### Accepted-risk approval is now bound to the exact defect ID — Run #1959

- Approval JSON must now identify the exact `defect_id` as well as the project and the approval fields. This prevents a valid approval record from being silently reused for a different defect that happens to carry matching approval metadata.
- Added a negative test that changes only the JSON `defect_id` while keeping the evidence file's SHA-256 current; the validator rejects the cross-defect reference.
- Updated the workflow-engine and INT-007 integration fixtures to include the exact defect ID in their approval JSON.
- Intermediate failures are preserved:
  - [Run #1957](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48941209365) exposed the workflow-engine fixture missing the new defect identity field.
  - [Run #1958](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48941220738) confirmed the unit fixture correction but exposed the remaining INT-007 fixture.
  - [Run #1959](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48941229162) passed on `52c0ac5afc420a53caf7e11f6a04ec83f523dfd8`: 62 workflow/handoff, 597 unit/artifact, and 78 FFmpeg/FFprobe integration tests passed. Continuity stress passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events in 1.976 seconds with zero errors (synthetic structured data only).
- The complete accepted-risk evidence checks establish project/defect/approval-field consistency and validity at decision time; they do not cryptographically authenticate the approver or delegated authority. Production ZIP import, live Codex, and provider-generated media remain unverified.


### Accepted-risk approval evidence now requires byte verification — Run #1964

- Cross-artifact review found that an accepted-risk defect could be represented with a matching approval evidence index entry while omitting `evidence_root` on a decision path whose gate checks did not cite evidence. In that case the validator could not inspect the approval JSON bytes or compare its payload fields.
- The M07 bundle validator now requires `evidence_root` whenever any supplied defect or release disposition is `ACCEPTED_RISK`. The approval file must therefore pass safe-path checks and SHA-256 verification before project ID, exact defect ID, approval ID, approver, rationale, and approval timestamp are compared.
- Added a negative regression using a valid BLOCKED / NOT RUN decision with empty gate evidence references; it confirms accepted-risk approval still fails without an evidence root. The test keeps the core gate requirements intact rather than weakening the release schema.
- Intermediate CI runs #1962 and #1963 failed because the first test fixture incorrectly removed the mandatory core-gate flags while retaining an APPROVE decision. The production validator was not relaxed; the fixture was corrected to a valid BLOCKED / NOT RUN state.
- Code-only Run #1961 passed the full suite (62 workflow/handoff, 597 unit/artifact, 78 FFmpeg/FFprobe integration; synthetic continuity stress passed). Complete code-plus-regression-test Run #1964 passed on `1452adde99398a7c179afb0d58d974e87b357488`: 62 workflow/handoff, 598 unit/artifact, and 78 FFmpeg/FFprobe integration tests. Synthetic continuity stress passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events in 2.012 seconds.
- This closes the missing-evidence-root path for accepted-risk records. It does not cryptographically authenticate the approver or delegated authority. Production ZIP import, live Codex skill invocation, and provider-generated video acceptance remain unverified.


### M07 parses only the exact bytes whose SHA-256 was verified — Run #1969

- A second integrity review found a read-after-hash race: the validator hashed evidence bytes, then reopened the path to parse approval/measurement JSON. A concurrent file change between those reads could make the parsed payload differ from the bytes whose digest had passed.
- The validator now reads each evidence file once, computes SHA-256 over that byte buffer, and parses approval, measurement, and JSON review payloads from the same verified buffer. The cache retains only JSON / measurement payload bytes, not large binary media, to avoid unnecessary memory growth.
- Added a regression that simulates a changed approval payload on a later text read; validation still uses the exact hash-verified bytes and remains consistent. Existing hash-tampering and semantic mismatch regressions remain in place.
- Run #1969 passed on code commit `eb9a9bb8e726e1f44ee418a4102adc01140d33e7`: 62 workflow/handoff, 599 unit/artifact, and 78 FFmpeg/FFprobe integration tests. Synthetic continuity stress passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events in 1.180 seconds.
- This closes the separate-read content race for evidence JSON parsing. It does not claim all filesystem path-check/open TOCTOU races are eliminated, and it does not authenticate the real identity or delegated authority of an approver. Production ZIP import, live Codex invocation, and provider-generated video acceptance remain unverified.


### Production-intake ZIP byte audit — local integrity only; import still blocked

- Restored local binary inspection and scanned all 19 ZIP files currently present in the Library. Exactly five outer handoff packages were found; the sixth outer attachment required by `docs/production-intake-37-record-runbook.md` is not present in the current Library inventory, and there are no ZIP attachments in the current conversation. No sixth package was inferred from a filename or size.
- The five located outer handoff packages all pass ZIP CRC, have four unique members, and contain no duplicate member names, unsafe paths, or symlink entries. Their measured outer SHA-256 values are:
  - `production-intake-37-record-ci-handoff-2026-12-12.zip`: `ab42ea524f021d64497e5ba9acb3c66c993faf340e7d6628ae997be7deabb5d7`
  - `production-intake-37-record-ci-handoff-2026-12-12(1).zip`: `01e06791e55a5ff18cbfa9a214eda3c24a824898001f7be556d19ea91c39b631`
  - `production-intake-37-record-ci-handoff-2026-12-12(2).zip`: `04249f57f8959dbbcdb0301da1eb6fce8c015370a9e0bdae02db62247261c188`
  - `production-intake-37-record-ci-handoff-2026-12-12(3).zip`: `3cd29b4647d64938b2f95f7e91f4085e4b499829c9bd4a298def69d0b8265ed6`
  - `production-intake-37-record-ci-handoff-2026-12-12(4).zip`: `868b781c3f1ea238e92fd8942051a8bb3bdf014265b938f61c638f223ef75c0d`
- All five contain the same expected inner archive: 39,022 bytes, SHA-256 `e4645960a5ae820fbbf95cb881eae0a3213e5937473e2d49153943c47824f144`; and the same expected manifest SHA-256 `0279ff8a0d817d3a8c94c6069e7676c907204b53c6ee93aa2ae253347291b111`. The inner archive passes CRC, has 37 unique members, and exactly matches the manifest inventory and 10/10/8/9 schema counts. The five outer packages have different embedded importer copies; none is byte-identical by size to the current repository importer. Do not execute the embedded copies; the runbook requires the current repository importer.
- Compared all 37 JSON records in the inner archive byte-for-byte with the corresponding records in `production-intake-evidence-2026-12-11-corrected.zip`: 37/37 exact matches.
- Independently cross-checked all 10 frame-sample plans against their frame manifests: sample IDs, shot IDs, timestamps and purposes matched; all 209 referenced JPEGs existed and matched their declared byte sizes and SHA-256 values (209/209).
- Independently cross-checked all eight available Kling preflight records against their corresponding QC reports and frame manifests: project/asset identity, filename, source SHA-256, container, codec, dimensions, video-stream duration and frame rate matched (8/8). The preflight records explicitly retain provider upload `NOT_RUN` and provider accessibility `NOT_VERIFIED`.
- Materialized the ten source MP4 candidates and matched each by SHA-256 to its frame manifest (10/10). FFprobe confirmed video codec, dimensions, frame rate and video-stream duration for all ten. IN-007 has no audio stream; IN-008 is 60 seconds. These checks do not constitute provider upload, human visual/audio review, lip-sync review, or official CLI validation.
- **Not yet run:** the repository importer, all 37 official `tools.validate_artifact` CLI invocations, and the resulting CI inventory test. No production fixtures were imported or committed. The sixth outer handoff ZIP remains an explicit blocker; preserve all source packages unchanged.


### Visual-review evidence now binds the exact candidate video hash — Run #1982

- M07 visual-review JSON evidence must now include both `video_asset_id` and `video_sha256`, matching the exact candidate edited-video asset. Omitting the video hash is rejected even if the evidence file itself is re-hashed correctly.
- The visual-review input and report schemas now require a 64-character SHA-256. `tools.visual_review_validator` compares the reviewer input's project ID, asset ID, and video hash against the frame manifest, then carries the manifest's verified video hash into the generated review report.
- Added negative coverage for missing and mismatched visual-review video hashes. Updated M07 fixtures, Workflow Engine integration fixtures, release-gate end-to-end review input, frame-sampler review input, and semantic report fixtures. Schema strictness and `additionalProperties: false` remain enabled.
- Intermediate CI runs exposed stale fixtures at several layers: Workflow Engine, release-gate end-to-end, visual-review schemas/reports, semantic report validation, and frame-sampler integration. Those fixtures were corrected to carry the candidate hash; no failed run is counted as a pass.
- [Run #1982](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48944777256) passed the complete code-plus-regression-test commit `ec769b17572ff01dd270ded0c93c2ccca79328a3`: 62 workflow/handoff tests, 601 unit/artifact tests, and 78 FFmpeg/FFprobe integration tests. Synthetic continuity stress passed with 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events in 1.216 seconds.
- This is candidate-byte binding and cross-artifact consistency, not proof of human reviewer identity or review quality. The 37 production records still have not run through the official CLI in the real repository checkout; the sixth outer handoff ZIP is still missing. Live Codex invocation, provider upload/access, generated video quality, and human visual/audio/lip-sync acceptance remain unverified.


### Production-intake handoff re-audit — five outer packages byte-checked; sixth and CLI gate remain open

- Re-enumerated the complete current Library inventory (137 files, 19 ZIPs) and the current conversation file inventory. Exactly five files named `production-intake-37-record-ci-handoff-2026-12-12*.zip` are present; no sixth matching handoff archive is present. The previously recorded 42,705-byte candidate is not in the current 137-file Library inventory. Its exact filename/identity remains unknown; no file was inferred by size or renamed to fill the gap.
- All five present outer ZIPs passed CRC and have exactly four members. Each contains the same inner `intake_cli_fixtures.zip` (39,022 bytes, SHA-256 `e4645960a5ae820fbbf95cb881eae0a3213e5937473e2d49153943c47824f144`) and byte-identical manifest (10,498 bytes, SHA-256 `0279ff8a0d817d3a8c94c6069e7676c907204b53c6ee93aa2ae253347291b111`). The inner archive passed CRC; all 37 manifest records matched exact inventory, byte counts, SHA-256, and JSON-object parsing; no ZIP symlink members were found.
- Independently recomputed cross-record relationships from the inner ZIP: 10/10 frame manifests pair with 10/10 plans by `video_asset_id`; all 209 sample tuples (`sample_id`, `shot_id`, `timestamp_seconds`, `purpose`) match in order; 8/8 Kling preflight hashes and 9/9 technical-QC hashes match their corresponding frame-evidence video hashes.
- **Handoff documentation/code mismatch found:** the five outer packages share the same embedded importer script hash `cffd582bad22ba878901c11beacf9fb9d3461e4c6502e46779094058ac660f4b`, while their README revisions are not identical. Later README revisions declare importer hashes `6816925a...` or `139d089b...`, which do not match the embedded script. The current Library importer (version 5) hashes to `6816925a8c8a0e7e132e19f04549bbd4e664ea0c43e50e39eb1b6b4e3d8279a9`; its generated test source contains only inventory/hash and official-CLI tests, and does not implement the cross-record/tamper/rollback coverage claimed by the latest README. Treat those README claims as unverified until the exact intended importer version and tests are recovered and reconciled.
- Executed the current Library importer in an isolated empty dummy checkout: 37/37 files installed; importer and generated test compiled; the generated inventory/hash test passed (1/1). This is a sandbox importer test only. No actual repository checkout was modified, and no official `tools.validate_artifact` CLI invocation was performed.
- Production import remains blocked on recovering the sixth outer package (or formally reconciling the six-package expectation) and reconciling the importer/README provenance mismatch. The 37 official CLI validations remain NOT RUN. No production fixtures were imported.


### M07 evidence-root path hardening — CI pending

- Static review found that rejecting only a final-component symlink did not reject a supplied evidence-root path whose parent component was a symlink. The evidence path would be checked beneath the resolved root, but the lexical root could traverse a symlinked ancestor.
- `tools/m07_bundle_validator.py` now rejects `..` in the evidence-root argument, checks each absolute path component for symlinks, requires the resolved root to exist as a directory, and records resolution failures as validation errors. Added negative tests for a symlinked ancestor and parent traversal; the existing direct-root and internal-evidence symlink tests remain.
- Commits: validator `a7c8e9d12aca6cfced220dd1fde20a0a027093c4`; symlink-ancestor test `1719fed408435c67ef4211c092afaedf98dc5cf9`; parent-traversal test `91c01b3614cf589818172b5c2a1433b8df0acd09`.
- No GitHub Actions run has been returned for these commits. This change is **PENDING CI**, not a pass. Latest full passing code CI remains Run #1982.


### M07 evidence-root symlink ancestor hardening — Run #1988 PASS

- [Run #1988](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48945731686) completed successfully for documentation/branch head `08509c27ddfdd7753e7f7fec1ea14d2987ccb3c0` (push event).
- The full workflow passed: 62 workflow/handoff tests, 603 unit/artifact tests, and 78 FFmpeg/FFprobe integration tests. This confirms the evidence-root regressions rejecting symlinked ancestor directories and explicit parent traversal.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.737 seconds, zero errors. Scope is synthetic structured data, not media or live-provider integration.
- The prior section marked this hardening pending CI; Run #1988 supersedes that status. It is now CI-verified. The latest full CI is Run #1988; latest tested head is `08509c27ddfdd7753e7f7fec1ea14d2987ccb3c0`.
- This does not resolve the production-intake importer/README provenance mismatch, missing sixth outer ZIP, 37 official CLI validations, live Codex invocation, or live Kling generation and human media acceptance. Those remain NOT RUN / BLOCKED as documented above.


### Production-intake importer source audit — repository implementation is richer than Library copy

- Re-read the actual feature-branch files `tools/import_production_intake_fixtures.py` and `tests/integration/test_production_intake_importer.py`. The repository importer contains the cross-record checks and transactional publication logic that were absent from the separately materialized Library importer version 5.
- The repository importer verifies the pinned manifest digest before JSON parsing; archive byte count and SHA-256; ZIP CRC, duplicate members, symlink entries, exact 37-record inventory and 10/10/8/9 distribution; per-record byte count/SHA-256/JSON-object root; and manifest-to-payload asset identity. Its generated CI module checks 10 frame-plan/evidence pairs and ordered sample tuples, eight preflight/QC media measurements, and invokes the official `tools.validate_artifact` CLI for every manifest record.
- Its publication routine stages outputs and rolls back newly published outputs after exceptions. The corresponding integration test file contains 19 test methods, including failure injection after each of the three publication steps, tampering, unsafe paths, symlink ancestors, duplicate ZIP entries, and refusal to overwrite existing destinations.
- This is a source-level code audit, **not** evidence that the real 37-record package was imported or that these tests passed in isolation during this audit. CI Run #1988 passed the current importer-related integration stage as part of the full suite (78 integration tests), but the generated 37-record production verifier has not yet been run against the actual imported production inventory.
- The earlier provenance warning remains: the Library importer copy and ZIP-embedded importer copy do not match the repository implementation by the recorded hashes, and README revisions declare inconsistent importer hashes. The repository code's richer behavior does not identify which handoff README/hash is authoritative; the exact package importer provenance must still be reconciled before production import.


### Production-intake importer source-audit documentation — Run #1990 PASS

- [Run #1990](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48946679185) passed for source-audit documentation commit `5cd40648e38130d35db8ec44ecdbf32445237f9e`.
- Full CI passed: 62 workflow/handoff tests, 603 unit/artifact tests, and 78 FFmpeg/FFprobe integration tests.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.409 seconds, zero errors. This remains synthetic structured-data testing only.
- Run #1990 validates the documentation follow-up and repository test suite. It does not constitute a production ZIP import or a run of the generated 37-record verifier against production-imported files. The sixth outer ZIP and importer/README provenance mismatch remain unresolved; all 37 official CLI checks on imported production fixtures remain NOT RUN.


### Latest documentation CI and complete Library ZIP inventory — Run #1991 PASS

- [Run #1991](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48946832613) passed for tested documentation head `f9def3f71b15cf3267b4176564785f8667ca9142`.
- Full CI: 62 workflow/handoff tests, 603 unit/artifact tests, and 78 FFmpeg/FFprobe integration tests passed.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.204 seconds, zero errors. This is synthetic structured-data testing, not media-generation validation.
- Re-enumerated the complete Library: 137 files across two pages, 19 ZIP files total, and exactly five `production-intake-37-record-ci-handoff-2026-12-12*.zip` outer packages (41,314; 43,368; 43,576; 42,210; 44,192 bytes). The previously mentioned 42,705-byte candidate is not present in the current inventory. Other ZIPs belong to separate review/previs packages and are not substitutes. Sixth outer handoff ZIP remains NOT FOUND.
- This inventory refresh does not resolve the importer/README hash discrepancy. No production import was performed; official CLI validation against the actual 37 imported production fixtures remains NOT RUN.


### Generated intake CI repository-root symlink hardening — Run #1994 PASS

- Source commit: `2e6ef1212d3b3a7b4312da2d5b2cff4052b86ac1`; regression test commit: `b1a652c0e293c6ab28088a11cdbb87f3f9b82aed`.
- The generated 37-record CI verifier now derives the repository root lexically with `os.path.abspath(__file__)` (without following symlinks) and checks every path component from the filesystem anchor before reading the manifest or fixtures.
- Added `test_generated_ci_rejects_symlinked_repository_root_ancestor`, which constructs a symlinked repository-root alias and confirms the generated verifier rejects it. The test is explicitly visible in the passing log.
- [Run #1994](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48947234244) passed for tested head `b1a652c0e293c6ab28088a11cdbb87f3f9b82aed`: 62 workflow/handoff, 603 unit/artifact, and 79 FFmpeg/FFprobe integration tests.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.470 seconds, zero errors.
- This verifies the repository-root symlink guard and full CI only. The missing sixth outer handoff ZIP and importer/README provenance mismatch remain unresolved; no production import or official CLI run against the actual 37 production fixtures has occurred.


### Root-symlink hardening documentation CI — Run #1995 PASS

- [Run #1995](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48947585777) passed for documentation head `41d93cc627e29c0e1544985122aff65ddbab1725`.
- Full CI passed: 62 workflow/handoff tests, 603 unit/artifact tests, and 79 FFmpeg/FFprobe integration tests.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.980 seconds, zero errors.
- The preceding Run #1994 remains the direct validation of the new symlinked-repository-root regression. Run #1995 validates this documentation follow-up; no new production-import claim is made.
- Sixth outer handoff ZIP and importer/README provenance discrepancy remain unresolved. No production import or official CLI validation against the actual 37 production fixtures has occurred.


### Latest root-symlink hardening documentation CI — Run #1996 PASS

- [Run #1996](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48947744412) passed for documentation head `b9c2cfce27b68013d27e95ab40b55c2eead75c23`.
- Full CI passed: 62 workflow/handoff tests, 603 unit/artifact tests, and 79 FFmpeg/FFprobe integration tests.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.741 seconds, zero errors.
- The generated intake verifier's symlinked repository-root regression remains directly verified by Run #1994. This run validates the documentation follow-up only. Production ZIP import and official CLI validation against the actual 37 records remain NOT RUN; the sixth outer ZIP and importer/README provenance mismatch remain unresolved.


### Generated intake CI symlinked integration-directory hardening — pending CI

- Audit found a separate path gap after the repository-root symlink regression: the generated verifier checked the repository root but did not check the generated module's own path beneath that root. A real repository with `tests/integration` replaced by a symlink to an external directory could therefore evade the root-only guard.
- Source commit `e4bcd648996aef2ad3ca300637096c2e2b61d8df` adds `_assert_no_symlink_path(Path(__file__), ROOT)` before fixture/manifest reads, checking the generated verifier module's complete path beneath the repository root.
- Regression test commit `b425103d42a65294364bce4f94dcabcc5107daf1` adds `test_generated_ci_rejects_symlinked_integration_directory`, which builds a real repository with a symlinked `tests/integration` directory pointing outside and expects verifier execution to fail closed.
- Source CI Run #1998: https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48948090839. Test CI Run #1999: https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48948094031. Both are pending at documentation time. Do not mark this guard accepted until the test-containing run completes successfully.
- The test suite now contains 21 importer integration tests (previously 20). No production import or official CLI validation against the actual 37 records has occurred; missing sixth ZIP and importer/README provenance mismatch remain unresolved.


### Generated verifier symlinked integration-directory hardening — Run #1999 PASS

- Source commit `e4bcd648996aef2ad3ca300637096c2e2b61d8df` adds `_assert_no_symlink_path(Path(__file__), ROOT)`, validating the generated verifier's own path beneath the lexical repository root.
- Regression commit `b425103d42a65294364bce4f94dcabcc5107daf1` adds `test_generated_ci_rejects_symlinked_integration_directory`. The test creates a real repository whose `tests/integration` directory is a symlink to an external directory and asserts the generated verifier rejects the path. The passing log explicitly records this test as `ok`.
- [Run #1999](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48948094031) passed: 62 workflow/handoff tests, 603 unit/artifact tests, and 80 FFmpeg/FFprobe integration tests.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.996 seconds, zero errors.
- This closes the discovered symlinked integration-directory gap in the generated verifier under CI. The test suite now contains 21 importer integration tests. It does not constitute production import; the sixth outer handoff ZIP and README/importer provenance discrepancy remain unresolved, and official CLI validation of the actual imported 37 records remains NOT RUN.


### Symlinked integration-directory guard documentation CI — Run #2001 PASS

- [Run #2001](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48948217768) passed for documentation head `b1ec5d936131063ba6c1f94f5581aec0c8197d46`.
- Full CI: 62 workflow/handoff tests, 603 unit/artifact tests, and 80 FFmpeg/FFprobe integration tests passed.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.407 seconds, zero errors.
- Run #1999 remains the direct validation of the symlinked `tests/integration` regression; Run #2001 validates this documentation follow-up. No production import or official CLI validation against actual imported 37 records has occurred. Sixth outer ZIP and importer/README provenance mismatch remain unresolved.


### Integration symlink guard documentation CI — Run #2002 PASS

- [Run #2002](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48948336028) passed for documentation head `60bb1d65b95d4ab2edfe526ffe2123720328c3e8`.
- Full CI: 62 workflow/handoff tests, 603 unit/artifact tests, and 80 FFmpeg/FFprobe integration tests passed.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.968 seconds, zero errors.
- This run validates the documentation follow-up only; Run #1999 remains the direct regression-test evidence. Production import and official CLI validation against the actual 37 imported records remain NOT RUN. The sixth outer ZIP and importer/README provenance discrepancy remain unresolved.


### Latest documentation CI — Run #2003 PASS and renewed handoff-source audit

- [Run #2003](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48948663953) passed for documentation commit `f349a590186e7fc21c4deba5f9696bf9869cf422`.
- Full CI: 62 workflow/handoff tests, 603 unit/artifact tests, and 80 FFmpeg/FFprobe integration tests passed.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.211 seconds, zero errors.
- Re-enumerated the complete Library again: 137 items, 19 ZIP files, and exactly five named `production-intake-37-record-ci-handoff-2026-12-12*.zip` outer handoff packages (41,314; 43,368; 43,576; 42,210; 44,192 bytes). No sixth package or 42,705-byte candidate is present. Other ZIPs are separate media-evidence/review/previs packages.
- Materialized both larger `production-intake-evidence-2026-12-11*.zip` packages and inspected their ZIP inventories: they contain frame-evidence images/manifests, QC and screening reports, and README material; neither contains a nested ZIP, importer Python file, or CI handoff package. These evidence bundles are not substitutes for the missing outer handoff.
- Rechecked importer source versions: Library importer v5 and the corresponding conversation attachment version 1 are both 10,106 bytes with SHA-256 `6816925a8c8a0e7e132e19f04549bbd4e664ea0c43e50e39eb1b6b4e3d8279a9`; the older 5,522-byte importer copy hashes to `4d3c12c6a7557ee1960f65fa2d952c116c1043e9e1109f61a32793158996a65e`. Neither is the README(4)-claimed `139d089b...` source. GitHub commit search and Library/conversation content search for `139d089b` returned no source match.
- The five outer handoff ZIPs still embed importer SHA-256 `cffd582bad22ba878901c11beacf9fb9d3461e4c6502e46779094058ac660f4b`; README(3)/(4) continue to declare hashes that do not match the embedded importer. Provenance discrepancy remains unresolved. No production import or official CLI validation against actual imported 37 records has occurred; these remain NOT RUN.


### Provenance-audit documentation CI — Run #2004 PASS

- [Run #2004](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48948850043) passed for provenance-audit documentation commit `698813231b53c505a54973bfd5346d464e9bcc79`.
- Full CI: 62 workflow/handoff tests, 603 unit/artifact tests, and 80 FFmpeg/FFprobe integration tests passed.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.222 seconds, zero errors.
- Additional source comparison: the current repository branch's `tools/import_production_intake_fixtures.py` contains 24,627 characters and five generated CI test methods; the Library importer v5 is a 10,106-byte file. They are not interchangeable copies. The branch version is the more complete audited implementation; do not substitute the Library file for it or infer a matching SHA from filename/version labels.
- The unresolved README(4) `139d089b...` importer is still not present in the Library, conversation attachments, or repository commit search. The five outer handoff packages remain the only matching named packages. Production import and official CLI checks against imported 37 records remain NOT RUN.


### M07 cross-artifact governance audit and provenance CI — Run #2005 PASS

- [Run #2005](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48949052836) passed for the provenance/source-divergence documentation follow-up: 62 workflow/handoff, 603 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.194 seconds, zero errors.
- Re-audited M07 governance docs, schemas, `tools/m07_bundle_validator.py`, `tools/release_gate.py`, and the corresponding unit/integration tests. The current bundle validator checks project/commit/report identity, exact supplied report references, evidence type and candidate-asset binding, reciprocal test/defect references, retest status/evidence attachment, defect severity/disposition, accepted-risk approval identity/timing/expiry, evidence-root traversal/symlink rejection, and actual-byte SHA-256 verification. The release-gate integration suite includes an end-to-end evidence-chain test.
- Run #2005 logs explicitly show M07 tests for root symlink, symlinked ancestor, internal symlink, parent traversal, byte rehashing, accepted-risk approval parsing from the same hashed bytes, approval timing/expiry, reciprocal references, and exact candidate video binding passing.
- No new M07 cross-artifact defect was established in this read-only audit. This is a code/test audit, not a real production release decision. Production ZIP import and official CLI validation against the actual imported 37 records remain NOT RUN; the sixth outer ZIP and importer/README provenance mismatch remain unresolved.


### Provider-output acceptance evidence binding — Run #2010 PASS

- M07 audit found that `provider_output_acceptance` was accepted without an evidence-type constraint or a required link to the candidate `edited_video`, unlike the five core media gates. A report unrelated to the candidate could therefore be cited for this required gate.
- Source commit `56cb258c30f808e090ae20bda598b16e5daf0cf6` adds a required `measurement_report` type for this gate, requires `source_asset_id` to identify the candidate video, and verifies the report JSON's `project_id`, `video_asset_id`, and `video_sha256` against the candidate's exact bytes.
- Unit-test commit `2d41adca8b8b6238443e3d9f0497131feb80bfcd` adds two regressions: wrong evidence type / unrelated source asset rejection, and candidate hash mismatch rejection. Both are explicitly shown as passing in Run #2010.
- The first CI attempts (Runs #2007–#2009) correctly exposed that the existing end-to-end fixture supplied raw Kling bundle/task/download notes but did not attach the release-gate measurement report to the candidate video. The fixture was corrected—not the validator requirement weakened—by binding the release report to `video-release-v1` and including it in the provider acceptance gate evidence references (commit `beb26db909aa756c27343abf5e158c27c5b1fd5e`).
- [Run #2010](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48949740370) passed on the corrected full branch state: 62 workflow/handoff tests, 605 unit/artifact tests, and 80 FFmpeg/FFprobe integration tests. Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.581 seconds, zero errors.
- This verifies the M07 provider-output evidence-binding rule under unit, end-to-end integration, and full CI. It is not a live provider generation or production release. Production import and official CLI validation of the actual 37 intake records remain NOT RUN; the sixth outer handoff ZIP and importer/README provenance mismatch remain unresolved.


### Provider acceptance evidence-binding documentation CI — Run #2011 PASS

- [Run #2011](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48949869530) passed for documentation head `27c44369a17ca206a71eb3a944e355d991dfb491`.
- Full CI: 62 workflow/handoff tests, 605 unit/artifact tests, and 80 FFmpeg/FFprobe integration tests passed.
- The two new provider-output evidence-binding regression tests passed, and the end-to-end release-gate integration test passed after its evidence fixture was corrected in Run #2010.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.187 seconds, zero errors.
- This run validates the documentation follow-up only; Run #2010 is the direct full validation of the code, tests, and corrected E2E fixture. No production ZIP import or actual 37-record official CLI validation has occurred.


### Provider acceptance documentation CI — Run #2012 PASS

- [Run #2012](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48950049312) passed for documentation head `7cec4b20a38f6443a4c1f25e993f61b8664f6b76`.
- Full CI: 62 workflow/handoff tests, 605 unit/artifact tests, and 80 FFmpeg/FFprobe integration tests passed; both provider-output evidence-binding regression tests passed.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.992 seconds, zero errors.
- Run #2010 directly validates the provider acceptance code and corrected end-to-end fixture; Run #2012 validates this documentation follow-up. Production import and actual 37-record official CLI validation remain NOT RUN.


### Provider evidence-binding documentation CI — Run #2013 PASS; expanded ZIP inventory

- [Run #2013](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48950203862) passed for documentation head `b7e4ec108929f7a3595a33d0bd6b729d45d21644`: 62 workflow/handoff, 605 unit/artifact, and 80 FFmpeg/FFprobe integration tests; both provider-output evidence-binding regressions passed.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.639 seconds, zero errors.
- Expanded archive inspection covered the remaining five non-handoff ZIP packages (official contract recheck, video acceptance, continuity review, dense-boundary review, and contact sheets). Their CRC checks passed; none contains a nested ZIP, importer script, or a matching `139d089b...` source reference. They remain distinct review/evidence packages, not substitutes for the 37-record CI handoff.
- Run #2010 directly validates the provider evidence-binding code and corrected E2E fixture; Run #2013 validates this documentation follow-up. Production import and official CLI validation of actual imported 37 records remain NOT RUN.


### Expanded archive-audit documentation CI — Run #2014 PASS

- [Run #2014](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48950346898) passed for documentation head `bc36b5d084fc4df35e9f4116ae9bbeaa3a8b99f4`.
- Full CI: 62 workflow/handoff tests, 605 unit/artifact tests, and 80 FFmpeg/FFprobe integration tests passed; both provider-output acceptance evidence-binding regressions passed.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.012 seconds, zero errors.
- Run #2010 remains the direct validation of the provider evidence-binding implementation and corrected end-to-end fixture; Run #2014 validates the documentation/archive-audit follow-up. Production import and official CLI validation against actual imported 37 records remain NOT RUN.


### Latest archive-audit documentation CI — Run #2015 PASS

- [Run #2015](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48950457953) passed for documentation head `dad64c19aa1950c75cf2f5559cd81e9f60ea55d1`.
- Full CI: 62 workflow/handoff tests, 605 unit/artifact tests, and 80 FFmpeg/FFprobe integration tests passed. Both provider-output acceptance regressions passed.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.747 seconds, zero errors.
- This validates the archive-audit documentation follow-up only. Run #2010 remains the direct full validation of provider evidence-binding code and E2E fixture. Production import and official CLI validation of actual imported 37 records remain NOT RUN.


### M07 CI #2064 PASS; 37-record outer handoff reconciled, provenance remains blocked

- [Run #2064](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48957349403) passed all workflow steps: 62 workflow/handoff tests, 615 unit/artifact tests, and 80 FFmpeg/FFprobe integration tests. The synthetic continuity stress test passed in 1.194 seconds with zero errors.
- Inspected all five available Library outer handoff ZIPs. All five contain the same 39,022-byte inner archive (SHA-256 `e4645960a5ae820fbbf95cb881eae0a3213e5937473e2d49153943c47824f144`) and the same 10,498-byte manifest (SHA-256 `0279ff8a0d817d3a8c94c6069e7676c907204b53c6ee93aa2ae253347291b111`). The runbook previously expected six outer copies; only five are currently present in the Library listing.
- Independently exercised the embedded outer-(4) importer in an isolated dummy checkout: 37/37 files installed; generated CI verifier compiled; three focused inventory, cross-record, and tamper-rejection tests passed. This does not count as production import or official repository CLI validation.
- Source provenance remains blocked: all 29 frame-evidence/plan/QC payloads use `UNASSIGNED_LIBRARY_INTAKE`; no payload in the 37-record package contains `source_task_id`, `task_id`, or `provider_task_id`. The visual-review workbook also has no assigned project ID or completed human-review statuses.
- The repository-pinned importer remains authoritative; no embedded importer replaced it. Production import, all 37 official CLI invocations, real-record CI, human visual acceptance, PR merge, and main modification remain NOT RUN.
- Detailed hashes and findings: `docs/production-intake-outer-handoff-audit-2026-12-12.json` and the updated 37-record runbook.


### Library source-video byte recheck — 2026-12-12

- Expanded Library inventory surfaced 13 MP4 files, including all ten expected source-video filenames. Materialized and independently SHA-256 hashed all 13.
- All ten expected source-video hashes match their frame-evidence manifests; all nine QC source hashes match; all eight available Kling preflight hashes match.
- Corrected the earlier IN-007 availability statement: `lamp_still_on_blockout_v0_7.mp4` exists in Library and matches its frame-evidence and QC hashes. It was absent only from the previously inspected local `source_videos` directory. It remains technically blocked at 1000x600 and 12 fps.
- Duplicate byte-identical Library copies were identified: `12449.mp4` / `12449(1).mp4`, and `12450.mp4` / `12450(1).mp4` / `12450(2).mp4`. These are duplicate copies, not additional distinct source assets.
- IN-008 remains 60 seconds, over the current 30-second preflight limit. IN-005 remains an audio listening/loudness review candidate.
- Hash equality establishes byte identity with the supplied evidence records, not provider task attribution. All 29 frame-evidence/plan/QC payloads still carry `UNASSIGNED_LIBRARY_INTAKE`, and none of the 37 records contains a task ID field. Human review worksheet statuses remain blank.
- Detailed source hashes and metadata are recorded in `docs/production-intake-outer-handoff-audit-2026-12-12.json`; the audio/eligibility audit now includes a `library_source_recheck` supplement.


### Human visual-review worksheet audit — 2026-12-12

- Materialized and inspected all 11 workbook tabs: one overview plus ten asset review tabs.
- The ten asset tabs cover all 209 sample rows and eight required review categories per sample (1,672 status cells total).
- All 1,672 status cells are blank. All ten reviewer-reference and reviewed-at fields are blank. All ten asset tabs retain an unassigned project ID.
- The workbook is a prepared review instrument, not a completed human visual assessment. No visual PASS/FAIL/NOT APPLICABLE status or reviewer attestation can be claimed.
- Recorded in `docs/production-intake-outer-handoff-audit-2026-12-12.json`.


### Preliminary AI frame spot-check — 2026-12-12

- Inspected existing contact sheets for IN-001, IN-004, IN-006, IN-003/009/010, and IN-008. This is a selected-frame AI spot check, not a full playback review and not human acceptance.
- IN-004 has a candidate train/empty-track/reappearance discontinuity around the 10–12 second region.
- IN-006 selected frames show the man remaining outside while the bus departs; boarding is not visible in the reviewed samples.
- IN-001 selected frames show the older man interacting with a tabletop mobile device, but do not establish exact device identity continuity.
- IN-008 has clear candidate scene transitions near 10, 20, 30, 40, and 50 seconds; continuity across cuts still requires the approved story/character map.
- IN-003/009/010 are highly visually similar by timestamp-matched SSIM, but this does not establish shared generation provenance.
- No human-review workbook cells were filled and no PASS/FAIL acceptance status was assigned. Detailed method and contact-sheet hashes are in `docs/production-intake-outer-handoff-audit-2026-12-12.json`.


### Runbook and IN-007 classification CI — Runs #2069 and #2070 PASS

- Runbook reconciliation commit `6f6e1241f67a76b736b5fe01176c1bbf0ca1e435` was included in [Run #2069](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48959484974), which passed.
- [Run #2070](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48959669365) passed after the IN-007 blockout-animatic classification update.
- Both full CI runs passed 62 workflow/handoff tests, 615 unit/artifact tests, and 80 FFmpeg/FFprobe integration tests. Run #2070 synthetic continuity stress completed in 1.426 seconds with zero errors.
- The expanded four-asset railway similarity comparison is recorded in the latest audit/status commits; [Run #2071](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48959856422) is QUEUED for that follow-up.


### IN-007 source package classification — 2026-12-12

- Inspected `lamp_still_on_previs_v0_7.zip`. Its embedded MP4 is byte-identical to Library `lamp_still_on_blockout_v0_7.mp4` (108,523 bytes; SHA-256 `dbb4aebe82fbea7eca36e16aed9016bd4744d32a99fa4f986d1818a5a4106ddb`).
- The package README explicitly classifies the MP4 as a 30-second schematic top-down blockout animatic, not a cinematic 3D preview. Its report states that realistic body/hand animation, physics, camera perspective, lens, exposure, lighting, occlusion, and final visual quality were not verified.
- IN-007 is therefore not a final production video candidate, in addition to failing the current minimum-side and frame-rate preflight constraints. Do not attempt to make it eligible by merely upscaling or frame-rate conversion.
- The package title `灯还亮着 V0.7` is a candidate project context only. No authoritative stable project ID or provider task ID was found, so `UNASSIGNED_LIBRARY_INTAKE` remains unchanged.
- Package SHA-256 and the exact embedded MP4 identity are recorded in the outer-handoff audit JSON.


### Railway near-duplicate candidate group expanded — 2026-12-12

- Inspected the IN-002 dense contact sheet and compared it against IN-003, IN-009, and IN-010 at timestamp-matched 0.5-second intervals, resizing frames to 640x360 grayscale.
- IN-002 vs IN-003 mean SSIM is 0.990745 across ten samples; IN-002 vs IN-009 is 0.975489; IN-002 vs IN-010 is 0.978005. Previously recorded comparisons remain: IN-003/IN-009 0.973975, IN-003/IN-010 0.973905, IN-009/IN-010 0.978042.
- This expands the unresolved railway similarity group to IN-002/003/009/010. These are similarity indicators only, not proof of same-generation provenance or duplicate files. Preserve all four asset IDs and require source-task records to resolve their relationship.


### Corrected evidence archive cross-check — 2026-12-12

- Inspected `production-intake-evidence-2026-12-11-corrected.zip` (28,131,883 bytes; SHA-256 `3199cf95...`; ZIP CRC PASS; 254 entries) and the earlier original archive (30,054,860 bytes; SHA-256 `2d7d7216...`; ZIP CRC PASS).
- Compared all 37 canonical JSON records in the corrected evidence archive against the 37 JSON payloads in `intake_cli_fixtures.zip`: 37/37 byte-identical, zero mismatches.
- Between the original and corrected evidence archives, only three common JSON files differ: preflight summary and the two blocked screening records for IN-007/IN-008. The canonical 37 CLI records are unchanged.
- This confirms the CLI handoff records are exactly the same canonical JSON records as the corrected evidence package. It does not supply the missing source project/task IDs and does not replace the repository's official 37 CLI invocations.
- Hashes and comparison result are recorded in `docs/production-intake-outer-handoff-audit-2026-12-12.json`.

### CI follow-up and production-intake CLI scope correction — 2026-12-12

- [Run #2071](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48959856422), [Run #2072](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48959955639), and [Run #2073](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48960157253) have completed successfully. Run #2073's job log confirms 62 workflow/handoff tests, 615 unit/artifact tests, and 80 FFmpeg/FFprobe integration tests passed; the synthetic continuity stress test passed for 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transitions in 1.753 seconds with zero errors. The stress test is synthetic structured-data testing, not live media/provider acceptance.
- A fresh source audit of `tests/integration/test_production_intake_artifact_cli.py` found that its test named `test_real_intake_records_pass_official_validate_artifact_cli` iterates the six paths in the local `FIXTURES` tuple: four core schema examples and two clip-prefix similarity reports. It does **not** invoke the official CLI for all 37 records in the external `intake_cli_fixtures.zip`.
- Therefore the existing CI proves that these six committed intake-derived fixtures pass the official CLI, and that the importer/verifier has synthetic 37-record regression coverage. It does not prove that the 37 external canonical records have been imported into this repository or individually passed the official CLI. The generated `test_full_production_intake_inventory.py` is still absent from the repository fixture tree until the controlled production import is performed.
- This is a scope clarification, not a CI failure and not a relaxation of the 37-record acceptance gate. Keep the external 37-record import, all 37 official CLI invocations, full 209-sample reconciliation in the repository checkout, source project/task provenance, and human visual review marked **NOT RUN / BLOCKED** until the exact production package and required provenance are authorized and reconciled.
- PR #1 remains Draft/Open/Unmerged; `main` remains untouched. No production fixture import was performed in this follow-up.


### ZIP special-file member rejection — Run #2076 PASS — 2026-12-12

- The production-intake ZIP verifier now rejects ZIP members whose Unix file-type metadata identifies anything other than a regular file or an unspecified type; the existing symlink-specific rejection remains in place.
- Added `test_verifier_rejects_non_regular_zip_members`, which constructs a synthetic FIFO-marked ZIP member and verifies that package validation fails closed.
- [Run #2076](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48961251976) passed the full workflow: 62 workflow/handoff tests, 615 unit/artifact tests, and 81 FFmpeg/FFprobe integration tests. The new special-file regression executed successfully. Synthetic continuity stress passed for 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events in 2.026 seconds with zero errors.
- This closes the tested ZIP special-file metadata gap; it does not claim to eliminate filesystem path-check/open TOCTOU races. The stress test is synthetic structured-data testing, not live media/provider acceptance.
- No production fixtures were imported. The missing sixth outer handoff ZIP, importer/README provenance reconciliation, source project/task provenance, all 37 official CLI invocations against imported production records, 209-sample repository reconciliation, human visual review, live Codex runtime, and provider-generated media acceptance remain NOT RUN / BLOCKED.
- PR #1 remains Draft/Open/Unmerged; `main` remains untouched.


### Importer filesystem TOCTOU review — open security item — 2026-12-12

- Follow-up review of `_reject_symlink_components`, `import_package`, and `publish_staged_outputs` found that output ancestry is checked before directory creation and `os.replace`. A concurrent process able to mutate the checkout path between validation and publication could invalidate the earlier path checks (TOCTOU window).
- This is a code-path security finding, not evidence of exploitation. Existing symlink-path tests verify static symlink conditions; they do not establish race resistance.
- Do not describe importer path safety as race-free or fully closed. Production import remains blocked. Before relying on this importer in a concurrently mutable checkout, evaluate descriptor-relative operations with no-follow semantics (and platform-specific behavior), or enforce an independently controlled, non-writable checkout during import; add deterministic race-oriented tests for the selected design.
- No change was made to the importer's publication behavior in this review. PR #1 remains Draft/Open/Unmerged; `main` remains untouched.


### Documentation-triggered CI — Run #2077 PASS — 2026-12-12

- Run: https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48961559200
- Workflow/handoff contract tests: 62 passed.
- Unit/artifact tests: 615 passed.
- FFmpeg/FFprobe media synchronization integration tests: 81 passed.
- Synthetic continuity scale stress test: PASS, 1.185 seconds, zero errors.
- This verifies the documentation-triggered branch state. It does not constitute production intake import, provenance verification, human visual review, or a resolution of the filesystem TOCTOU item above.
- PR #1 remains Draft/Open/Unmerged; `main` remains untouched.


### Documentation-triggered CI — Run #2079 PASS — 2026-12-12

- Run: https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48962519555
- Workflow/handoff contract tests: 62 passed (job completed successfully).
- Unit/artifact tests: 615 passed in 3.890 seconds.
- FFmpeg/FFprobe media synchronization integration tests: 81 passed in 15.443 seconds.
- Synthetic continuity scale stress test: PASS; 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.231 seconds, zero errors.
- Stress-test scope remains synthetic structured data, not media or live-module integration. This CI run does not perform production intake, provenance verification, or human visual review and does not resolve the filesystem TOCTOU item.
- PR #1 remains Draft/Open/Unmerged; `main` remains untouched.


### Documentation-triggered CI — Run #2080 PASS — 2026-12-12

- Run: https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48962811434
- Workflow/handoff contract tests: 62 passed in 0.451 seconds.
- Unit/artifact tests: 615 passed in 3.844 seconds.
- FFmpeg/FFprobe media synchronization integration tests: 81 passed in 14.803 seconds.
- Synthetic continuity scale stress test: PASS; 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.208 seconds, zero errors.
- Stress-test scope is synthetic structured data, not media or live-module integration. This run does not perform production intake, provenance verification, or human visual review and does not resolve the documented filesystem TOCTOU item.
- Importer source review reconfirmed the remaining race window: path-component checks precede pathname-based `mkdir` / `os.replace`; input path checks precede pathname-based `stat` / reads. Static symlink tests do not prove race resistance. No race-hardening claim is made.


### Documentation-triggered CI — Run #2081 PASS — 2026-12-12

- Run: https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48963202343
- Workflow/handoff contract tests: 62 passed in 0.545 seconds.
- Unit/artifact tests: 615 passed in 4.463 seconds.
- FFmpeg/FFprobe media synchronization integration tests: 81 passed in 16.674 seconds.
- Synthetic continuity scale stress test: PASS; 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.376 seconds, zero errors.
- This is synthetic structured-data stress coverage, not real-video/provider acceptance. No production intake, provenance verification, or human visual review was performed. The filesystem TOCTOU security item remains open; no race-hardening claim is made.


### Documentation-triggered CI — Run #2082 PASS — 2026-12-12

- Run: https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48963398020
- Workflow/handoff contract tests: 62 passed.
- Unit/artifact tests: 615 passed.
- FFmpeg/FFprobe media synchronization integration tests: 81 passed in 18.819 seconds.
- Synthetic continuity scale stress test: PASS; 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.435 seconds, zero errors.
- Stress-test scope is synthetic structured data, not real-media/provider acceptance. This run did not perform production intake, source provenance verification, or human visual review.
- Importer filesystem TOCTOU remains an open security item. Existing static symlink and rollback tests do not exercise concurrent path replacement; no race-hardening claim is made.
- PR #1 remains Draft/Open/Unmerged; `main` remains untouched.

### Importer descriptor-relative publication and dual-input preflight — Run #2093 PASS — 2026-12-12

- Tested commit: `56e1f6c719a632ad1354755e2a8ff560f11b431b`; [Run #2093](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48965396563) completed successfully.
- Workflow/handoff contract tests: 62 passed.
- Unit/artifact tests: 615 passed.
- FFmpeg/FFprobe integration tests: 87 passed, including production-intake importer transaction and filesystem-safety regression coverage.
- Synthetic continuity scale stress test completed successfully. Its scope is synthetic structured data, not live media, live creative-module execution, or provider acceptance.
- Importer publication now resolves staged source and destination parents through directory descriptors and validates the staged leaf type without following symlinks. Package verification safely opens both manifest and archive before parsing the manifest.
- This run verifies the importer implementation and regression suite only. It does not execute the 37 external production-record CLI invocations, import production records into the repository, establish source project/provider task provenance, or perform human visual review. Production acceptance remains BLOCKED.
- The separate filesystem crash-consistency limitation remains: exception rollback tests do not establish recovery after process termination or power loss. Do not claim crash-atomic multi-path publication.
- PR #1 remains Draft/Open/Unmerged; `main` remains untouched.


### Direct source-binding regression coverage — Runs #2097–#2098 PASS — 2026-12-12

- [Run #2097](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48973019815) completed successfully for commit `921b1dda7bc10d35150dac07d9c74563a198c967`. The generated CI source includes QC-to-frame-manifest identity checks for `project_id`, `video_file_name`, and `video_sha256`, with tampering regressions.
- [Run #2098](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48973131298) completed successfully for commit `adc8967180beba38751dca2b5dfebb9ef6c95eb4`. The integration harness dynamically loads the generated CI source and invokes both preflight-to-frame-manifest and QC-to-frame-manifest direct-binding tests; the identity-tampering regression passed.
- Run #2098 completed all workflow steps: targeted workflow/handoff contract tests, unit/artifact validation, FFmpeg/FFprobe media synchronization integration, and continuity scale stress. The unit/artifact test stage reported 88 tests passed. Stress coverage used synthetic structured data (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, zero errors); it is not live-media or provider acceptance.
- These CI runs validate code and tests only. They do not import the 37 external production records, establish missing source-project/provider-task provenance, execute live provider tasks, or supply human visual/audio review. Production intake and formal production acceptance remain BLOCKED.
- Current GitHub branch metadata reports `creator-first-refactor` as unprotected (`protected: false`). Branch protection is NOT ENABLED; the current integration does not have permission to change it. Do not claim branch protection is active.
- PR #1 remains Draft/Open/Unmerged; PR #2 remains Open/Unmerged and non-Draft. `main` remains untouched.
