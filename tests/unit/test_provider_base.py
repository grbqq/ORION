from __future__ import annotations

import pytest
from pydantic import BaseModel, Field, ValidationError

from orion_core.config import Settings
from orion_core.errors import ProviderError
from orion_providers import (
    ChatMessage,
    GenerationRequest,
    MockProvider,
    ModelProvider,
    ModelResponse,
    ProviderConfig,
    ProviderConfigurationError,
    ProviderDefaults,
    ProviderStructuredOutputError,
    TokenUsage,
    build_provider,
    config_from_settings,
)


class Answer(BaseModel):
    answer: str
    confidence: float = Field(ge=0.0, le=1.0)


def test_model_provider_is_abstract() -> None:
    with pytest.raises(TypeError):
        ModelProvider()  # type: ignore[abstract]


def test_chat_message_validation() -> None:
    message = ChatMessage(role="user", content="Hello")
    assert message.role == "user"
    with pytest.raises(ValidationError):
        ChatMessage(role="user", content="")
    with pytest.raises(ValidationError):
        ChatMessage(role="tool", content="x")  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        ChatMessage(role="user", content="x", unexpected=1)  # type: ignore[call-arg]


def test_generation_request_validation() -> None:
    request = GenerationRequest(messages=[ChatMessage(role="user", content="Hi")])
    assert request.temperature is None
    assert request.metadata == {}
    with pytest.raises(ValidationError):
        GenerationRequest(messages=[])
    with pytest.raises(ValidationError):
        GenerationRequest(messages=[ChatMessage(role="user", content="Hi")], temperature=2.5)
    with pytest.raises(ValidationError):
        GenerationRequest(
            messages=[ChatMessage(role="user", content="Hi")],
            max_tokens=33_000,
        )


def test_token_usage_computes_total() -> None:
    usage = TokenUsage(prompt_tokens=10, completion_tokens=5)
    assert usage.total_tokens == 15
    assert usage.has_usage is True
    empty = TokenUsage()
    assert empty.total_tokens is None
    assert empty.has_usage is False


def test_provider_config_validation() -> None:
    config = ProviderConfig(provider="mock", model="mock-orion-v1")
    assert config.defaults.temperature == 0.0
    with pytest.raises(ValidationError):
        ProviderConfig(provider="mock", model="   ")
    with pytest.raises(ValidationError):
        ProviderConfig(provider="unknown", model="x")  # type: ignore[arg-type]
    with pytest.raises(ValidationError, match="credentials"):
        ProviderConfig(
            provider="deepseek", model="deepseek-flash", base_url="https://user:pw@api.example.com"
        )
    with pytest.raises(ValidationError, match="http"):
        ProviderConfig(provider="deepseek", model="deepseek-flash", base_url="file:///etc/passwd")
    with pytest.raises(ValidationError, match="query"):
        ProviderConfig(
            provider="deepseek", model="deepseek-flash", base_url="https://api.example.com?x=1"
        )


def test_provider_defaults_bounds() -> None:
    with pytest.raises(ValidationError):
        ProviderDefaults(temperature=-0.1)
    with pytest.raises(ValidationError):
        ProviderDefaults(max_retries=6)
    with pytest.raises(ValidationError):
        ProviderDefaults(timeout_seconds=0)


def test_config_from_settings_mock() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        default_provider="mock",
        provider_timeout_seconds=12.5,
        provider_max_retries=1,
    )
    config = config_from_settings(settings)
    assert config.provider == "mock"
    assert config.model == "mock-orion-v1"
    assert config.base_url is None
    assert config.defaults.timeout_seconds == 12.5
    assert config.defaults.max_retries == 1
    provider = build_provider(config, settings)
    assert isinstance(provider, MockProvider)
    assert provider.provider_name == "mock"
    assert provider.model_id == "mock-orion-v1"


def test_config_from_settings_deepseek_uses_current_default_model() -> None:
    settings = Settings(_env_file=None, environment="test", default_provider="deepseek")
    config = config_from_settings(settings)
    assert config.provider == "deepseek"
    assert config.model == "deepseek-flash"
    assert config.base_url == "https://api.deepseek.com"
    assert config.defaults.thinking is False


def test_build_deepseek_without_key_fails_safely() -> None:
    settings = Settings(_env_file=None, environment="test", default_provider="deepseek")
    with pytest.raises(ProviderConfigurationError) as exc_info:
        build_provider(config_from_settings(settings), settings)
    message = str(exc_info.value)
    assert "DEEPSEEK_API_KEY" in message
    assert "sk-" not in message


def test_build_deepseek_with_key() -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        default_provider="deepseek",
        deepseek_api_key="sk-unit-test-secret",
    )
    provider = build_provider(config_from_settings(settings), settings)
    assert provider.provider_name == "deepseek"
    assert provider.model_id == "deepseek-flash"
    assert "sk-unit-test-secret" not in repr(provider)


@pytest.mark.asyncio
async def test_mock_provider_scripted_text_and_estimate() -> None:
    provider = MockProvider(responses=["hello", {"answer": "yes"}])
    request = GenerationRequest(messages=[ChatMessage(role="user", content="Say hello")])
    first = await provider.generate(request)
    second = await provider.generate(request)
    assert first.content == "hello"
    assert second.content == '{"answer": "yes"}'
    assert first.provider == "mock"
    assert first.model_id == "mock-orion-v1"
    assert first.finish_reason == "stop"
    assert first.usage.estimated is True
    assert first.usage.prompt_tokens is not None
    assert first.usage.total_tokens == first.usage.prompt_tokens + first.usage.completion_tokens


@pytest.mark.asyncio
async def test_mock_provider_exhaustion_is_explicit() -> None:
    provider = MockProvider(responses=[])
    request = GenerationRequest(messages=[ChatMessage(role="user", content="Hi")])
    with pytest.raises(ProviderError) as exc_info:
        await provider.generate(request)
    assert exc_info.value.code == "mock_response_exhausted"


@pytest.mark.asyncio
async def test_mock_provider_responder_can_be_async_and_inspects_request() -> None:
    captured: list[GenerationRequest] = []

    async def responder(request: GenerationRequest) -> dict:
        captured.append(request)
        return {"ok": True}

    provider = MockProvider(responder=responder)
    request = GenerationRequest(
        messages=[ChatMessage(role="user", content="Hi")],
        metadata={"agent_role": "PLANNER"},
    )
    response = await provider.generate(request)
    assert response.content == '{"ok": true}'
    assert captured[0].metadata == {"agent_role": "PLANNER"}


@pytest.mark.asyncio
async def test_mock_provider_scripted_exception_is_raised() -> None:
    provider = MockProvider(responses=[ProviderError("scripted failure")])
    request = GenerationRequest(messages=[ChatMessage(role="user", content="Hi")])
    with pytest.raises(ProviderError, match="scripted failure"):
        await provider.generate(request)


@pytest.mark.asyncio
async def test_mock_provider_structured_output_validates() -> None:
    captured: list[GenerationRequest] = []

    def responder(request: GenerationRequest) -> dict:
        captured.append(request)
        return {"answer": "yes", "confidence": 0.9}

    provider = MockProvider(responder=responder)
    request = GenerationRequest(messages=[ChatMessage(role="user", content="Is it true?")])
    result = await provider.generate_structured(request, Answer)
    assert isinstance(result.data, Answer)
    assert result.data.answer == "yes"
    assert result.response.provider == "mock"
    assert captured[0].json_mode is True
    assert "JSON Schema" in captured[0].messages[-1].content
    # The caller's request object is not mutated.
    assert "JSON Schema" not in request.messages[-1].content


@pytest.mark.asyncio
async def test_mock_provider_structured_accepts_code_fence() -> None:
    provider = MockProvider(responses=['```json\n{"answer":"yes","confidence":1}\n```'])
    request = GenerationRequest(messages=[ChatMessage(role="user", content="Q?")])
    result = await provider.generate_structured(request, Answer)
    assert result.data.answer == "yes"


@pytest.mark.asyncio
async def test_mock_provider_structured_rejects_invalid_json() -> None:
    provider = MockProvider(responses=["not json at all"])
    request = GenerationRequest(messages=[ChatMessage(role="user", content="Q?")])
    with pytest.raises(ProviderStructuredOutputError) as exc_info:
        await provider.generate_structured(request, Answer)
    error = exc_info.value
    assert error.raw_content == "not json at all"
    assert error.details["reason"] == "invalid_json"
    assert "not json at all" not in str(error)


@pytest.mark.asyncio
async def test_mock_provider_structured_rejects_schema_mismatch() -> None:
    provider = MockProvider(responses=['{"answer": 5, "confidence": 2}'])
    request = GenerationRequest(messages=[ChatMessage(role="user", content="Q?")])
    with pytest.raises(ProviderStructuredOutputError) as exc_info:
        await provider.generate_structured(request, Answer)
    details = exc_info.value.details
    assert details["errors"]
    assert {item["location"] for item in details["errors"]} >= {"answer", "confidence"}


@pytest.mark.asyncio
async def test_mock_provider_structured_rejects_non_object_and_empty() -> None:
    provider = MockProvider(responses=["[1, 2, 3]", "   "])
    request = GenerationRequest(messages=[ChatMessage(role="user", content="Q?")])
    with pytest.raises(ProviderStructuredOutputError) as non_object:
        await provider.generate_structured(request, Answer)
    assert non_object.value.details["reason"] == "not_an_object"
    with pytest.raises(ProviderStructuredOutputError) as empty:
        await provider.generate_structured(request, Answer)
    assert empty.value.details["reason"] == "empty"


def test_mock_provider_rejects_ambiguous_configuration() -> None:
    with pytest.raises(ValueError, match="not both"):
        MockProvider(responses=["x"], responder=lambda _request: "y")


@pytest.mark.asyncio
async def test_mock_provider_rejects_unsupported_scripted_type() -> None:
    provider = MockProvider(responses=[123])  # type: ignore[list-item]
    request = GenerationRequest(messages=[ChatMessage(role="user", content="Q?")])
    with pytest.raises(ProviderError) as exc_info:
        await provider.generate(request)
    assert exc_info.value.code == "mock_invalid_response"


@pytest.mark.asyncio
async def test_mock_provider_pydantic_response_is_serialised() -> None:
    provider = MockProvider(responses=[Answer(answer="yes", confidence=0.5)])
    request = GenerationRequest(messages=[ChatMessage(role="user", content="Q?")])
    result = await provider.generate_structured(request, Answer)
    assert result.data.confidence == 0.5


@pytest.mark.asyncio
async def test_mock_provider_aclose_is_noop() -> None:
    provider = MockProvider()
    await provider.aclose()


def test_model_response_validation() -> None:
    response = ModelResponse(
        content="x",
        provider="mock",
        model_id="m",
        usage=TokenUsage(prompt_tokens=1, completion_tokens=2),
    )
    assert response.usage.total_tokens == 3
    with pytest.raises(ValidationError):
        ModelResponse(content="x", provider="mock", model_id="m", latency_ms=-1)
