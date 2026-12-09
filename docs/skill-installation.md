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

Repository-level PASS results are supported by GitHub file reads and the successful automated run [#48421180397](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48421180397), on commit `30395410aaf616961331eed4588ae31e9d869717`. They do not prove runtime discovery or successful invocation.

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
