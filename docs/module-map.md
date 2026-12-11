Core Module Map and Interface Contracts

1. Purpose

This document defines the seven core modules of the AI Video Workflow system, including their responsibilities, inputs, outputs, dependencies, interfaces, and acceptance criteria.

The system is designed for:

- Original cinematic short films
- AI-generated short dramas
- Seedance and Kling video production
- Multi-shot narrative video generation
- Audio-visual synchronized production
- Automated quality assurance

This document defines architectural requirements. It does not claim that any module has already been implemented or passed testing.

2. Core Module Overview

ID| Module| Directory| Responsibility
M01| Story Design| "skills/story/"| Narrative structure and causal consistency
M02| Character Design| "skills/character/"| Character identity and visual continuity
M03| Cinematography Design| "skills/cinematography/"| Camera, lighting, composition, and spatial continuity
M04| Video Prompt Engineering| "skills/video-prompt/"| Executable video-generation prompts
M05| Audio Design| "skills/audio-engineering/"| Dialogue, sound effects, music, and synchronization
M06| Editing and Assembly| "skills/editing/"| Shot assembly, pacing, transitions, and delivery
M07| Quality Validation| "skills/validation/"| Testing, evidence, defect tracking, and release gates

2.1. Skill Source and Codex Discovery Paths

The canonical source specification for each module is stored under `skills/<module-name>/SKILL.md`.

The project-level Codex discovery copy is stored under `.agents/skills/<module-name>/SKILL.md`.

The seven source-to-discovery mappings are:

| Module | Canonical source | Project-level Codex copy |
|---|---|---|
| Story Design | `skills/story/SKILL.md` | `.agents/skills/story/SKILL.md` |
| Character Design | `skills/character/SKILL.md` | `.agents/skills/character/SKILL.md` |
| Cinematography Design | `skills/cinematography/SKILL.md` | `.agents/skills/cinematography/SKILL.md` |
| Video Prompt Engineering | `skills/video-prompt/SKILL.md` | `.agents/skills/video-prompt/SKILL.md` |
| Audio Design | `skills/audio-engineering/SKILL.md` | `.agents/skills/audio-engineering/SKILL.md` |
| Editing and Assembly | `skills/editing/SKILL.md` | `.agents/skills/editing/SKILL.md` |
| Quality Validation | `skills/validation/SKILL.md` | `.agents/skills/validation/SKILL.md` |

The source and project-level copy must remain identical. Repository presence does not prove that a Codex runtime has discovered or invoked a skill. See `docs/skill-installation.md` for runtime verification steps.

3. Module Specifications

M01 — Story Design

Directory: "skills/story/"

Responsibilities:

- Develop original story concepts and themes.
- Define characters, motivations, objectives, and conflicts.
- Establish causal relationships between events.
- Design acts, scenes, and shot-level narrative requirements.
- Detect plot holes and contradictions.
- Ensure that important actions have credible causes and consequences.

Inputs:

- Creative brief
- Genre and theme
- Target duration
- Audience requirements
- Production constraints

Outputs:

- Story concept
- Logline and synopsis
- Character motivation map
- Conflict structure
- Scene breakdown
- Causal chain
- Narrative continuity requirements

Acceptance criteria:

- The story has a coherent beginning, development, and resolution.
- Character actions are consistent with established motivations.
- Important events have identifiable causes and consequences.
- Scene transitions preserve narrative logic.
- Critical plot contradictions are resolved.

M02 — Character Design

Directory: "skills/character/"

Responsibilities:

- Define stable character identities and appearances.
- Specify facial, physical, and distinguishing features.
- Define clothing, accessories, and carried objects.
- Track character and prop states across scenes.
- Maintain visual identity across generated shots.
- Define character positions, movement, and interactions.
- Detect identity drift and continuity errors.

Inputs:

- Story structure
- Character descriptions
- Scene breakdown
- Character relationships
- Visual style requirements

Outputs:

- Character profiles
- Visual reference specifications
- Clothing and accessory specifications
- Prop ownership and state records
- Character continuity sheets
- Scene-specific character states
- Ordered `character_continuity_sequence` with event-backed cross-shot state transitions

Acceptance criteria:

- Every character has a distinguishable and stable identity.
- Appearance changes are explicitly justified.
- Clothing and accessories remain consistent.
- Props remain associated with the correct characters.
- Character positions and actions remain consistent between connected shots.

M03 — Cinematography Design

Directory: "skills/cinematography/"

Responsibilities:

- Define shot sizes and camera angles.
- Select lenses and focal lengths.
- Design camera movement and movement speed.
- Establish composition and visual hierarchy.
- Plan lighting sources, direction, intensity, and color.
- Maintain spatial orientation and screen direction.
- Design shot transitions and camera continuity.
- Ensure camera movement is physically plausible.

Inputs:

- Story and scene breakdown
- Character specifications
- Location descriptions
- Visual style requirements
- Shot duration constraints

Outputs:

- Shot list
- Camera position and angle specifications
- Lens and focal length specifications
- Camera movement plans
- Lighting plans
- Composition descriptions
- Spatial continuity records
- Shot transition requirements

Acceptance criteria:

- Camera positions are clearly defined.
- Camera movement has a start point, direction, trajectory, and end point.
- Lens and shot-size choices support the narrative.
- Lighting remains logically consistent.
- Screen direction and spatial relationships remain understandable.
- Camera movement respects physical constraints.

M04 — Video Prompt Engineering

Directory: "skills/video-prompt/"

Responsibilities:

- Convert approved creative plans into executable video prompts.
- Organize prompts using explicit timelines and timecodes.
- Specify character appearance, actions, expressions, and movement.
- Specify camera position, lens, framing, and movement.
- Specify lighting, environment, and physical interactions.
- Define continuity constraints between shots.
- Adapt prompts to different video-generation models.
- Detect ambiguous or conflicting instructions.

Inputs:

- Approved story structure
- Character specifications
- Cinematography plans
- Scene and shot breakdowns
- Model-specific constraints
- Audio requirements

Outputs:

- Model-ready video prompts
- Timecoded shot instructions
- Character consistency instructions
- Camera and lighting instructions
- Physical interaction requirements
- Negative constraints
- Model adaptation notes

Acceptance criteria:

- Prompts are clear and executable.
- Timecodes cover the intended duration.
- Character identity and state are explicitly controlled.
- Camera instructions are physically understandable.
- Actions follow a chronological sequence.
- Continuity constraints are included where necessary.
- Model-specific limitations are documented.

M05 — Audio Design

Directory: "skills/audio-engineering/"

Responsibilities:

- Design dialogue and vocal performance.
- Specify speaker identity and dialogue ownership.
- Design environmental sound.
- Design Foley and physical sound effects.
- Plan music and its narrative function.
- Define audio timing and synchronization.
- Maintain acoustic continuity between shots.
- Detect dialogue, sound-effect, and music conflicts.
- Validate synchronization using actual media when available.

Inputs:

- Story and scene breakdown
- Character profiles
- Shot list and timecodes
- Video prompts
- Audio style requirements
- Generated or recorded media

Outputs:

- Dialogue scripts
- Speaker assignment records
- Voice specifications
- Sound-effect plans
- Environmental audio plans
- Music plans
- Audio timing sheets
- Synchronization requirements

Acceptance criteria:

- Every dialogue line has an identifiable speaker.
- Dialogue timing is compatible with the intended action.
- Sound effects correspond to visible or narratively established events.
- Environmental sound remains consistent.
- Music does not unintentionally obscure important dialogue.
- Synchronization claims are supported by actual media inspection or measurement.

M06 — Editing and Assembly

Directory: "skills/editing/"

Responsibilities:

- Organize generated shots and source assets.
- Assemble shots according to the approved sequence.
- Control pacing and shot duration.
- Design cuts, transitions, and continuity.
- Synchronize audio and video.
- Balance dialogue, music, and sound effects.
- Check technical export requirements.
- Preserve the approved narrative and visual intent.

Inputs:

- Generated video shots
- Audio assets
- Approved shot list
- Editing instructions
- Timing requirements
- Export specifications

Outputs:

- Edited sequence
- Timeline and edit decision records
- Audio mix
- Synchronization report
- Exported video
- Technical delivery report

Acceptance criteria:

- Required shots are present or documented as unavailable.
- Shot order follows the approved narrative.
- No unintended gaps or overlaps remain.
- Audio-video synchronization is checked against actual media.
- Transitions are intentional and technically valid.
- Export settings match delivery requirements.
- Final output can be played and inspected.

M07 — Quality Validation

Directory: "skills/validation/"

Responsibilities:

- Validate narrative consistency.
- Validate character and prop continuity.
- Validate spatial and camera continuity.
- Validate prompt completeness and executability.
- Validate audio design and synchronization.
- Validate editing and technical delivery.
- Execute unit, integration, stress, and end-to-end tests.
- Record defects, evidence, and test results.
- Enforce release gates.

Inputs:

- Outputs from all production modules
- Test cases
- Acceptance criteria
- Generated media and source assets
- Execution logs
- Test evidence

Outputs:

- Validation reports
- Test execution records
- Defect reports
- Evidence references
- Module status records
- Release recommendations

Acceptance criteria:

- Each test has a defined objective and expected result.
- Test results are supported by evidence.
- Failed tests are not silently ignored.
- Blocked tests include documented reasons.
- Untested functionality is not marked as passed.
- Release decisions follow the project's acceptance policy.

4. Module Handoff and Dependency Map

The standard production sequence is:

1. Story Design establishes narrative requirements.
2. Character Design establishes character identity and continuity.
3. Cinematography Design establishes camera and visual execution.
4. Video Prompt Engineering converts approved plans into generation instructions.
5. Audio Design defines dialogue and sound requirements.
6. Editing and Assembly integrates generated assets.
7. Quality Validation evaluates the complete workflow.

Handoff Table

From| To| Required Handoff
Story Design| Character Design| Character roles, motivations, and scene appearances
Story Design| Cinematography Design| Scene structure and dramatic beats
Character Design| Video Prompt Engineering| Character identity and continuity specifications
Cinematography Design| Video Prompt Engineering| Shot, lens, camera, lighting, and movement specifications
Story Design| Audio Design| Dialogue context and narrative sound requirements
Character Design| Audio Design| Speaker identity and voice requirements
Video Prompt Engineering| Audio Design| Timed shot instructions and generation constraints
Video Prompt Engineering| Editing and Assembly| Shot generation specifications and expected timing
Audio Design| Editing and Assembly| Audio assets, timing, and synchronization requirements
Editing and Assembly| Quality Validation| Edited media, timeline, and technical delivery records
Story Design| Quality Validation| Narrative outline, scene breakdown, and causal chain
Character Design| Quality Validation| Character bible, continuity sheet, and prop-state ledger
Cinematography Design| Quality Validation| Shot list, camera plan, and spatial continuity map
Video Prompt Engineering| Quality Validation| Prompt package, timed shot instructions, and generation constraints
Audio Design| Quality Validation| Audio cue sheet, synchronization references, and mix specification
Editing and Assembly| Quality Validation| Edited media, edit timeline, synchronization report, and export manifest

Downstream modules must not silently overwrite upstream decisions. Changes must be documented and communicated to affected modules.

5. Standard Interface Contracts

Each module should use a consistent conceptual interface.

Standard Input Fields

Where applicable:

- "project_id"
- "task_id"
- "module_id"
- "input_artifacts"
- "constraints"
- "requirements"
- "version"
- "previous_results"

Standard Output Fields

Where applicable:

- "project_id"
- "task_id"
- "module_id"
- "status"
- "artifacts"
- "decisions"
- "warnings"
- "errors"
- "validation_results"
- "version"

Interface Rules

1. Inputs and outputs must be explicitly defined.
2. Required fields must not be silently omitted.
3. Unsupported inputs must be reported.
4. Interface changes must be versioned.
5. Downstream modules must not assume undocumented fields.
6. Errors must be distinguishable from warnings.
7. Output artifacts must be traceable to source inputs.
8. A module must not report successful execution if it did not execute.

These requirements are now formalized in `contracts/module-envelope.schema.json` (common exchange envelope) and `contracts/module-catalog.json` (seven module IDs, declared output artifact types, and typed handoff edges). The implementation and compatibility rules are documented in `docs/module-interface-contracts.md`. Dedicated payload schemas currently cover shot/camera specifications, character/prop continuity, audio cues and synchronization events, and edit timelines. Additional schemas for story packages, model-specific prompt packages, export manifests, and validation reports remain follow-up work.

6. Continuity Data Model

The workflow must maintain continuity information across production stages.

Character Continuity

- Character ID
- Character name
- Stable visual identity
- Clothing state
- Accessory state
- Prop ownership
- Physical condition
- Position and orientation
- Current action
- Scene and shot references

Spatial Continuity

- Location ID
- Environment layout
- Character positions
- Object positions
- Entry and exit points
- Screen direction
- Camera position
- Movement path
- Spatial relationships

Cinematography Continuity

- Shot ID
- Shot size
- Camera angle
- Lens and focal length
- Camera movement
- Movement direction
- Lighting state
- Exposure and color conditions
- Start and end framing

Audio Continuity

- Audio asset ID
- Speaker ID
- Dialogue text
- Start and end time
- Sound source
- Spatial position
- Ambient sound state
- Music state
- Synchronization reference

Asset Traceability

Each generated or edited asset should contain:

- Asset ID
- Source module
- Source task
- Creation or modification version
- Relevant prompt or specification
- Validation status
- Known defects

Intentional continuity changes must be documented. Unexplained changes should be treated as potential defects.

7. Testing Architecture

Testing is divided into four levels.

7.1 Unit Tests

Verify individual module behavior in isolation.

Examples:

- Story causal-chain checks.
- Character identity consistency checks.
- Camera instruction completeness checks.
- Prompt structure validation.
- Dialogue speaker assignment checks.
- Timeline and asset metadata checks.
- Validation report schema checks.

7.2 Integration Tests

Verify that connected modules exchange compatible data.

Examples:

- Story to Character handoff.
- Character and Cinematography to Video Prompt handoff.
- Video Prompt and Audio requirement compatibility.
- Audio and video timeline integration.
- Editing output to Validation input.

7.3 Stress Tests

Evaluate workflow behavior under complex or high-volume conditions.

Examples:

- Large numbers of scenes and shots.
- Multiple characters in the same scene.
- Frequent costume and prop changes.
- Complex camera movement.
- Dense dialogue and overlapping sound.
- Long-duration timelines.
- Multiple revisions across connected modules.

7.4 End-to-End Tests

Evaluate the complete production workflow.

A full test should proceed through:

1. Story design.
2. Character design.
3. Cinematography design.
4. Video prompt generation.
5. Audio design.
6. Editing and assembly.
7. Final validation.

Tests requiring actual generated media must use actual media assets. Text-only simulation cannot establish successful video generation, audio generation, editing, or synchronization.

8. Test Status and Evidence Rules

Every test and module must use one of these statuses:

Status| Meaning
PASS| Actually executed and all defined acceptance criteria were satisfied.
FAIL| Actually executed and one or more acceptance criteria were not satisfied.
BLOCKED| Execution could not proceed because of a documented blocker.
NOT RUN| The test has not been executed.

Mandatory rules:

- Simulated tests must be labeled as simulated.
- Simulated results must never be presented as real media-generation results.
- Prompt review does not prove that a video model generated the intended result.
- A planned audio timeline does not prove actual synchronization.
- An unexecuted test must remain "NOT RUN".
- A blocked test must remain "BLOCKED" until it is executed.
- A failed test must not become "PASS" without a new successful execution.
- Every "PASS" must have identifiable supporting evidence.
- Test records must identify the tested version and input artifacts.

9. Defect Management

Every defect should contain:

- Defect ID
- Affected module
- Description
- Severity
- Reproduction steps
- Expected result
- Actual result
- Evidence
- Root cause, when known
- Corrective action
- Retest status

Severity levels:

- Critical: Prevents essential workflow execution or invalidates delivery.
- High: Causes major narrative, continuity, generation, or synchronization failure.
- Medium: Causes noticeable quality degradation or partial functional failure.
- Low: Causes minor inconsistencies or documentation issues.

Critical and High defects must be resolved or formally accepted through a documented release decision.

10. Change Management

Changes to module responsibilities, interfaces, data structures, or acceptance criteria must be documented.

Each change should identify:

- Change ID
- Reason for change
- Affected modules
- Previous behavior or interface
- New behavior or interface
- Compatibility impact
- Required regression tests
- Approval or review status

Changes to upstream modules must trigger an impact review of dependent downstream modules.

Interface changes must not be considered complete until affected integration tests have been reviewed and executed where possible.

11. Release Gates

A project release must satisfy these conditions:

1. Required production modules have completed their assigned work.
2. Required artifacts are present and traceable.
3. Critical continuity issues are resolved.
4. Required integration tests have been executed.
5. Required end-to-end tests have been executed where actual assets and tools are available.
6. Actual media has been inspected when release claims concern generated video or audio quality.
7. Audio-video synchronization claims are supported by actual media inspection or measurement.
8. Critical and High defects are resolved or formally documented as accepted exceptions.
9. The final validation report accurately reflects PASS, FAIL, BLOCKED, and NOT RUN states.

A release must not be labeled fully validated when required tests remain unexecuted.

12. Implementation Roadmap

Recommended implementation sequence:

1. Establish documentation and module contracts.
2. Implement Story Design.
3. Implement Character Design.
4. Implement Cinematography Design.
5. Implement Video Prompt Engineering.
6. Implement Audio Design.
7. Implement Editing and Assembly.
8. Implement Quality Validation.
9. Add unit tests.
10. Add integration tests.
11. Execute stress tests.
12. Execute end-to-end tests using actual production assets.
13. Resolve defects and perform regression testing.
14. Produce a release validation report.

Implementation status must be tracked separately from architectural definition.

13. Current Document Status

This document establishes the intended module architecture, responsibilities, handoffs, interface expectations, continuity requirements, and testing principles.

It does not establish that:

- All seven modules have been implemented.
- All interfaces have executable schemas.
- Any module has passed unit or integration testing.
- Any video or audio model has been successfully executed.
- Real audio-video synchronization has been verified.
- The complete workflow is production-ready.

Those claims require implementation records and actual test evidence.

---

End of Document


## Executable Cross-shot Continuity Gate

The M02-to-M04 and M02-to-M07 handoffs include `character_continuity_sequence`. Its ordered state snapshots and required transition events are validated by `tools/continuity_engine.py`; see `docs/continuity-engine.md` for the executable contract and limitations.


## Cross-shot Continuity Artifact Flow

1. M02 emits `character_continuity_sequence`: character identity, appearance revisions, costume/accessory/body states, prop ledger snapshots, state lineage, and evidence-backed events.
2. M03 emits `shot_spatial_sequence`: ordered shot specs plus axis/camera-side, screen direction, eyelines, fixed anchors, and transition contexts.
3. M04 must merge the two inputs only when `project_id` and the exact `shot_order` match, emit `cross_shot_continuity_sequence`, and run the continuity engine with `--require-complete`.
4. M06 and M07 receive the validated combined sequence. M07 still performs separate frame/media inspection; the structured validator cannot establish what is actually visible in generated footage.


## Deterministic Continuity Merge Tool

M04 assembles the M02 and M03 artifacts with `tools/merge_continuity_sequence.py`. The tool rejects project/shot-order mismatches, incomplete per-shot specs/contexts, invalid transitions, and invalid character/prop state chains. It writes only a fully validated combined sequence, then the strict continuity CLI is run as a separate acceptance gate.


## Model-Specific Prompt Adapters

M04 maintains model-specific prompt guidance separately from the universal creative specification:

- [Seedance adapter](seedance-model-adapter.md) and [Seedance regression pack](seedance-prompt-regression-tests.md).
- [Kling 4.0 / 4.0 Flash adapter](kling-model-adapter.md) and [Kling regression pack](kling-prompt-regression-tests.md).

These documents are capability-scoped prompt specifications. Their existence does not establish live account access or successful model execution; generated-media tests remain separately recorded as PASS, FAIL, BLOCKED, or NOT RUN.


## M06 Clip Prefix Similarity Review

M06 may emit the optional `clip_prefix_similarity_report` from `tools/clip_prefix_similarity.py` when comparing candidate variants or clips that may repeat the same opening. A `REVIEW_REQUIRED` result is advisory and must be resolved in the EDL; it is not a replacement for full edit review. See [Clip Prefix Similarity Review](clip-prefix-similarity.md).
