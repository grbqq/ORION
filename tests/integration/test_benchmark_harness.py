from __future__ import annotations

import pytest
from orion_benchmarks.cli import render_markdown
from orion_benchmarks.runner import run_suite


@pytest.mark.benchmark
def test_benchmark_runner_scores_checks_and_renders_markdown() -> None:
    report = run_suite(["stats.metric_reference", "safety.allowlist"])
    assert report.total == 2
    assert report.passed == 2
    assert report.overall_score == 1.0
    assert {case.case_id for case in report.cases} == {"stats.metric_reference", "safety.allowlist"}
    assert all(case.checks for case in report.cases)
    assert all(check.name for case in report.cases for check in case.checks)
    assert report.categories
    markdown = render_markdown(report)
    assert "# ORION benchmark report" in markdown
    assert "2/2 cases" in markdown
    assert "PASS" in markdown


@pytest.mark.benchmark
def test_benchmark_runner_rejects_unknown_case() -> None:
    with pytest.raises(ValueError, match="Unknown benchmark case"):
        run_suite(["does.not.exist"])


@pytest.mark.benchmark
def test_default_benchmark_suite_passes_all_11_cases() -> None:
    report = run_suite()
    assert report.total == 11
    assert report.passed == 11
    assert report.overall_score == 1.0
    assert len(report.categories) == 8
    assert report.environment["model_provider"] == "mock + demo responder (explicitly labelled)"
