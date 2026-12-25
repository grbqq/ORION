# Provider Architecture

> Implementation status for this layer is recorded in
> [`docs/development/STATUS.md`](../development/STATUS.md). The provider package and
> its tests are implemented as of Phase 3.

## 1. Boundary

`orion-providers` is the only package that knows how to call a model provider. It
defines a small contract (`ModelProvider`) and two initial adapters:

- `DeepSeekProvider` — HTTPS adapter for DeepSeek Chat Completions.
- `MockProvider` — deterministic, offline provider for tests and explicitly labelled
  mock runs.

Research, agent, evaluation, and reporting code depend on the contract, never on an
SDK or HTTP response shape. A contract test confirms that the provider package does
not import FastAPI, SQLAlchemy, or any ORION application package.

## 2. Contract

```text
ModelProvider
  provider_name: str
  model_id: str
  supports_structured_output: bool
  supports_seed: bool
  async generate(GenerationRequest) -> ModelResponse
  async generate_structured(GenerationRequest, schema) -> StructuredGeneration[T]
  async aclose() -> None
```

### Request

`GenerationRequest` is a validated Pydantic model:

- `messages`: one or more `system`/`user`/`assistant` messages;
- optional `temperature` (0–2), `max_tokens` (1–32,768), `seed`, per-call
  `timeout_seconds`;
- `json_mode`;
- `metadata` (agent/task routing context, never sent to the provider).

### Response

`ModelResponse` carries:

- text content (untrusted data);
- `provider` and returned `model_id` (falling back to the configured ID);
- normalised `TokenUsage` with an `estimated` flag (only mock usage is estimated);
- total latency, `finish_reason`, provider request ID when present, and
  `retry_count`.

Validation happens at the boundary: malformed provider payloads raise typed errors,
not arbitrary dictionaries.

### Structured output

`ModelProvider.generate_structured(request, schema)`:

1. serialises the Pydantic schema and appends a JSON-Schema instruction to the last
   user message (the caller's request object is not mutated);
2. sets JSON mode and calls `generate`;
3. rejects truncated/incomplete completions before parsing;
4. tolerates Markdown code fences but rejects prose around the object;
5. validates with Pydantic and returns `StructuredGeneration(data, response)`.

Failures raise `ProviderStructuredOutputError` with safe validation details and a
`raw_content` attribute for an in-process repair attempt. The raw model output is
untrusted; it must never be logged or returned to an API client.

## 3. Error model

| Error | Code | HTTP status | Retry? |
| --- | --- | --- | --- |
| `ProviderConfigurationError` | `provider_not_configured` | 503 | No |
| `ProviderAuthenticationError` | `provider_authentication_failed` | 502 | No |
| `ProviderRateLimitError` | `provider_rate_limited` | 503 | Yes, then surfaced |
| `ProviderTimeoutError` | `provider_timeout` | 504 | Yes, then surfaced |
| `ProviderUnavailableError` | `provider_unavailable` | 503 | Yes, then surfaced |
| `ProviderRequestError` | `provider_invalid_request` | 502 | No |
| `ProviderResponseError` | `provider_invalid_response` | 502 | No |
| `ProviderStructuredOutputError` | `provider_structured_output_invalid` | 502 | Agent repair layer |

Provider error messages and details never include API keys, response bodies, or raw
provider errors. Only a status code, safe reason, validation locations/messages, and
bounded retry-after metadata may be exposed.

## 4. DeepSeek adapter

Endpoint: `POST {base_url}/chat/completions` with the current official base URL
`https://api.deepseek.com`. The adapter is OpenAI-compatible at the wire level but
isolated behind ORION's contract.

### Current API alignment (checked 2026-12-25)

The official DeepSeek documentation lists `deepseek-flash` and `deepseek-v4-pro` as
current model IDs and supports:

- `response_format: {"type": "json_object"}` for JSON mode (with an explicit JSON
  instruction required from the caller);
- an explicit `thinking` toggle (`enabled`/`disabled`). ORION defaults to `disabled`
  and exposes `thinking` in non-secret provider defaults;
- temperature, max_tokens, usage, finish_reason, and request IDs.

Reference: <https://api-docs.deepseek.com/api/create-chat-completion/>.

**Seed limitation:** the current Chat Completions API does not document a `seed`
field. ORION records a requested seed in experiment/run metadata but does **not**
transmit it to DeepSeek and does not claim deterministic sampling. `supports_seed` is
`False`.

### Retry and timeout policy

- Retry statuses: 408, 429, 500, 502, 503, 504.
- Retry transport errors: timeouts and HTTP transport failures.
- Defaults: 2 retries, exponential delay `0.5s × 2^attempt` capped at 8s; a numeric or
  HTTP-date `Retry-After` is honoured and capped at 30s.
- Per-call timeout default: 60s (bounded 1–600s); the request can override it.
- No retry for 4xx client/authentication errors or malformed 200 responses.
- Every retry is logged with provider, model, attempt, safe error code, status, and
  delay — never prompt/response body or credentials.
- `ModelResponse.retry_count` reports retries performed for that logical call.

### Usage and provenance

- Prompt/completion/total tokens are recorded when returned; missing values remain
  `None` rather than being invented.
- Returned model ID and provider request ID are recorded when available.
- The provider does not write to the database. Agent and experiment layers persist
  invocation/run records.

### Credentials

`DEEPSEEK_API_KEY` is read by the provider factory from environment-backed settings
and held only in the adapter instance. It is not written to the database, logs,
responses, or exceptions. The provider `repr` deliberately omits it. Base URLs with
embedded credentials, query strings, or fragments are rejected.

## 5. Mock provider

`MockProvider`:

- performs no network calls;
- returns scripted responses in order, or calls an optional sync/async responder that
  can inspect request metadata (e.g. `agent_role`);
- raises scripted exceptions (useful for failure-path tests);
- marks usage as `estimated=True` and never presents it as real token accounting;
- identifies itself as provider `mock` with model `mock-orion-v1` by default.

It is used for automated tests and for explicitly labelled mock runs. It does not
simulate DeepSeek's exact sampling; tests must not treat mock output as evidence of
real model behaviour.

## 6. Factory and configuration

`ProviderConfig` contains only non-secret data:

- `provider` (`deepseek` or `mock`);
- `model`;
- optional validated HTTP(S) `base_url`;
- defaults for temperature, max_tokens, timeout, retries, and thinking.

`build_provider(config, settings)` reads credentials from `settings` and returns a
`ModelProvider`. `orion_research` will map persisted `provider_configurations` rows to
`ProviderConfig`; agent code receives the constructed provider.

## 7. Extending to other OpenAI-compatible providers

Add an adapter implementing `ModelProvider`. Most OpenAI-compatible endpoints can
reuse the DeepSeek wire logic, but it is intentionally not exported as a generic
caller-facing client yet: provider-specific differences (model IDs, JSON mode support,
rate-limit headers, seed support, reasoning controls, token accounting) must be
reviewed and tested. Register the new provider in the factory and add contract tests.

A future local-model integration (e.g. an OpenAI-compatible server on the user's
machine) should implement the same contract; it must not leak the local endpoint or
credentials into research logic.

## 8. Testing and known limitations

Automated tests use `httpx.MockTransport` and scripted mock responses; they require no
API credits and perform no live calls. A live smoke test was **not** executed because
no DeepSeek credential is available in the environment. Coverage includes payload
construction, retries, Retry-After, timeouts, auth/request errors, malformed responses,
usage parsing, structured-output validation, credential non-leakage, and provider
import isolation.

Not implemented in the initial provider layer:

- streaming responses (SSE);
- native tool/function calling or provider-hosted web tools;
- a generic configurable OpenAI-compatible adapter for arbitrary base URLs via API;
- server-side API key storage or UI entry;
- provider-level persistence of every retry attempt (logical calls are persisted with
  retry counts; retry details are logged).
