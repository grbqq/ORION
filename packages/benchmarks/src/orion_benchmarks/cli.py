"""Command line entry point for the ORION benchmark suite."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from orion_benchmarks.models import BenchmarkReport
from orion_benchmarks.runner import run_suite


def render_markdown(report: BenchmarkReport) -> str:
    lines = [
        f"# ORION benchmark report — {report.suite} v{report.suite_version}",
        "",
        f"- Started: {report.started_at}",
        f"- Completed: {report.completed_at}",
        f"- Duration: {report.duration_ms / 1000:.1f}s",
        f"- Overall: **{report.passed}/{report.total} cases** ({report.overall_score:.1%})",
        "",
        "## Environment",
        "",
    ]
    for key, value in report.environment.items():
        lines.append(f"- `{key}`: {value}")
    lines.extend(
        ["", "## Category scores", "", "| Category | Passed | Total | Score |", "|---|---|---|---|"]
    )
    for category in report.categories:
        lines.append(
            f"| {category.title} | {category.passed} | {category.total} | {category.score:.1%} |"
        )
    lines.extend(["", "## Cases", ""])
    for case in report.cases:
        status = "PASS" if case.passed else "FAIL"
        lines.append(f"### [{status}] {case.case_id} — {case.title}")
        lines.append("")
        lines.append(case.description)
        lines.append("")
        if case.error:
            lines.append(f"- Error: {case.error}")
        for check in case.checks:
            mark = "x" if check.passed else " "
            suffix = f" — {check.detail}" if check.detail else ""
            lines.append(f"- [{mark}] {check.name}{suffix}")
        lines.append("")
    lines.append(
        "> These benchmarks use the offline mock provider and a deterministic literature fixture. "
        "They measure ORION's workflow mechanics and guardrails, not the scientific quality of "
        "an external model."
    )
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="orion-benchmark", description="Run the ORION benchmark suite"
    )
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown")
    parser.add_argument("--output", type=Path, default=None, help="Write the report to a file")
    parser.add_argument(
        "--case", action="append", default=None, help="Run only this case id (repeatable)"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] == "campaign":
        from orion_benchmarks.campaign_cli import main as campaign_main

        return campaign_main(raw_args[1:] or ["--help"])
    args = build_parser().parse_args(raw_args)
    try:
        report = run_suite(args.case)
    except ValueError as exc:
        print(f"Benchmark error: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        text = report.model_dump_json(indent=2) + "\n"
    else:
        text = render_markdown(report)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
        print(f"Wrote {args.output}")
    else:
        print(text)
    return 0 if report.overall_score == 1.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
