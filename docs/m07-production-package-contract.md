# M07 Production Acceptance Package Contract

This document defines the minimum reproducible handoff for a **real production candidate**. It is an intake and assembly contract, not an acceptance record. Empty templates, synthetic fixtures, and CI-generated media must never be represented as production evidence.

## 1. Package layout

Keep one immutable release candidate under one versioned directory:

```text
production/<project-id>/<release-id>/
  source/
    brief-and-requirements/
    story-and-continuity/
  provider/                         # only when a provider generated the candidate
    task-result.original.json
    download-report.original.json
  media/
    candidate-video.mp4
    final-audio.wav                 # if separately delivered
  plans/
    frame-sample-plan.json
    reviewed-sync-markers.json
    continuity-sequence.json
  review/
    visual-review-input.json        # reviewer-authored
    visual-review-report.json
  reports/
    technical-qc-report.json
    frame-evidence-manifest.json
    media-sync-report.json
    release-gate-report.json
    m04-acceptance-bundle.json      # when Kling acceptance applies
    test-report.json
    evidence-bundle.json
    release-decision.json
  defects/
    defect-001.json
  evidence/
    media/
    frames/
    logs/
    reviews/
    provider/
```

The exact directory names may differ, but every `content_ref` in the evidence bundle must resolve beneath the one supplied evidence root. Preserve original provider JSON and original downloaded media bytes. Do not edit or re-encode the candidate after hashing; a changed file is a new candidate asset and must be re-probed and re-hashed.

## 2. Minimum source-of-truth artifacts

| Artifact | Required provenance |
|---|---|
| Candidate video | Exact original downloaded/rendered bytes; SHA-256, byte size, filename |
| Provider task result | Original provider response with task ID/status and output identity, if provider-generated |
| Provider download report | Original download URL/output identity, local path/name, SHA-256, size and probe result, if provider-generated |
| Frame sample plan | Reviewer-selected timestamps, shot IDs and sampling purposes |
| Frame manifest | Generated from the exact candidate video; includes candidate SHA-256 and per-frame hashes |
| Visual review input/report | Reviewer identity and explicit assessments for all required categories; no inferred PASS |
| Continuity sequence | Exact shot/character/prop/spatial state sequence used for this candidate |
| Media sync markers/report | Reviewer-authored visual event timestamps plus measured audio onset and declared tolerance |
| Technical QC report | FFmpeg/FFprobe report bound to the exact candidate hash |
| Test report | Executed test inventory, exact tested commit, actual result, timestamps and evidence references |
| Defect records | Every known defect, evidence references, status and retest or formal risk acceptance |
| Release decision | Required gate checks, candidate asset hash, defect dispositions and accountable decision owner |
| Evidence bundle | Unique evidence IDs, relative content paths, SHA-256 hashes and reciprocal relationships |

If a required source artifact is unavailable, record the corresponding check as BLOCKED or NOT RUN. Do not manufacture provider task IDs, reviewer identities, measurements, or approvals.

## 3. Media acceptance sequence

### A. Establish candidate identity first

Record the candidate's filename, exact byte size, SHA-256, container, video/audio stream metadata, dimensions, frame rate and per-stream duration using FFprobe. Assign a stable `video_asset_id`. Keep that ID and hash consistent across all reports.

### B. Run technical QC on the exact candidate

```bash
python -m tools.media_qc_analyzer \
  --video production/<project>/<release>/media/candidate-video.mp4 \
  --project-id <project-id> \
  --video-asset-id <video-asset-id> \
  --output production/<project>/<release>/reports/technical-qc-report.json
python -m tools.validate_artifact \
  --schema media_technical_qc_report \
  --input production/<project>/<release>/reports/technical-qc-report.json
```

The scan checks black intervals, freeze intervals, silence intervals and basic audio levels. Any finding is REVIEW_REQUIRED, not an automatic creative defect or automatic pass. A clean technical scan does not establish visual continuity, intelligibility, narrative quality, or lip synchronization.

### C. Extract planned frames and obtain human review

Create `frame-sample-plan.json` against the actual edit: include shot starts, midpoints, ends, visual events and continuity-critical handoffs. Then run:

```bash
python -m tools.media_frame_sampler \
  --video production/<project>/<release>/media/candidate-video.mp4 \
  --plan production/<project>/<release>/plans/frame-sample-plan.json \
  --output-dir production/<project>/<release>/evidence/frames
```

The resulting frame manifest must identify the same candidate SHA-256. A reviewer must inspect the extracted frames and author `visual-review-input.json`, covering every sample ID and exact frame SHA-256. The eight required categories are character identity, wardrobe, prop continuity, screen direction, eyeline, spatial continuity, lighting continuity and camera continuity. Mark NOT APPLICABLE only with a reason. Then validate the review input:

```bash
python -m tools.visual_review_validator \
  --manifest production/<project>/<release>/evidence/frames/frame-evidence-manifest.json \
  --review production/<project>/<release>/review/visual-review-input.json \
  --output production/<project>/<release>/review/visual-review-report.json
```

Frame extraction is not a visual review. The validator checks the reviewer-authored input's structure, identity, sample coverage and consistency; it does not independently decide whether the reviewer judged the frames correctly.

### D. Measure audiovisual synchronization

Create `reviewed-sync-markers.json` from frame-reviewed visual event timestamps and the intended audio cues. Do not invent visual timestamps or infer audio onsets from a waveform preview. Run:

```bash
python -m tools.media_sync_analyzer \
  --video production/<project>/<release>/media/candidate-video.mp4 \
  --markers production/<project>/<release>/plans/reviewed-sync-markers.json \
  --output production/<project>/<release>/reports/media-sync-report.json
```

For a separate final audio asset, also provide `--audio`, `--audio-asset-id`, and the explicitly measured `--audio-offset-seconds`. A/V synchronization is only as reliable as the reviewer-authored visual event annotations and declared tolerances. This tool measures onset timing; it is not semantic lip-sync recognition.

### E. Run the evidence-aggregated release gate

For non-Kling media, run `tools.release_gate` with the exact video, continuity sequence, frame manifest, visual-review input/report, media-sync report and technical-QC report. For Kling-generated media, also provide all three original provider inputs: `--kling-acceptance-bundle`, `--kling-task-result`, and `--kling-download-report`. The three Kling inputs are an all-or-none group. A task-result JSON alone is not proof of a live provider generation.

Prepare the hash-bound Kling acceptance bundle before the release gate:

```bash
python -m tools.m04_video_acceptance \
  --task-result production/<project>/<release>/provider/task-result.original.json \
  --download-report production/<project>/<release>/provider/download-report.original.json \
  --video production/<project>/<release>/media/candidate-video.mp4 \
  --frame-plan production/<project>/<release>/plans/frame-sample-plan.json \
  --project-id <project-id> \
  --video-asset-id <video-asset-id> \
  --output-dir production/<project>/<release>/reports/kling-acceptance
```

`AWAITING_VISUAL_REVIEW` means provider/download binding, duration agreement, technical QC and frame extraction passed their automated checks; it explicitly does not mean visual review or final release approval passed. The reviewer must still inspect the exact extracted frames and complete the visual-review workflow.

The release gate must write its report even when the result is FAIL, BLOCKED, NOT RUN or REVIEW_REQUIRED. Only a report whose required checks are PASS can support a release PASS.

## 4. Build the M07 governance graph

The M07 command validates already-created governance artifacts; it does not run tests or create a release decision:

```bash
python -m tools.m07_bundle_validator \
  --test-report production/<project>/<release>/reports/test-report.json \
  --evidence-bundle production/<project>/<release>/reports/evidence-bundle.json \
  --release-decision production/<project>/<release>/reports/release-decision.json \
  --defect-record production/<project>/<release>/defects/defect-001.json \
  --evidence-root production/<project>/<release>/evidence
```

Repeat `--defect-record` for each supplied defect. Omit it only when the release has no defect records. The test report and evidence bundle must identify the same exact tested commit. Every automated test/CLI/static-analysis PASS or FAIL needs code-execution evidence, and that evidence's `source_commit` must equal `tested_commit`. JSON evidence used by the `visual_review` gate must bind both `video_asset_id` and `video_sha256` to the exact candidate edited-video asset; an asset ID alone is not sufficient to establish byte identity.

For each evidence item:
- `content_ref` is a unique, safe relative path; absolute paths, parent traversal and symbolic links are rejected.
- `sha256` is computed from the actual file bytes, not copied from a claim.
- `related_test_ids` must be reciprocated by the referenced test's `evidence_refs`.
- `related_defect_ids` must be reciprocated by the referenced defect's `evidence_refs`.

The evidence-root directory itself must not be a symbolic link. Keep the evidence root immutable while validation is running.

## 5. Release decision rules

- `APPROVE` requires every test in the supplied test report to PASS.
- Every required release-gate check must PASS and carry evidence.
- Every supplied defect must have exactly one disposition.
- A VERIFIED defect must be RESOLVED with a passing retest and documented resolution.
- An ACCEPTED_RISK disposition is permitted only for a defect record formally marked ACCEPTED_RISK and must retain the exact approval reference.
- Disposition severity must match the defect record severity.
- No unresolved CRITICAL/HIGH defect may be silently omitted or downgraded.
- The release decision must reference exactly the supplied test report and evidence bundle.

A successful M07 validator result proves cross-artifact traceability and (when an evidence root is supplied) byte-hash consistency. It does not independently re-run tests, inspect video content, judge reviewer correctness, or authorize a release. The release owner remains accountable for the decision.

## 6. Current project status and honest boundaries

The repository's CI integration suite uses synthetic fixtures to validate gate implementation. That is implementation evidence, not a production video acceptance. A real production package remains NOT RUN until the exact candidate, its source/provenance records, reviewer-authored plans and reviews, measured reports, defects and release decision have been assembled and validated together.
