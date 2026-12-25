# ADR-0009: Provider contract aligned with the current DeepSeek API

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

ORION needs a provider-independent model contract, a DeepSeek adapter, and an offline
mock provider. Requirements include timeouts, bounded retries, rate-limit handling,
usage metadata, structured output, configurable generation parameters, and no
credential leakage. The current DeepSeek Chat Completions API (checked 2026-12-25)
lists `deepseek-flash` and `deepseek-v4-pro` as model IDs, supports JSON mode and an
explicit thinking toggle, and does not document a `seed` field. The target machine has
no DeepSeek credential available for live verification.

## Decision

- Define `ModelProvider` with `generate`, `generate_structured`, model identity,
  `supports_structured_output`, `supports_seed`, and async resource cleanup. Use typed
  `GenerationRequest` / `ModelResponse` / `TokenUsage` objects and typed provider
  errors.
- Implement `DeepSeekProvider` directly over HTTPX against `/chat/completions`; do not
  add a provider SDK for the initial integration. Validate responses at the boundary.
- Align the default model with the current API (`deepseek-flash`; `deepseek-v4-pro`
  is configurable). Model IDs remain configuration, not hardcoded in research logic.
- Send an explicit `thinking` toggle; default to disabled for predictable, cheaper
  agent steps. It is configurable in non-secret provider defaults.
- Use JSON mode plus an appended JSON-Schema instruction for structured output.
  Tolerate Markdown fences; reject prose and truncated/incomplete responses.
- Do **not** transmit a requested seed to DeepSeek, because the current API does not
  expose one. Record seed requests as requested, not honoured, and document the
  nondeterminism limitation. `supports_seed = False`.
- Handle retries inside the adapter for 408/429/5xx and transport timeouts/errors with
  bounded exponential backoff and `Retry-After`; do not retry 4xx auth/request errors
  or malformed 200 responses. Persist one logical invocation per agent call; retry
  details are safely logged and the count is returned.
- Keep credentials environment-only and hold them only in the adapter instance. Logs
  and errors never include prompts, responses, or credentials.
- Keep the mock provider offline, scripted, and clearly labelled; its usage is marked
  estimated.
- Verify the adapter with `httpx.MockTransport`; live calls remain an optional,
  explicitly recorded smoke test that requires credentials.

## Alternatives considered

1. **Use the OpenAI Python SDK.** Convenient, but adds a dependency and couples ORION
   to one wire contract; HTTPX is already required and gives explicit timeout/retry
   control. Revisit if many OpenAI-compatible providers make shared transport
   worthwhile.
2. **Send `seed` anyway.** Some OpenAI-compatible endpoints accept it, but the current
   DeepSeek API does not document it. Sending an undocumented parameter and claiming
   reproducibility would be misleading.
3. **Leave thinking mode at the API default.** The API defaults to thinking enabled
   when omitted; that increases cost/latency and interacts with temperature. An
   explicit configurable default is more transparent. Users can enable it.
4. **Default to `deepseek-chat`.** This ID is not in the current official model list.
   Using the current documented IDs avoids silently broken defaults.
5. **Record a database row per retry.** More granular, but requires provider-to-DB
   callbacks; retries are logged with safe metadata and counted for now. This can be
   added later without changing the contract if needed.
6. **Native structured-output/tool calling.** Not required for the initial typed agent
   pipeline; JSON mode + schema validation is portable and sufficient. Tool calling
   is deliberately not exposed to agents.

## Consequences

- The provider package has no dependency on ORM or workflow code and can be tested in
  isolation.
- Requested seeds are recorded but never represented as provider-honoured determinism.
- Model IDs and thinking mode must be kept under configuration review when providers
  change; `.env.example` documents the current defaults.
- No streaming, tool use, native JSON Schema enforcement, or generic arbitrary base
  URL configuration is claimed.
- A live DeepSeek call remains unverified until a credential is supplied; tests prove
  the wire adapter against recorded mock responses, not DeepSeek's production
  behaviour.
