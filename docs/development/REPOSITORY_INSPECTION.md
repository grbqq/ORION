# Repository Inspection Report

- **Date (UTC):** 2026-12-25
- **Workspace:** `/Users/naimtasli/Documents/deepseek-harness/default-workspace`
- **ORION location:** `/Users/naimtasli/Documents/deepseek-harness/default-workspace/ORION`
- **Conclusion:** New standalone repository. No pre-existing ORION code, configuration, or Git history existed.

## 1. What was present before ORION

The workspace root is **not** a Git repository and is shared with unrelated work. The
following must be preserved and is out of scope for ORION:

- A video-production toolchain (`.tools/`, `tools/`, `video-projects/`, `reels/`,
  `build/`, and related media assets).
- Numerous independent application projects (`projeler/`, `yemek-menusu-app/`,
  `nano-gpt/`, `odev-*`, `agentcanary/`, and others).
- Existing research notes under `.research/video-director` and general documentation
  under `docs/`. These are unrelated to ORION and were not modified.
- A root `AGENTS.md` describing the video workshop. ORION has its own engineering
  rules in this repository and does not inherit the video-specific defaults.

No file outside the new `ORION/` directory was created, modified, or deleted.

## 2. ORION repository initialization

- Directory created at `ORION/`.
- A new Git repository was initialized on branch `main` with local identity
  `ORION Maintainers <orion@localhost.invalid>`. No remote was configured.
- No remote push, release, or publication has been performed.

## 3. Verified tooling

| Tool | Status |
| --- | --- |
| macOS | 27.2.1 (Darwin 27.2.0, arm64, Apple M4) |
| Memory | 16 GiB unified memory |
| CPU | 10 logical cores |
| Python 3.12 | 3.12.16 available via `uv`-managed interpreter |
| `uv` | 0.13.14 |
| Node.js | v22.17.0 |
| npm | 10.9.2 |
| Git | 2.54.0 (Apple Git-157) |
| Playwright browser cache | Chromium 1260 available for UI verification |
| OpenAlex / Crossref / PyPI | Reachable over HTTPS at inspection time |
| Docker / Docker Compose | **Not installed** |
| PostgreSQL client/server (`psql`, `postgres`) | **Not installed** |
| `pnpm` | **Not installed** |

## 4. Environment constraints and responses

1. **No Docker locally.** Dockerfiles and Compose files will be written and
   statically validated where possible, but `docker compose up` cannot be executed on
   this machine. This limitation will be reported explicitly.
2. **No system PostgreSQL.** The production database target remains PostgreSQL 16.
   Automated tests use SQLite by default for fast, isolated execution. A real
   PostgreSQL verification path is provided for CI and for local runs through
   `ORION_TEST_DATABASE_URL`; whether that path was executed locally is recorded in
   `docs/development/STATUS.md` and never assumed.
3. **Python 3.12 is not the system interpreter.** All commands use a repository-local
   virtual environment created with `uv` and the uv-managed Python 3.12 interpreter.
   The uv cache is redirected into the repository because the user-level cache is not
   writable in this sandbox.
4. **No `pnpm`.** The frontend uses npm with a committed `package-lock.json`.
5. **No AI credentials are present in the environment.** Provider integration must be
   testable without external API access and without real API credits. DeepSeek
   credentials are read from the environment at runtime only.
6. **No local GPU training.** ORION will not require local model training. Scientific
   dependencies are limited to CPU-sized operations appropriate for 16 GiB RAM.
7. **Network APIs are reachable**, but tests must not depend on their availability.
   Literature connectors are verified against recorded fixtures and optional live
   smoke tests.

## 5. Protected boundaries

- The repository root for all ORION writes is `ORION/`.
- No destructive operation may target a path outside `ORION/`.
- No secrets, tokens, or personal API credentials will be committed.
- No Git remote push, release, or package publication is permitted.
