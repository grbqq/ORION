# Reporting Architecture

Reports are structured, versioned records (`reports`, `report_sections`) assembled only
from persisted data. Each section carries `content_origin`, and the report records the
latest audit it references. Manual API generation is deterministic; the workflow's
`REPORT_WRITER` stage may add model narrative for Abstract, Executive Summary,
Limitations, and Conclusion, marked `MODEL_GENERATED` or `MIXED`.

## Required sections (ordered)

1. Abstract
2. Executive Summary
3. Research Question
4. Methodology
5. Literature Review
6. Hypotheses
7. Experiment Design
8. Experiment Results
9. Statistical Analysis
10. Evidence Assessment
11. Audit Findings (additional section; required for audit visibility)
12. Limitations
13. Conclusion
14. References
15. Reproducibility Information

## Provenance and honesty rules

- Abstract/Executive Summary/Conclusion are `MODEL_GENERATED` only when narrative is
  supplied; otherwise `SYSTEM_GENERATED`.
- Literature Review and Evidence Assessment are `MIXED` because they combine source
  records with model-extracted claims and verification outcomes.
- Experiment Results are `EXPERIMENT_OBSERVED`; Statistical Analysis is
  `STATISTICAL_RESULT`; References are `SOURCE_BASED`.
- Limitations always include metadata-only/full-text, semantic-support, nondeterminism,
  experimental generalisability, advisory model review, mock-provider use when observed,
  and the absence of experiments when applicable.
- Missing metrics or runs are described as missing; no result is invented. Failed runs
  and missing audit records are visible.
- References retain identifier, URL, verification status, and retrieval timestamp.

## Exports

- **Markdown:** title, version/status, legend, section headings, `Provenance:` labels.
- **HTML:** self-contained page; section bodies rendered from Markdown with sanitization
  (`nh3`; allowed URL schemes http/https/mailto); provenance badges.
- **JSON:** report metadata plus ordered sections with content, origin, and evidence refs.
- **PDF:** ReportLab document using a bundled DejaVu Sans font for Unicode text. Markdown
  is rendered and safe text extracted for the PDF; PDF is intended for reading, not as
  the authoritative machine-readable format (use JSON).

Export responses set `Content-Disposition: attachment` and do not log tokens.
