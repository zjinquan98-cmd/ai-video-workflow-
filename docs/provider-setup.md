# Provider Setup

## OpenAI

Set the base URL to `https://api.openai.com/v1`, select a model available to your API project, and provide the key through `AI_VIDEO_API_KEY` in the local environment.

## OpenRouter

Set the base URL to `https://openrouter.ai/api/v1`, use an API key created by OpenRouter, and set `AI_VIDEO_MODEL` to the exact `provider/model` slug shown in its model catalog. OpenRouter documents an OpenAI-compatible Chat Completions endpoint and optional `HTTP-Referer` / `X-Title` headers. See [OpenRouter setup guide](https://openrouter.ai/blog/tutorials/any-coding-agent/).

## Configure safely

1. Copy `.env.example` to `.env`.
2. Replace the API key and model placeholder locally.
3. Ensure `.env` remains ignored by Git.
4. Load the variables into the environment used to run the adapter.
5. Run `python -m adapters.openai_compatible_chat --check-config`.

The check reports the API base host, model, and whether a key is present. It redacts the key and does not make a network request or validate that the key works. Never paste the key into GitHub files or ChatGPT messages.

## Run one module

Create a module execution request and command file, then run `tools.module_executor`. The provider adapter calls Chat Completions with JSON mode. OpenAI's current API docs recommend Responses for new OpenAI-native projects; this Chat Completions adapter is retained for broad OpenAI-compatible gateway support. See [OpenAI Chat Completions API](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) and [Structured Outputs / JSON mode](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat).

CI uses a local HTTP mock. No live provider request or billing is part of repository CI.
