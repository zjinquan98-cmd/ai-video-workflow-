AI Video Workflow

A modular, testable, and extensible AI video production workflow designed for ChatGPT.

Project Overview

AI Video Workflow is a structured production system for creating original cinematic short films, AI-generated short dramas, and Seedance-based video content.

The project aims to transform creative ideas into production-ready video workflows through clearly defined modules, standardized interfaces, continuity management, and evidence-based quality validation.

Core Objectives

- Develop complete and logically consistent original stories.
- Maintain character identity, prop state, spatial continuity, and event-backed cross-shot state transitions.
- Design physically plausible cinematography and camera movement.
- Generate detailed, executable video prompts.
- Integrate dialogue, sound effects, music, and audio-video synchronization.
- Support shot assembly, editing, and final delivery.
- Validate production quality through repeatable tests and documented evidence.

Core Modules

Module| Responsibility
Story Design| Narrative structure, conflicts, motivations, and causal consistency
Character Design| Character identity, appearance, clothing, props, and continuity
Cinematography Design| Camera, lens, composition, lighting, and spatial continuity
Video Prompt Engineering| Model-ready prompts and timecoded shot instructions
Audio Design| Dialogue, voice, sound effects, music, and synchronization
Editing and Assembly| Shot assembly, pacing, transitions, mixing, and export
Quality Validation| Unit, integration, stress, and end-to-end testing

Project Structure

ai-video-workflow/
├── .agents/
│   └── skills/
│       ├── story/SKILL.md
│       ├── character/SKILL.md
│       ├── cinematography/SKILL.md
│       ├── video-prompt/SKILL.md
│       ├── audio-engineering/SKILL.md
│       ├── editing/SKILL.md
│       └── validation/SKILL.md
├── README.md
├── contracts/
│   ├── module-envelope.schema.json
│   ├── module-catalog.json
│   ├── shot-spec.schema.json
│   ├── character-continuity.schema.json
│   ├── audio-cue.schema.json
│   └── edit-timeline.schema.json
├── docs/
│   ├── architecture.md
│   ├── acceptance-policy.md
│   ├── module-map.md
│   ├── module-interface-contracts.md
│   ├── skill-installation.md
│   └── archive/
│       └── module-map-legacy-duplicate.md
├── skills/                     # Canonical source specifications
│   ├── story/SKILL.md
│   ├── character/SKILL.md
│   ├── cinematography/SKILL.md
│   ├── video-prompt/SKILL.md
│   ├── audio-engineering/SKILL.md
│   ├── editing/SKILL.md
│   └── validation/SKILL.md
├── tests/
│   ├── unit/
│   │   ├── test_skill_layout.py
│   │   └── test_module_contracts.py
│   ├── integration/
│   │   └── README.md
│   ├── stress/
│   │   └── README.md
│   └── README.md
└── reports/

Quality Principles

1. Narrative logic must be established before production.
2. Character, prop, spatial, and visual continuity must be tracked.
3. Camera and physical instructions must be explicit and executable.
4. Audio and video timing must be validated against actual media.
5. Simulated tests must never be represented as real execution.
6. Untested functionality must never be marked as passed.
7. Every release decision must be supported by traceable evidence.

Testing Status

The project distinguishes four test states:

- "PASS": Actually executed and passed all defined criteria.
- "FAIL": Actually executed and failed one or more criteria.
- "BLOCKED": Cannot execute because of a documented blocker.
- "NOT RUN": Has not been executed.

Architectural documentation does not imply implementation or successful testing. The latest verified CI run (#104) executed 77 unit tests and a 200-shot/20-character continuity scale test (4,000 state records and 12,000 prop snapshots) successfully. See `docs/implementation-status.md` for exact evidence and remaining NOT RUN/NOT IMPLEMENTED boundaries.

Module Interface Contracts

The common module exchange envelope is defined in `contracts/module-envelope.schema.json`; `contracts/module-catalog.json` registers the seven modules, typed handoffs, and domain schema mappings. Dedicated payload schemas cover shot/camera plans, character/prop continuity, ordered cross-shot continuity sequences, audio cues/synchronization, and edit timelines. `tools/continuity_engine.py` checks state lineage, event-backed changes, axis/screen direction/eyelines, anchors, camera paths, blocking, lighting, and lens continuity. See `docs/continuity-engine.md` and `docs/module-interface-contracts.md` for the executable contract and its media-inspection limits. Static checks do not prove runtime execution or actual media quality.

Development Approach

Development proceeds incrementally:

1. Establish architecture and acceptance policies.
2. Define module responsibilities and interfaces.
3. Implement core production modules.
4. Add unit and integration tests.
5. Execute stress and end-to-end tests.
6. Validate actual generated media.
7. Resolve defects and perform regression testing.
8. Produce evidence-based release reports.

Project Status

This repository is under active development.

Implementation, testing, and validation status will be documented separately. No capability will be considered verified without appropriate execution evidence.


Codex Skill Installation

The project-level Codex skill copies are stored in `.agents/skills/<skill-name>/SKILL.md`. The maintained source specifications are stored in `skills/<skill-name>/SKILL.md`. Keep each source file and its corresponding project-level copy synchronized when making future changes. Codex must open this repository as its project workspace and discover project skills before runtime recognition can be confirmed.


Continuity sequence validation:

```bash
python -m tools.continuity_engine --input examples/continuity-sequence.example.json
python tests/stress/test_continuity_scale.py
```
