# M07 Evidence-aggregated Release Gate

## Required evidence

The release gate requires:

1. M04 complete structured continuity sequence.
2. Approved M06 edit timeline, the deterministic frame sample plan rebuilt from it, and the M07 frame evidence manifest extracted from the target video.
3. M07 visual review report bound to the exact frame manifest and on-disk frame hashes, plus the original reviewer-authored assessment input for release-time revalidation.
4. M07 media sync report measured from the target video's audio track.
5. A full-duration human listening review bound to the exact final video SHA-256, with all ten audio-quality categories assessed.
5. M07 technical QC report from the same target video.
6. One identity-matched, hash-verified per-shot media acceptance report for every shot in the ordered continuity sequence.
7. A hash-verified M06 timeline-to-source-asset provenance check against the project's archive.
8. A post-render receipt binding the final MP4 bytes, approved timeline bytes, source asset hashes, and measured output delivery metadata.

## Run

```bash
python -m tools.release_gate \\
  --video path/to/rendered-video.mp4 \\
  --continuity-sequence path/to/cross-shot-continuity-sequence.json \\
  --frame-manifest path/to/frame-evidence/frame-evidence-manifest.json \\
  --edit-timeline path/to/edit-timeline.json \\
  --frame-sample-plan path/to/frame-sample-plan.json \\
  --visual-review-report path/to/visual-review-report.json \\
  --visual-review-input path/to/visual-review-input.json \\
  --media-sync-report path/to/media-sync-report.json \\
  --technical-qc-report path/to/media-technical-qc-report.json \\
  --shot-acceptance-dir runs/archive/PROJECT_ID \\
  --output path/to/release-gate-report.json
python -m tools.validate_artifact --schema release_gate_report --input path/to/release-gate-report.json
```

## Gate checks

- Source media identity: computes the current video SHA-256 and compares it with frame, sync, and QC reports; verifies project/video asset IDs and the exact frame-manifest hash referenced by visual review.
- Structured continuity: executes the continuity engine and requires complete shot-spec and spatial coverage.
- Timeline asset provenance: verifies every video clip's source asset ID and explicit version against the archive, re-hashes the actual archived bytes, probes measured media duration, and checks source trim bounds and source-to-timeline duration mapping. Missing archive input is NOT RUN and prevents release PASS; mismatches or tampering are BLOCKED.
- Render provenance: revalidates the receipt's final-video filename/size/SHA-256, approved timeline SHA-256/version, current source asset hashes, measured duration, and output container/codec/resolution/frame-rate/audio metadata against the timeline's declared `delivery` profile. Missing receipt is NOT RUN and prevents release PASS; any mismatch is BLOCKED. Renderer name/version remains operator-declared; this is not a cryptographic renderer attestation or proof that a specific application executed the timeline.
- Frame-plan provenance: rebuilds the deterministic frame sample plan from the supplied M06 timeline and compares it with both the supplied plan and every extracted manifest sample (sample ID, shot ID, purpose, and timestamp). Missing inputs are NOT RUN and prevent release PASS; malformed inputs are BLOCKED; mismatches are FAIL.
- Frame evidence integrity: re-checks every extracted image on disk, including safe in-directory paths, non-symlink files, unique sample/image IDs, file sizes, SHA-256 hashes, sample-count consistency, and timestamps inside the source duration. Missing/unsafe files or malformed metadata are BLOCKED; byte/size tampering is FAIL.
- Frame-to-shot coverage: requires each approved shot ID to have extracted `shot_start`, `shot_midpoint`, and `shot_end` frames; missing coverage is BLOCKED and evidence for an unapproved shot ID is FAIL.
- Visual-review provenance: re-runs the visual-review validator against the original reviewer input and current frame manifest, then compares the regenerated report with the submitted report. Missing input is NOT RUN (therefore no release PASS); invalid/missing input is BLOCKED; report/input disagreement is FAIL.
- Visual review: requires a schema-valid reviewer report tied to the exact extracted frames.
- A/V sync: requires the media sync report's measured events to pass declared tolerances.
- Human audio listening review: revalidates the original full-duration listening checklist against the exact final video SHA-256 and compares it with the submitted report. It requires dialogue accuracy, speaker attribution, intelligibility/pronunciation, voice consistency, Foley/effects, ambience continuity, music balance, clipping/distortion/noise, channel integrity, and perceived A/V sync to be assessed. Missing evidence is NOT RUN; stale or mismatched video/reports are BLOCKED or FAIL. This subjective review supplements, and does not replace, measured onset, stream, and technical QC checks.
- Technical media QC: requires no unresolved black/freeze/silence findings. Any detected interval yields REVIEW_REQUIRED until reviewed and dispositioned outside this gate.

Overall status precedence is FAIL, BLOCKED, NOT RUN, REVIEW_REQUIRED, then PASS. The gate writes a report even when a check does not pass, so unresolved work remains visible.


- Per-shot media metadata acceptance: checks one schema-valid `shot-acceptance.json` for every ordered shot under the supplied project archive directory. Missing/unsafe evidence is BLOCKED; project/shot identity mismatch is FAIL; any REVIEW_REQUIRED shot prevents release PASS. If `--shot-acceptance-dir` is omitted, this check is NOT RUN and the overall gate cannot be PASS.

Add the archive directory when running M07:

```bash
--shot-acceptance-dir runs/archive/PROJECT_ID
```


The per-shot acceptance gate fails closed on unsafe or duplicate shot IDs, malformed media hashes/paths, symlinked evidence, missing files, paths outside the project archive, and archive SHA-256 mismatches. Shot IDs must be safe filesystem identifiers. Archived media paths are checked against the resolved project archive root.

The per-shot check validates measured aspect ratio, minimum resolution, and requested audio-stream presence. It does not replace frame-level visual review or continuity review.

## Acceptance boundary

The gate validates provenance and joins evidence; it does not infer visual event timestamps, judge whether human visual assessments are correct, perform phoneme alignment, or certify creative quality. A synthetic integration PASS validates the gate implementation only. A production release still requires actual project media and human disposition of intentional technical findings.

### Decoded frame evidence integrity

`frame_evidence_integrity` now reopens every extracted frame at release time. It verifies on-disk size and SHA-256, requires `ffprobe` to identify JPEG/MJPEG data, reads the actual pixel dimensions, and performs a full FFmpeg decode with error escalation. Corrupt, non-JPEG, missing, or undecodable evidence is `BLOCKED`; decoded width/height disagreement with the manifest is `FAIL`. Hash equality alone is not sufficient evidence that an image is valid.


## Timeline-to-source asset provenance

The M06 timeline's video clips declare `source_asset_id` and `source_asset_version`. Before preparing the review workspace, verify every referenced clip against the project's hash-addressed archive:

```bash
python -m tools.timeline_asset_provenance \
  --timeline path/to/edit-timeline.json \
  --archive-root runs/archive \
  --output path/to/timeline-asset-provenance-report.json
```

Each referenced asset must have a valid `media-manifest.json` under `<archive-root>/<project_id>/<shot_id>/` for asset ID `source`, or `<archive-root>/<project_id>/<shot_id>/assets/<asset_id>/` for other IDs. The manifest's project, shot, asset ID, and explicit asset version must match the timeline. The checker recomputes the media SHA-256 and file size, probes the actual archived file duration, and verifies that `source_in`/`source_out` are inside that measured duration. Because the current edit-timeline contract has no playback-speed field, source interval duration must equal the timeline clip duration within 1 ms.

The offline acceptance pipeline accepts `--asset-archive-root runs/archive` and performs this verification before creating its review workspace. If omitted, the report records `timeline_asset_provenance=NOT RUN`; it does not imply that source assets were verified.

The authoritative release gate also accepts `--asset-archive-dir runs/archive`. Omitting it produces a `NOT RUN` check and prevents release PASS. A mismatch or tampered asset is BLOCKED. This check establishes source identity and time-range provenance; it does not prove the selected source interval contains the intended visual content.
## Final render provenance receipt

After the final MP4 has been exported and archived source assets plus the approved M06 timeline are available, create a post-render receipt:

```bash
python -m tools.render_provenance \
  --video path/to/final.mp4 \
  --timeline path/to/approved-edit-timeline.json \
  --archive-root runs/archive \
  --renderer "your-editor-or-renderer" \
  --renderer-version "version-or-build" \
  --output path/to/render-provenance-receipt.json
```

The command records the final MP4 filename, byte size, SHA-256 and measured duration; the exact timeline file SHA-256 and a complete timeline snapshot (including video/audio tracks, transition declarations, cue references and delivery settings); the declared renderer name/version; and every video clip's freshly verified source asset ID, version and SHA-256. It rejects a final-video duration that differs from the timeline's final sequence endpoint across all timeline tracks by more than 50 ms.

Pass `--render-receipt path/to/render-provenance-receipt.json` to the release gate. At release time, the gate recomputes the final MP4 and timeline hashes, re-probes duration, and re-verifies every referenced source asset. Missing receipts are NOT RUN and prevent release PASS; stale or mismatched receipts are BLOCKED.

**Evidence boundary:** this is a post-render operator record, not a cryptographically signed renderer log. It proves that the exact final file, exact timeline file and current source hashes match the receipt. The renderer name/version is operator-declared. It does not independently prove that the editor actually consumed that timeline, that each frame was rendered from the declared source interval, or that transitions/audio edits were visually and audibly executed as intended. Those require renderer-native project/export logs or frame/audio comparison evidence and human review.


## Post-render receipt and delivery-profile verification

The approved M06 timeline must declare a `delivery` profile containing `container`, `video_codec`, `resolution`, and `frame_rate_fps`. Add `audio_codec`, `audio_sample_rate_hz`, and `channel_count` when those are required.

After rendering, create a receipt from the actual output file:

```bash
python -m tools.render_provenance \
  --video path/to/rendered-video.mp4 \
  --timeline path/to/edit-timeline.json \
  --archive-root runs/archive \
  --renderer "Renderer name" \
  --renderer-version "version" \
  --output path/to/render-provenance-receipt.json
```

Receipt creation fails closed if ffprobe metadata does not match the approved delivery profile, if the final duration differs from the timeline, or if any source asset hash/version/trim check fails. At release time, `--render-receipt` causes the gate to recompute the final file hash and probe the file again; changing the final MP4, timeline, or any source asset invalidates the receipt.

The receipt records the complete timeline snapshot and SHA-256, final MP4 SHA-256/size/probe metadata, every referenced source clip and trim interval, and the operator-declared renderer name/version. It validates the resulting file's declared technical profile, not visual edit semantics. It cannot independently prove that the renderer consumed the timeline or that the exported frames correspond to each listed clip; that stronger claim requires renderer-generated logs or a signed native project/render manifest.

The approved M06 timeline must include a `delivery` profile declaring at least container, video codec, resolution, and frame rate. The receipt probes the final MP4 and checks these fields against actual ffprobe metadata; optional declared audio codec, sample rate, and channel count are also enforced. Missing or mismatched delivery specifications block receipt creation.
## Paired source-to-render frame evidence

Generate a paired comparison workspace from the final MP4, approved timeline, and hash-addressed source archive:

```bash
python -m tools.source_render_frame_compare \
  --video path/to/final.mp4 \
  --timeline path/to/approved-edit-timeline.json \
  --archive-root runs/archive \
  --output-dir runs/review/source-render-pairs
```

This extracts source and final frames at 5%, 50%, and 95% of every video clip, with independent source/render timestamps. It writes the JSON manifest, hash-addressed JPEG pairs, and a side-by-side HTML review page. The manifest binds the timeline and final MP4 hashes and records source asset identity/version/hash.

Pass the manifest to M07 with `--source-render-comparison runs/review/source-render-pairs/source-render-frame-comparison.json`. At release time, M07 verifies every stored JPEG and the HTML artifact, checks their hashes and decoded dimensions, then rebuilds all source/final pairs from the current MP4, timeline and archive in a temporary workspace and byte-compares the regenerated evidence with the submitted manifest. Missing evidence is NOT RUN; stale or non-reproducible evidence is BLOCKED.

A PASS on this check means the paired evidence is authentic and reproducible from the current inputs. It does **not** mean the source and final images should be identical or that the edit is creatively correct. Human visual review remains responsible for judging clip selection, framing, transitions, continuity and intended changes.

## Paired source/render frame evidence

When the offline acceptance pipeline is run with `--asset-archive-root`, it extracts three paired frame positions (5%, 50%, 95%) for every M06 video clip and writes a self-contained review page plus `source-render-frame-comparison.json`.

Pass the manifest to the release gate:

```bash
python -m tools.release_gate \
  --video path/to/rendered-video.mp4 \
  --edit-timeline path/to/edit-timeline.json \
  --asset-archive-dir runs/archive \
  --source-render-comparison acceptance-run/source-render-comparison/source-render-frame-comparison.json \
  ...the other required release evidence arguments... \
  --output acceptance-run/release-gate-report.json
```

At release time, the gate verifies the manifest contract, timeline and final-video hashes, every paired JPEG's filename/size/SHA-256/decodability/dimensions, and the offline HTML worksheet hash. It then deterministically re-extracts all source/render pairs from the current archived assets, approved timeline, and final MP4 and compares the rebuilt evidence. Missing evidence is `NOT RUN`; stale or modified evidence is `BLOCKED`.

This establishes reproducible timestamp-to-frame evidence for human inspection. It does not automatically decide whether the source and rendered frames are visually equivalent or whether transitions, speed changes, overlays, motion, or audio are correct. Human review remains mandatory. A three-position sample is not a frame-by-frame proof of the entire clip.
## Temporal video-quality review

M07 accepts three additional artifacts: `--temporal-review-manifest`, `--temporal-review-input`, and `--temporal-review-report`. The manifest contains five summary frames per clip plus denser temporal samples and cut-boundary windows. The human input assesses motion coherence, physical plausibility, temporal stability, anatomy/geometry stability, prompt adherence and style fidelity for every clip. Every non-PASS decision requires an explanation.

At release time, M07 rebuilds the temporal evidence from the current final MP4, approved M06 timeline and source archive, verifies every image and HTML byte/hash/dimension, revalidates complete per-clip human assessments, and compares the regenerated report with the submitted report. Missing artifacts are NOT RUN; stale evidence or report disagreement is BLOCKED/FAIL. This check is not a model-generated quality verdict: a PASS means the reviewer-authored assessment is complete and hash-bound. It does not independently prove that the human judgment is correct.

## Dense temporal motion and cut-boundary evidence

The optional `--temporal-review-manifest`, `--temporal-review-input`, and `--temporal-review-report` inputs now refer to the extended canonical temporal-review manifest. In addition to five summary frames per clip, it binds 0.5-second motion samples and 0.1-second samples in a 0.5-second window around adjacent hard cuts by default. M07 checks all recorded JPEGs and deterministically rebuilds the manifest from the current video, approved timeline, and source archive using the sampling parameters recorded in that manifest.

The human-authored temporal review input remains required for a temporal review PASS. It must cover every clip and assess motion coherence, physical plausibility, temporal stability, anatomy/geometry stability, prompt adherence, and style fidelity. The tool validates evidence identity and completeness; it does not independently judge the reviewer.

The denser samples improve visibility but do not provide full frame-by-frame analysis. Brief defects between samples, transitions, speed ramps, overlays, camera movement, and audio remain subject to direct playback and human review. See `docs/temporal-video-quality-review.md`.



## Full-duration human audio listening review

M07 requires both `--audio-review-input` and `--audio-review-report` for a release PASS. Start from `examples/audio-review-input.example.json`, replace every project/video/reviewer field, and bind `video_sha256` to the exact final MP4. A reviewer must listen to the complete final video at normal speed, record the playback method and duration, and assess all ten required categories. For a category that genuinely does not apply (for example, speaker attribution when the approved project contains no speech), record PASS and explain the N/A basis in notes; do not leave a category unassessed.

Validate and create the report:

```bash
python -m tools.audio_review_validator \\
  --video path/to/final.mp4 \\
  --review examples-or-project/audio-review-input.json \\
  --output path/to/audio-review-report.json
```

Then pass both files to `tools.release_gate.py` using `--audio-review-input` and `--audio-review-report`. The validator checks the video filename and SHA-256, confirms an audio stream and matching full playback duration, and validates the ten-category checklist. The current implementation reviews the first audio stream (ordinal 0). A missing input/report is NOT RUN and prevents release PASS. The validator verifies evidence binding and completeness, not the reviewer's honesty or the correctness of subjective judgments.

## Trusted module-executor enforcement

When M07 is run through `tools.module_executor`, the adapter's own release decision is not accepted as authoritative. A PASS request requires an EXTERNAL `release_gate_execution_manifest` input validated by `contracts/release-gate-execution-manifest.schema.json`. See `examples/release-gate-execution-manifest.example.json` for the exact path fields.

The executor derives the final MP4 from the hash-verified M06 `edited_video` artifact and confirms it against M06's `export_manifest`; the manifest cannot override the video path. It resolves all evidence paths inside the repository workspace, rejects symlinks/path traversal, checks M07 evidence payloads against the addressed files, and invokes `build_release_report()` in-process. The generated report replaces the adapter-supplied `release_gate_report`. A non-PASS result, absent manifest, missing evidence, or changed input prevents M07 PASS.

The standalone CLI documented above remains useful for manual diagnostics. It is not a substitute for this executor-side invocation in a module execution.
