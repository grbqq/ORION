# ADR-0003: Workspace-scoped API keys; provider secrets remain environment-only

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

The first release is a local single-user research tool, but ORION is designed for
public open-source use and must include workspace boundaries. An unauthenticated
multi-user deployment must not be possible. The platform needs AI provider credentials
(initially DeepSeek) and a web client, and it must never leak secrets to the frontend,
logs, or the database. The original target API includes resource endpoints but does not
specify an authentication scheme.

## Decision

- Every business endpoint under `/api/v1` requires
  `Authorization: Bearer <orion_api_key>`; only health/readiness probes are public.
- An API key maps to exactly one workspace and its owner user. Keys are generated with
  a visible `orion_` prefix plus 256 bits of randomness, shown once at bootstrap, and
  stored only as a SHA-256 hash with a short searchable prefix. The default workspace
  and key are created by an explicit bootstrap command, never automatically by an
  unauthenticated endpoint.
- All resource queries are scoped by the authenticated workspace. Cross-workspace IDs
  return `404`. The API has no workspace-switching header; a key is bound to one
  workspace.
- Provider credentials (`DEEPSEEK_API_KEY`) are read from the environment at runtime.
  Provider configuration stored in the database contains only non-secret fields
  (provider, model, base URL, generation parameters). The Settings API reports whether
  a credential is present (boolean) and never returns it.
- API keys have hashed storage; no plaintext key is retrievable after creation. The web
  client stores its own API token in browser storage, offers disconnect, and never
  displays it after entry.
- No authentication bypass is provided by default. Tests create real hashed keys.

## Alternatives considered

1. **No authentication (local only).** Rejected: it would become an unsafe default when
   deployed and cannot demonstrate workspace isolation.
2. **JWT/OIDC with a user database and passwords.** More appropriate for a hosted
   multi-user service; adds account recovery, password hashing, and UI flows not
   required for the local first release.
3. **Storing provider API keys in the database, encrypted with a local key.** Would let
   users configure keys through the UI, but introduces key management and at-rest
   secret handling that is not justified for the initial release. Environment-only
   credentials are simpler to audit and can migrate to a secret manager later.
4. **Static global token from an environment variable.** Simple but maps poorly to
   multi-workspace and makes revocation/rotation awkward.

## Consequences

- Local setup requires one bootstrap command to obtain the first API key.
- The frontend has a connection screen and a Settings "disconnect" action.
- Multi-user deployment still needs per-user identity, key rotation/revocation UI,
  transport TLS, and deployment hardening; this ADR does not claim those are complete.
- Key compromise requires revocation in the database (an admin/CLI action in the first
  release) and rotation.
- Provider setup remains environment-based; the Settings page shows configured status
  and allows non-secret provider selection.
