# Test Suite

This directory contains executable repository checks and plans for higher-level workflow tests.

## Current executable checks

- `unit/test_skill_layout.py`: verifies that all seven canonical skill files and project-level Codex copies exist, have the expected YAML frontmatter, and are identical. It also checks all seven documented source/discovery path pairs and rejects the obsolete `skills/audio/` path.
- `unit/test_module_contracts.py`: checks the common envelope and four domain payload schema structures, all seven unique module IDs, producer-declared artifact types, valid handoff endpoints, direct typed validation handoffs, explicit frame-rate requirements, and skill-to-module ID/copy consistency.
- `.github/workflows/skill-layout-tests.yml`: runs the unit suite on pushes to `main`, pull requests, and manual dispatch.

Run locally from the repository root:

```bash
python -m unittest discover -s tests/unit -v
```

The latest GitHub Actions execution passed on commit `a7858c3ce811b1834b6fcfa155c6a20cbc910853`: [workflow run #48424106968](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48422746512).

A passing repository-layout and contract-catalog test proves only the tested repository structure and static schema/catalog invariants. It does not yet execute a full JSON Schema validator against representative payload instances, perform cross-field semantic checks, or execute live module handoffs. It does not prove Codex runtime discovery, skill invocation, model generation, editing, or audiovisual synchronization.

## Test levels

- `unit/`: deterministic checks of repository artifacts and individual validation logic.
- `integration/`: real handoff checks between modules; each test must record inputs, outputs, and evidence.
- `stress/`: high-complexity and high-volume scenarios; record workload and environment.

Until a test is actually executed in its target environment, its status remains NOT RUN.
