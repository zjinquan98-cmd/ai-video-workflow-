# AI Video Workflow — Remaining Delivery Roadmap

Last updated: 2026-12-10

The project is in its final four delivery stages. The goal is a practical Muse / 即梦 / LibTV video workflow, not an indefinitely expanding software platform.

## Stage 4 — Render provenance and execution evidence

**Software implementation: substantially complete. Real renderer attestation: NOT VERIFIED.**

Implemented:
- Hash-bound final MP4 receipt with measured duration and delivery-profile conformance.
- Exact M06 timeline snapshot and source-asset lineage.
- Deterministic source/render paired-frame evidence, re-extracted at release time.
- M07 revalidation that blocks stale final video, timeline, source assets, or paired-frame evidence.

Remaining acceptance:
- Obtain a real renderer-native export log/project record from a supported editor or platform and verify its authenticity and mapping to the final MP4.
- The current renderer name/version is operator-declared; it is not a signed renderer attestation.
- A real production render must be used before this stage can be marked fully accepted.

## Stage 5 — Temporal and visual quality acceptance

**Implementation: IN PROGRESS; CI and real-media acceptance pending.**

Implemented:
- Five ordered summary frames per clip.
- Dense motion sampling at a configurable interval (default 0.5 seconds).
- Dense sampling around adjacent cut boundaries (default ±0.5 seconds at 0.1-second intervals).
- Hash-bound images and HTML review worksheet, with deterministic release-time regeneration.
- Human review categories per clip: motion coherence, physical plausibility, temporal stability, anatomy/geometry stability, prompt adherence, and style fidelity.
- Temporal review status surfaced by the unified offline media acceptance pipeline and enforced by M07.

Remaining acceptance:
- Finish CI verification for the integrated pipeline and release-gate path.
- Review an actual Muse/即梦/LibTV video at normal playback speed; synthetic FFmpeg fixtures do not count.
- Confirm the rubric catches real motion defects, flicker, geometry drift, implausible movement, prompt deviations, and style drift.

## Stage 6 — Live platform workflow acceptance

**NOT VERIFIED as a complete cross-platform workflow.**

Scope:
- Muse: verify prompt handoff, generation result retrieval, actual output metadata, archive and review path.
- 即梦: verify supported generation settings, reference handling, output retrieval and archive path.
- LibTV: verify prompt handoff, output retrieval, metadata and archive path.
- Confirm failure/retry behavior, asset identity and task-to-output lineage.

Rules:
- Never submit a paid generation, buy credits, top up, or subscribe without explicit user approval.
- Distinguish live provider capability from adapter preflight and synthetic tests.
- Record account-specific quota behavior only as a scoped observation, not a platform-wide guarantee.

## Stage 7 — Final integration and user handoff

**NOT STARTED.**

Acceptance:
- One canonical workflow from prompt package to generation handoff, asset archive, edit timeline, technical QC, visual/temporal review, release gate and delivery bundle.
- Clear mobile-first instructions with minimal manual steps.
- A clean example project that can be repeated without editing Python source.
- Final audit of permissions, cost boundaries, evidence provenance, documentation and known limitations.

## Completion rule

A stage is complete only when its stated acceptance criteria are met and recorded. Passing CI proves software behavior against its fixtures; it does not prove a real platform integration or the quality of a real generated video. Unknown or unavailable evidence remains NOT VERIFIED.
