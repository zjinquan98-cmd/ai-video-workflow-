# Test Suite

This directory contains executable repository checks and plans for higher-level workflow tests.

## Current executable checks

- `unit/test_skill_layout.py`: verifies that all seven canonical skill files and project-level Codex copies exist, have the expected YAML frontmatter, and are identical. It also checks all seven documented source/discovery path pairs and rejects the obsolete `skills/audio/` path.
- `.github/workflows/skill-layout-tests.yml`: runs the unit suite on pushes to `main`, pull requests, and manual dispatch.

Run locally from the repository root:

```bash
python -m unittest discover -s tests/unit -v
```

The latest GitHub Actions execution passed on commit `bdc34e88ec58c75ef34325da18ae3ed10ed4a338`: [workflow run #48420977984](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48420977984).

A passing repository-layout test proves only the tested repository structure and documentation invariants. It does not prove Codex runtime discovery, skill invocation, model generation, editing, or audiovisual synchronization.

## Test levels

- `unit/`: deterministic checks of repository artifacts and individual validation logic.
- `integration/`: real handoff checks between modules; each test must record inputs, outputs, and evidence.
- `stress/`: high-complexity and high-volume scenarios; record workload and environment.

Until a test is actually executed in its target environment, its status remains NOT RUN.
