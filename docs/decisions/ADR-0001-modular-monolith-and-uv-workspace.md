# ADR-0001: Modular monolith packaged as a uv workspace

- **Status:** Accepted
- **Date:** 2026-12-25
- **Deciders:** ORION architecture group

## Context

ORION must start as a coherent, testable platform without distributed infrastructure.
The requested target tree separates `packages/core`, `packages/research`,
`packages/literature`, and other modules. A single `src/orion` tree would be simpler,
but the modules must be independently testable and have explicit dependency
boundaries. The development machine is a 16 GiB Apple Silicon laptop without Docker or
a system PostgreSQL; the project still needs a reproducible Python environment and a
public open-source layout.

## Decision

Use a **modular monolith** with a **uv workspace**. Each requested module is an
installable distribution under `packages/<module>/` (and `infrastructure/`) with its
own `pyproject.toml` and a `src/orion_<module>/` import package. The web application is
a standalone npm package under `apps/web`. The API and worker are separate workspace
packages. A root lockfile (`uv.lock`) pins all Python dependencies.

The requested tree is preserved at the top level (`apps/`, `packages/`, `infrastructure/`,
`docs/`, etc.). The code-level deviation is the addition of `src/orion_<module>/`
inside each package and the `orion_` import prefix. This avoids installing a generic
top-level Python package named `packages`, prevents accidental imports between private
modules, and lets the dependency direction be tested.

## Alternatives considered

1. **Single Python distribution and a flat `src/orion` package.** Simpler tooling, but
   module boundaries become conventions rather than enforced package boundaries, and it
   does not match the requested package layout.
2. **Multiple repositories or microservices.** Adds operational overhead without a
   measured need and contradicts the resource constraints.
3. **Top-level Python package named `packages`.** Directly maps the target tree but
   creates a dangerously generic import name and fragile packaging.
4. **No workspace metadata, ad-hoc `PYTHONPATH`.** Not reproducible and unsuitable for
   CI, Docker, or external contributors.

## Consequences

- Contributors run one command (`uv sync --all-packages`) to create a working env.
- Module dependency boundaries can be checked by import tests and Ruff configuration.
- Docker/CI must install the workspace; package versions are local and locked.
- Some tooling requires running from the repository root.
- Prompt/DB modules are application packages; `orion-core` stays free of infrastructure
  imports, enforced by a contract test.
- If deployment later requires a smaller service boundary, the packages can be
  extracted without rewriting domain code.
