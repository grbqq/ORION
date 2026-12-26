"""Provider/model profiles, usage accounting, and paid-provider gating.

A campaign profile declares the provider and model used by a benchmark repetition.
Mock profiles are deterministic and fully offline. Non-mock profiles are refused
unless the caller opts in, the process environment opts in, and the provider
credentials are configured. A requested non-mock provider never falls back to a
mock provider.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from orion_core.config import Settings
from orion_core.errors import ProviderError
from orion_providers import (
    GenerationRequest,
    MockProvider,
    ModelProvider,
    ModelResponse,
    ProviderConfig,
    ProviderDefaults,
    ProviderStructuredOutputError,
    StructuredGeneration,
    build_provider,
)
from orion_research.demo import demo_responder

MockBehavior = Literal["stable", "noisy", "invalid_choice"]
ProfileProvider = Literal["mock", "deepseek"]
UsageSource = Literal[
    "none",
    "mock_estimated",
    "provider_reported",
    "provider_estimated",
    "mixed",
]
CostBasis = Literal["mock_no_charge", "provider_pricing_estimate", "not_configured"]

PAID_PROVIDER_OPT_IN_ENV = "ORION_CAMPAIGN_ALLOW_PAID_PROVIDERS"

_TRUTHY_VALUES = {"1", "true", "yes", "on"}
_CHOICES_PATTERN = re.compile(r"Choices \(choose exactly one\):\s*(.+)", flags=re.DOTALL)

type MockResponder = Callable[[GenerationRequest], Any]


class CampaignProviderError(RuntimeError):
    """Base class for provider-profile gating and configuration failures."""


class PaidProviderGatingError(CampaignProviderError):
    """A non-mock profile was requested without explicit paid-provider opt-in."""


class ProviderNotConfiguredError(CampaignProviderError):
    """An opted-in provider cannot be used because its credentials are missing."""


def paid_provider_opt_in_enabled(environ: Mapping[str, str] | None = None) -> bool:
    """Return whether the process-level paid-provider opt-in is set."""

    source = os.environ if environ is None else environ
    return source.get(PAID_PROVIDER_OPT_IN_ENV, "").strip().lower() in _TRUTHY_VALUES


class ProfileSpec(BaseModel):
    """A provider/model profile used by a benchmark campaign."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    provider: ProfileProvider = "mock"
    model: str = Field(min_length=1, max_length=128)
    behavior: MockBehavior | None = None
    description: str | None = Field(default=None, max_length=500)
    input_cost_per_million_usd: float | None = Field(default=None, ge=0.0)
    output_cost_per_million_usd: float | None = Field(default=None, ge=0.0)

    @field_validator("model")
    @classmethod
    def _validate_model(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("model must not be blank")
        return stripped

    @model_validator(mode="after")
    def _validate_provider_fields(self) -> ProfileSpec:
        if self.provider == "mock":
            if self.behavior is None:
                self.behavior = "stable"
            if (
                self.input_cost_per_million_usd is not None
                or self.output_cost_per_million_usd is not None
            ):
                raise ValueError(
                    "mock profiles cannot declare token pricing; their cost is zero by contract"
                )
            return self
        if self.behavior is not None:
            raise ValueError("behavior is only valid for mock profiles")
        has_input = self.input_cost_per_million_usd is not None
        has_output = self.output_cost_per_million_usd is not None
        if has_input != has_output:
            raise ValueError(
                "input_cost_per_million_usd and output_cost_per_million_usd must be provided "
                "together"
            )
        return self


class UsageAccounting(BaseModel):
    """Provider-call and token accounting aggregated for a profile or campaign."""

    model_config = ConfigDict(extra="forbid")

    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated: bool = False
    source: UsageSource = "none"
    usage_complete: bool = True
    latency_ms: float = 0.0


class CostAccounting(BaseModel):
    """Estimated or not-computed cost, always distinct from a billed amount."""

    model_config = ConfigDict(extra="forbid")

    usd: float | None = None
    estimated: bool = True
    basis: CostBasis = "not_configured"
    note: str = "No cost computed; no spend is claimed."


@dataclass(slots=True)
class UsageMeter:
    """Accumulate provider responses returned during a benchmark execution."""

    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_responses: int = 0
    reported_responses: int = 0
    missing_usage_responses: int = 0
    latency_ms: float = 0.0

    def record(self, response: ModelResponse) -> None:
        self.calls += 1
        self.latency_ms += max(0.0, float(response.latency_ms))
        usage = response.usage
        if not usage.has_usage:
            self.missing_usage_responses += 1
            return
        if usage.prompt_tokens is not None:
            self.prompt_tokens += usage.prompt_tokens
        if usage.completion_tokens is not None:
            self.completion_tokens += usage.completion_tokens
        if usage.total_tokens is not None:
            self.total_tokens += usage.total_tokens
        elif usage.prompt_tokens is not None and usage.completion_tokens is not None:
            self.total_tokens += usage.prompt_tokens + usage.completion_tokens
        if usage.estimated:
            self.estimated_responses += 1
        else:
            self.reported_responses += 1

    def merge(self, other: UsageMeter) -> None:
        self.calls += other.calls
        self.prompt_tokens += other.prompt_tokens
        self.completion_tokens += other.completion_tokens
        self.total_tokens += other.total_tokens
        self.estimated_responses += other.estimated_responses
        self.reported_responses += other.reported_responses
        self.missing_usage_responses += other.missing_usage_responses
        self.latency_ms += other.latency_ms

    def accounting(self, *, provider: str) -> UsageAccounting:
        if self.calls == 0:
            source: UsageSource = "none"
        elif self.estimated_responses and self.reported_responses:
            source = "mixed"
        elif self.estimated_responses:
            source = "mock_estimated" if provider == "mock" else "provider_estimated"
        elif self.reported_responses:
            source = "provider_reported"
        else:
            source = "none"
        return UsageAccounting(
            calls=self.calls,
            prompt_tokens=self.prompt_tokens,
            completion_tokens=self.completion_tokens,
            total_tokens=self.total_tokens,
            estimated=self.estimated_responses > 0,
            source=source,
            usage_complete=self.missing_usage_responses == 0,
            latency_ms=round(self.latency_ms, 2),
        )


def cost_accounting(
    *,
    provider: str,
    usage: UsageAccounting,
    input_price: float | None,
    output_price: float | None,
) -> CostAccounting:
    """Return cost accounting without ever claiming an unverified real charge."""

    if provider == "mock":
        return CostAccounting(
            usd=0.0,
            estimated=False,
            basis="mock_no_charge",
            note=("Mock provider: no external call and no billing; zero is not a price estimate."),
        )
    if input_price is None or output_price is None:
        return CostAccounting(
            usd=None,
            estimated=True,
            basis="not_configured",
            note=(
                "No per-million-token prices were supplied; cost is not computed and no spend "
                "is claimed."
            ),
        )
    if not usage.usage_complete:
        return CostAccounting(
            usd=None,
            estimated=True,
            basis="not_configured",
            note=(
                "Some provider calls did not report token usage; cost is not computed and no "
                "spend is claimed."
            ),
        )
    usd = round(
        usage.prompt_tokens / 1_000_000 * input_price
        + usage.completion_tokens / 1_000_000 * output_price,
        6,
    )
    return CostAccounting(
        usd=usd,
        estimated=True,
        basis="provider_pricing_estimate",
        note=(
            "Estimated from manifest-supplied per-million-token prices and reported usage; "
            "actual billing may differ."
        ),
    )


def combine_cost_accounting(costs: Sequence[CostAccounting]) -> CostAccounting:
    """Combine profile cost accounting into one conservative campaign value."""

    items = list(costs)
    if not items:
        return CostAccounting(
            usd=0.0,
            estimated=False,
            basis="mock_no_charge",
            note="No profiles were executed; no spend is claimed.",
        )
    if any(item.usd is None for item in items):
        return CostAccounting(
            usd=None,
            estimated=True,
            basis="not_configured",
            note=(
                "At least one profile has no cost estimate; campaign cost is not computed and "
                "no spend is claimed."
            ),
        )
    if all(item.basis == "mock_no_charge" for item in items):
        return CostAccounting(
            usd=0.0,
            estimated=False,
            basis="mock_no_charge",
            note=(
                "All profiles used the mock provider: no external calls and no billing; zero "
                "is not a price estimate."
            ),
        )
    total = round(sum(item.usd for item in items if item.usd is not None), 6)
    return CostAccounting(
        usd=total,
        estimated=any(item.estimated for item in items),
        basis="provider_pricing_estimate",
        note=(
            "Sum of profile cost estimates (mock profiles contribute zero); actual billing may "
            "differ."
        ),
    )


def assert_profile_allowed(
    profile: ProfileSpec,
    *,
    allow_paid_providers: bool = False,
    settings: Settings | None = None,
) -> None:
    """Fail closed unless a non-mock profile has both explicit opt-ins and credentials."""

    if profile.provider == "mock":
        return
    if not allow_paid_providers or not paid_provider_opt_in_enabled():
        raise PaidProviderGatingError(
            f"Refusing to run non-mock provider '{profile.provider}' for profile "
            f"'{profile.id}' (model '{profile.model}'). Paid providers are disabled by "
            "default. Re-run with --allow-paid-providers and set "
            f"{PAID_PROVIDER_OPT_IN_ENV}=1 only after confirming credentials and budget. "
            "No provider call was made."
        )
    if profile.provider == "deepseek":
        effective = settings or Settings(_env_file=None, environment="test")
        if not effective.deepseek_key_configured:
            raise ProviderNotConfiguredError(
                "DeepSeek is not configured: DEEPSEEK_API_KEY (or ORION_DEEPSEEK_API_KEY) is "
                f"missing for profile '{profile.id}'. Refusing to fall back to mock; configure "
                "the key or remove the non-mock profile. No provider call was made."
            )
        return
    raise ProviderNotConfiguredError(
        f"Provider '{profile.provider}' is not supported by the campaign runner for profile "
        f"'{profile.id}'. No provider call was made."
    )


def _stability_choices(request: GenerationRequest) -> list[str]:
    content = request.messages[-1].content if request.messages else ""
    match = _CHOICES_PATTERN.search(content)
    choices = [item.strip() for item in match.group(1).split("|")] if match else []
    return [item for item in choices if item]


def mock_profile_response(behavior: MockBehavior, request: GenerationRequest) -> dict[str, Any]:
    """Deterministic mock responses for a profile behavior."""

    if request.metadata.get("experiment_type") != "llm_stability":
        return demo_responder(request)
    if behavior == "stable":
        return demo_responder(request)
    choices = _stability_choices(request)
    if not choices:
        raise ProviderError(
            "The offline mock profile could not determine the choices.",
            code="mock_profile_invalid_request",
        )
    raw_index = request.metadata.get("sample_index", 0)
    index = raw_index if isinstance(raw_index, int) else 0
    if behavior == "noisy":
        return {"choice": choices[index % len(choices)]}
    invalid = "NotAChoice"
    while invalid in choices:
        invalid += "-"
    return {"choice": invalid}


def build_profile_provider(
    profile: ProfileSpec,
    *,
    settings: Settings,
    responder: MockResponder,
) -> ModelProvider:
    """Construct the provider adapter for a profile without any silent fallback."""

    if profile.provider == "mock":
        return MockProvider(model_id=profile.model, responder=responder)
    config = ProviderConfig(
        provider=profile.provider,
        model=profile.model,
        base_url=settings.deepseek_base_url if profile.provider == "deepseek" else None,
        defaults=ProviderDefaults(
            temperature=0.0,
            max_tokens=2048,
            timeout_seconds=settings.provider_timeout_seconds,
            max_retries=settings.provider_max_retries,
            thinking=False,
        ),
    )
    return build_provider(config, settings)


class MeteredProvider(ModelProvider):
    """Record token usage and latency for every provider response."""

    supports_structured_output = True
    supports_seed = False

    def __init__(self, inner: ModelProvider, meter: UsageMeter) -> None:
        self._inner = inner
        self._meter = meter

    @property
    def provider_name(self) -> str:  # type: ignore[override]
        return self._inner.provider_name

    @property
    def model_id(self) -> str:
        return self._inner.model_id

    async def generate(self, request: GenerationRequest) -> ModelResponse:
        response = await self._inner.generate(request)
        self._meter.record(response)
        return response

    async def generate_structured[T: BaseModel](
        self, request: GenerationRequest, schema: type[T]
    ) -> StructuredGeneration[T]:
        try:
            result = await self._inner.generate_structured(request, schema)
        except ProviderStructuredOutputError as exc:
            if isinstance(exc.response, ModelResponse):
                self._meter.record(exc.response)
            raise
        self._meter.record(result.response)
        return result

    async def aclose(self) -> None:
        await self._inner.aclose()


__all__ = [
    "PAID_PROVIDER_OPT_IN_ENV",
    "CampaignProviderError",
    "CostAccounting",
    "CostBasis",
    "MeteredProvider",
    "MockBehavior",
    "PaidProviderGatingError",
    "ProfileProvider",
    "ProfileSpec",
    "ProviderNotConfiguredError",
    "UsageAccounting",
    "UsageMeter",
    "UsageSource",
    "assert_profile_allowed",
    "build_profile_provider",
    "combine_cost_accounting",
    "cost_accounting",
    "mock_profile_response",
    "paid_provider_opt_in_enabled",
]
