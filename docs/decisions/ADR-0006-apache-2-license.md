# ADR-0006: Apache License 2.0

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

ORION is intended as a public open-source research platform. It needs a permissive
license with an explicit patent grant and clear attribution/notice requirements. The
workspace contained no pre-existing ORION repository or license that would override
this choice.

## Decision

License ORION under the **Apache License, Version 2.0**. Include `LICENSE`, a `NOTICE`
only if attribution notices become necessary, and state the license in `pyproject.toml`,
`package.json`, and the README. Contributions are accepted under the same license as
described in `CONTRIBUTING.md`.

## Alternatives considered

1. **MIT.** Simpler and permissive but lacks an express patent grant. Apache-2.0 is
   more explicit for a research/software platform.
2. **GPL-3.0.** Strong copyleft; may discourage organizational adoption of a research
   infrastructure component. Not required.
3. **Dual license / no license.** No license would make the repository legally
   unusable for contributions and reuse.

## Consequences

- Redistribution must retain the license and notices and state changes.
- External dependencies must remain license-compatible; dependency review is part of
  CI/release checks.
- The license does not grant rights to third-party datasets or provider terms. Those
  remain governed by their own licenses/sources; example datasets must be clearly
  documented and synthetic or properly licensed.
