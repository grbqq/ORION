"""Command line entry point for ORION benchmark campaigns."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from orion_benchmarks.campaign import (
    CampaignError,
    default_manifest_path,
    load_manifest,
    run_campaign,
)
from orion_benchmarks.campaign_report import render_campaign_markdown
from orion_benchmarks.profiles import CampaignProviderError

DEFAULT_CAMPAIGN_MANIFEST = default_manifest_path()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="orion-campaign",
        description=(
            "Run repeatable ORION benchmark campaigns across provider/model profiles. "
            "Mock profiles are offline. Non-mock profiles are disabled unless both the "
            "--allow-paid-providers flag and ORION_CAMPAIGN_ALLOW_PAID_PROVIDERS=1 are set "
            "and the provider credential is configured."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    run = subparsers.add_parser(
        "run",
        help="Run a campaign manifest and emit Markdown and/or JSON reports.",
    )
    run.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_CAMPAIGN_MANIFEST,
        help=(
            "Path to a JSON campaign manifest. Defaults to the packaged mock-only "
            f"manifest at {DEFAULT_CAMPAIGN_MANIFEST}."
        ),
    )
    run.add_argument(
        "--format",
        choices=["markdown", "json", "both"],
        default=None,
        help="Report format. Defaults to markdown when printing, both when --output-dir is set.",
    )
    run.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help=(
            "Write campaign-<campaign_id>.md and/or .json into this directory instead of "
            "printing the report to stdout."
        ),
    )
    run.add_argument(
        "--allow-paid-providers",
        action="store_true",
        help=(
            "Explicitly permit non-mock provider profiles. Also requires "
            "ORION_CAMPAIGN_ALLOW_PAID_PROVIDERS=1 and configured credentials; without both, "
            "the campaign fails closed and makes no provider call."
        ),
    )
    run.add_argument(
        "--fail-on-failing-profiles",
        action="store_true",
        help=(
            "Exit with status 1 when any profile does not pass every case. By default the "
            "command exits 0 when a report is produced, because failing profiles are valid "
            "campaign measurements."
        ),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command != "run":  # pragma: no cover - argparse enforces the subcommand
        print("Campaign error: unknown command.", file=sys.stderr)
        return 2
    report_format = args.format or ("both" if args.output_dir is not None else "markdown")
    if report_format == "both" and args.output_dir is None:
        print(
            "Campaign error: --format both requires --output-dir; use --format markdown or "
            "--format json to print a single report.",
            file=sys.stderr,
        )
        return 2
    try:
        manifest = load_manifest(args.manifest)
        report = run_campaign(manifest, allow_paid_providers=args.allow_paid_providers)
    except (CampaignError, CampaignProviderError, OSError) as exc:
        print(f"Campaign error: {exc}", file=sys.stderr)
        return 2
    markdown = render_campaign_markdown(report)
    json_text = report.model_dump_json(indent=2) + "\n"
    if args.output_dir is not None:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        written: list[Path] = []
        if report_format in {"markdown", "both"}:
            markdown_path = args.output_dir / f"campaign-{report.campaign_id}.md"
            markdown_path.write_text(markdown, encoding="utf-8")
            written.append(markdown_path)
        if report_format in {"json", "both"}:
            json_path = args.output_dir / f"campaign-{report.campaign_id}.json"
            json_path.write_text(json_text, encoding="utf-8")
            written.append(json_path)
        for path in written:
            print(f"Wrote {path}")
        print(
            f"Campaign {report.campaign_id}: {report.passed_profiles}/{report.total_profiles} "
            f"profiles fully passing; {report.passed_cases}/{report.total_cases} case "
            "executions passed."
        )
    elif report_format == "json":
        print(json_text, end="")
    else:
        print(markdown, end="")
    if args.fail_on_failing_profiles and not report.all_profiles_passed:
        return 1
    return 0


__all__ = ["DEFAULT_CAMPAIGN_MANIFEST", "build_parser", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
