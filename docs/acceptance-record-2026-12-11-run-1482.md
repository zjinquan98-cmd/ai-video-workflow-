# Acceptance Record — 2026-12-11 / Run 1482

## Verified revision

- Repository: `zjinquan98-cmd/ai-video-workflow-`
- Branch: `creator-first-refactor`
- Commit: `5c06bd1b25d6d52b393ca122441bf4e242dc8a77`
- Pull request: #1 (draft, open, unmerged)
- GitHub Actions: [Run #1482](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48735502907)
- Workflow: `Skill Layout Tests`
- Overall result: **SUCCESS**

## Executed checks

| Check | Result |
|---|---:|
| Targeted workflow/handoff suite | PASS — 62 tests |
| Complete unit/artifact suite | PASS — 422 tests |
| Integration suite | PASS — 30 tests |
| Continuity scale stress | PASS — 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 event-backed transitions; 1.187 seconds |

## Seedance 2.5 adapter corrections

Official BytePlus ModelArk documentation was rechecked (last updated 2026-12-10). The adapter now explicitly distinguishes ModelArk API constraints from other Seedance hosts and records:
- Direct reference-image/video uploads containing real human faces are not supported on the ModelArk Seedance 2.5 series route.
- 2.5 and 2.5 Flash have different image/video/audio reference quotas.
- Video-editing, first-frame, and extension tasks have task-specific parameter locks and input-duration constraints.
- Draft mode is supported by Seedance 2.5, not 2.5 Flash; draft-to-final has a same-model requirement, final-resolution requirement, and expiring draft task ID.

The Seedance prompt regression pack now has S01–S05. S04 covers the real-human-face route guard; S05 covers the Draft-to-final lifecycle. These are static regression specifications, not live generation tests; both remain **NOT RUN**.

## M04 capability contract

The model compatibility schema now has distinct capability identifiers for:
- `real_human_face_reference`
- `draft_mode`

Two M04 tests verify that a documentation-backed unsupported required face-reference capability yields BLOCKED for the exact ModelArk route, while a verified Draft capability can be represented as supported. This prevents the new limitations from living only in prose documentation.

## Verification boundary

- Run #1482 proves repository tests and local synthetic media checks pass at this commit.
- The 422 unit tests include schema/semantic validation and static adapter documentation guards; the 30 integration tests use local fixture-backed module handoffs and synthetic media.
- It does **not** prove live Codex discovery/invocation of the seven skills.
- Live Seedance/Kling generation, live account UI verification, real generated-video audiovisual inspection, and end-to-end M01–M07 execution using actual skill-produced artifacts remain **NOT RUN**.
- No paid provider request, purchase, subscription, or account-setting change was performed by this CI run.
