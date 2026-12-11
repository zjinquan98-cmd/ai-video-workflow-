# M04 Prompt Package Renderer

## Purpose

`tools.render_prompt_package` is the deterministic delivery/export step for an already approved M04 package. It writes one UTF-8 text file per shot and a JSON manifest containing target-route identity, reference asset IDs, prompt character counts, and SHA-256 hashes.

It deliberately copies each shot's `provider_prompt` verbatim. It does **not** translate or optimize prompts for Kling or Seedance, call a provider, upload assets, verify live account entitlements, or inspect generated media. Provider-specific prompt compilation remains a separate implementation task.

## Preconditions

The command validates all four M04 artifacts together:

- Video prompt package.
- Timed shot instructions.
- Generation constraints.
- Model compatibility report.

It then requires:

- A verified model version and identified interface.
- A non-empty adapter version for reproducible export.
- A non-empty provider prompt for every shot.
- Accurate Unicode code-point character counts.
- Unique shot IDs and contiguous ordered shot sequences.
- M04 cross-artifact consistency and a READY or READY_WITH_ADAPTATIONS compatibility report.

Any failure blocks export. No output files are written until validation succeeds.

## Usage

```bash
python -m tools.render_prompt_package \
  --prompt-package artifacts/video-prompt-package.json \
  --timed-instructions artifacts/timed-shot-instruction.json \
  --generation-constraints artifacts/generation-constraints.json \
  --compatibility-report artifacts/model-compatibility-report.json \
  --output-dir build/prompt-export
```

Successful output:

- `01-shot-id.txt`, `02-shot-id.txt`, etc.: copy-ready prompt text, one shot per file.
- `render-manifest.json`: package and route identity, per-shot reference IDs, character counts, and SHA-256 of the exact exported bytes.

Exit codes: 0 = export PASS; 1 = contract or readiness BLOCKED; 2 = unreadable input or filesystem error.

## Evidence boundary

A successful export proves only that the supplied M04 artifacts passed their structural and cross-artifact checks and that prompt text was deterministically written. It does not prove that Kling, Seedance, or any other provider accepted the prompt or generated the intended video.
