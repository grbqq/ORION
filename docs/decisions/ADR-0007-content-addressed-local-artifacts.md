# ADR-0007: Content-addressed local artifact storage with checksums

- **Status:** Accepted
- **Date:** 2026-12-25

## Context

ORION produces experiment results, logs, dataset files, report exports, and agent
reference payloads. These must be traceable, immutable, safe from path traversal, and
downloadable through an authorised endpoint. The initial deployment is single-node
with no object store or Docker provided locally; introducing cloud storage or a
database BLOB store would add operational complexity.

## Decision

- Artifacts are stored on a local filesystem volume behind an `ArtifactStore`
  interface. The default implementation writes atomically (temporary file + rename)
  to a path derived from SHA-256 and a stable storage key under a configured root.
- A row in `artifacts` records workspace, optional research/run/report links, kind,
  original filename, content type, byte size, SHA-256, and the **relative** storage
  path. Absolute paths are never returned by the API.
- All writes go through the store; no caller constructs a storage path. Names are
  generated safely (not derived solely from model/source text). Content is immutable:
  the same digest maps to the same bytes and is not overwritten with different content.
- Downloads require authentication and are scoped to the artefact's workspace. The
  download handler resolves the path, confirms it stays within the configured root, and
  serves with a safe content type and `Content-Disposition`.
- Checksums are verified for datasets before execution and exposed for run artifacts.
- A future S3-compatible backend can implement the same interface without changing
  research logic.

## Alternatives considered

1. **Store artifacts as PostgreSQL BYTEA.** Transactional, but bloats the database and
   backups; less suitable for logs/datasets.
2. **Cloud object storage from day one.** Better for scale, but adds credentials,
   network dependency, and operational setup not available/needed locally.
3. **Plain filenames in a shared directory.** Simple but vulnerable to traversal,
   collisions, and silent overwrites. Rejected.

## Consequences

- Backup/migration must include both PostgreSQL and the artifact volume; this is
  documented in deployment/runbooks.
- The initial release is single-node; shared storage/concurrency semantics for multiple
  API/worker hosts need a future ADR.
- Local storage can be lost with the machine; backups are the operator's responsibility.
- Security tests must cover traversal, cross-workspace download, and path confinement.
