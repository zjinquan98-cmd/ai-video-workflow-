# M07 Governance Bundle Validation

The M07 governance validator is the final cross-artifact traceability gate. It validates an existing test report, evidence bundle, release decision, and any supplied defect records. It does **not** execute tests, inspect media, or create a release decision.

## Inputs

- **Test report** — tested commit, environment, test inventory, execution status, actual results, evidence references, defect references, and a reconciled summary.
- **Evidence bundle** — unique evidence IDs, content references, media types, SHA-256 hashes, source commits, and optional asset/test/defect relationships.
- **Release decision** — candidate asset references, evidence-bundle reference, test-report references, required gate checks, defect dispositions, and the decision.
- **Defect records** — optional repeatable inputs. Every supplied defect must have exactly one release disposition.

## Run

Use evidence references that resolve to either an evidence ID or a content reference in the supplied bundle. Supply an evidence root whenever any accepted-risk defect or disposition is present: approval JSON must be read from its hash-verified file, not inferred from metadata. For other decisions, evidence-root verification is mandatory whenever a release gate cites evidence.

```bash
python -m tools.m07_bundle_validator \
  --test-report path/to/test-report.json \
  --evidence-bundle path/to/evidence-bundle.json \
  --release-decision path/to/release-decision.json \
  --defect-record path/to/defects/defect-001.json \
  --evidence-root path/to/evidence-root
```

Repeat `--defect-record` for each defect. Omit it when the release has no defect records. Each evidence bundle `content_ref` must be a safe relative path beneath `--evidence-root`; the evidence-root directory itself must not be a symbolic link. Absolute paths, parent traversal, any symbolic link in the path (including links whose targets remain inside the evidence root), missing files, and SHA-256 mismatches fail validation.

## Cross-artifact checks

- All supplied governance artifacts share one `project_id`.
- The test report and evidence bundle identify the same `tested_commit`.
- The release decision references the exact supplied evidence bundle and exactly the one test report supplied to this validator; extra unprovided report references fail closed.
- Test IDs, evidence IDs, gate-check IDs, defect IDs, and defect-disposition IDs are unique where required.
- Test and gate evidence references resolve to the supplied evidence bundle. Required `provider_output_acceptance` gate evidence must be a JSON `measurement_report` bound through `source_asset_id` to the candidate `edited_video`; its `project_id`, `video_asset_id`, and `video_sha256` must match the exact candidate bytes. PASS/FAIL tests run by automated tests, CLI tools, or static analysis must reference at least one `test_log`, `workflow_run`, or `schema_validation` evidence item; code-execution evidence must identify the tested commit.
- Test defect references, defect retest test IDs and statuses, and evidence related-test/defect references resolve to supplied records. Evidence references are strictly bidirectional: every test or defect `evidence_refs` entry must be named by the evidence item's matching `related_test_ids` or `related_defect_ids`, and every evidence-side relationship must be reciprocated by the record's `evidence_refs`. An ID existing on both sides is not enough if the evidence item itself is not attached. A defect retest status must equal the referenced test report result; the retest test must also reference that defect, and every retest evidence reference must be attached to that test's evidence references.
- Code-execution evidence source commits match the tested commit.
- Candidate assets are limited to the supported `edited_video`, `audio_mix`, and `audio_asset` types; each must have matching content-addressed evidence.
- Every supplied defect has exactly one disposition. The disposition severity must match the defect record severity. VERIFIED defects must be RESOLVED; ACCEPTED_RISK dispositions are permitted only for defect records formally marked ACCEPTED_RISK and must retain the matching approval reference; an unverified defect cannot be silently marked RESOLVED.
- APPROVE requires every test to PASS, every required gate check to PASS with evidence, and no unresolved CRITICAL/HIGH defect. The release-decision semantic validator permits CRITICAL/HIGH dispositions only when they are RESOLVED or ACCEPTED_RISK; accepted risk must carry a matching approval reference, and the bundle validator verifies the corresponding approval evidence bytes and fields. Non-required checks may remain REVIEW_REQUIRED or NOT RUN without blocking approval.

## Exit states

- **PASS / exit 0** — all schemas, cross-artifact links, and requested byte hashes validate.
- **FAIL / exit 1** — one or more supplied records or links contradict the release decision, or evidence bytes do not match their declared hashes.
- **BLOCKED / exit 2** — an input cannot be read or parsed.

A PASS means the submitted governance records are internally consistent and, when an evidence root is supplied, their referenced bytes match the declared hashes. It is not an independent re-execution of the tests or a judgment that the underlying creative work is good.

### CI status source of truth

The current verified CI run, tested commit, exact test counts, and acceptance boundaries are maintained in [Implementation Status](implementation-status.md). That document is the single source of truth for changing CI results. This governance guide intentionally avoids pinning a run number or test count that would become stale.

A successful CI run validates only the code and tests identified by that run. It does not establish production intake, live provider execution, human visual review, or release approval. Production acceptance remains blocked until the required source provenance, provider records, and human review evidence are supplied and verified.
