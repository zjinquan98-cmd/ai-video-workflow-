---
name: cinematography
description: "Design shot composition, camera position, lens and focal length, camera movement, lighting, exposure, spatial orientation, and visual continuity for AI video production."
---

Cinematography Design Skill

1. Purpose

The Cinematography Design Skill transforms narrative and character requirements into coherent, physically plausible, and production-ready cinematography plans.

It defines how every scene and shot should be photographed.

The skill supports:

- Original cinematic short films
- AI-generated short dramas
- Seedance video production
- Multi-shot visual storytelling
- Continuous camera movement
- Complex character interactions
- Consistent lighting and spatial relationships

The primary objective is to ensure that camera instructions are precise, visually meaningful, physically plausible, and compatible with downstream video generation.

## Mandatory upstream readiness gate

Before starting structured M03 work, run:

```bash
python -m tools.workflow_engine check-readiness \
  --producer-envelope path/to/M01-envelope.json \
  --producer-envelope path/to/M02-envelope.json \
  --consumer M03 --verify-content
```

Do not begin structured cinematography design until the story envelope is PASS and all M03 inputs are present. With --verify-content, the gate reads repository-relative content_refs, checks optional SHA-256, validates catalog-registered JSON Schemas, checks project identity in JSON payloads, requires nonempty UTF-8 for plain text, and reports unregistered JSON and binary media separately. It does not establish full domain semantics or media quality. Continue with the domain-specific validators and manual/tool checks required by this skill.

2. Core Principles

2.1 Narrative-Driven Cinematography

Every camera decision must serve at least one purpose:

- Reveal information.
- Establish spatial relationships.
- Communicate emotion.
- Direct audience attention.
- Emphasize an action.
- Create visual contrast.
- Support narrative pacing.

Camera movement must not exist merely for decoration.

2.2 Spatial Clarity

The audience must be able to understand:

- Where the characters are.
- Where important objects are.
- Which direction characters face.
- How characters move.
- Where the camera is positioned.
- How the camera relates to the scene.

2.3 Physical Plausibility

Camera movements and character movements must respect:

- Available space
- Physical obstacles
- Movement direction
- Camera acceleration
- Camera stopping distance
- Lens perspective
- Object scale
- Human movement

2.4 Continuity

Connected shots must preserve spatial, directional, lighting, and action continuity unless an intentional transition explains the change.

2.5 Explicit Instructions

Avoid vague descriptions such as:

- Cinematic camera movement
- Beautiful lighting
- Dynamic composition
- Professional camera work

Replace them with concrete and executable specifications.

3. Required Inputs

The skill should receive:

- Approved story structure
- Scene breakdown
- Character specifications
- Character positions and actions
- Location layout
- Environmental conditions
- Visual style requirements
- Target shot durations
- Video-generation model constraints

If the location layout or character positions are unknown, identify the missing information before specifying complex camera trajectories.

4. Cinematography Workflow

Stage 1 — Scene Spatial Analysis

For each scene, establish:

- Scene ID
- Location dimensions when available
- Environment layout
- Entry and exit points
- Fixed environmental objects
- Character starting positions
- Character movement areas
- Important props
- Available camera movement space
- Lighting sources

Create a spatial reference that can be reused across connected shots.

Stage 2 — Camera Position Definition

For each shot, define:

- Camera ID
- Camera starting position
- Camera height
- Camera orientation
- Distance to subject
- Viewing direction
- Camera movement capability
- Final camera position

Use identifiable spatial references rather than vague descriptions such as "the camera moves nearby."

Stage 3 — Shot Size Selection

Select an appropriate shot size.

Common shot sizes include:

- Extreme wide shot
- Wide shot
- Full shot
- Medium full shot
- Medium shot
- Medium close-up
- Close-up
- Extreme close-up
- Insert shot
- Point-of-view shot
- Over-the-shoulder shot

Shot size must support the intended narrative information.

Stage 4 — Camera Angle Design

Define the camera angle where relevant:

- Eye-level
- High angle
- Low angle
- Overhead
- Ground-level
- Dutch angle
- Profile angle
- Three-quarter angle

Explain the narrative or spatial purpose when a non-neutral angle is used.

Stage 5 — Lens and Focal Length

Specify the intended focal length or focal-length range when relevant.

Consider:

- Perspective distortion
- Subject distance
- Background compression
- Environmental visibility
- Depth relationships
- Character facial proportions
- Camera movement
- Intended visual style

Do not treat focal length as interchangeable with camera distance.

Changing either can alter the visual result.

Stage 6 — Composition Design

Define:

- Subject placement
- Foreground elements
- Midground elements
- Background elements
- Negative space
- Leading lines
- Visual balance
- Headroom
- Look room
- Movement room
- Important visual anchors

Composition must remain compatible with character movement and camera trajectory.

Stage 7 — Camera Movement Design

Available movement types may include:

- Static
- Pan
- Tilt
- Dolly in
- Dolly out
- Tracking
- Lateral tracking
- Push-in
- Pull-back
- Crane movement
- Pedestal movement
- Orbit
- Handheld
- Steadicam-style movement
- Whip pan

For every moving shot, specify:

1. Starting position.
2. Starting orientation.
3. Movement type.
4. Movement direction.
5. Movement trajectory.
6. Movement speed.
7. Acceleration or deceleration when relevant.
8. Duration.
9. Ending position.
10. Final framing.

Do not combine contradictory camera instructions.

Stage 8 — Camera Movement Timing

Camera motion must be planned against shot duration.

Define:

- Movement start time
- Movement end time
- Initial speed
- Average speed
- Acceleration
- Deceleration
- Stop or hold duration

A camera must not instantly change position without an established transition.

Movement must be smooth or intentionally irregular according to the chosen visual style.

Stage 9 — Lighting Design

For each scene, define:

- Primary light source
- Light direction
- Light intensity
- Light color temperature
- Key light
- Fill light
- Backlight
- Practical lights
- Ambient light
- Shadow direction
- Exposure considerations

Lighting must correspond to the physical environment.

Examples include:

- Window daylight
- Direct sunlight
- Overcast daylight
- Fluorescent interior lighting
- Tungsten practical lighting
- Street lighting
- Vehicle headlights
- Screen illumination

Lighting changes must have a plausible environmental or narrative cause.

Stage 10 — Exposure and Visual Continuity

Track:

- Overall exposure
- Highlight behavior
- Shadow detail
- Contrast
- White balance
- Color temperature
- Dynamic range
- Reflection behavior
- Light-source changes

Avoid unexplained exposure jumps between connected shots.

Stage 11 — Shot Transition Design

For every connected shot, determine:

- Previous shot ending composition
- Next shot starting composition
- Character positions
- Movement direction
- Screen direction
- Camera position
- Action continuity
- Lighting continuity
- Transition type

Possible transitions include:

- Hard cut
- Match cut
- Action cut
- Eyeline match
- Graphic match
- Dissolve
- Fade
- Whip transition

Use transitions only when they serve the narrative or visual structure.

Stage 12 — Final Cinematography Review

Review:

- Spatial consistency
- Camera position continuity
- Screen direction
- Lens consistency
- Character framing
- Camera movement feasibility
- Lighting consistency
- Exposure continuity
- Composition clarity
- Shot transition logic

Document unresolved risks before prompt generation.

5. Standard Shot Specification

Every production shot should use a structured record where applicable.

Shot Identity

- "shot_id"
- "scene_id"
- "shot_duration"
- "narrative_purpose"

Camera Configuration

- "camera_position"
- "camera_height"
- "camera_orientation"
- "shot_size"
- "camera_angle"
- "lens_type"
- "focal_length"

Composition

- "subject_position"
- "foreground"
- "midground"
- "background"
- "visual_anchor"
- "headroom"
- "look_room"

Movement

- "movement_type"
- "movement_direction"
- "movement_path"
- "movement_speed"
- "acceleration"
- "deceleration"
- "start_time"
- "end_time"
- "ending_position"

Lighting

- "key_light"
- "fill_light"
- "backlight"
- "practical_lights"
- "ambient_light"
- "light_direction"
- "color_temperature"
- "exposure_requirements"

Continuity

- "previous_shot_id"
- "next_shot_id"
- "screen_direction"
- "character_positions"
- "action_transition"
- "lighting_state"

These fields describe the conceptual shot model. Executable schemas must be implemented separately.

6. Spatial Continuity Rules

6.1 Screen Direction

Maintain consistent screen direction across connected shots.

If a character moves from left to right in one shot, the next shot must preserve the established direction unless a motivated camera or character movement changes it.

6.2 The 180-Degree Rule

Establish the scene's principal interaction axis.

Camera positions should generally remain on the same side of that axis to preserve screen direction.

Crossing the axis requires a motivated transition, such as:

- A continuous camera move.
- A neutral establishing shot.
- A deliberate axis-crossing shot.
- A clearly established change in character orientation.

6.3 Eyeline Continuity

Character eyelines must correspond to the established positions of other characters and important objects.

6.4 Movement Continuity

Character movement must remain compatible with camera framing and neighboring shots.

6.5 Environmental Anchors

Use fixed objects and architectural features to maintain spatial orientation.

7. Physical Feasibility Rules

Camera instructions must be checked for:

- Collision with characters or objects
- Impossible camera paths
- Unavailable camera space
- Sudden unexplained position changes
- Incompatible camera and subject movement
- Unrealistic acceleration
- Unmotivated lens changes
- Incorrect perspective assumptions

If a proposed camera path cannot be physically executed, redesign it or explicitly classify it as a stylized or simulated camera movement.

8. Video Prompt Handoff Requirements

The Cinematography Design Skill must provide Video Prompt Engineering with:

- Shot ID and duration
- Shot size
- Camera angle
- Camera position
- Lens and focal length
- Composition
- Camera movement type
- Movement direction and trajectory
- Movement speed
- Start and end framing
- Lighting configuration
- Exposure and color requirements
- Spatial continuity constraints
- Shot transition instructions

All essential instructions must be explicit enough to translate into a video-generation prompt.

9. Quality Validation

Camera Validation

- Is the camera position defined?
- Is the viewing direction clear?
- Is the selected shot size appropriate?
- Is the lens specification consistent with the intended perspective?

Movement Validation

- Is the trajectory understandable?
- Is the movement physically plausible?
- Are start and end positions defined?
- Is movement speed compatible with the shot duration?

Composition Validation

- Is the main subject identifiable?
- Is the visual hierarchy clear?
- Is sufficient movement space available?
- Are important objects visible when required?

Lighting Validation

- Are light sources identifiable?
- Is light direction consistent?
- Are exposure changes justified?
- Are connected shots visually compatible?

Continuity Validation

- Is screen direction preserved?
- Are character positions consistent?
- Are eyelines correct?
- Are camera and action transitions understandable?

10. Failure Conditions

The skill must flag:

- Undefined camera positions
- Contradictory movement instructions
- Impossible camera trajectories
- Unclear shot sizes
- Incompatible lens and framing requirements
- Broken screen direction
- Incorrect eyeline relationships
- Unexplained camera jumps
- Inconsistent lighting
- Unexplained exposure changes
- Composition conflicts
- Physically impossible camera interactions

Critical cinematography defects must be resolved before affected shots are approved for prompt generation.

11. Output Status

Every cinematography task must report:

- "PASS": Defined cinematography requirements have been reviewed and satisfied.
- "FAIL": One or more critical requirements remain unsatisfied.
- "BLOCKED": Missing information or resources prevent completion.
- "NOT RUN": The task has not been executed.

A cinematography design PASS does not prove that a video-generation model has reproduced the intended camera movement or lighting.

Actual generated footage must be inspected before making that claim.

12. Handoff Requirements

To Video Prompt Engineering

Provide complete shot specifications, camera movement instructions, lighting requirements, and continuity constraints.

To Editing and Assembly

Provide:

- Intended shot order
- Shot durations
- Transition requirements
- Visual continuity notes
- Required framing relationships

To Quality Validation

Provide:

- Cinematography acceptance criteria
- Shot specifications
- Camera movement plans
- Spatial continuity records
- Lighting requirements
- Known physical feasibility risks

13. Operating Rule

A cinematography plan is not complete merely because it contains cinematic terminology.

Every important camera instruction must describe an understandable position, framing, movement, lighting condition, or continuity requirement.

The final plan must be sufficiently precise for downstream prompt generation and subsequent visual inspection.

---

End of Skill Specification

## Structured Spatial Sequence Deliverable

M03 must produce one ordered `shot_spatial_sequence` artifact defined by `contracts/shot-spatial-sequence.schema.json`. Its `shot_order` is authoritative and must match the shot specs exactly. Include one `shot_context` for every shot with `shot_id`, `scene_id`, `axis_id`, and `camera_side`. Also include explicit `screen_direction`, `eyelines`, and `anchors` fields for every shot; use empty maps/arrays when no entry applies rather than omitting the category.

Record axis crossings, neutral establishing shots, camera-side changes, screen-direction reversals, eyeline changes, fixed environmental anchors, lighting changes, and lens changes with their required transition or evidence references. The downstream M04 module merges this artifact with M02's character/prop state sequence and validates the combined result.

## Machine-Readable Module Exchange Contract

This skill uses module ID `M03` and contract version `1.0.0`. Wrap module inputs and outputs in the common envelope defined by `contracts/module-envelope.schema.json`. Use only this module's declared output artifact types in `contracts/module-catalog.json`. Preserve artifact IDs, versions, source module/task IDs, and resolvable content references. Record consumed artifacts in `input_artifacts`; do not silently overwrite upstream decisions. Report PASS only after execution and evidence; otherwise use FAIL, BLOCKED, or NOT RUN as defined by the contract. See `docs/module-interface-contracts.md` for handoff requirements and versioning rules.

## Creator-first operating mode

Translate the story into camera instructions that a creator can understand and paste into a prompt.

- Choose framing, camera height, lens intention, movement, lighting, and focus to serve the story beat; do not add camera jargon for decoration.
- For each moving shot, describe a clear start, path/direction, speed or motion character, and end framing. If the model cannot reliably execute a complex move, simplify it and disclose the trade-off.
- Keep screen direction, the 180-degree axis, eyelines, spatial anchors, and light direction consistent across connected shots.
- Distinguish a real camera move from a change in framing or a cut. Never prescribe contradictory simultaneous moves.
- For casual, documentary, or home-video requests, preserve imperfect handheld operation, plausible autofocus/exposure behavior, natural available light, and unposed timing when appropriate. Do not apply a glossy cinema look by default.
- Do not generate a full shot-spatial data package for a one-shot task unless the user asks for it or continuity risk requires it.


- For a one-shot task, keep the camera plan concise. If the task proceeds through the typed M04/M06/M07 pipeline, emit only the minimum valid one-shot shot/context record required by the catalog, with empty non-applicable fields as the schema requires; do not build a multi-shot spatial package.

Creator-facing delivery: shot-by-shot camera plan in plain language, followed by a compact camera/lighting continuity lock for the final prompt.


## Dedicated Cinematography Artifact Schemas

Validate each typed M03 artifact against its own schema rather than reusing the generic shot specification:

```bash
python -m tools.validate_artifact --schema camera_plan --input path/to/camera-plan.json
python -m tools.validate_artifact --schema lighting_plan --input path/to/lighting-plan.json
python -m tools.validate_artifact --schema spatial_continuity_map --input path/to/spatial-continuity-map.json
```

The camera plan records story purpose, framing, camera height, lens intention, focus behavior, movement path/speed/start/end, and screen direction. The lighting plan records motivated sources, direction, quality, color temperature, exposure intention, and continuity anchors. The spatial map records scene orientation, spatial zones, character positions, and explicit movement paths. These schemas validate the authored plan structure; they do not prove that generated footage executed the plan correctly. That requires frame-by-frame visual review.



## Cross-artifact M03 cinematography validator

After creating the shot list, camera plan, lighting plan, spatial continuity map, and ordered shot-spatial sequence, run:

```bash
python -m tools.m03_bundle_validator \
  --shot-specs path/to/shot-specs.json \
  --camera-plan path/to/camera-plan.json \
  --lighting-plan path/to/lighting-plan.json \
  --spatial-map path/to/spatial-continuity-map.json \
  --shot-spatial-sequence path/to/shot-spatial-sequence.json
```

The validator checks shared project identity, exact shot IDs/order across shot specs, camera plan and spatial sequence, scene-to-lighting coverage, scene-to-space coverage, valid spatial zone adjacency/positions/routes, and camera axis/side agreement with the spatial context. It also checks that blocking subjects are represented in the scene spatial map when character positions are declared.

A PASS establishes cross-artifact plan consistency only. It does not establish that a rendered video obeys the camera, lighting, blocking, or spatial plan; rendered footage still requires visual inspection.
