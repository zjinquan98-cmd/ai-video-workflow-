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

## Execution boundary

The runner orchestrates only the configured external adapter process. A local mock adapter test proves handoff routing and artifact persistence, not that an actual model or Codex runtime has been connected. A live provider request is required before model-backed execution can be marked as run.
