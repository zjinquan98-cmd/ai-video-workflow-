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
├── adapters/                         # External provider adapters
│   ├── openai_compatible_chat.py
│   ├── jimeng_visual.py
│   └── volcengine_video.py
├── .env.example                       # Placeholder-only local provider template
├── requirements-video.txt              # Optional official Volcengine Visual SDK dependency
├── .gitignore
├── .agents/skills/                 # Project-level Codex skill copies
├── skills/                         # Canonical skill specifications
├── contracts/
│   ├── module-envelope.schema.json
│   ├── video-generation-request.schema.json
│   ├── video-generation-manifest.schema.json
│   ├── shot-audio-context.schema.json
│   ├── module-execution-request.schema.json
│   ├── module-catalog.json
│   ├── workflow-run-plan.schema.json
│   ├── workflow-run-report.schema.json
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
│   ├── module_executor.py
│   ├── workflow_runner.py
│   ├── shot_request_builder.py
│   ├── video_task_queue.py
│   ├── video_task_worker.py
│   ├── media_archive.py
│   ├── validate_artifact.py
│   ├── workflow_engine.py
│   ├── continuity_engine.py
│   ├── merge_continuity_sequence.py
│   ├── media_hash.py
│   ├── media_frame_sampler.py
│   ├── visual_review_validator.py
│   ├── media_sync_analyzer.py
│   ├── media_qc_analyzer.py
│   ├── release_gate.py
│   └── video_generation_router.py
├── examples/
│   ├── continuity-sequence.example.json
│   ├── character-continuity-sequence.example.json
│   ├── shot-spatial-sequence.example.json
│   ├── sync-marker-set.example.json
│   ├── frame-sample-plan.example.json
│   ├── module-execution-request.example.json
│   ├── workflow-run-plan.example.json
│   ├── full-production-workflow-plan.example.json
│   ├── video-generation-request.example.json
│   ├── video-generation-manifest.example.json
│   └── shot-audio-context.example.json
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
│   ├── module-executor.md
│   ├── workflow-runner.md
│   ├── provider-setup.md
│   ├── video-platform-integration.md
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

## External module adapter

`tools/module_executor.py` can invoke a configured external agent process, provide the selected skill and declared inputs, validate its module envelope, persist JSON artifact payloads, and calculate their SHA-256 values. It uses a JSON argv array without a shell and does not store credentials.

```bash
python -m tools.module_executor \
  --request path/to/module-request.json \
  --adapter-command path/to/adapter-command.json \
  --output-dir path/to/module-output
```

The repository includes `adapters/openai_compatible_chat.py` and a placeholder-only `.env.example`. Copy it to `.env`, set `AI_VIDEO_API_KEY`, `AI_VIDEO_MODEL`, and `AI_VIDEO_API_BASE_URL`, then run `python -m adapters.openai_compatible_chat --check-config` to inspect a redacted configuration without a network request. For OpenRouter use `https://openrouter.ai/api/v1` and the provider/model slug; for OpenAI use `https://api.openai.com/v1`. The `.gitignore` excludes local `.env` files. CI uses a local HTTP mock, so no live provider request has been made. See [Module Executor](docs/module-executor.md).

## Multi-module workflow runner

`tools/workflow_runner.py` executes an ordered task plan through the configured external adapter. It resolves required upstream artifacts from the module catalog, verifies each producer-to-consumer handoff, passes the actual artifact files to the next task, and stops when a module is not PASS.

```bash
python -m tools.workflow_runner --plan examples/full-production-workflow-plan.example.json --dry-run
python -m tools.workflow_runner \
  --plan examples/workflow-run-plan.example.json \
  --adapter-command examples/openai-compatible-adapter-command.example.json \
  --output-root runs/example-wf
```

The example plan runs M01 then M02. A complete M01–M07 plan must follow the catalog dependency order. The runner does not itself provide an AI model; a configured provider adapter is required.

## Evidence-aggregated release gate

The M07 release gate combines complete structured continuity, frame-hash-bound visual review, measured audio onset, technical media QC, and source-video identity. It requires all evidence to refer to the same source-video SHA-256:

```bash
python -m tools.release_gate \
  --video path/to/rendered-video.mp4 \
  --continuity-sequence path/to/cross-shot-continuity-sequence.json \
  --frame-manifest path/to/frame-evidence/frame-evidence-manifest.json \
  --visual-review-report path/to/visual-review-report.json \
  --media-sync-report path/to/media-sync-report.json \
  --technical-qc-report path/to/media-technical-qc-report.json \
  --output path/to/release-gate-report.json
```

A PASS is possible only when every required check passes. Technical QC findings produce REVIEW_REQUIRED until editorially dispositioned; they are not automatically defects. The gate does not replace automated semantic vision or full end-to-end production testing.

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

The latest verified CI run is [Run #283](https://github.com/zjinquan98-cmd/ai-video-workflow-/actions/runs/48461956229): **164 unit tests and 4 ffmpeg/ffprobe integration tests passed**. The integration tests generated a synthetic MP4 and verified aligned audio onset, missing-event detection, and hash-addressed frame extraction, hash-verified visual review, and black/freeze/silence technical QC, and an evidence-aggregated release gate that exercises both PASS and REVIEW_REQUIRED outcomes. The scale test validated 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 event-backed transitions in **1.159 seconds**.

The multi-module runner tests execute a synthetic local adapter across M01→M02, verify persisted artifact handoffs and blocking behavior, and preflight the complete M01–M07 plan without network calls. This is not a live AI-provider run. The scale test uses synthetic structured data; neither test is generated-media acceptance.

## Acceptance status

Test results use four explicit states:

- **PASS** — actually executed and passed the declared criteria.
- **FAIL** — actually executed and failed one or more criteria.
- **BLOCKED** — execution was prevented by a documented blocker.
- **NOT RUN** — not executed.

Runtime discovery and invocation of skills in a real Codex project, AI/model-backed module execution, automatic retrieval/persistence of live module artifacts, automated visual event detection, phoneme/lip-sync alignment, generated-video visual continuity review, rendering, and audio mixing remain unimplemented or unverified. Audio onset measurement is implemented but still requires reviewer-supplied visual timestamps. See [Implementation Status](docs/implementation-status.md) for exact evidence and outstanding boundaries.

## Codex skill installation

Canonical skill specifications are stored under `skills/<skill-name>/SKILL.md`. Project-level discovery copies are stored under `.agents/skills/<skill-name>/SKILL.md`. Keep each pair byte-for-byte synchronized. Repository presence alone does not prove that a Codex runtime has discovered or invoked the skills.


## M04/M05 per-shot generation queue

The workflow runner can optionally compile a local per-shot queue after M04 and M05 both return PASS:

```bash
python -m tools.workflow_runner \\
  --plan examples/full-production-workflow-plan.example.json \\
  --adapter-command path/to/your-adapter-command.json \\
  --output-root runs/project-001 \\
  --build-video-queue
```

M04 must emit a `video_generation_requests` manifest with shot-specific visual continuity; M05 receives that exact manifest and emits `shot_audio_context` for the same ordered shot IDs. The compiler verifies both persisted payload hashes and merges the M05 sound/synchronization plan into each normalized request. The runner writes a queue and a separate queue-build report; this step is local-only and never submits paid provider jobs. The live-submit worker remains a separate explicit action. See [Video Platform Integration](docs/video-platform-integration.md).
