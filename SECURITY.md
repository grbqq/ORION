# Security Policy

## Reporting a vulnerability

Do not open a public issue for a vulnerability that could expose workspaces, credentials,
or arbitrary execution. Report it privately to the maintainers through the repository's
private security advisory channel. Include affected versions, reproduction steps, and
impact. Do not include real credentials or personal data.

## Security model

- **Authentication:** workspace API keys issued by `orion-bootstrap`, stored only as
  SHA-256 hashes. A key maps to exactly one workspace. Missing/invalid/revoked keys get
  `401`; cross-workspace object access returns `404`.
- **Secrets:** provider credentials come from environment variables only. They are never
  accepted by API endpoints, stored in the database, logged, or returned. Provider
  settings APIs expose only model names and non-secret generation defaults.
- **Execution:** experiments use only explicitly registered implementations with strict
  parameters. Model-generated code, scripts, URLs to execute, and filesystem paths are
  never executed. Workflow/model outputs are parsed as data and schema-validated.
- **Inputs:** agent inputs are labelled as untrusted JSON; source text and abstracts are
  not treated as instructions. The graph/report UIs and HTML exports sanitize markup.
- **Artifacts:** content-addressed local storage, SHA-256 checksums, path confinement,
  and workspace-scoped artifact queries.
- **Data:** request/response logs redact known secret patterns; error messages are safe
  and bounded. API keys are shown once by bootstrap.

## Accepted dependency advisories

As of 2026-12-25, `pip-audit` reports **CVE-2026-137940** in Pillow 13.0.0, a
transitive dependency of ReportLab used for text-only PDF report export. No fixed
Pillow release is available from PyPI at the time of writing. ORION's PDF renderer
embeds text and a bundled font; it does not accept or process untrusted images through
Pillow. The advisory is therefore accepted with this documented rationale and excluded
from the CI audit gate; it must be revisited as soon as a fixed release exists. CI runs
`pip-audit --skip-editable --ignore-vuln CVE-2026-137940`; removing Pillow/ReportLab or
upgrading to a fixed release is required before a security sign-off.

## Supported versions

The project is at `0.1.0` and has no long-term support branch yet. Security fixes apply
to the current `main` line.

## Known limitations

- No role-based access control: every API key in a workspace has workspace-level access.
- Audit records are not tamper-evident at rest; a database administrator can modify them.
- Rate limiting is configured but not enforced.
- In-process background workflow tasks are not durably queued and can be interrupted by a
  process restart.
- Metadata verification is a bounded heuristic and does not establish semantic support.
- Dependency auditing runs in CI with `pip-audit`; new advisories require maintainer
  action.

## Safeguards for deployments

- Use PostgreSQL 16 and TLS in production; restrict the API and database network paths.
- Keep `DEEPSEEK_API_KEY` in a secret manager/environment, never in `.env` committed to
  Git.
- Configure `ORION_ALLOWED_ORIGINS`/`ORION_ALLOWED_HOSTS` explicitly; production forbids
  wildcard origins.
- Run ORION as a non-root user; mount only the intended storage root.
- Back up PostgreSQL and the artifact root together; they are both required for
  reproducibility.
