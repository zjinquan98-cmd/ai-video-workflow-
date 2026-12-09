Core Module Map and Interface Contracts

1. Purpose

This document defines the core modules of the AI Video Workflow system, their responsibilities, inputs, outputs, interface contracts, dependencies, and validation requirements.

The goal is to establish a modular, testable, and extensible production workflow for:

- Original cinematic short films
- AI-generated short dramas
- Seedance-based video production
- Multi-shot narrative video generation
- Audio-visual synchronized production
- Automated quality assurance

This document defines the system architecture and contracts. It does not claim that any module has already been implemented, executed, or passed testing.

2. Core Module Overview

The system consists of seven core modules.

ID| Module| Directory| Primary Responsibility
M01| Story Design| "skills/story/"| Narrative structure and causal consistency
M02| Character Design| "skills/character/"| Character identity and visual continuity
M03| Cinematography Design| "skills/cinematography/"| Camera, lighting, composition, and spatial continuity
M04| Video Prompt Engineering| "skills/video-prompt/"| Executable video-generation prompts
M05| Audio Design| "skills/audio-engineering/"| Dialogue, sound effects, music, and synchronization
M06| Editing and Assembly| "skills/editing/"| Shot assembly, pacing, transitions, and final output
M07| Quality Validation| "skills/validation/"| Quality assurance, testing, evidence, and release gates

3. Module Specifications

M01 — Story Design

Directory: "skills/story/"

Responsibilities

- Develop original story concepts and themes.
- Define protagonists, supporting characters, objectives, and motivations.
- Establish conflicts, obstacles, stakes, and resolutions.
- Build a complete causal chain.
- Design acts, scenes, and shot-level narrative requirements.
- Detect plot holes, contradictions, and unexplained actions.
- Ensure that every important action has a credible narrative cause and consequence.

Inputs

- Creative brief
- Genre and theme
- Target duration
- Target audience
- Production constraints
- User-defined narrative requirements

Outputs

- Story concept
- Logline and synopsis
- Character motivation map
- Conflict structure
- Scene breakdown
- Causal chain
- Narrative continuity requirements

Acceptance Criteria

- The story has a clear beginning, development, and resolution.
- Character actions are consistent with established motivations.
- Important events have identifiable causes and consequences.
- Scene transitions preserve narrative logic.
- No critical plot contradiction remains unresolved.
- The story can be translated into a practical visual production plan.

M02 — Character Design

Directory: "skills/character/"

Responsibilities

- Define character identity and appearance.
- Establish stable facial, physical, and distinguishing features.
- Define clothing, accessories, and carried objects.
- Track clothing and prop states across scenes.
- Maintain identity consistency across generated shots.
- Define character positions, movement, and interactions.
- Detect identity drift and continuity errors.

Inputs

- Story structure
- Character descriptions
- Scene breakdown
- Character relationships
- Visual style requirements

Outputs

- Character profiles
- Character visual reference specifications
- Clothing and accessory specifications
- Prop ownership and state records
- Character continuity sheets
- Scene-specific character state data

Acceptance Criteria

- Each character has a stable and distinguishable identity.
- Appearance remains consistent unless a change is explicitly justified.
- Clothing and accessories do not change unexpectedly.
- Props remain associated with the correct characters.
- Character positions and actions remain consistent between connected shots.
- Character changes are documented and traceable.

M03 — Cinematography Design

Directory: "skills/cinematography/"

Responsibilities

- Define shot sizes and camera angles.
- Select lenses and focal lengths.
- Design camera movement and movement speed.
- Establish composition and visual hierarchy.
- Plan lighting sources, direction, intensity, and color.
- Maintain spatial orientation and screen direction.
- Design shot transitions and camera continuity.
- Ensure camera movement is physically plausible.

Inputs

- Story and scene breakdown
- Character specifications
- Location and environment descriptions
- Visual style requirements
- Shot duration constraints

Outputs

- Shot list
- Camera position and angle specifications
- Lens and focal length specifications
- Camera movement plans
- Lighting plans
- Composition descriptions
- Spatial continuity records
- Shot transition requirements

Acceptance Criteria

- Camera positions are clearly defined.
- Camera movement has a start point, direction, trajectory, and end point.
- Lens and shot-size choices support the narrative.
- Lighting remains logically consistent.
- Screen direction and spatial relationships remain understandable.
- Camera movement does not violate physical constraints.
- Shot transitions preserve spatial and visual continuity.

M04 — Video Prompt Engineering

Directory: "skills/video-prompt/"

Responsibilities

- Convert approved creative plans into executable video-generation prompts.
- Organize prompts using explicit timelines and timecodes.
- Specify character appearance, actions, expressions, and movement.
- Specify camera position, lens, framing, and movement.
- Specify lighting, environment, and physical interactions.
- Define continuity constraints between shots.
- Adapt prompts to different video-generation models.
- Detect ambiguous, conflicting, or physically impossible instructions.

Inputs

- Approved story structure
- Character specifications
- Cinematography plans
- Scene and shot breakdowns
- Model-specific generation constraints
- Audio requirements

Outputs

- Model-ready video prompts
- Timecoded shot instructions
- Character consistency instructions
- Camera and lighting instructions
- Physical interaction requirements
- Negative constraints
- Model adaptation notes

Acceptance Criteria

- Prompts are unambiguous and executable.
- Timecodes cover the intended shot duration.
- Character identity and state are explicitly controlled.
- Camera instructions are physically understandable.
- Actions follow a clear chronological sequence.
- Continuity constraints are included where necessary.
- Model-specific limitations are documented.
- No essential production requirement is silently omitted.

M05 — Audio Design

Directory: "skills/audio-engineering/"

Responsibilities

- Design dialogue and vocal performance.
- Specify speaker identity and dialogue ownership.
- Design environmental sound.
- Design Foley and physical sound effects.
- Plan music and its relationship to the narrative.
- Define audio timing and synchronization.
- Maintain acoustic continuity between shots.
- Detect dialogue, sound-effect, and music conflicts.
- Validate audio-video synchronization when actual media is available.

Inputs

- Story and scene breakdown
- Character profiles
- Shot list and timecodes
- Video prompts
- Audio style requirements
- Available generated or recorded media

Outputs

- Dialogue scripts
- Speaker assignment records
- Voice and performance specifications
- Sound-effect plans
- Environmental audio plans
- Music plans
- Audio timing sheets
- Synchronization requirements

Acceptance Criteria

- Every dialogue line has an identifiable speaker.
- Dialogue timing is compatible with the intended action.
- Sound effects correspond to visible or narratively established events.
- Environmental sound remains spatially and temporally consistent.
- Music does not unintentionally obscure important dialogue.
- Audio transitions are controlled.
- Actual synchronization claims require inspection or measurement of real audio and video assets.

M06 — Editing and Assembly

Directory: "skills/editing/"

Responsibilities

- Organize generated shots and source assets.
- Assemble shots according to the approved sequence.
- Control pacing and shot duration.
- Design cuts, transitions, and continuity.
- Synchronize audio and video.
- Balance dialogue, music, and sound effects.
- Check technical export requirements.
- Preserve the approved narrative and visual intent.

Inputs

- Generated video shots
- Audio assets
- Approved shot list
- Editing instructions
- Timing and synchronization requirements
- Export specifications

Outputs

- Edited sequence
- Timeline and edit decision records
- Audio mix
- Synchronization report
- Exported video
- Technical delivery report

Acceptance Criteria

- All required shots are present or explicitly documented as unavailable.
- Shot order follows the approved narrative structure.
- No unintended gaps, overlaps, or discontinuities remain.
- Audio and video synchronization is checked against actual media.
- Transitions are intentional and technically valid.
- Export settings match delivery requirements.
- Final output can be played and inspected.

M07 — Quality Validation

Directory: "skills/validation/"

Responsibilities

- Validate narrative consistency.
- Validate character and prop continuity.
- Validate spatial and camera continuity.
- Validate prompt completeness and executability.
- Validate audio design and synchronization.
- Validate editing and technical delivery.
- Execute unit, integration, stress, and end-to-end tests.
- Record defects, evidence, and test results.
- Enforce release gates.

Inputs

- Outputs from all six production modules
- Test cases
- Acceptance criteria
- Generated media and source assets
- Execution logs
- Test evidence

Outputs

- Validation reports
- Test execution records
- Defect reports
- Evidence references
- Module status records
- Release recommendations

Acceptance Criteria

- Each test has a defined objective and expected result.
- Test results are supported by evidence.
- Failed tests are not silently ignored.
- Blocked tests include a documented reason.
- Untested functionality is not marked as passed.
- Release decisions follow the project's acceptance policy.

4. Module Handoff and Dependency Map

The standard production flow is:

1. Story Design establishes narrative requirements.
2. Character Design establishes character identity and continuity.
3. Cinematography Design establishes visual and camera execution.
4. Video Prompt Engineering converts the approved plans into generation instructions.
5. Audio Design defines dialogue and sound requirements.
6. Editing and Assembly integrates the generated assets.
7. Quality Validation evaluates the complete workflow and its outputs.

Handoff Table

From| To| Required Handoff
Story Design| Character Design| Character roles, motivations, and scene appearances
Story Design| Cinematography Design| Scene structure, dramatic beats, and visual requirements
Character Design| Video Prompt Engineering| Character identity and continuity specifications
Cinematography Design| Video Prompt Engineering| Shot, lens, camera, lighting, and movement specifications
Story Design| Audio Design| Dialogue context and narrative sound requirements
Character Design| Audio Design| Speaker identity and voice requirements
Video Prompt Engineering| Editing and Assembly| Shot generation specifications and expected timing
Audio Design| Editing and Assembly| Audio assets, timing, and synchronization requirements
Editing and Assembly| Quality Validation| Edited media, timeline, and technical delivery records
All Modules| Quality Validation| Module outputs, acceptance evidence, and known limitations

A downstream module must not silently overwrite an upstream decision. Any necessary change must be recorded and communicated to affected modules.

5. Interface Contracts

Each module must expose a consistent conceptual interface.

Standard Input Contract

Every module should accept, where applicable:

- "project_id"
- "task_id"
- "module_id"
- "input_artifacts"
- "constraints"
- "requirements"
- "version"
- "previous_results"

Standard Output Contract

Every module should produce, where applicable:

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
3. Unknown or unsupported inputs must be reported.
4. Changes to an interface must be versioned.
5. Downstream modules must not assume undocumented fields.
6. Errors must be distinguishable from warnings.
7. Output artifacts must be traceable to their source inputs.
8. A module must not report successful execution if it did not actually execute.

These are conceptual interface requirements. Concrete schemas and executable implementations must be added and tested separately.

6. Continuity Data Model

The workflow must maintain continuity information across production stages.

At minimum, the project should track the following categories.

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

Each generated or edited asset should be traceable through:

- Asset ID
- Source module
- Source task
- Creation or modification version
- Relevant prompt or specification
- Validation status
- Known defects

Continuity records must be updated when an intentional change occurs. Unexplained changes should be treated as potential defects.

7. Testing Architecture

Testing is divided into four levels.

7.1 Unit Tests

Purpose: Verify individual module behavior in isolation.

Examples:

- Story causal-chain checks.
- Character identity consistency checks.
- Camera instruction completeness checks.
- Prompt structure validation.
- Dialogue speaker assignment checks.
- Timeline and asset metadata checks.
- Validation report schema checks.

7.2 Integration Tests

Purpose: Verify that connected modules exchange compatible data.

Examples:

- Story to Character handoff.
- Character and Cinematography to Video Prompt handoff.
- Video Prompt and Audio requirement compatibility.
- Audio and video timeline integration.
- Editing output to Validation input.

7.3 Stress Tests

Purpose: Evaluate workflow behavior under complex or high-volume conditions.

Examples:

- Large numbers of scenes and shots.
- Multiple characters in the same scene.
- Frequent costume and prop changes.
- Complex camera movement.
- Dense dialogue and overlapping sound.
- Long-duration timelines.
- Multiple revisions across connected modules.

7.4 End-to-End Tests

Purpose: Evaluate the complete production workflow.

A full test should begin with a defined creative brief and proceed through:

1. Story design.
2. Character design.
3. Cinematography design.
4. Video prompt generation.
5. Audio design.
6. Editing and assembly.
7. Final validation.

When actual generated media is required, the test must use actual media assets. A text-only simulation cannot establish that real video generation, audio generation, editing, or synchronization has succeeded.

8. Test Status and Evidence Rules

Every test and module must use one of the following statuses.

Status| Meaning
PASS| The test was actually executed and all defined acceptance criteria were satisfied.
FAIL| The test was actually executed and one or more acceptance criteria were not satisfied.
BLOCKED| Execution could not proceed because of a documented blocker.
NOT RUN| The test has not been executed.

Mandatory Rules

- Simulated tests must be labeled as simulated.
- Simulated results must never be presented as real media-generation results.
- A prompt review does not prove that a video model generated the intended result.
- A planned audio timeline does not prove actual audio-video synchronization.
- An unexecuted test must remain "NOT RUN".
- A blocked test must remain "BLOCKED" until the blocker is resolved and the test is executed.
- A failed test must not be converted to "PASS" without a new successful execution.
- Every "PASS" must have identifiable supporting evidence.
- Test records must identify the tested version and relevant input artifacts.

9. Defect Management

Every identified defect should contain:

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

Defects should be classified by impact:

- Critical: Prevents essential workflow execution or invalidates final delivery.
- High: Causes major narrative, continuity, generation, or synchronization failure.
- Medium: Causes noticeable quality degradation or partial functional failure.
- Low: Causes minor inconsistencies or documentation issues.

Critical and High defects must be resolved or explicitly accepted through a documented release decision before final release.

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

A project release must satisfy the following conditions:

1. Required production modules have completed their assigned work.
2. Required artifacts are present and traceable.
3. Critical continuity issues are resolved.
4. Required integration tests have been executed.
5. Required end-to-end tests have been executed where the necessary real assets and tools are available.
6. Actual media has been inspected when the release claims concern generated video or audio quality.
7. Audio-video synchronization claims are supported by actual media inspection or measurement.
8. Critical and High defects are resolved or formally documented as accepted exceptions.
9. The final validation report accurately reflects PASS, FAIL, BLOCKED, and NOT RUN states.

A release must not be labeled fully validated when required tests remain unexecuted.

12. Implementation Roadmap

The recommended implementation sequence is:

1. Establish documentation and module contracts.
2. Implement the Story Design module.
3. Implement the Character Design module.
4. Implement the Cinematography Design module.
5. Implement the Video Prompt Engineering module.
6. Implement the Audio Design module.
7. Implement the Editing and Assembly module.
8. Implement the Quality Validation module.
9. Add unit tests for individual modules.
10. Add integration tests for module handoffs.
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