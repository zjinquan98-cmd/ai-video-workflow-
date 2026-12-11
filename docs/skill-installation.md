# Codex Skill Installation and Verification

## 1. Purpose

This repository contains seven maintained source skill specifications and seven project-level Codex skill copies. The project-level copies are intended to be discoverable when this repository is opened as the active Codex project.

This document describes repository layout and verification steps. It does not claim that a Codex runtime has already discovered or invoked the skills.

## 2. Directory Layout

- `skills/<skill-name>/SKILL.md`: canonical source specification maintained by this project.
- `.agents/skills/<skill-name>/SKILL.md`: project-level Codex discovery copy.

The seven skill names are:

1. `story`
2. `character`
3. `cinematography`
4. `video-prompt`
5. `audio-engineering`
6. `editing`
7. `validation`

Each installed copy must retain the YAML frontmatter fields `name` and `description`.

## 3. Using the Project Skills in Codex

1. Open the GitHub repository as the active Codex project/workspace. Merely viewing the repository on GitHub does not load its skills into a Codex runtime.
2. Ensure the project root is the repository root, where the `.agents/skills/` directory is located.
3. Start or refresh the Codex task/session after opening the project so project-level skill discovery can run.
4. Ask Codex to list the skills it actually discovered. Require it to report the skill names and the paths it scanned.
5. Invoke one skill by name in a small, bounded task and ask Codex to state which skill it used.
6. Repeat for all seven skills before marking runtime discovery and invocation as verified.

If Codex does not discover the skills, record the actual environment, project root, scanned paths, and error output. Do not copy files into an unverified user directory or delete existing skill folders as a guess.

## 4. Synchronization Rule

When a skill changes, update its canonical source under `skills/` first, then copy the complete updated file to the matching path under `.agents/skills/`. Verify byte-for-byte or text equality after the update.

A source file and its installed copy that differ must be treated as a synchronization defect.

## 5. Acceptance Checklist

| Check | Required evidence | Status |
|---|---|---|
| Repository contains all seven source skills | Git tree and file reads | PASS |
| All seven project-level copies exist | Git tree and file reads | PASS |
| Each file has the required YAML frontmatter | Static unit test and GitHub read-back | PASS |
| Source and project copy are identical | Static unit test and GitHub read-back | PASS |
| Codex opens this repository as the active project | Codex runtime/workspace evidence | BLOCKED |
| Codex discovers all seven skills | Actual skill discovery output | NOT RUN |
| Each skill can be invoked | Actual invocation output for each skill | NOT RUN |
| Cross-skill handoffs work | Executed integration cases and artifacts | NOT RUN |

Repository-level PASS results are supported by GitHub file reads and automated CI; the latest completed verification is tracked in `docs/implementation-status.md`. These runs do not prove runtime discovery or successful invocation.

## 6. Safe Cleanup of Earlier Copies

Do not delete a parent skills directory, the repository's `skills/` source directory, or unrelated Codex configuration.

Earlier manually copied skill folders can only be removed after their exact location and ownership are identified. This repository cannot delete files from a phone's file manager or from a separate Codex runtime.

## 7. Reporting Rule

Use the project acceptance statuses:

- PASS: executed successfully with evidence.
- FAIL: executed and failed.
- BLOCKED: could not execute because of a documented blocker.
- NOT RUN: not executed.

Do not mark Codex runtime discovery, invocation, local installation, or mobile-file cleanup as PASS based only on GitHub commits.

## 8. Runtime Acceptance Record

A machine-readable report must conform to `contracts/codex-runtime-acceptance.schema.json` and can be checked with:

```bash
python -m tools.validate_artifact --schema codex_runtime_acceptance --input path/to/codex-runtime-acceptance.json
```

The report is an evidence container, not proof by itself: every invocation and handoff reference must resolve to an actual Codex runtime trace and saved artifact. Do not synthesize references or mark a run PASS from static CI.

Create one record per actual Codex project/session. Do not infer any field from repository CI.

| Field | Required evidence |
|---|---|
| Runtime/product and version | Visible runtime version/build or explicit unavailable value |
| Active project root | Exact repository root shown by the runtime |
| Discovery scan | Actual scanned paths or runtime discovery diagnostic |
| Discovered skills | Exact names returned by the runtime; require all seven |
| Invocation | One bounded task per skill, with the runtime's invocation trace or explicit skill attribution |
| Produced artifact | Output path or complete captured result for each invocation |
| Handoff | Consumer invocation references the exact producer artifact; validate the artifact with the repository contract tools |
| Result | PASS, FAIL, BLOCKED, or NOT RUN, with evidence and timestamp |

Minimum bounded invocation tasks:
- `story`: turn a one-sentence premise into a causal beat outline.
- `character`: create one stable character profile and one prop ownership record from the story output.
- `cinematography`: produce one spatially grounded camera plan from the story output.
- `video-prompt`: compile a short timecoded prompt using the approved upstream artifacts.
- `audio-engineering`: produce timed ambience/dialogue/Foley cues without changing approved dialogue.
- `editing`: create a short edit decision list from the prompt and audio timing.
- `validation`: review the supplied prompt/media evidence and report only observed defects.

A skill counts as invoked only when the runtime actually routes the task to that skill. Merely mentioning a skill name in the prompt, reading its file manually, or running the repository's static tests is not invocation evidence. A cross-skill handoff counts only when the consumer reads the producer's saved output, not when the output is copied into an unrelated test fixture.

**Current runtime status:** all seven repository skill files and project copies are statically verified, but actual Codex runtime discovery and invocation remain **NOT RUN**. The GitHub Actions runner is not a Codex project runtime and cannot provide those traces. Do not create synthetic invocation IDs or mark a skill PASS until the actual Codex session trace and its produced artifact have been saved and hashed.


## 9. Conditional handoff decisions

The runtime acceptance report records every catalog condition in `condition_decisions`. For `native_audio_generation`, record an explicit decision, a runtime-trace evidence reference, and a concise rationale. Set `selected` to true only when native audio generation was explicitly selected; set `capability_verified` to true only after the exact model and interface capability were verified. A selected native-audio route requires the conditional `audio-engineering → video-prompt` handoff. If it was not selected (including post-produced audio), omit that handoff. An overall PASS cannot omit the decision record.


## 10. Per-artifact consumption evidence

Each `handoffs[].artifacts[]` entry must include `consumption_evidence_ref` pointing to a `handoff_trace` evidence record. The record must bind its `consumer_invocation_ref` to the consumer invocation named by the handoff. The trace payload should capture the actual read/open event and identify the exact artifact reference and resolved content digest. `consumed_artifact_refs` remains a report-level cross-check, not independent proof of a read. Synthetic fixtures test validator behavior only; they cannot establish real runtime consumption.

The `handoff_trace` record must also declare `event: artifact_read`, the exact `artifact_ref`, and both producer and consumer invocation references. The validator cross-checks all three references against the catalog handoff and invocation records; the trace file itself should preserve the underlying runtime event and content digest. Each `runtime_trace` evidence record for a skill invocation also declares the same execution status as its `skill_invocations[]` entry; the validator checks that status both in the report graph and against the JSON trace payload. Each record is bound to exactly one `skill` and `invocation_ref`; each artifact evidence record is bound to its `producer_skill`, `producer_invocation_ref`, and `artifact_type`. A handoff trace must carry `content_sha256` equal to the producer artifact's SHA-256, and `--evidence-root` verifies that the trace file is valid JSON whose event fields match the report. This prevents a report from re-labeling an unrelated trace or artifact while keeping a valid file hash. Discovery logs and skill invocation traces must also be JSON evidence envelopes preserving non-empty `raw_output`; the verifier parses these files and compares their event, scan results, skill identity, and invocation reference to the report. The native-audio condition decision has its own `condition_decision` trace envelope. The `raw_output` field should contain the exact runtime output captured for review, not a summary written after the fact.
