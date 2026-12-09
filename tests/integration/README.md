# Integration Test Plan

Integration tests must execute actual module handoffs rather than merely describe them.

Minimum scenarios:

1. Story output is consumed by Character Design without losing character IDs, motivations, or scene references.
2. Character continuity constraints are consumed by Cinematography and Video Prompt Engineering.
3. Shot timing and physical action requirements are passed to Audio Design.
4. Audio cue timelines are consumed by Editing and Assembly with stable event IDs and time references.
5. Validation receives source artifacts, versions, and evidence references from every upstream module.

For each executed case, record the test ID, commit, environment, inputs, outputs, expected result, actual result, evidence, and status. These tests remain NOT RUN until executed.
