"""Benchmark suite executor and scorer."""

from __future__ import annotations

import contextlib
import platform
import time
from collections.abc import Iterable
from datetime import UTC, datetime

from orion_benchmarks.cases import CASES, BenchmarkCase
from orion_benchmarks.environment import BenchmarkEnvironment
from orion_benchmarks.models import (
    CATEGORIES,
    BenchmarkReport,
    CaseResult,
    CategoryScore,
    CheckResult,
)
from orion_benchmarks.profiles import ProfileSpec, UsageMeter, assert_profile_allowed
from orion_infrastructure.execution.environment import collect_environment

SUITE_NAME = "orion_research_pipeline"
SUITE_VERSION = "1.0"


def _case_result(
    case: BenchmarkCase,
    *,
    provider_profile: ProfileSpec | None = None,
    usage_meter: UsageMeter | None = None,
    allow_paid_providers: bool = False,
) -> CaseResult:
    started = time.perf_counter()
    checks: list[CheckResult] = []
    error: str | None = None
    environment: BenchmarkEnvironment | None = None
    try:
        if case.env_mode is not None:
            environment = BenchmarkEnvironment(
                injection=case.env_mode == "injection",
                provider_profile=provider_profile,
                usage_meter=usage_meter,
                allow_paid_providers=allow_paid_providers,
            )
        checks = case.function(environment)
    except Exception as exc:  # a benchmark case must never abort the suite
        error = f"{type(exc).__name__}: {str(exc)[:500]}"
    finally:
        if environment is not None:
            with contextlib.suppress(Exception):
                environment.close()
    passed = bool(checks) and all(check.passed for check in checks) and error is None
    return CaseResult(
        case_id=case.case_id,
        category=case.category,
        title=case.title,
        description=case.description,
        passed=passed,
        score=1.0 if passed else 0.0,
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
        checks=checks,
        error=error,
    )


def run_suite(
    case_ids: Iterable[str] | None = None,
    *,
    provider_profile: ProfileSpec | None = None,
    usage_meter: UsageMeter | None = None,
    allow_paid_providers: bool = False,
) -> BenchmarkReport:
    """Run the benchmark suite, optionally under an explicit provider/model profile.

    ``allow_paid_providers`` is an additional opt-in for non-mock profiles; the
    environment opt-in and configured credentials are still required. The default
    call with no profile remains entirely offline.
    """

    if provider_profile is not None:
        assert_profile_allowed(
            provider_profile,
            allow_paid_providers=allow_paid_providers,
        )
    selected = set(case_ids) if case_ids is not None else None
    cases = [case for case in CASES if selected is None or case.case_id in selected]
    unknown = (selected or set()) - {case.case_id for case in CASES}
    if unknown:
        raise ValueError(f"Unknown benchmark case(s): {', '.join(sorted(unknown))}")
    meter = usage_meter if usage_meter is not None else UsageMeter()
    started_at = datetime.now(UTC)
    suite_started = time.perf_counter()
    results = [
        _case_result(
            case,
            provider_profile=provider_profile,
            usage_meter=meter,
            allow_paid_providers=allow_paid_providers,
        )
        for case in cases
    ]
    duration_ms = round((time.perf_counter() - suite_started) * 1000, 2)
    category_scores = []
    for category, metadata in CATEGORIES.items():
        category_results = [result for result in results if result.category == category]
        if not category_results:
            continue
        passed = sum(1 for result in category_results if result.passed)
        total = len(category_results)
        category_scores.append(
            CategoryScore(
                category=category,
                title=metadata["title"],
                passed=passed,
                total=total,
                score=passed / total if total else 0.0,
            )
        )
    passed_total = sum(1 for result in results if result.passed)
    environment = collect_environment()
    environment["platform"] = platform.platform()
    environment["benchmark_suite_version"] = SUITE_VERSION
    environment["test_database"] = "sqlite (temporary per case)"
    environment["literature_provider"] = "deterministic offline fixture"
    if provider_profile is None:
        environment["model_provider"] = "mock + demo responder (explicitly labelled)"
    else:
        if provider_profile.provider == "mock":
            labeling = (
                f"{provider_profile.provider}:{provider_profile.model} "
                f"(profile={provider_profile.id}, behavior={provider_profile.behavior})"
            )
        else:
            labeling = (
                f"{provider_profile.provider}:{provider_profile.model} "
                f"(profile={provider_profile.id}, explicitly opted in)"
            )
        environment["model_provider"] = labeling
        environment["campaign_profile_id"] = provider_profile.id
        environment["campaign_profile"] = {
            "id": provider_profile.id,
            "provider": provider_profile.provider,
            "model": provider_profile.model,
            "behavior": provider_profile.behavior,
        }
    return BenchmarkReport(
        suite=SUITE_NAME,
        suite_version=SUITE_VERSION,
        started_at=started_at.isoformat(),
        completed_at=datetime.now(UTC).isoformat(),
        duration_ms=duration_ms,
        overall_score=passed_total / len(results) if results else 0.0,
        passed=passed_total,
        total=len(results),
        categories=category_scores,
        cases=results,
        environment=environment,
    )
