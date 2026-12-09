# AI Video Workflow

A modular, testable, and extensible AI video production workflow designed for ChatGPT and project-based agent environments.

## Project overview

AI Video Workflow is a structured production system for original cinematic short films, AI-generated short dramas, and Seedance-based video content. It separates story, character, cinematography, video prompt, audio, editing, and quality-validation responsibilities behind versioned contracts.

## Core objectives

- Develop complete and causally consistent stories.
- Maintain character identity, appearance, costume, prop ownership, and physical state across shots.
- Preserve spatial orientation, screen direction, eyelines, environmental anchors, and camera continuity.
- Produce explicit camera, lighting, and timecoded video-prompt instructions.
- Integrate dialogue, sound effects, music, editing, and audiovisual synchronization.
- Validate production artifacts with executable rules and traceable evidence.
- Never present synthetic tests as live module integration or media inspection.

## Core modules

| Module | Responsibility |
|---|---|
| Story Design | Narrative structure, conflicts, motivations, and causal consistency |
| Character Design | Character identity, appearance, clothing, props, and continuity |
| Cinematography Design | Camera, lens, composition, lighting, and spatial continuity |
| Video Prompt Engineering | Model-ready prompts and timecoded shot instructions |
| Audio Design | Dialogue, voice, sound effects, music, and synchronization |
| Editing and Assembly | Shot assembly, pacing, transitions, mixing, and export |
| Quality Validation | Unit, integration, stress, and end-to-end testing |

## Executable continuity validation

The repository includes `tools/continuity_engine.py`, which validates ordered multi-shot JSON sequences, and `tools/merge_continuity_sequence.py`, which deterministically combines M02 character-state data with M03 spatial-shot data. It checks:

- Character identity references and per-character state lineage.
- Event-backed changes to costume, accessories, physical condition, action, scene, position, and orientation.
- Prop ownership, state, location, disappearance, and re-entry.
- 180-degree axis crossings and explicit neutral establishing shots.
- Screen direction, eyelines, fixed environmental anchors, and camera-side consistency.
- Camera path endpoints and average speed, camera-position joins, action-cut blocking, lighting changes, and lens changes.
- Explicit coverage reporting, including PARTIAL/NOT RUN for missing layers and NOT RUN for generated-media visual inspection.

Merge M02 and M03 outputs into the combined sequence:

```bash
python -m tools.continuity_engine --input examples/continuity-sequence.example.json --require-complete
```

Validate your own sequence:

```bash
python -m tools.continuity_engine --input path/to/continuity-sequence.json
```

The merger requires exact project and shot-order agreement, validates each shot spec and context, and writes the combined artifact only after validation. The engine validates authored structured data. It does not inspect generated video frames, authenticate the referenced evidence files, or prove that a video model followed the plan.

## Project structure

```text
ai-video-workflow/
├── .agents/skills/                 # Project-level Codex skill copies
├── skills/                         # Canonical skill specifications
├── contracts/
│   ├── module-envelope.schema.json
│   ├── module-catalog.json
│   ├── shot-spec.schema.json
│   ├── character-continuity.schema.json
│   ├── continuity-sequence.schema.json
│   ├── audio-cue.schema.json
│   └── edit-timeline.schema.json
├── tools/
│   ├── validate_artifact.py
│   ├── workflow_engine.py
│   └── continuity_engine.py
├── examples/
│   ├── continuity-sequence.example.json\n│   └── shot-spatial-sequence.example.json
├── docs/
│   ├── architecture.md
│   ├── acceptance-policy.md
│   ├── module-map.md
│   ├── module-interface-contracts.md
│   ├── workflow-engine.md
│   ├── continuity-engine.md
│   ├── implementation-status.md
│   └── skill-installation.md
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── stress/
│   │   └── test_continuity_scale.py
│   └── README.md
└── .github/workflows/
    └── skill-layout-tests.yml
```

## Testing

Install development dependencies:

```bash
python -m pip install -r requirements-dev.txt
```

Run unit tests and the deterministic scale test:

```bash
python -m unittest discover -s tests/unit -v
python tests/stress/test_continuity_scale.py
```

The latest verified CI run is [Run #154](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48429559963): **109 unit tests passed**, and the scale test validated 200 shots, 20 characters, 4,000 character-state records, and 12,000 prop snapshots in 0.951 seconds.

The scale test uses synthetic structured data. It is not a live creative-module integration test or generated-media acceptance test.

## Acceptance status

Test results use four explicit states:

- **PASS** — actually executed and passed the declared criteria.
- **FAIL** — actually executed and failed one or more criteria.
- **BLOCKED** — execution was prevented by a documented blocker.
- **NOT RUN** — not executed.

Runtime discovery and invocation of skills in a real Codex project, AI/model-backed module execution, live artifact merging/persistence, generated-video visual inspection, rendering, audio mixing, and independent A/V measurement remain unimplemented or unverified. See [Implementation Status](docs/implementation-status.md) for the exact evidence and outstanding boundaries.

## Codex skill installation

Canonical skill specifications are stored under `skills/<skill-name>/SKILL.md`. Project-level discovery copies are stored under `.agents/skills/<skill-name>/SKILL.md`. Keep each pair byte-for-byte synchronized. Repository presence alone does not prove that a Codex runtime has discovered or invoked the skills.
