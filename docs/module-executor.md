# External Module Adapter Executor

## Purpose

`tools/module_executor.py` provides a provider-neutral process boundary for executing one of the seven modules. It loads the canonical skill, resolves and reads declared input artifacts, sends a structured request to a configured external adapter process, validates the returned module envelope, persists output artifact JSON, computes artifact SHA-256 values, and writes an execution record.

It does not include an AI model, API key, Codex runtime, or media-generation service. A real configured adapter is required for model-backed execution.

## Adapter protocol

The executor starts the command from a JSON argv array using `subprocess.run` with no shell. It sends one JSON object to stdin containing:
- request and module identity;
- the canonical `skills/<slug>/SKILL.md` instructions;
- declared module output types;
- input artifact metadata, text content, and SHA-256;
- the required output protocol.

The adapter must write one JSON object to stdout:

```json
{
  "envelope": { "schema_version": "1.0.0" },
  "artifact_payloads": {
    "artifact-id-001": { "structured": "JSON payload" }
  }
}
```

The complete envelope must satisfy `contracts/module-envelope.schema.json`. The executor requires the envelope project/task/module identity and input artifact list to match the request, checks output types against the module catalog, and requires each artifact to have exactly one payload. It writes each payload to `artifacts/<artifact_id>.json`, sets its content reference and media type, computes SHA-256, and revalidates the envelope.

## Run

Prepare a request JSON conforming to `contracts/module-execution-request.schema.json` and a command JSON containing an argv array, for example:

```json
["python", "path/to/your_adapter.py"]
```

Then run:

```bash
python -m tools.module_executor \
  --request path/to/module-request.json \
  --adapter-command path/to/adapter-command.json \
  --output-dir path/to/module-output
```

The adapter inherits the calling process environment so secrets can be supplied through environment variables. The executor does not persist environment variables or adapter credentials. Never commit API keys or tokens.

## Execution states and limits

- A module envelope PASS is accepted only if the common validator accepts its status and evidence fields.
- FAIL, BLOCKED, and NOT RUN remain distinct and are not promoted to PASS.
- Input content references must be repository-relative and remain inside the workspace.
- Existing output directories are never overwritten.
- The executor validates the adapter's claims and artifact provenance; it cannot independently prove what model or external service the adapter used.

No real AI provider adapter has been configured or executed by the repository CI. The tests use a synthetic local adapter process to verify the protocol and persistence behavior.

## OpenAI-compatible chat adapter

The repository includes `adapters/openai_compatible_chat.py` for providers exposing the OpenAI-compatible Chat Completions endpoint. It sends JSON mode requests and returns the adapter protocol object expected by `tools.module_executor.py`.

Configure environment variables locally (never in Git):
- `AI_VIDEO_API_KEY`: provider key.
- `AI_VIDEO_MODEL`: exact model identifier from the provider.
- `AI_VIDEO_API_BASE_URL`: defaults to `https://api.openai.com/v1`.
- Optional `AI_VIDEO_HTTP_REFERER` and `AI_VIDEO_APP_TITLE` (sent as the optional `X-Title` attribution header) for OpenRouter.

For OpenRouter, use base URL `https://openrouter.ai/api/v1` and the model's provider/model slug. A key from an OpenAI-compatible gateway must be sent to that gateway's base URL, not automatically to the OpenAI endpoint. The adapter never writes the key into execution records.

Example command file:

```json
["python", "adapters/openai_compatible_chat.py"]
```

Copy `.env.example` to `.env`, replace the placeholders locally, and load the variables into the shell without committing `.env`. Check configuration without sending a request:

```bash
python -m adapters.openai_compatible_chat --check-config
```

This prints the endpoint host/model and confirms that a key is present, but always redacts the key and does not verify that the key is valid. Then run the normal module executor with the adapter command file. CI tests use a local HTTP mock; no live provider call, billing, or credential is exercised. This adapter uses Chat Completions for broad endpoint compatibility; OpenAI recommends the Responses API for new OpenAI-native projects, so a dedicated Responses adapter may be preferable where provider support permits.
