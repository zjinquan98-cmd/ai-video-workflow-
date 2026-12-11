AI Video Workflow — System Architecture

1. Purpose

This document defines the architecture, module boundaries, interfaces, and quality requirements of the AI Video Workflow project.

The system supports:

Original cinematic short films

AI-generated drama and episodic video

Provider-based AI video production (including separately verified Seedance and Kling routes)

End-to-end audiovisual production and validation

2. Architecture Principles

Modular design: each module has a clearly defined responsibility.

Interface consistency: modules exchange structured, documented inputs and outputs.

Traceability: important production decisions and validation results must be recorded.

Reproducibility: test cases should be repeatable under documented conditions.

Honest reporting: simulated tests must never be represented as real integration tests.

Continuity: character, scene, prop, camera, and audio states must remain consistent across shots.

3. Core Modules

3.1 Story

Responsibilities:

Concept development

Narrative structure

Character motivation

Causal relationships

Scene and shot breakdown

Output:

Story outline

Script

Scene list

Narrative continuity constraints

3.2 Character

Responsibilities:

Character identity definition

Appearance and costume specifications

Character reference management

Cross-shot identity consistency

Character state tracking

Output:

Character profiles

Appearance constraints

Costume and prop continuity records

3.3 Cinematography

Responsibilities:

Shot composition

Camera position and lens selection

Camera movement and speed

Lighting and exposure

Spatial blocking

Visual continuity

Output:

Shot specifications

Camera movement plans

Lighting plans

Spatial continuity constraints

3.4 Video Prompt

Responsibilities:

Convert production plans into executable video prompts

Define shot duration and action timing

Specify subject movement and camera movement

Describe physical interactions

Preserve continuity constraints

Output:

Structured video prompts

Time-coded shot instructions

Generation constraints

3.5 Audio

Responsibilities:

Dialogue planning

Voice and ambience design

Sound effects

Music placement

Audio timing and synchronization

Output:

Audio cue sheets

Dialogue timing

Sound event timelines

Synchronization requirements

3.6 Editing

Responsibilities:

Shot ordering

Transition design

Temporal continuity

Rhythm and pacing

Audio-video alignment

Output:

Editing plan

Timeline specifications

Transition instructions

Continuity reports

3.7 Validation

Responsibilities:

Input and output validation

Interface compatibility checks

Unit and integration testing

Cross-module stress testing

Audiovisual synchronization acceptance

Output:

Test reports

Defect records

Acceptance decisions

4. Cross-Module Workflow

The intended production sequence is:

Story defines narrative intent and causal structure.

Character defines identity and continuity constraints.

Cinematography defines visual execution.

Video Prompt integrates the production specifications.

Audio defines dialogue and sound events.

Editing assembles the generated material.

Validation checks module compatibility and final quality.

Feedback may return to earlier modules when defects are discovered.

5. Interface Requirements

Each module should document:

Input schema

Output schema

Required fields

Optional fields

Validation rules

Error conditions

Version compatibility

No module should silently reinterpret or discard required fields from another module.

The common exchange envelope is defined in `contracts/module-envelope.schema.json`; module IDs, declared output artifact types, and typed handoff requirements are defined in `contracts/module-catalog.json`. See `docs/module-interface-contracts.md` for contract version 1.0.0, artifact provenance, status semantics, and handoff rules. Dedicated payload schemas cover story, character/prop continuity, cinematography, prompt compilation, audio cues and synchronization events, edit timelines, media evidence, and release governance. Cross-field semantic validation and payload-instance validation are implemented through the module-specific bundle validators and workflow engine; their scope is documented per gate and does not imply live model execution.

6. Continuity Requirements

The workflow must track:

Character appearance and identity

Costume and accessory states

Prop ownership and positions

Scene geography

Character movement paths

Camera position and movement

Lighting direction and exposure

Audio event timing

Continuity violations must be recorded as defects.

7. Testing Architecture

The project uses four test levels:

Unit tests: individual module behavior.

Integration tests: interfaces between modules.

Stress tests: behavior under complex or high-volume workloads.

End-to-end tests: complete production workflow validation.

A mock or simulated test may verify logic, but cannot establish that a real external generation service works correctly.

8. Acceptance Status

Every test must use one of these statuses:

StatusMeaningPASSExecuted and passed with recorded evidenceFAILExecuted and failedBLOCKEDCould not execute because of a documented blockerNOT RUNNot yet executed 

A test cannot be marked PASS without execution evidence.

9. Versioning

Changes to module interfaces must be documented.

Breaking changes require compatibility review.

Test results must identify the tested version.

Previous acceptance reports must remain traceable.


11. Skill Packaging and Codex Discovery

Each of the seven modules has a canonical source specification at `skills/<module-name>/SKILL.md` and a project-level Codex discovery copy at `.agents/skills/<module-name>/SKILL.md`.

The source and project-level copy must remain identical. Every skill file must begin with YAML frontmatter containing a non-empty `name` and `description`.

The project-level directory is intended for discovery when the repository is opened as the active Codex project. A GitHub file existing at this path does not prove that a Codex runtime has mounted the repository, scanned the directory, discovered the skill, or invoked it.

Runtime discovery and invocation require separate tests in an actual Codex task. See `docs/skill-installation.md`.

12. Repository-Level Verification

The repository includes a Python unit test at `tests/unit/test_skill_layout.py` and a GitHub Actions workflow at `.github/workflows/skill-layout-tests.yml`. The workflow runs on pushes to `main`, pull requests, and manual dispatch. Run the test locally from the repository root with:

```bash
python -m unittest discover -s tests/unit -v
```

The current test suite checks all seven source files and project-level copies, required frontmatter fields, source/copy equality, module-map path mappings, module IDs, contract registry integrity, handoff endpoints, and declared producer artifact types. GitHub Actions runs the suite on relevant pushes and pull requests. A successful static contract test does not test Codex runtime discovery, skill invocation, external generation services, actual media editing, or audiovisual synchronization.

13. Current Implementation Status

The seven source skill specifications and seven project-level Codex copies are present in the GitHub repository. A versioned module envelope, module catalog, typed handoff registry, and static contract consistency tests have been added. The latest fully verified contract, workflow, media-integration, and skill-layout CI run is [Run #1744](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48790323276) on commit `51e27c1ac78c9a5337d572663680045a5c0e7460`.

Codex runtime discovery, skill invocation, real cross-module integration, media generation, editing, and audiovisual synchronization remain unverified until executed with the relevant runtime, tools, and assets.
