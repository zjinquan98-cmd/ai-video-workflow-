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
- APPROVE requires every test to PASS, every required gate check to PASS with evidence, and no unresolved CRITICAL/HIGH defect. A CRITICAL/HIGH defect must be VERIFIED with a RESOLVED disposition, formally ACCEPTED_RISK with its evidence-backed approval, or explicitly REJECTED; OPEN, TRIAGED, IN_PROGRESS, and FIXED_PENDING_RETEST remain blocking. Non-required checks may remain REVIEW_REQUIRED or NOT RUN without blocking approval. Accepted risk requires a matching approval record.

## Exit states

- **PASS / exit 0** — all schemas, cross-artifact links, and requested byte hashes validate.
- **FAIL / exit 1** — one or more supplied records or links contradict the release decision, or evidence bytes do not match their declared hashes.
- **BLOCKED / exit 2** — an input cannot be read or parsed.

A PASS means the submitted governance records are internally consistent and, when an evidence root is supplied, their referenced bytes match the declared hashes. It is not an independent re-execution of the tests or a judgment that the underlying creative work is good.

### Latest governance documentation CI — Run #2016 PASS

- [Run #2016](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48950580931) passed for tested commit `162570254bb7d874220cbedbc19280a0b223a687`: 62 workflow/handoff, 605 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- Both provider-output acceptance regressions passed: typed candidate-video evidence is required, and measurement payload identity/hash must match the exact candidate video.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.182 seconds, zero errors. The runner explicitly labels this a synthetic structured-data scale test, not a media or live-module integration test.
- Run #2010 remains the direct code/test acceptance for provider-output evidence binding; Run #2016 validates the documentation head. Production import and official CLI validation against the actual 37 records remain NOT RUN; the sixth outer ZIP and importer/README provenance mismatch remain unresolved.

### Run #2017 — governance documentation follow-up PASS

- [Run #2017](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48951110109) passed for documentation commit `aeee59ce7caab51a47902abb62093fea3ffc7256`: 62 workflow/handoff, 605 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- Both provider-output acceptance evidence-binding regressions passed. Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.187 seconds, zero errors.
- Run #2017 validates the Run #2016 documentation follow-up; it does not validate the subsequent evidence-reference namespace-collision hardening, which is tracked separately under Run #2019.

### M07 evidence-reference namespace collision hardening — Run #2019 PASS

- [Run #2019](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48951404222) passed for test commit `a51e956026e3aece90ce0588c1ca79fd24713f8b`: 62 workflow/handoff, 606 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- New regression `test_evidence_ids_cannot_collide_with_other_content_refs` passed. Evidence-bundle validation now rejects cross-namespace collisions between evidence IDs and content paths, preventing ambiguous resolution through M07's shared reference lookup.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.182 seconds, zero errors.
- This is validator/test hardening; it does not change the unresolved production intake blockers or establish live provider generation.

### Evidence-reference collision documentation CI — Run #2020 PASS

- [Run #2020](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48951497873) passed for documentation head `dbe0aa7d8b5ef672f0e3da39d82dbd86a7f5fa9d`: 62 workflow/handoff, 606 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.388 seconds, zero errors.
- Run #2019 directly validates the evidence-reference collision code and regression; Run #2020 validates the documentation follow-up. The next documentation head has a separate CI run pending.

### M07 evidence-reference documentation follow-up — Run #2021 PASS

- [Run #2021](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48951609918) passed for documentation head `64f2d875fe24bc6a8f511bcb9ae62808b127b3b7`: 62 workflow/handoff, 606 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- The new evidence-ID/content-ref collision regression passed again. Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.991 seconds, zero errors.
- Run #2019 directly validates the code change; Run #2021 validates the documentation head. Run #2022 is queued for the subsequent documentation commit.

### Evidence-reference collision follow-up documentation CI — Runs #2022–#2023 PASS

- [Run #2022](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48951701664) passed for documentation head `6c91b5a856d4ba6f160bf9b8460ac487e29490c8`: 62 workflow/handoff, 606 unit/artifact, and 80 FFmpeg/FFprobe integration tests; collision regression passed; synthetic stress 200 shots / 20 characters / 4,000 states / 12,000 prop snapshots / 140 transitions / 1.209s / zero errors.
- [Run #2023](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48951784364) passed for documentation head `3bc3c33dfeeb9d245ea09201a42e1283e979dca4`: the same 62/606/80 test stages; collision regression passed; synthetic stress completed in 1.382s with zero errors.
- Runs #2019 and #2021 directly validated the collision implementation/test commit and its first documentation follow-up. Runs #2022–#2023 validate subsequent documentation heads only.

### Documentation CI — Run #2024 PASS

- [Run #2024](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48951927330) passed for documentation commit `5b577c68f0aa589443461c58f7f35076c6c4584c`: 62 workflow/handoff, 606 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- The evidence-ID/content-ref collision regression passed. Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 states, 12,000 prop snapshots, 140 transitions, 1.416 seconds, zero errors.
- Run #2024 validates documentation only; Run #2019 remains the direct code/test acceptance for namespace-collision prevention.


### Multi-candidate video gate coverage — Run #2028 PASS

- [Run #2028](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48952292019) passed for test commit `58e0dc08da489b25397faf7ec27c0dc55d4b38a9`: 62 workflow/handoff, 607 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- New regression `test_required_media_gates_must_cover_every_candidate_video` passed. Every required media-bound gate now needs allowed evidence bound to each candidate edited video; source identity also requires exact video evidence matching each candidate asset ID and SHA-256.
- Runs #2026 and #2027 are retained as failed intermediate attempts: they exposed compatibility issues in assertion wording. The existing error-message substrings were preserved and the regression assertion was aligned; the final combined code/test head passed in Run #2028.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.934 seconds, zero errors. This remains synthetic structured-data testing.
- Production import, live provider generation, and human media acceptance are outside this CI result.

### Multi-candidate gate documentation CI — Run #2029 PASS

- [Run #2029](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48952483000) passed for documentation head `f28e86008b5715554f662926c4b899f32b8b4f5c`: 62 workflow/handoff, 607 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- Multi-candidate gate regression passed. Synthetic continuity stress: 200 shots, 20 characters, 4,000 states, 12,000 prop snapshots, 140 transitions, 2.003 seconds, zero errors.
- Run #2028 directly validates the multi-candidate code/test change; Run #2029 validates its documentation follow-up. Candidate digest normalization is a separate subsequent change and remains pending CI.

### Candidate digest normalization — Run #2031 PASS

- [Run #2031](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48952570015) passed for test commit `83d8532fe09351091b3807181a541422d453d799`: 62 workflow/handoff, 608 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- New regression `test_candidate_asset_hash_comparison_is_case_insensitive` passed. Candidate-asset evidence matching now normalizes SHA-256 hexadecimal case consistently with the evidence-byte and source-identity comparisons.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 0.989 seconds, zero errors.
- This closes a false-rejection inconsistency for valid uppercase/lowercase representations of the same digest; it does not relax byte-integrity checks.

### Candidate digest normalization documentation CI — Run #2032 PASS

- [Run #2032](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48952655539) passed for documentation head `547655ef9e1a944c93dd6cb86dba627d348a6045`: 62 workflow/handoff, 608 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 states, 12,000 prop snapshots, 140 transitions, 1.200 seconds, zero errors.
- Run #2031 directly validates digest normalization code/test; Run #2032 validates this documentation follow-up. Run #2033 is queued for the subsequent documentation head.

### Candidate digest normalization documentation follow-up — Run #2033 PASS

- [Run #2033](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48952751790) passed for documentation head `ee4c542287858c92d66820f9edc85ecb1c032c44`: 62 workflow/handoff, 608 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 states, 12,000 prop snapshots, 140 transitions, 1.181 seconds, zero errors.
- Run #2031 directly validates the digest-normalization code/test; Run #2033 validates the documentation follow-up. Run #2034 is pending for the next documentation commit.

### Digest-normalization documentation CI — Runs #2034–#2035 PASS

- [Run #2034](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48952921677) passed for documentation head `3b9df6c973e4a2bc9e53025c005d258e57eddb75`: 62 workflow/handoff, 608 unit/artifact, and 80 FFmpeg/FFprobe integration tests; synthetic stress 1.410s / zero errors.
- [Run #2035](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48953056831) passed for documentation head `96db086ca3dd6dfd992e1d9cf0d78fd8a96f5f41`: the same 62/608/80 test stages; the uppercase/lowercase digest regression passed; synthetic stress 1.104s / zero errors.
- Runs #2031 and #2032 directly validate the digest-normalization implementation and its first documentation follow-up. Runs #2033–#2035 validate subsequent documentation heads only.

### Digest-normalization documentation follow-up — Run #2036 PASS

- [Run #2036](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48953243734) passed for documentation head `a3cdf333a923b748ed888ac560a91a6aceea12da`: 62 workflow/handoff, 608 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 states, 12,000 prop snapshots, 140 transitions, 1.066 seconds, zero errors.
- Run #2031 directly validates the candidate-digest normalization code/test; Runs #2032–#2036 validate documentation follow-ups only.

### Digest-normalization documentation follow-up — Run #2037 PASS

- [Run #2037](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48953377497) passed for documentation head `ce9f1de7a3efacb64a32f77dc46e13307230fd5e`: 62 workflow/handoff, 608 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.196 seconds, zero errors.
- Run #2031 directly validates candidate-digest normalization; Runs #2032–#2037 validate subsequent documentation heads.

### M07 documentation CI — Run #2038 PASS

- [Run #2038](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48953632138) passed for documentation head `3ab0b13b138e1b82bbda7c63123c87075ccca7a9`: 62 workflow/handoff, 608 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.411 seconds, zero errors.
- This run validates documentation only; the next code/test change normalizes hexadecimal commit-ID comparisons and requires its own full CI acceptance.

### Execution commit hash normalization and risk approval expiry binding — Run #2043 PASS

- [Run #2043](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48954174427) passed for combined code/test head `d5a143d40839d5b4529bfd624b51a6218ef3a16c`: 62 workflow/handoff, 610 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- `test_automated_test_execution_commit_comparison_is_case_insensitive` passed; the existing mismatched-commit rejection remains in place.
- `test_accepted_risk_expiry_must_match_approval_evidence` passed; an expiry changed in the defect record after the approval evidence bytes were created is rejected.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 2.019 seconds, zero errors.
- Runs #2040 and #2041 separately passed the commit-hash normalization code/test and its following documentation head. Run #2043 validates the combined current code/test head.

### Risk approval, execution commit, and release candidate semantics — Runs #2043–#2049

- [Run #2043](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48954174427) passed: 62 workflow/handoff, 610 unit/artifact, and 80 FFmpeg/FFprobe integration tests. It validates approval-evidence expiry binding and case-insensitive execution commit SHA comparison; synthetic stress 2.019s / zero errors.
- [Run #2044](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48954439808) passed for the documentation follow-up: 62/610/80 tests; synthetic stress 1.403s / zero errors.
- Runs #2046 and #2047 are retained as failed intermediate attempts. They exposed diagnostic-precedence and existing integration assertion compatibility issues; the release rule was retained and diagnostic behavior corrected.
- [Run #2049](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48955009318) passed for the corrected release-candidate rule: 62 workflow/handoff, 611 unit/artifact, and 80 FFmpeg/FFprobe integration tests. The new regression requiring at least one `edited_video` candidate passed, as did the existing unsupported-asset diagnostic regression and M01–M06-to-M07 integration handoff. Synthetic stress: 200 shots, 20 characters, 4,000 states, 12,000 prop snapshots, 140 transitions, 1.420s, zero errors.
- M07 release decisions now require at least one candidate edited video because all mandatory core release gates are video-specific. Audio mix/source assets remain valid additional candidate assets.
- These are governance-code and integration-test results, not real provider generation or production release acceptance.

### Documentation verification — Run #2051 PASS

- [Run #2051](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48955416081) passed for documentation commit `cc88023cf71f61e2cf28f153b08f46f4e36699c0`: 62 workflow/handoff, 611 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.990 seconds, zero errors.
- Run #2049 (not #2048) is the actual workflow run for edited-video candidate validation; the earlier duplicate Run #2048 heading has been corrected in this record.

### M07 test-report commit digest normalization — Run #2053 PASS

- [Run #2053](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48955630243) passed for code/test head `e051b7a5c45275a4753b8f2f900e94a4ddaf9311`: 62 workflow/handoff, 612 unit/artifact, and 80 FFmpeg/FFprobe integration tests.
- Regression `test_test_report_commit_comparison_is_case_insensitive` passed. The existing mismatch rejection remains intact.
- Synthetic continuity stress passed: 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events, 1.046 seconds, zero errors.
- This closes the remaining case-sensitive M07 graph-level comparison between `test_report.tested_commit` and `evidence_bundle.tested_commit`. The separate evidence-item `source_commit` comparison was normalized and accepted earlier in Run #2043.
