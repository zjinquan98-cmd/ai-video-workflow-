# Test Suite

This directory contains executable repository checks and plans for higher-level workflow tests.

## Current executable checks

- `unit/test_skill_layout.py`: verifies that all seven canonical skills and project-level Codex copies exist, contain the required frontmatter fields, and have identical contents.

Run from the repository root:

```bash
python -m unittest discover -s tests/unit -v
```

A passing repository-layout test proves only the tested file-layout and content invariants. It does not prove that Codex runtime discovery, skill invocation, model generation, editing, or audiovisual synchronization works.

## Test levels

- `unit/`: deterministic checks of repository artifacts and individual validation logic.
- `integration/`: real handoff checks between modules; each test must record inputs, outputs, and evidence.
- `stress/`: high-complexity and high-volume scenarios; record workload and environment.

Until a test is actually executed in its target environment, its status remains NOT RUN.
