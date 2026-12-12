# Production intake 37-record acceptance runbook

## Purpose and acceptance boundary

This runbook describes the controlled import and acceptance sequence for the external production-intake fixture package. A passing synthetic importer test is not acceptance of the production package. Do not mark the package accepted until the real archive is identified, its bytes are verified, the importer succeeds, and the generated CI module passes against all 37 real records.

## Expected inner archive identity

The expected inner archive is:

- File: `intake_cli_fixtures.zip`
- Byte count: `39022`
- SHA-256: `e4645960a5ae820fbbf95cb881eae0a3213e5937473e2d49153943c47824f144`

Expected import manifest:

- File: `intake-cli-fixture-import-manifest-2026-12-12.json`
- SHA-256: `0279ff8a0d817d3a8c94c6069e7676c907204b53c6ee93aa2ae253347291b111`

The six outer handoff ZIP attachments are not interchangeable by assumption. Identify the correct outer package by inspecting its contents and verifying the embedded archive and manifest; filename, MIME type, or outer file size alone is insufficient.

## Required record inventory

| Schema | Expected records |
|---|---:|
| `media_frame_evidence` | 10 |
| `frame_sample_plan` | 10 |
| `kling_asset_preflight` | 8 |
| `media_technical_qc_report` | 9 |
| **Total** | **37** |

The ten frame-plan/evidence pairs must reconcile all sample identities and ordered fields. The expected aggregate is 209 samples in each side. The eight Kling preflight records must match their corresponding technical-QC source identity and media measurements.

## Controlled execution sequence

1. Preserve the received outer ZIPs unchanged. Record their exact filenames and byte counts.
2. Inspect candidate outer ZIPs without extracting over existing repository content. Identify the inner archive and manifest.
3. Verify the inner archive byte count and SHA-256 against the values above. Verify the manifest SHA-256 independently. The importer also pins the expected Manifest SHA-256 in code and checks it before parsing JSON; do not remove or bypass this trust anchor.
4. Confirm that the manifest declares exactly 37 records, the exact 10/10/8/9 schema distribution, and 37 ZIP entries.
5. Run the repository importer from the repository root:

   ```bash
   python -m tools.import_production_intake_fixtures \
     --repo . \
     --archive /absolute/path/to/intake_cli_fixtures.zip \
     --manifest /absolute/path/to/intake-cli-fixture-import-manifest-2026-12-12.json
   ```

6. Run the generated integration verifier:

   ```bash
   python -m unittest discover -s tests/integration -p 'test_full_production_intake_inventory.py' -v
   ```

7. Commit the imported fixture inventory, manifest, and generated verifier to the working feature branch only. Do not commit to `main`.
8. Push the feature branch and inspect the resulting GitHub Actions run. Require all 37 official `validate_artifact` CLI invocations, all ten frame-plan/evidence comparisons (including the 209/209 sample checks), all eight preflight/QC measurement comparisons, and the remaining CI stages to pass.
9. Record the exact archive SHA-256, manifest SHA-256, commit, run ID, and test counts in the implementation status and PR description.

## Failure handling

- Any mismatch in archive hash, byte count, ZIP CRC, exact inventory, unsafe path, duplicate member, symlink member, record digest, JSON root type, or manifest-to-payload identity is a hard stop.
- Do not edit the supplied archive or manifest to make a check pass. Resolve the provenance discrepancy at the source and obtain a corrected handoff.
- The importer refuses existing output destinations. Do not delete or overwrite existing fixture outputs as an automatic retry strategy.
- If import or CI fails, preserve the failure logs and correct the cause before rerunning.
- A passing synthetic 37-entry package test validates importer behavior only; it does not establish production-package acceptance.
- Keep PR #1 Draft/Open/Unmerged until the independent repository-history/base reconciliation and all outstanding acceptance gates are resolved.

## Current status

At the time this runbook was added, the external 37-record package had not been identified and imported in CI. Its 37 official CLI checks and real cross-record comparisons remain pending.


## Pinned manifest trust anchor

The importer constant `EXPECTED_MANIFEST_SHA256` is pinned to the expected handoff manifest digest `0279ff8a0d817d3a8c94c6069e7676c907204b53c6ee93aa2ae253347291b111`. `verify_package` hashes the manifest bytes and rejects a mismatch before JSON parsing. Synthetic unit tests pass an explicit test digest; the production CLI path uses the pinned default.


## Latest outer handoff reconciliation — 2026-12-12

The Library inventory currently contains five files matching the 37-record outer handoff naming pattern, while this runbook's earlier inventory expectation was six. All five available outer ZIPs were inspected byte-for-byte. Each contains the same inner `intake_cli_fixtures.zip` (39,022 bytes; SHA-256 `e4645960a5ae820fbbf95cb881eae0a3213e5937473e2d49153943c47824f144`) and the same manifest (10,498 bytes; SHA-256 `0279ff8a0d817d3a8c94c6069e7676c907204b53c6ee93aa2ae253347291b111`). The outer wrappers differ in README and embedded importer revisions; do not replace the repository-pinned importer with an embedded copy merely because its wrapper is newer.

The exact inner package was imported into an isolated dummy checkout using the hardened outer-(4) importer as a package-behavior cross-check: 37/37 files installed, generated verifier compiled, and three focused inventory/cross-record/tamper tests passed. This is explicitly a dummy-checkout test. The repository importer has been inspected and remains the intended production importer. No production repository import, official CLI run, or real-record GitHub Actions validation has occurred.

A separate source-identity inspection found that all 29 frame-evidence, frame-plan, and QC payloads use `project_id: UNASSIGNED_LIBRARY_INTAKE`; none of the 37 payloads contains `source_task_id`, `task_id`, or `provider_task_id`. The visual-review workbook also says the project ID must be assigned only after source-project mapping is confirmed, and its reviewer/status fields are blank. Therefore byte integrity and cross-record consistency are established for the package, but production source provenance and human visual acceptance remain blocked. Do not rewrite the project ID or invent task IDs to make the records appear attributable.

The five-outer-copy observation, embedded digests, importer comparison, and provenance findings are recorded in `docs/production-intake-outer-handoff-audit-2026-12-12.json`. The absent sixth wrapper is a packaging inventory discrepancy; it does not change the matching inner archive/manifest digests of the five available copies.


## Source-video and visual-review recheck — 2026-12-12

The Library now contains all ten expected source-video filenames. Their SHA-256 values were independently recomputed and match all ten frame-evidence manifests and all nine QC reports; the eight available Kling preflight source hashes also match. IN-007's source file was found in Library and reverified, correcting the earlier local-directory-only availability note. IN-007 remains blocked by its 1000x600 dimensions and 12 fps; IN-008 remains over the 30-second preflight duration limit. Byte-identical duplicate Library copies exist for 12449 and 12450; do not count them as additional source assets.

The 37 JSON payloads still do not identify a source project/task: 29 frame-evidence, plan, and QC payloads retain `UNASSIGNED_LIBRARY_INTAKE`, and none of the 37 contains `source_task_id`, `task_id`, or `provider_task_id`. A media-container comment tag is not accepted as provider task provenance without an authoritative provider record.

The 209-frame visual-review workbook contains 1,672 required status cells; all are blank. Reviewer and review-time fields are also blank. Existing contact sheets were inspected as a preliminary AI spot check, but this does not substitute for human review and does not authorize PASS/FAIL acceptance. The AI spot-check findings and hashes are recorded in `docs/production-intake-outer-handoff-audit-2026-12-12.json`.

Accordingly, the source-video bytes are now reverified, but source project/task attribution, human visual review, official 37-record repository CLI execution, and real-record CI remain outstanding. Keep production acceptance blocked until each independent gate is satisfied.
