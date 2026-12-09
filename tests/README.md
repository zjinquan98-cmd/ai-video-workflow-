# Test Suite

This directory contains executable repository checks and plans for higher-level workflow tests.

## Current executable checks

- `unit/test_skill_layout.py`: verifies all seven canonical skill files and Codex project copies, frontmatter, byte-for-byte equality, and documented paths.
- `unit/test_module_contracts.py`: checks schema/catalog structure, module IDs, typed handoffs, and skill-to-module consistency.
- `unit/test_semantic_validation.py`: exercises JSON Schema validation and cross-field rules for audio synchronization measurements, frame-based timebases, PASS evidence requirements, and edit-timeline clip ranges.
- `tools/validate_artifact.py`: command-line validator for `module_envelope`, `shot_spec`, `character_continuity`, `audio_cue`, and `edit_timeline` artifacts.
- `.github/workflows/skill-layout-tests.yml`: installs the pinned-range development dependency and runs the unit suite on pushes to `main`, pull requests, and manual dispatch.

Install the development dependency and run tests from the repository root:

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests/unit -v
```

Validate an artifact:

```bash
python tools/validate_artifact.py --schema audio_cue --input path/to/audio-cue.json
python tools/validate_artifact.py --schema edit_timeline --input path/to/edit-timeline.json
```

The validator checks JSON structure and defined cross-field invariants. It does not inspect media files, generate video/audio, measure synchronization from waveforms, or prove Codex runtime skill discovery. A supplied `measured_offset` is treated as input evidence; the tool checks its declared tolerance but cannot independently establish that the measurement was performed correctly.

## Test levels

- `unit/`: deterministic checks of repository artifacts and validation logic.
- `integration/`: real handoff checks between modules; each test must record inputs, outputs, and evidence.
- `stress/`: high-complexity and high-volume scenarios; record workload and environment.

Until a test is actually executed in its target environment, its status remains NOT RUN.
