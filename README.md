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

## Executable continuity pipeline

The repository includes:

- `tools/continuity_engine.py`: validates character/prop state lineage, event-backed changes, camera/spatial continuity, and strict coverage.
- `tools/merge_continuity_sequence.py`: deterministically merges M02 character/prop states with M03 shot specs and spatial contexts.

M02 and M03 produce separate typed JSON artifacts. Merge them:

```bash
python -m tools.merge_continuity_sequence \
  --character-input examples/character-continuity-sequence.example.json \
  --spatial-input examples/shot-spatial-sequence.example.json \
  --output cross-shot-continuity-sequence.json
```

Then run strict structured acceptance:

```bash
python -m tools.continuity_engine \
  --input cross-shot-continuity-sequence.json \
  --require-complete
```

The engine checks:

- Character identity references, appearance revisions, and per-character state lineage.
- Event-backed changes to costume, accessories, physical condition, action, scene, position, and orientation.
- Prop ownership, state, location, disappearance, re-entry, and transfer-event provenance.
- 180-degree axis crossings and explicit neutral establishing shots.
- Screen direction, eyelines, fixed environmental anchors, and camera-side consistency.
- Camera path endpoints and average speed, camera-position joins, action-cut blocking, lighting changes, and lens changes.
- Explicit PASS/PARTIAL/NOT RUN coverage, with generated-media visual inspection always NOT RUN.

The merger requires exact project ID and shot-order agreement, one shot spec and one spatial context per ordered shot, validates the combined data, writes atomically, and validates the persisted output again. A structured PASS does not prove that generated footage visually matches the records.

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
│   ├── shot-spatial-sequence.schema.json
│   ├── audio-cue.schema.json
│   ├── edit-timeline.schema.json
│   ├── sync-marker-set.schema.json
│   ├── media-sync-report.schema.json
│   ├── frame-sample-plan.schema.json
│   ├── media-frame-evidence.schema.json
│   ├── visual-review-input.schema.json
│   ├── visual-review-report.schema.json
│   ├── media-technical-qc-report.schema.json
│   └── release-gate-report.schema.json
├── tools/
│   ├── validate_artifact.py
│   ├── workflow_engine.py
│   ├── continuity_engine.py
│   ├── merge_continuity_sequence.py
│   ├── media_hash.py
│   ├── media_frame_sampler.py
│   ├── visual_review_validator.py
│   ├── media_sync_analyzer.py
│   ├── media_qc_analyzer.py
│   └── release_gate.py
├── examples/
│   ├── continuity-sequence.example.json
│   ├── character-continuity-sequence.example.json
│   ├── shot-spatial-sequence.example.json
│   ├── sync-marker-set.example.json
│   └── frame-sample-plan.example.json
├── docs/
│   ├── architecture.md
│   ├── acceptance-policy.md
│   ├── module-map.md
│   ├── module-interface-contracts.md
│   ├── workflow-engine.md
│   ├── continuity-engine.md
│   ├── media-sync-analyzer.md
│   ├── media-frame-evidence.md
│   ├── media-technical-qc.md
│   ├── visual-review-validator.md
│   ├── release-gate.md
│   ├── implementation-status.md
│   └── skill-installation.md
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── stress/
│   └── README.md
└── .github/workflows/
    └── skill-layout-tests.yml
```

## Measured media synchronization

For real rendered media, first mark visual event times during frame-by-frame review. Then run:

```bash
python -m tools.media_sync_analyzer \
  --video path/to/rendered-video.mp4 \
  --markers path/to/reviewed-sync-markers.json \
  --output path/to/media-sync-report.json
python -m tools.validate_artifact --schema media_sync_report --input path/to/media-sync-report.json
```

The analyzer uses ffprobe/ffmpeg to extract the actual audio track and measure RMS onset against reviewer-supplied visual timestamps. It does not infer visual events or measure phoneme-level lip sync. A successful synthetic integration test does not mean a production video has been inspected.

The frame sampler extracts timestamped frames with SHA-256 evidence. The visual review validator requires human-authored PASS/FAIL/BLOCKED/NOT RUN assessments for identity, wardrobe, props, screen direction, eyeline, spatial, lighting, and camera continuity, tied to the exact frame hashes. It validates evidence integrity and completeness, not the semantic correctness of the review.

The technical QC analyzer detects black intervals, frozen frames, silence, and sample-level volume. Findings require editorial disposition and are not automatically defects.

## Frame evidence collection

After reviewing the shot list, prepare a frame-sample plan and extract representative frames from the actual rendered video:

```bash
python -m tools.media_frame_sampler \
  --video path/to/rendered-video.mp4 \
  --plan path/to/frame-sample-plan.json \
  --output-dir path/to/frame-evidence
python -m tools.validate_artifact --schema media_frame_evidence --input path/to/frame-evidence/frame-evidence-manifest.json
```

The manifest contains selected timestamps, shot IDs, image dimensions, SHA-256 hashes, and tool versions. This produces auditable frame evidence, not an automated visual continuity verdict.

## Objective technical media QC

Run FFmpeg-based technical inspection on an actual rendered video:

```bash
python -m tools.media_qc_analyzer \
  --video path/to/rendered-video.mp4 \
  --output path/to/media-technical-qc-report.json
python -m tools.validate_artifact --schema media_technical_qc_report --input path/to/media-technical-qc-report.json
```

It reports black, freeze, and silence intervals plus sample-level audio volume. Detected intervals are `REVIEW_REQUIRED`, not automatic defects, because they may be intentional. It does not assess narrative or visual continuity and does not certify loudness standards.

## Evidence-linked visual review

For each extracted frame, reviewers record PASS/FAIL/BLOCKED/NOT RUN for identity, wardrobe, prop continuity, screen direction, eyeline, spatial continuity, lighting, and camera continuity. Validate the review against the exact frame evidence:

```bash
python -m tools.visual_review_validator \
  --manifest path/to/frame-evidence/frame-evidence-manifest.json \
  --review path/to/visual-review-input.json \
  --output path/to/visual-review-report.json
python -m tools.validate_artifact --schema visual_review_report --input path/to/visual-review-report.json
```

The tool verifies frame hashes and complete review coverage. It validates human-authored assessments; it is not an automated vision model.

## Evidence-aggregated release gate

The M07 release gate combines complete structured continuity, frame-hash-bound visual review, measured audio onset, technical media QC, and source-video identity. It requires all evidence to refer to the same source-video SHA-256:

```bash
python -m tools.release_gate \
  --video path/to/rendered-video.mp4 \
  --continuity-sequence path/to/cross-shot-continuity-sequence.json \
  --frame-manifest path/to/frame-evidence/frame-evidence-manifest.json \
  --visual-review-report path/to/visual-review-report.json \
  --visual-review-input path/to/visual-review-input.json \
  --media-sync-report path/to/media-sync-report.json \
  --technical-qc-report path/to/media-technical-qc-report.json \
  --kling-acceptance-bundle path/to/kling-acceptance/acceptance-bundle.json \
  --kling-task-result path/to/kling-task-result.json \
  --kling-download-report path/to/kling-download-report.json \
  --output path/to/release-gate-report.json
```

A PASS is possible only when every required check passes. Technical QC findings produce REVIEW_REQUIRED until editorially dispositioned; they are not automatically defects. For non-Kling media, omit the three Kling flags; for Kling media, supply the acceptance bundle and original task/download evidence together. The gate binds provider identity, exact video bytes, container metadata, QC/frame-manifest hashes, and provider/download/FFprobe duration agreement. The gate does not replace automated semantic vision or full end-to-end production testing.

## M07 governance bundle

After the release gate, validate the test report, evidence bundle, release decision, and defect dispositions as one traceable graph. Supplying an evidence root re-hashes every referenced file:

```bash
python -m tools.m07_bundle_validator \
  --test-report path/to/test-report.json \
  --evidence-bundle path/to/evidence-bundle.json \
  --release-decision path/to/release-decision.json \
  --defect-record path/to/defect-record.json \
  --evidence-root path/to/evidence-root
```

Repeat `--defect-record` for additional defects; omit it when there are none. The validator does not run tests or inspect media. See [M07 Governance Bundle Validation](docs/m07-governance.md) for the evidence graph, approval rules, and exit states.

## Testing

Install development dependencies:

```bash
python -m pip install -r requirements-dev.txt
```

Run unit tests, the ffmpeg media integration tests, and the deterministic scale test:

```bash
python -m unittest discover -s tests/unit -v
python -m unittest discover -s tests/integration -v
python tests/stress/test_continuity_scale.py
```

The latest verified CI run is [Run #1753](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48796361423): **62 workflow/handoff tests, 569 unit/artifact tests, and 50 ffmpeg/ffprobe integration tests passed**, and the continuity scale stress test passed. Integration coverage includes M06 separate-audio synchronization and M07 release-gate plus governance-bundle end-to-end tests using synthetic media and provider evidence. The release-gate integration verifies actual FFmpeg/FFprobe measurements, frame-hash-bound human review, technical QC, Kling task/download identity, evidence hashes, duration/container checks, and the M07 governance validator's byte rehashing, including edited-video and final-audio candidate assets, exact test-report references, defect-retest status reconciliation, unique evidence paths, and rejection of unsupported candidate types, and Codex runtime invocation-trace status binding. The M06 cut-only FFmpeg renderer now has real synthetic-media integration coverage for export manifests, measured output properties, sample-grid audio placement, source-range/hash validation, destination safety, unsupported audio transitions, and failed continuity status.

The scale test uses synthetic structured data. It is not a live creative-module integration test or generated-media acceptance test.

## Acceptance status

Test results use four explicit states:

- **PASS** — actually executed and passed the declared criteria.
- **FAIL** — actually executed and failed one or more criteria.
- **BLOCKED** — execution was prevented by a documented blocker.
- **NOT RUN** — not executed.

Runtime discovery and invocation of skills in a real Codex project, AI/model-backed module execution, automatic retrieval/persistence of live module artifacts, automated visual event detection, phoneme/lip-sync alignment, generated-video visual continuity review, rendering, and audio mixing remain unimplemented or unverified. Audio onset measurement is implemented but still requires reviewer-supplied visual timestamps. See [Implementation Status](docs/implementation-status.md) for exact evidence and outstanding boundaries.

## Creator-first workflow

The seven specialist skills can be used as a lightweight creative assistant or as a full production workflow. See [Creator-First Workflow](docs/creator-first-workflow.md) for task routing, prompt compilation, model-adaptation rules, and the boundary between prompt design and actual media verification.


- [Seedance Model Adapter](docs/seedance-model-adapter.md) — task-specific prompt design for Seedance workflows.
- [Creative Pressure Test 01 — The Kitchen Light](docs/creative-pressure-test-01-kitchen-light.md) — integrated seven-skill test with a copy-ready Seedance prompt and explicit validation status.

## Codex skill installation

Canonical skill specifications are stored under `skills/<skill-name>/SKILL.md`. Project-level discovery copies are stored under `.agents/skills/<skill-name>/SKILL.md`. Keep each pair byte-for-byte synchronized. Repository presence alone does not prove that a Codex runtime has discovered or invoked the skills.
