# Workflow Engine

The catalog-driven workflow engine provides a deterministic routing and contract gate for the seven registered modules.

## Commands

List modules and declared outputs:

```bash
python -m tools.workflow_engine list-modules
```

Validate one module exchange envelope:

```bash
python -m tools.workflow_engine validate-envelope --input artifacts/M01/story-envelope.json
```

Check that an upstream module has supplied every artifact type required by a declared handoff:

```bash
python -m tools.workflow_engine check-handoff \
  --producer-envelope artifacts/M01/story-envelope.json \
  --consumer M02
```

Exit codes: `0` means the requested check passed, `1` means an envelope failed validation, and `2` means execution is blocked by invalid input, a missing edge, or an incomplete/non-PASS producer.

## Execution boundary

This is a real executable contract router, not an AI agent scheduler. It does not invoke the creative skills, call language or media-generation models, create missing artifacts, resolve remote asset URLs, or perform video/audio editing. It accepts a producer handoff only when the producer envelope validates, the producer status is PASS, output types are declared for that module, artifact provenance matches, and all catalog-required types for the selected edge are present. Integration tests against live creative module outputs remain NOT RUN.
