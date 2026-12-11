# Provisional Media Intake Contract Cross-check — 2026-12-11

## Scope

This record documents an independent local cross-check of the provisional media-intake evidence package at `/mnt/data/production_intake_2026-12-11/`. It is not a claim that the repository CLI was executed.

The repository branch at the time of this review was `creator-first-refactor`. The checked-in contracts inspected were:

- `contracts/frame-sample-plan.schema.json`
- `contracts/media-frame-evidence.schema.json`
- `contracts/media-technical-qc-report.schema.json`
- `contracts/kling-asset-preflight.schema.json`

The corresponding validator registry in `tools/validate_artifact.py` names these schema keys: `frame_sample_plan`, `media_frame_evidence`, `media_technical_qc_report`, and `kling_asset_preflight`.

## Results

An independent local JSON Schema Draft 2020-12 cross-check was performed against the retrieved checked-in schema definitions, including date-time format checks. It was deliberately not described as execution of `python -m tools.validate_artifact`.

| Artifact class | Checked | Schema-valid | Result |
|---|---:|---:|---|
| Frame sample plans | 10 | 10 | PASS |
| Frame evidence manifests | 10 | 10 | PASS |
| Technical QC reports | 9 | 9 | PASS |
| Kling local preflight reports | 8 | 8 | PASS |
| **Total** | **37** | **37** | **PASS** |

The QC folder also contains two non-report records that are intentionally not counted as `media_technical_qc_report` artifacts: the IN-007 video-only freeze diagnostic and the IN-007 A/V QC BLOCKED record. The preflight folder contains one summary index, not an individual `kling_asset_preflight` report; it is excluded from the 8 report count.

The 10 frame plans and 10 manifests were cross-linked by asset ID. Their project/asset identity and per-sample ID, shot placeholder, timestamp, and purpose fields matched. All 209 extracted JPEG files were checked for existence, byte size, and SHA-256 against their manifest entries. All 10 manifest source-video SHA-256 values matched their original mounted MP4 files. All 8 individual preflight report SHA-256 values matched the corresponding source videos.

## Important limits

- This was an independent local schema cross-check using the checked-in schema definitions retrieved from the repository. The exact repository CLI `tools.validate_artifact` and `tools.m04_asset_preflight` were not executed against these generated package files.
- No production project IDs, shot IDs, or provider task provenance have been assigned; the intake identifiers remain provisional.
- No Kling upload or provider accessibility test was performed. The individual preflight reports preserve `provider_upload_status=NOT_RUN` and `provider_accessibility_status=NOT_VERIFIED`.
- No human-authored visual review, dialogue intelligibility review, lip-sync review, or measured A/V synchronization report is included.
- The technical QC findings are limited to the recorded FFmpeg filters and thresholds. A technical scan PASS is not a creative or release approval.
- IN-007 remains a video-only blockout without an audio stream and has long freeze intervals requiring an explicit reviewer disposition.
- IN-008 remains 60 seconds and exceeds the local Kling preflight duration ceiling of 30 seconds. It must be segmented only after the story/scene structure is mapped; no arbitrary split is approved.
- The package remains provisional evidence, not an M07 production release bundle. No release decision is issued.

## Next required work

1. Run the exact repository CLI on the package using a checkout of the same branch revision and preserve stdout/stderr and exit codes.
2. Assign real project and shot identifiers only after source provenance is confirmed.
3. Obtain reviewer-authored visual review inputs for the required review dimensions.
4. Measure A/V synchronization using identified reference events; do not infer sync from stream presence or silence scans.
5. Record defects, retests, residual risks, and a release decision only after the required evidence exists.
