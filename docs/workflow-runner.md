# Multi-module Workflow Runner

## Purpose

`tools/workflow_runner.py` runs an ordered list of module tasks through a configured external adapter. For each consumer task it reads incoming edges from `contracts/module-catalog.json`, requires prior PASS producer envelopes, validates each handoff with `WorkflowEngine.check_handoff`, resolves required artifact files, and passes their workspace-relative references into the next module execution request.

## Example

```bash
python -m tools.workflow_runner \\
  --plan examples/workflow-run-plan.example.json \\
  --adapter-command examples/openai-compatible-adapter-command.example.json \\
  --output-root runs/example-wf
```

The short example plan executes M01 then M02. The complete M01–M07 plan template is `examples/full-production-workflow-plan.example.json`. Preflight it without API calls:

```bash
python -m tools.workflow_runner --plan examples/full-production-workflow-plan.example.json --dry-run
```

The full production plan lists M01 through M07 in topological order, with task-specific instructions. The dry run checks catalog dependency order and performs no adapter invocation or network request. The runner does not silently invent missing inputs: if a required producer task or artifact is absent, it marks the consumer BLOCKED and does not run later tasks.

## Output layout

```text
runs/<workflow-id>/
├── <task-id>/
│   ├── module-envelope.json
│   ├── execution-record.json
│   └── artifacts/*.json
└── workflow-run-report.json
```

The runner protects existing output roots. Generated run directories are ignored by Git. The report records per-task status, output directory, artifact count, and non-secret adapter metadata.

## Optional per-shot video queue stage

After the configured module sequence, pass `--build-video-queue` to compile a local queue from successful M04 and M05 outputs:

```bash
python -m tools.workflow_runner \\
  --plan examples/full-production-workflow-plan.example.json \\
  --adapter-command path/to/adapter-command.json \\
  --output-root runs/project-001 \\
  --build-video-queue
```

M04 must emit `video_generation_requests`; the catalog passes that artifact to M05, which must emit `shot_audio_context` for the exact same ordered shot IDs. The compiler verifies both envelopes and payload hashes, then merges shot-specific character, wardrobe, prop, spatial, camera, lighting, sound, and synchronization constraints into each queued request. The output root receives `video-generation-requests.json`, `video-queue.json`, and `video-queue-build-report.json`. If either producer did not PASS or shot identity/order differs, the sidecar report is BLOCKED. This stage performs no provider calls and does not enable paid generation. See `docs/video-platform-integration.md` for guarded dispatch, polling, and manual-result completion.

## Execution boundary

The runner orchestrates only the configured external adapter process. A local mock adapter test proves handoff routing and artifact persistence, not that an actual model or Codex runtime has been connected. A live provider request is required before model-backed execution can be marked as run.
