"""Markdown rendering for scientific benchmark campaign reports."""

from __future__ import annotations

import json
from typing import Any

from orion_benchmarks.campaign import (
    CampaignProfileResult,
    CampaignReport,
)
from orion_benchmarks.profiles import CostAccounting, UsageAccounting


def _format_cost(cost: CostAccounting) -> str:
    if cost.usd is None:
        return f"not computed ({cost.basis})"
    if cost.basis == "mock_no_charge":
        return "USD 0.00 (mock; no billing)"
    qualifier = "estimated" if cost.estimated else "not estimated"
    return f"USD {cost.usd:.6f} ({qualifier}; {cost.basis})"


def _format_usage(usage: UsageAccounting) -> str:
    if usage.calls == 0:
        return "0 calls"
    qualifier = "estimated" if usage.estimated else "reported"
    return f"{usage.calls} calls; {usage.total_tokens} tokens ({qualifier}; {usage.source})"


def _format_repeatable(repeatable: bool | None, repetitions: int) -> str:
    if repeatable is None:
        return f"not assessed ({repetitions} repetition)"
    if repeatable:
        return f"consistent across {repetitions} repetitions"
    return f"INCONSISTENT across {repetitions} repetitions"


def _format_environment_value(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def _profile_heading(profile: CampaignProfileResult) -> str:
    behavior = profile.behavior or "provider default"
    return f"{profile.profile_id} — {profile.provider}:{profile.model} ({behavior})"


def _render_profile(profile: CampaignProfileResult) -> list[str]:
    lines = [
        f"### {_profile_heading(profile)}",
        "",
        f"- Status: **{'PASS' if profile.passed else 'FAIL'}**",
        f"- Case executions: **{profile.passed_cases}/{profile.total_cases}** "
        f"({profile.overall_score:.1%})",
        f"- Fully passed runs: {profile.passed_runs}/{profile.repetitions_completed}",
        f"- Repeatability: {_format_repeatable(profile.repeatable, profile.repetitions_completed)}",
        f"- Wall time: {profile.timing.total_ms / 1000:.2f}s "
        f"(mean run {profile.timing.mean_run_ms:.2f}ms; "
        f"mean case {profile.timing.mean_case_ms:.2f}ms)",
        f"- Provider calls: {profile.usage.calls}; model-call latency: "
        f"{profile.usage.latency_ms:.2f}ms",
        f"- Tokens: {profile.usage.total_tokens} ({profile.usage.source}; "
        f"estimated={profile.usage.estimated}; complete={profile.usage.usage_complete})",
        f"- Cost: {_format_cost(profile.cost)} — {profile.cost.note}",
        "",
        "#### Category scores",
        "",
        "| Category | Passed | Total | Score |",
        "|---|---|---|---|",
    ]
    for category in profile.categories:
        lines.append(
            f"| {category.title} | {category.passed} | {category.total} | {category.score:.1%} |"
        )
    lines.extend(
        [
            "",
            "#### Case outcomes",
            "",
            "| Case | Category | Passed | Total | Pass rate | Mean duration |",
            "|---|---|---|---|---|---|",
        ]
    )
    for case in profile.cases:
        lines.append(
            f"| `{case.case_id}` | {case.category} | {case.passed_runs} | "
            f"{case.total_runs} | {case.pass_rate:.1%} | {case.mean_duration_ms:.2f}ms |"
        )
    lines.extend(
        [
            "",
            "#### Runs",
            "",
            "| Repetition | Passed | Total | Score | Duration | Tokens | Cost |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for run in profile.runs:
        lines.append(
            f"| {run.repetition} | {run.report.passed} | {run.report.total} | "
            f"{run.report.overall_score:.1%} | {run.report.duration_ms:.2f}ms | "
            f"{run.usage.total_tokens} | {_format_cost(run.cost)} |"
        )
    lines.extend(["", "#### Failed cases", ""])
    failures = False
    for run in profile.runs:
        for run_case in run.report.cases:
            if run_case.passed:
                continue
            failures = True
            lines.append(
                f"**Repetition {run.repetition} — `{run_case.case_id}` — {run_case.title}**"
            )
            lines.append("")
            if run_case.error:
                lines.append(f"- Error: {run_case.error}")
            for check in run_case.checks:
                if check.passed:
                    continue
                suffix = f" — {check.detail}" if check.detail else ""
                lines.append(f"- [ ] {check.name}{suffix}")
            lines.append("")
    if not failures:
        lines.append("No failed cases in this profile.")
        lines.append("")
    return lines


def render_campaign_markdown(report: CampaignReport) -> str:
    """Render a campaign report as Markdown."""

    lines = [
        f"# ORION benchmark campaign report — {report.name}",
        "",
        f"- Campaign ID: `{report.campaign_id}`",
    ]
    if report.description:
        lines.append(f"- Description: {report.description}")
    lines.extend(
        [
            f"- Manifest: v{report.manifest_version} (sha256 `{report.manifest_sha256}`)",
            f"- Suite: {report.suite} v{report.suite_version}",
            f"- Started: {report.started_at}",
            f"- Completed: {report.completed_at}",
            f"- Duration: {report.duration_ms / 1000:.1f}s",
            f"- Repetitions requested per profile: {report.repetitions}",
            f"- Overall: **{report.passed_cases}/{report.total_cases} case executions** "
            f"(score {report.overall_score:.1%}); "
            f"**{report.passed_profiles}/{report.total_profiles} profiles fully passing**",
            f"- Repeatability: {_format_repeatable(report.repeatable, report.repetitions)}",
            "",
            "## Provider gating",
            "",
            f"- Mock-only campaign: {report.gating.mock_only}",
            f"- Non-mock profiles: {', '.join(report.gating.non_mock_profiles) or 'none'}",
            f"- Caller opt-in requested: {report.gating.allow_paid_providers_requested}",
            f"- Environment opt-in set: {report.gating.paid_opt_in_env_configured}",
            f"- Paid providers enabled: {report.gating.paid_providers_enabled}",
            f"- Note: {report.gating.note}",
            "",
            "## Model profiles",
            "",
            "| Profile | Provider | Model | Behavior | Reps | Profile | Cases | Score | "
            "Duration | Tokens | Cost |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for profile in report.profiles:
        lines.append(
            f"| `{profile.profile_id}` | {profile.provider} | {profile.model} | "
            f"{profile.behavior or 'provider default'} | {profile.repetitions_completed} | "
            f"{'PASS' if profile.passed else 'FAIL'} | "
            f"{profile.passed_cases}/{profile.total_cases} | "
            f"{profile.overall_score:.1%} | {profile.timing.total_ms / 1000:.2f}s | "
            f"{profile.usage.total_tokens} ({profile.usage.source}) | "
            f"{_format_cost(profile.cost)} |"
        )
    lines.extend(["", "## Profile details", ""])
    for profile in report.profiles:
        if profile.description:
            lines.append(f"_{profile.description}_")
            lines.append("")
        lines.extend(_render_profile(profile))
    lines.extend(
        [
            "## Usage and cost accounting",
            "",
            "| Profile | Calls | Prompt tokens | Completion tokens | Total tokens | "
            "Source | Estimated | Complete | Model latency | Cost | Cost basis |",
            "|---|---|---|---|---|---|---|---|---|---|---|",
        ]
    )
    for profile in report.profiles:
        lines.append(
            f"| `{profile.profile_id}` | {profile.usage.calls} | "
            f"{profile.usage.prompt_tokens} | {profile.usage.completion_tokens} | "
            f"{profile.usage.total_tokens} | {profile.usage.source} | "
            f"{profile.usage.estimated} | {profile.usage.usage_complete} | "
            f"{profile.usage.latency_ms}ms | "
            f"{'not computed' if profile.cost.usd is None else f'{profile.cost.usd:.6f} USD'} | "
            f"{profile.cost.basis} |"
        )
    lines.extend(
        [
            "",
            "> Token counts marked `mock_estimated` come from the deterministic mock "
            "provider and are not measured real usage. Mock cost is exactly zero because no "
            "external call is made and no billing occurs; it is not a price estimate. "
            "Real-provider cost is only an estimate when the manifest supplies "
            "per-million-token prices, and is otherwise reported as not computed.",
            "",
            f"Campaign-wide tokens: {_format_usage(report.usage)}. Campaign-wide cost: "
            f"{_format_cost(report.cost)} — {report.cost.note}",
            "",
            "## Environment",
            "",
        ]
    )
    for key, value in report.environment.items():
        lines.append(f"- `{key}`: {_format_environment_value(value)}")
    lines.extend(["", "## Limitations", ""])
    for limitation in report.limitations:
        lines.append(f"- {limitation}")
    lines.append("")
    return "\n".join(lines)


__all__ = ["render_campaign_markdown"]
