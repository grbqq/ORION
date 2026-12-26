"""Tests for the repeatable ORION benchmark campaign framework."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from orion_benchmarks.campaign import (
    CampaignManifest,
    CampaignManifestError,
    CampaignReport,
    default_manifest_path,
    load_manifest,
    preflight_campaign,
    run_campaign,
)
from orion_benchmarks.campaign_cli import main as campaign_main
from orion_benchmarks.campaign_report import render_campaign_markdown
from orion_benchmarks.cli import main as benchmark_cli_main
from orion_benchmarks.profiles import (
    PAID_PROVIDER_OPT_IN_ENV,
    PaidProviderGatingError,
    ProfileSpec,
    ProviderNotConfiguredError,
    UsageAccounting,
    combine_cost_accounting,
    cost_accounting,
    mock_profile_response,
)
from orion_benchmarks.runner import run_suite

from orion_providers import ChatMessage, GenerationRequest

pytestmark = pytest.mark.benchmark


def _profile(
    profile_id: str,
    *,
    provider: str = "mock",
    model: str | None = None,
    behavior: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": profile_id,
        "provider": provider,
        "model": model or f"{profile_id}-v1",
    }
    if behavior is not None:
        payload["behavior"] = behavior
    return payload


def _manifest(
    profiles: list[dict[str, Any]],
    *,
    campaign_id: str = "test-campaign",
    cases: list[str] | None = None,
    repetitions: int = 2,
) -> CampaignManifest:
    return CampaignManifest.model_validate(
        {
            "manifest_version": "1.0",
            "campaign_id": campaign_id,
            "name": "Test campaign",
            "description": "A deterministic test campaign.",
            "cases": cases,
            "repetitions": repetitions,
            "profiles": profiles,
        }
    )


def _mock_manifest(*, cases: list[str] | None = None, repetitions: int = 2) -> CampaignManifest:
    return _manifest(
        [
            _profile("mock-stable", behavior="stable"),
            _profile("mock-noisy", behavior="noisy"),
        ],
        cases=cases,
        repetitions=repetitions,
    )


def _real_provider_manifest() -> CampaignManifest:
    return _manifest(
        [
            _profile("mock-baseline", model="mock-orion-v1", behavior="stable"),
            {"id": "deepseek-profile", "provider": "deepseek", "model": "deepseek-flash"},
        ],
        cases=["stats.metric_reference"],
        repetitions=1,
    )


def _clear_paid_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DEEPSEEK_API_KEY", "ORION_DEEPSEEK_API_KEY", PAID_PROVIDER_OPT_IN_ENV):
        monkeypatch.delenv(name, raising=False)


def _forbid_suite_execution(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    def _never_run(*args: Any, **kwargs: Any) -> None:
        calls.append("run_suite")
        raise AssertionError("benchmark cases must not run while the provider gate is closed")

    monkeypatch.setattr("orion_benchmarks.campaign.run_suite", _never_run)
    return calls


@pytest.fixture(scope="module")
def mock_campaign() -> CampaignReport:
    return run_campaign(_mock_manifest(cases=["stats.metric_reference", "e2e.approved_supported"]))


def test_mock_campaign_scores_profiles_categories_and_accounting(
    mock_campaign: CampaignReport,
) -> None:
    report = mock_campaign
    assert report.suite == "orion_research_pipeline"
    assert report.total_profiles == 2
    assert report.passed_profiles == 1
    assert report.passed_cases == 6
    assert report.total_cases == 8
    assert report.overall_score == 0.75
    assert report.all_profiles_passed is False
    assert report.repeatable is True
    assert report.gating.mock_only is True
    assert report.gating.paid_providers_enabled is False
    assert report.total_profiles == len(report.profiles)

    profiles = {profile.profile_id: profile for profile in report.profiles}
    stable = profiles["mock-stable"]
    noisy = profiles["mock-noisy"]
    assert stable.passed is True
    assert stable.overall_score == 1.0
    assert stable.passed_cases == 4
    assert stable.passed_runs == 2
    assert noisy.passed is False
    assert noisy.overall_score == 0.5
    assert noisy.passed_cases == 2
    assert noisy.passed_runs == 0
    assert stable.provider == noisy.provider == "mock"
    assert stable.model == "mock-stable-v1"
    assert noisy.model == "mock-noisy-v1"

    stable_categories = {score.category: score for score in stable.categories}
    assert stable_categories["end_to_end_workflow"].passed == 2
    assert stable_categories["end_to_end_workflow"].total == 2
    assert stable_categories["statistical_evaluation"].score == 1.0

    noisy_categories = {score.category: score for score in noisy.categories}
    assert noisy_categories["end_to_end_workflow"].passed == 0
    assert noisy_categories["end_to_end_workflow"].total == 2
    assert noisy_categories["end_to_end_workflow"].score == 0.0
    assert noisy_categories["statistical_evaluation"].passed == 2
    assert noisy_categories["statistical_evaluation"].score == 1.0

    noisy_cases = {case.case_id: case for case in noisy.cases}
    assert noisy_cases["e2e.approved_supported"].passed_runs == 0
    assert noisy_cases["e2e.approved_supported"].total_runs == 2
    assert noisy_cases["e2e.approved_supported"].pass_rate == 0.0
    assert noisy_cases["stats.metric_reference"].passed_runs == 2
    assert noisy_cases["stats.metric_reference"].pass_rate == 1.0
    assert all(case.mean_duration_ms > 0 for case in noisy.cases)

    assert stable.usage.calls > 0
    assert stable.usage.total_tokens == (
        stable.usage.prompt_tokens + stable.usage.completion_tokens
    )
    assert stable.usage.estimated is True
    assert stable.usage.source == "mock_estimated"
    assert stable.usage.usage_complete is True
    assert stable.cost.usd == 0.0
    assert stable.cost.estimated is False
    assert stable.cost.basis == "mock_no_charge"
    assert "no external call" in stable.cost.note
    assert "price estimate" in stable.cost.note
    assert report.cost.usd == 0.0
    assert report.cost.basis == "mock_no_charge"
    assert report.usage.calls == sum(profile.usage.calls for profile in report.profiles)
    assert report.usage.total_tokens == sum(
        profile.usage.total_tokens for profile in report.profiles
    )
    assert stable.timing.total_ms > 0
    assert stable.timing.mean_run_ms > 0
    assert stable.timing.mean_case_ms > 0
    assert report.timing.total_ms > 0


def test_campaign_repetitions_are_repeatable(mock_campaign: CampaignReport) -> None:
    for profile in mock_campaign.profiles:
        assert profile.repetitions_completed == 2
        assert profile.repeatable is True
        signatures = [
            tuple(
                (
                    case.case_id,
                    case.passed,
                    case.score,
                    tuple((c.name, c.passed) for c in case.checks),
                )
                for case in run.report.cases
            )
            for run in profile.runs
        ]
        assert signatures[0] == signatures[1]
        assert profile.runs[0].report.passed == profile.runs[1].report.passed
        assert profile.runs[0].report.overall_score == profile.runs[1].report.overall_score
        assert [case.duration_ms > 0 for case in profile.runs[0].report.cases] == [
            case.duration_ms > 0 for case in profile.runs[1].report.cases
        ]
    assert mock_campaign.repeatable is True


def test_cost_accounting_never_fabricates_real_spend() -> None:
    mock_usage = UsageAccounting(
        calls=2,
        prompt_tokens=10,
        completion_tokens=5,
        total_tokens=15,
        estimated=True,
        source="mock_estimated",
        usage_complete=True,
    )
    mock_cost = cost_accounting(
        provider="mock", usage=mock_usage, input_price=None, output_price=None
    )
    assert mock_cost.usd == 0.0
    assert mock_cost.estimated is False
    assert mock_cost.basis == "mock_no_charge"
    assert "no external call" in mock_cost.note

    reported = UsageAccounting(
        calls=4,
        prompt_tokens=1_000_000,
        completion_tokens=500_000,
        total_tokens=1_500_000,
        estimated=False,
        source="provider_reported",
        usage_complete=True,
    )
    estimated = cost_accounting(
        provider="deepseek", usage=reported, input_price=1.0, output_price=2.0
    )
    assert estimated.usd == 2.0
    assert estimated.estimated is True
    assert estimated.basis == "provider_pricing_estimate"
    unconfigured = cost_accounting(
        provider="deepseek", usage=reported, input_price=None, output_price=None
    )
    assert unconfigured.usd is None
    assert unconfigured.basis == "not_configured"
    assert "no spend is claimed" in unconfigured.note

    incomplete = UsageAccounting(
        calls=4,
        prompt_tokens=10,
        completion_tokens=5,
        total_tokens=15,
        estimated=False,
        source="provider_reported",
        usage_complete=False,
    )
    assert (
        cost_accounting(
            provider="deepseek", usage=incomplete, input_price=1.0, output_price=2.0
        ).usd
        is None
    )
    combined = combine_cost_accounting([mock_cost, estimated])
    assert combined.usd == 2.0
    assert combined.estimated is True
    assert combined.basis == "provider_pricing_estimate"
    assert combine_cost_accounting([mock_cost]).usd == 0.0
    assert combine_cost_accounting([mock_cost, unconfigured]).usd is None


def _stability_request(index: int) -> GenerationRequest:
    return GenerationRequest(
        messages=[
            ChatMessage(role="system", content="Choose one offered option."),
            ChatMessage(
                role="user",
                content="Question: Stable?\nChoices (choose exactly one): Yes | No",
            ),
        ],
        metadata={"experiment_type": "llm_stability", "sample_index": index},
    )


def test_mock_profile_behaviors_are_deterministic() -> None:
    indices = range(3)
    assert [
        mock_profile_response("stable", _stability_request(index))["choice"] for index in indices
    ] == ["Yes", "Yes", "Yes"]
    assert [
        mock_profile_response("noisy", _stability_request(index))["choice"] for index in indices
    ] == ["Yes", "No", "Yes"]
    assert [
        mock_profile_response("invalid_choice", _stability_request(index))["choice"]
        for index in indices
    ] == ["NotAChoice", "NotAChoice", "NotAChoice"]


def test_default_manifest_is_mock_only_and_reports_render(
    mock_campaign: CampaignReport,
) -> None:
    manifest = load_manifest(default_manifest_path())
    assert manifest.repetitions >= 2
    assert len(manifest.profiles) >= 2
    assert {profile.provider for profile in manifest.profiles} == {"mock"}
    assert {"stable", "noisy"} <= {profile.behavior for profile in manifest.profiles}
    assert len({profile.id for profile in manifest.profiles}) == len(manifest.profiles)

    markdown = render_campaign_markdown(mock_campaign)
    assert "# ORION benchmark campaign report" in markdown
    assert "## Provider gating" in markdown
    assert "## Usage and cost accounting" in markdown
    assert "mock_estimated" in markdown
    assert "USD 0.00 (mock; no billing)" in markdown
    assert "not a price estimate" in markdown
    assert "Mock profiles are deterministic offline fixtures" in markdown
    for profile in mock_campaign.profiles:
        assert profile.profile_id in markdown
    assert "e2e.approved_supported" in markdown
    assert "Failed cases" in markdown

    payload = json.loads(mock_campaign.model_dump_json())
    assert payload["campaign_id"] == "test-campaign"
    assert payload["profiles"][0]["usage"]["source"] == "mock_estimated"
    assert payload["profiles"][0]["cost"]["usd"] == 0.0
    assert payload["profiles"][0]["cost"]["basis"] == "mock_no_charge"
    assert CampaignReport.model_validate_json(mock_campaign.model_dump_json()) == mock_campaign


def test_manifest_rejects_unknown_cases_and_duplicate_profiles(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Unknown benchmark case"):
        _manifest(
            [_profile("one", behavior="stable"), _profile("two", behavior="noisy")],
            cases=["missing.case"],
        )
    with pytest.raises(ValueError, match="profile ids must be unique"):
        _manifest([_profile("same", behavior="stable"), _profile("same", behavior="noisy")])

    invalid = tmp_path / "invalid.json"
    invalid.write_text("{not json", encoding="utf-8")
    with pytest.raises(CampaignManifestError, match="not valid JSON"):
        load_manifest(invalid)
    with pytest.raises(CampaignManifestError, match="Could not read"):
        load_manifest(tmp_path / "missing.json")


def test_real_provider_profile_is_blocked_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_paid_environment(monkeypatch)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only-key-never-used")
    calls = _forbid_suite_execution(monkeypatch)
    with pytest.raises(PaidProviderGatingError) as excinfo:
        run_campaign(_real_provider_manifest())
    message = str(excinfo.value)
    assert "deepseek" in message
    assert "--allow-paid-providers" in message
    assert PAID_PROVIDER_OPT_IN_ENV in message
    assert "No provider call was made" in message
    assert calls == []


def test_paid_opt_in_requires_both_flag_and_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_paid_environment(monkeypatch)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only-key-never-used")
    calls = _forbid_suite_execution(monkeypatch)
    with pytest.raises(PaidProviderGatingError, match=PAID_PROVIDER_OPT_IN_ENV):
        run_campaign(_real_provider_manifest(), allow_paid_providers=True)
    assert calls == []


def test_real_provider_without_credentials_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_paid_environment(monkeypatch)
    monkeypatch.setenv(PAID_PROVIDER_OPT_IN_ENV, "1")
    calls = _forbid_suite_execution(monkeypatch)
    with pytest.raises(ProviderNotConfiguredError) as excinfo:
        run_campaign(_real_provider_manifest(), allow_paid_providers=True)
    message = str(excinfo.value)
    assert "not configured" in message
    assert "fall back to mock" in message
    assert "No provider call was made" in message
    assert calls == []


def test_preflight_allows_configured_opt_in_without_provider_calls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_paid_environment(monkeypatch)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only-key-never-used")
    monkeypatch.setenv(PAID_PROVIDER_OPT_IN_ENV, "1")
    gating = preflight_campaign(_real_provider_manifest(), allow_paid_providers=True)
    assert gating.mock_only is False
    assert gating.non_mock_profiles == ["deepseek-profile"]
    assert gating.allow_paid_providers_requested is True
    assert gating.paid_opt_in_env_configured is True
    assert gating.paid_providers_enabled is True


def test_run_suite_refuses_non_mock_profile_without_opt_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_paid_environment(monkeypatch)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only-key-never-used")
    profile = ProfileSpec(
        id="deepseek-profile",
        provider="deepseek",
        model="deepseek-flash",
    )
    with pytest.raises(PaidProviderGatingError):
        run_suite(["stats.metric_reference"], provider_profile=profile)


def test_mock_only_campaign_works_with_paid_credentials_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_paid_environment(monkeypatch)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only-key-never-used")
    report = run_campaign(_mock_manifest(cases=["stats.metric_reference"], repetitions=1))
    assert report.gating.mock_only is True
    assert report.gating.paid_providers_enabled is False
    assert report.overall_score == 1.0
    assert report.cost.usd == 0.0


def test_campaign_cli_writes_markdown_and_json(tmp_path: Path) -> None:
    manifest = {
        "manifest_version": "1.0",
        "campaign_id": "cli-smoke",
        "name": "CLI smoke campaign",
        "cases": ["stats.metric_reference"],
        "repetitions": 1,
        "profiles": [
            _profile("stable", behavior="stable"),
            _profile("noisy", behavior="noisy"),
        ],
    }
    manifest_path = tmp_path / "campaign.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    output_dir = tmp_path / "reports"
    exit_code = campaign_main(
        ["run", "--manifest", str(manifest_path), "--output-dir", str(output_dir)]
    )
    assert exit_code == 0
    markdown_path = output_dir / "campaign-cli-smoke.md"
    json_path = output_dir / "campaign-cli-smoke.json"
    assert markdown_path.is_file()
    assert json_path.is_file()
    markdown = markdown_path.read_text(encoding="utf-8")
    assert "# ORION benchmark campaign report" in markdown
    assert "cli-smoke" in markdown
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["campaign_id"] == "cli-smoke"
    assert payload["total_profiles"] == 2
    assert payload["all_profiles_passed"] is True


def test_benchmark_cli_dispatches_campaign_subcommand(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[list[str]] = []

    def _fake_campaign_main(argv: list[str] | None = None) -> int:
        seen.append(list(argv or []))
        return 0

    monkeypatch.setattr("orion_benchmarks.campaign_cli.main", _fake_campaign_main)
    assert benchmark_cli_main(["campaign", "run", "--manifest", "campaign.json"]) == 0
    assert benchmark_cli_main(["campaign"]) == 0
    assert seen == [["run", "--manifest", "campaign.json"], ["--help"]]


def test_campaign_cli_fails_closed_for_real_provider(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _clear_paid_environment(monkeypatch)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-only-key-never-used")
    manifest = {
        "manifest_version": "1.0",
        "campaign_id": "cli-gated",
        "name": "CLI gated campaign",
        "cases": ["stats.metric_reference"],
        "repetitions": 1,
        "profiles": [
            _profile("mock-baseline", model="mock-orion-v1", behavior="stable"),
            {"id": "deepseek-profile", "provider": "deepseek", "model": "deepseek-flash"},
        ],
    }
    manifest_path = tmp_path / "gated.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    exit_code = campaign_main(["run", "--manifest", str(manifest_path), "--format", "json"])
    assert exit_code == 2
    captured = capsys.readouterr()
    assert "Refusing to run non-mock provider" in captured.err
    assert captured.out == ""
