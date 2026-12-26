"""Repeatable benchmark campaigns across provider/model profiles.

A campaign manifest selects benchmark cases, one or more provider/model profiles,
and a repetition count. Each repetition runs the existing offline benchmark harness
with the profile's provider override. Reports include per-profile and per-category
scores, pass/fail, timings, token accounting, and cost accounting.

Non-mock providers are gated twice: the caller must pass ``allow_paid_providers``
and the process must set ``ORION_CAMPAIGN_ALLOW_PAID_PROVIDERS=1``. Missing
credentials fail closed; the campaign never falls back to a mock provider.
"""

from __future__ import annotations

import hashlib
import json
import platform
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from orion_benchmarks.cases import CASES
from orion_benchmarks.models import BenchmarkReport, CategoryId
from orion_benchmarks.profiles import (
    CostAccounting,
    ProfileSpec,
    UsageAccounting,
    UsageMeter,
    assert_profile_allowed,
    combine_cost_accounting,
    cost_accounting,
    paid_provider_opt_in_enabled,
)
from orion_benchmarks.runner import SUITE_NAME, SUITE_VERSION, run_suite
from orion_core.config import Settings
from orion_infrastructure.execution.environment import collect_environment

_SCHEMA_VERSION: Literal["1.0"] = "1.0"


class CampaignError(ValueError):
    """Base class for campaign manifest and execution errors."""


class CampaignManifestError(CampaignError):
    """A campaign manifest could not be read or validated."""


class CampaignManifest(BaseModel):
    """Declarative campaign specification loaded from a JSON manifest."""

    model_config = ConfigDict(extra="forbid")

    manifest_version: Literal["1.0"] = _SCHEMA_VERSION
    campaign_id: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    cases: list[str] | None = None
    repetitions: int = Field(default=1, ge=1, le=20)
    profiles: list[ProfileSpec] = Field(min_length=2)

    @field_validator("cases")
    @classmethod
    def _validate_cases(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        if not value:
            raise ValueError("cases must contain at least one case id or be null")
        if len(set(value)) != len(value):
            raise ValueError("cases must not contain duplicate case ids")
        known = {case.case_id for case in CASES}
        unknown = sorted(set(value) - known)
        if unknown:
            raise ValueError(f"Unknown benchmark case(s): {', '.join(unknown)}")
        return value

    @field_validator("profiles")
    @classmethod
    def _validate_profiles(cls, value: list[ProfileSpec]) -> list[ProfileSpec]:
        ids = [profile.id for profile in value]
        duplicates = sorted({item for item in ids if ids.count(item) > 1})
        if duplicates:
            raise ValueError(f"profile ids must be unique; duplicates: {', '.join(duplicates)}")
        return value


class CampaignCaseSummary(BaseModel):
    """Pass rates and timing for one benchmark case across repetitions."""

    model_config = ConfigDict(extra="forbid")

    case_id: str
    category: CategoryId
    title: str
    passed_runs: int
    total_runs: int
    pass_rate: float
    mean_duration_ms: float


class CampaignCategoryScore(BaseModel):
    """Aggregated category score for one profile across repetitions."""

    model_config = ConfigDict(extra="forbid")

    category: CategoryId
    title: str
    passed: int
    total: int
    score: float


class CampaignTiming(BaseModel):
    """Wall-clock timing aggregated across runs."""

    model_config = ConfigDict(extra="forbid")

    total_ms: float
    mean_run_ms: float
    mean_case_ms: float


class CampaignRunResult(BaseModel):
    """One suite execution under one profile with its own accounting."""

    model_config = ConfigDict(extra="forbid")

    repetition: int
    report: BenchmarkReport
    usage: UsageAccounting
    cost: CostAccounting


class CampaignProfileResult(BaseModel):
    """Aggregated results and accounting for one provider/model profile."""

    model_config = ConfigDict(extra="forbid")

    profile_id: str
    provider: str
    model: str
    behavior: str | None
    description: str | None
    repetitions: int
    repetitions_completed: int
    passed: bool
    passed_runs: int
    overall_score: float
    passed_cases: int
    total_cases: int
    repeatable: bool | None
    categories: list[CampaignCategoryScore]
    cases: list[CampaignCaseSummary]
    timing: CampaignTiming
    usage: UsageAccounting
    cost: CostAccounting
    runs: list[CampaignRunResult]


class CampaignGating(BaseModel):
    """Machine-readable description of the paid-provider gate for this campaign."""

    model_config = ConfigDict(extra="forbid")

    mock_only: bool
    non_mock_profiles: list[str]
    allow_paid_providers_requested: bool
    paid_opt_in_env_configured: bool
    paid_providers_enabled: bool
    note: str


class CampaignReport(BaseModel):
    """JSON-serialisable campaign report; Markdown is rendered from this model."""

    model_config = ConfigDict(extra="forbid")

    campaign_id: str
    name: str
    description: str | None
    manifest_version: str
    manifest_sha256: str
    suite: str
    suite_version: str
    started_at: str
    completed_at: str
    duration_ms: float
    repetitions: int
    profiles: list[CampaignProfileResult]
    passed_profiles: int
    total_profiles: int
    passed_cases: int
    total_cases: int
    overall_score: float
    all_profiles_passed: bool
    repeatable: bool | None
    timing: CampaignTiming
    usage: UsageAccounting
    cost: CostAccounting
    gating: CampaignGating
    environment: dict[str, Any]
    limitations: list[str]


def default_manifest_path() -> Path:
    """Path to the built-in mock-only campaign manifest."""

    return Path(__file__).with_name("manifests") / "mock-campaign.json"


def load_manifest(path: str | Path) -> CampaignManifest:
    """Load and validate a JSON campaign manifest."""

    source = Path(path)
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except OSError as exc:
        raise CampaignManifestError(f"Could not read campaign manifest {source}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise CampaignManifestError(f"Campaign manifest {source} is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise CampaignManifestError("Campaign manifest root must be a JSON object.")
    try:
        return CampaignManifest.model_validate(payload)
    except ValidationError as exc:
        raise CampaignManifestError(f"Campaign manifest {source} is invalid: {exc}") from exc


def manifest_sha256(manifest: CampaignManifest) -> str:
    """Return a stable digest of the validated manifest."""

    return hashlib.sha256(manifest.model_dump_json().encode("utf-8")).hexdigest()


def preflight_campaign(
    manifest: CampaignManifest,
    *,
    allow_paid_providers: bool = False,
    settings: Settings | None = None,
) -> CampaignGating:
    """Validate paid-provider gating and credentials before any benchmark runs.

    ``settings`` is an optional ``Settings`` instance used only for credential
    presence checks. Secrets are never included in the returned report.
    """

    non_mock = [profile for profile in manifest.profiles if profile.provider != "mock"]
    for profile in non_mock:
        assert_profile_allowed(
            profile,
            allow_paid_providers=allow_paid_providers,
            settings=settings,
        )
    opt_in = paid_provider_opt_in_enabled()
    mock_only = not non_mock
    enabled = bool(non_mock) and allow_paid_providers and opt_in
    if mock_only:
        note = (
            "All profiles use the mock provider. No external provider call, credential use, "
            "or spend can occur in this campaign."
        )
    else:
        note = (
            "Non-mock profiles are enabled only by the explicit caller and environment "
            "opt-ins after credentials were found. Token counts use provider-reported or "
            "explicitly estimated values; cost is never assumed to be a billed amount."
        )
    return CampaignGating(
        mock_only=mock_only,
        non_mock_profiles=[profile.id for profile in non_mock],
        allow_paid_providers_requested=allow_paid_providers,
        paid_opt_in_env_configured=opt_in,
        paid_providers_enabled=enabled,
        note=note,
    )


@dataclass(slots=True)
class _CaseAccumulator:
    case_id: str
    category: CategoryId
    title: str
    passed_runs: int = 0
    total_runs: int = 0
    total_duration_ms: float = 0.0


def _run_signature(report: BenchmarkReport) -> tuple[tuple[object, ...], ...]:
    return tuple(
        (
            case.case_id,
            case.passed,
            case.score,
            tuple((check.name, check.passed) for check in case.checks),
        )
        for case in report.cases
    )


def _case_summaries(runs: Sequence[CampaignRunResult]) -> list[CampaignCaseSummary]:
    order: list[str] = []
    accumulators: dict[str, _CaseAccumulator] = {}
    for run in runs:
        for case in run.report.cases:
            accumulator = accumulators.get(case.case_id)
            if accumulator is None:
                accumulator = _CaseAccumulator(
                    case_id=case.case_id,
                    category=case.category,
                    title=case.title,
                )
                accumulators[case.case_id] = accumulator
                order.append(case.case_id)
            accumulator.total_runs += 1
            accumulator.passed_runs += int(case.passed)
            accumulator.total_duration_ms += case.duration_ms
    return [
        CampaignCaseSummary(
            case_id=accumulator.case_id,
            category=accumulator.category,
            title=accumulator.title,
            passed_runs=accumulator.passed_runs,
            total_runs=accumulator.total_runs,
            pass_rate=(
                accumulator.passed_runs / accumulator.total_runs if accumulator.total_runs else 0.0
            ),
            mean_duration_ms=round(
                accumulator.total_duration_ms / accumulator.total_runs
                if accumulator.total_runs
                else 0.0,
                2,
            ),
        )
        for accumulator in (accumulators[case_id] for case_id in order)
    ]


def _category_scores(runs: Sequence[CampaignRunResult]) -> list[CampaignCategoryScore]:
    order: list[CategoryId] = []
    aggregates: dict[CategoryId, tuple[int, int, str]] = {}
    for run in runs:
        for category in run.report.categories:
            key = category.category
            if key not in aggregates:
                aggregates[key] = (0, 0, category.title)
                order.append(key)
            passed, total, title = aggregates[key]
            aggregates[key] = (passed + category.passed, total + category.total, title)
    scores: list[CampaignCategoryScore] = []
    for key in order:
        passed, total, title = aggregates[key]
        scores.append(
            CampaignCategoryScore(
                category=key,
                title=title,
                passed=passed,
                total=total,
                score=passed / total if total else 0.0,
            )
        )
    return scores


def _timing(runs: Sequence[CampaignRunResult]) -> CampaignTiming:
    total_ms = round(sum(run.report.duration_ms for run in runs), 2)
    case_durations = [case.duration_ms for run in runs for case in run.report.cases]
    mean_run = round(total_ms / len(runs), 2) if runs else 0.0
    mean_case = round(sum(case_durations) / len(case_durations), 2) if case_durations else 0.0
    return CampaignTiming(total_ms=total_ms, mean_run_ms=mean_run, mean_case_ms=mean_case)


def _repeatable(runs: Sequence[CampaignRunResult]) -> bool | None:
    if len(runs) < 2:
        return None
    signature = _run_signature(runs[0].report)
    return all(_run_signature(run.report) == signature for run in runs[1:])


def _profile_result(
    profile: ProfileSpec,
    runs: list[CampaignRunResult],
    meter: UsageMeter,
    *,
    requested_repetitions: int,
) -> CampaignProfileResult:
    passed_cases = sum(run.report.passed for run in runs)
    total_cases = sum(run.report.total for run in runs)
    passed_runs = sum(
        1 for run in runs if run.report.total > 0 and run.report.passed == run.report.total
    )
    usage = meter.accounting(provider=profile.provider)
    cost = cost_accounting(
        provider=profile.provider,
        usage=usage,
        input_price=profile.input_cost_per_million_usd,
        output_price=profile.output_cost_per_million_usd,
    )
    return CampaignProfileResult(
        profile_id=profile.id,
        provider=profile.provider,
        model=profile.model,
        behavior=profile.behavior,
        description=profile.description,
        repetitions=requested_repetitions,
        repetitions_completed=len(runs),
        passed=total_cases > 0 and passed_cases == total_cases,
        passed_runs=passed_runs,
        overall_score=passed_cases / total_cases if total_cases else 0.0,
        passed_cases=passed_cases,
        total_cases=total_cases,
        repeatable=_repeatable(runs),
        categories=_category_scores(runs),
        cases=_case_summaries(runs),
        timing=_timing(runs),
        usage=usage,
        cost=cost,
        runs=runs,
    )


def _campaign_environment(
    manifest: CampaignManifest,
    gating: CampaignGating,
    digest: str,
) -> dict[str, Any]:
    environment = collect_environment()
    environment["platform"] = platform.platform()
    environment["campaign_manifest_version"] = manifest.manifest_version
    environment["campaign_manifest_sha256"] = digest
    environment["benchmark_suite"] = SUITE_NAME
    environment["benchmark_suite_version"] = SUITE_VERSION
    environment["test_database"] = "sqlite (temporary per case)"
    environment["literature_provider"] = "deterministic offline fixture"
    environment["selected_cases"] = manifest.cases if manifest.cases is not None else "all cases"
    environment["provider_gating"] = "mock-only" if gating.mock_only else "explicit paid opt-in"
    environment["profiles"] = [
        {
            "id": profile.id,
            "provider": profile.provider,
            "model": profile.model,
            "behavior": profile.behavior,
        }
        for profile in manifest.profiles
    ]
    return environment


_LIMITATIONS = [
    "Mock profiles are deterministic offline fixtures. They measure ORION's workflow "
    "mechanics, provider-profile handling, and guardrails, not the scientific quality of "
    "a real model.",
    "Mock token counts are deterministic estimates supplied by the mock provider, not "
    "measured real usage.",
    "Mock cost is zero because no external call is billed; it is not a price estimate. "
    "Real-provider cost is only an estimate when the manifest supplies per-million-token "
    "prices, and is otherwise not computed.",
    "Timing varies between executions; repeatability is assessed on case outcomes, checks, "
    "and scores, not on wall-clock time.",
    "Non-mock profiles require both --allow-paid-providers and "
    "ORION_CAMPAIGN_ALLOW_PAID_PROVIDERS=1 plus configured credentials; missing credentials "
    "fail closed with no fallback to mock.",
]


def run_campaign(
    manifest: CampaignManifest,
    *,
    allow_paid_providers: bool = False,
) -> CampaignReport:
    """Execute every profile and repetition, returning a full campaign report."""

    gating = preflight_campaign(manifest, allow_paid_providers=allow_paid_providers)
    digest = manifest_sha256(manifest)
    started_at = datetime.now(UTC)
    campaign_started = time.perf_counter()
    campaign_meter = UsageMeter()
    profile_results: list[CampaignProfileResult] = []
    for profile in manifest.profiles:
        profile_meter = UsageMeter()
        runs: list[CampaignRunResult] = []
        for repetition in range(1, manifest.repetitions + 1):
            run_meter = UsageMeter()
            report = run_suite(
                manifest.cases,
                provider_profile=profile,
                usage_meter=run_meter,
                allow_paid_providers=allow_paid_providers,
            )
            profile_meter.merge(run_meter)
            campaign_meter.merge(run_meter)
            usage = run_meter.accounting(provider=profile.provider)
            runs.append(
                CampaignRunResult(
                    repetition=repetition,
                    report=report,
                    usage=usage,
                    cost=cost_accounting(
                        provider=profile.provider,
                        usage=usage,
                        input_price=profile.input_cost_per_million_usd,
                        output_price=profile.output_cost_per_million_usd,
                    ),
                )
            )
        profile_results.append(
            _profile_result(
                profile,
                runs,
                profile_meter,
                requested_repetitions=manifest.repetitions,
            )
        )
    duration_ms = round((time.perf_counter() - campaign_started) * 1000, 2)
    passed_cases = sum(profile.passed_cases for profile in profile_results)
    total_cases = sum(profile.total_cases for profile in profile_results)
    passed_profiles = sum(1 for profile in profile_results if profile.passed)
    repeatables = [profile.repeatable for profile in profile_results]
    if any(item is False for item in repeatables):
        repeatable: bool | None = False
    elif all(item is True for item in repeatables):
        repeatable = True
    else:
        repeatable = None
    all_runs = [run for profile in profile_results for run in profile.runs]
    return CampaignReport(
        campaign_id=manifest.campaign_id,
        name=manifest.name,
        description=manifest.description,
        manifest_version=manifest.manifest_version,
        manifest_sha256=digest,
        suite=SUITE_NAME,
        suite_version=SUITE_VERSION,
        started_at=started_at.isoformat(),
        completed_at=datetime.now(UTC).isoformat(),
        duration_ms=duration_ms,
        repetitions=manifest.repetitions,
        profiles=profile_results,
        passed_profiles=passed_profiles,
        total_profiles=len(profile_results),
        passed_cases=passed_cases,
        total_cases=total_cases,
        overall_score=passed_cases / total_cases if total_cases else 0.0,
        all_profiles_passed=passed_profiles == len(profile_results),
        repeatable=repeatable,
        timing=_timing(all_runs),
        usage=campaign_meter.accounting(provider="mock" if gating.mock_only else "mixed"),
        cost=combine_cost_accounting([profile.cost for profile in profile_results]),
        gating=gating,
        environment=_campaign_environment(manifest, gating, digest),
        limitations=list(_LIMITATIONS),
    )


__all__ = [
    "CampaignCaseSummary",
    "CampaignCategoryScore",
    "CampaignError",
    "CampaignGating",
    "CampaignManifest",
    "CampaignManifestError",
    "CampaignProfileResult",
    "CampaignReport",
    "CampaignRunResult",
    "CampaignTiming",
    "default_manifest_path",
    "load_manifest",
    "manifest_sha256",
    "preflight_campaign",
    "run_campaign",
]
