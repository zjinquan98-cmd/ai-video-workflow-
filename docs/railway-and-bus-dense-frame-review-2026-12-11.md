# Dense Frame Review — Railway IN-004 and Bus IN-006 — 2026-12-11

## Review method and limits

This is a preliminary visual inspection note based on decoding the original Library MP4 bytes and sampling at 2 frames per second (0.5-second intervals). It is not a formal reviewer-authored M04 visual-review input, not a complete frame-by-frame inspection, and not a production release decision. Exact candidate SHA-256 values are from `production-media-inventory-2026-12-11.md`.

## IN-004 — 12473.mp4 — 15.000 seconds

### Observed sequence

- 0.0–0.5 s: empty railway/valley establishing composition.
- 1.0–9.5 s: one passenger train enters from the distant left and advances through the composition; by 9.5 s the train occupies the foreground and is exiting the view.
- 10.0–10.5 s: the railway is empty again.
- 11.0–14.5 s: a train with matching red locomotive / passenger consist appears again at the same distant entry region and repeats the approach through the same composition.

### Finding

The clip contains two train-entry/pass sequences separated by an empty-track reset. The second sequence is visually similar in train identity, camera composition, track and direction to the first. This is stronger evidence of a repeated action/reset than the earlier sparse sampling showed.

If the intended shot is one uninterrupted train pass, this is a **continuity FAIL**: the train leaves, the track resets to empty, then a matching train re-enters. If the intent is two passes, a time jump, or an intentional loop, that edit/story intent has not been supplied and needs an explicit shot plan. Do not classify it as a single continuous pass without resolving that intent.

### Review status

- Repeated train-pass/reset: **OBSERVED**.
- Single-pass continuous action: **FAIL**.
- Intentional two-pass edit: **NOT DETERMINED**.
- Formal eight-category visual review: **NOT RUN**.
- M04/M07 release acceptance: **NOT RUN**.

## IN-006 — 12551.mp4 — 15.042 seconds

### Observed sequence

- 0.0–2.0 s: a man stands under a bus shelter in rain, looking down toward a handheld object; the roadway is initially empty.
- 2.5–4.5 s: a blue bus approaches from the background and moves into the foreground beside the waiting man.
- 5.0–12.5 s: the bus continues moving past the shelter. Its passenger doorway is visibly open across multiple sampled frames while the vehicle is still moving. A passenger in a red hooded garment is visible seated near the doorway.
- 13.0–15.0 s: the bus clears the frame; the man remains at the stop and is still outside. No boarding action is visible in the sampled sequence.

### Finding

The man does not visibly board the bus. The bus passes the stop while the doorway appears open for an extended portion of its movement. If the intended event is a normal passenger pickup, the current sequence does not show a completed stop-and-board action and raises a vehicle-door/vehicle-motion plausibility issue. If the intent is that the bus passes without stopping, the open doorway during motion is still a potential physical-continuity defect.

The red-clad passenger remains visible inside the bus near the doorway in the sampled frames. This establishes a visible passenger presence, but does not establish any interaction with the man outside.

### Review status

- Man remains outside; no boarding observed: **OBSERVED**.
- Bus passes while doorway appears open: **OBSERVED; physical plausibility concern**.
- Intended narrative (bus picks up passenger vs passes without stopping): **NOT DETERMINED**.
- Formal eight-category visual review: **NOT RUN**.
- Lip-sync / dialogue intelligibility / A/V sync: **NOT RUN**.

## Required next steps

1. Obtain the intended shot description for each clip: single pass, repeated pass, bus pickup, or bus passes without stopping.
2. For IN-004, either split the two passes into separately identified shots or revise/regenerate the clip if one continuous pass is required.
3. For IN-006, decide whether the bus should stop and close doors before departure, or pass with doors closed; then inspect the entire doorway/vehicle movement at frame-level temporal density.
4. Assign project IDs, video asset IDs and shot IDs only after source-project mapping is confirmed.
5. Generate hash-bound frame-sample plans and manifests, and obtain an accountable reviewer-authored eight-category visual assessment.

No provider provenance, reviewer approval, release gate PASS, or M07 production acceptance is claimed by this note.
