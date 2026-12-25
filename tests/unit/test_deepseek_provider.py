from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from pydantic import BaseModel, Field

from orion_core.errors import ProviderError
from orion_providers import (
    ChatMessage,
    DeepSeekProvider,
    GenerationRequest,
    ProviderAuthenticationError,
    ProviderConfigurationError,
    ProviderRateLimitError,
    ProviderRequestError,
    ProviderResponseError,
    ProviderStructuredOutputError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

Handler = Callable[[httpx.Request], httpx.Response]


class Answer(BaseModel):
    answer: str
    confidence: float = Field(ge=0.0, le=1.0)


class SleepRecorder:
    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.delays.append(delay)


def _response(
    *,
    content: str = "hello",
    finish_reason: str = "stop",
    status: int = 200,
    headers: dict[str, str] | None = None,
    usage: dict[str, Any] | None = None,
    model: str = "deepseek-flash",
    request_id: str = "chatcmpl-test",
    omit_usage: bool = False,
) -> httpx.Response:
    payload: dict[str, Any] = {
        "id": request_id,
        "object": "chat.completion",
        "created": 1_800_000_000,
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": finish_reason,
                "logprobs": None,
            }
        ],
    }
    if not omit_usage:
        payload["usage"] = usage or {
            "prompt_tokens": 12,
            "completion_tokens": 7,
            "total_tokens": 19,
        }
    return httpx.Response(status, json=payload, headers=headers)


def _request(content: str = "Hello", **kwargs: Any) -> GenerationRequest:
    return GenerationRequest(messages=[ChatMessage(role="user", content=content)], **kwargs)


def test_constructor_validates_credentials() -> None:
    with pytest.raises(ProviderConfigurationError):
        DeepSeekProvider(api_key="")
    with pytest.raises(ProviderConfigurationError):
        DeepSeekProvider(api_key="   ")
    with pytest.raises(ProviderConfigurationError):
        DeepSeekProvider(api_key="sk-line\nbreak")
    provider = DeepSeekProvider(api_key="sk-unit-test-secret")
    assert "sk-unit-test-secret" not in repr(provider)
    assert provider.provider_name == "deepseek"
    assert provider.model_id == "deepseek-flash"
    assert provider.supports_seed is False


@pytest.mark.asyncio
async def test_text_generation_normalises_response() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return _response(content="Four", request_id="req-123")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(
            api_key="sk-unit-test-secret",
            model="deepseek-v4-pro",
            http_client=client,
        )
        response = await provider.generate(
            _request("What is 2+2?", seed=42, metadata={"agent_role": "PLANNER"})
        )

    assert response.content == "Four"
    assert response.provider == "deepseek"
    assert response.model_id == "deepseek-flash"  # returned model, not requested alias
    assert response.usage.prompt_tokens == 12
    assert response.usage.completion_tokens == 7
    assert response.usage.total_tokens == 19
    assert response.usage.estimated is False
    assert response.finish_reason == "stop"
    assert response.provider_request_id == "req-123"
    assert response.retry_count == 0
    assert response.latency_ms >= 0

    request = captured[0]
    assert request.method == "POST"
    assert str(request.url) == "https://api.deepseek.com/chat/completions"
    assert request.headers["authorization"] == "Bearer sk-unit-test-secret"
    assert request.headers["content-type"] == "application/json"
    payload = json.loads(request.content)
    assert payload["model"] == "deepseek-v4-pro"
    assert payload["messages"] == [{"role": "user", "content": "What is 2+2?"}]
    assert payload["temperature"] == 0.0
    assert payload["max_tokens"] == 2048
    assert payload["stream"] is False
    assert payload["thinking"] == {"type": "disabled"}
    assert "seed" not in payload
    assert "metadata" not in payload
    assert "response_format" not in payload
    assert "sk-unit-test-secret" not in json.dumps(payload)


@pytest.mark.asyncio
async def test_request_overrides_and_json_mode_payload() -> None:
    captured: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return _response(content='{"answer":"yes","confidence":0.9}')

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(api_key="sk-test", http_client=client)
        await provider.generate(
            _request(
                "Answer in JSON",
                temperature=0.7,
                max_tokens=512,
                seed=7,
                json_mode=True,
                timeout_seconds=5.0,
            )
        )

    payload = captured[0]
    assert payload["temperature"] == 0.7
    assert payload["max_tokens"] == 512
    assert payload["response_format"] == {"type": "json_object"}
    assert "seed" not in payload


@pytest.mark.asyncio
async def test_thinking_can_be_enabled() -> None:
    captured: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return _response()

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(api_key="sk-test", http_client=client, enable_thinking=True)
        await provider.generate(_request())

    assert captured[0]["thinking"] == {"type": "enabled"}


@pytest.mark.asyncio
async def test_structured_generation_appends_schema_instruction_and_validates() -> None:
    captured: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(json.loads(request.content))
        return _response(content='{"answer":"yes","confidence":0.9}')

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(api_key="sk-test", http_client=client)
        request = _request("Is the sky blue?")
        result = await provider.generate_structured(request, Answer)

    assert isinstance(result.data, Answer)
    assert result.data.answer == "yes"
    assert result.data.confidence == 0.9
    assert captured[0]["response_format"] == {"type": "json_object"}
    last_user_message = captured[0]["messages"][-1]["content"]
    assert last_user_message.startswith("Is the sky blue?")
    assert "JSON Schema" in last_user_message
    assert "answer" in last_user_message
    # Caller request is not mutated.
    assert "JSON Schema" not in request.messages[-1].content


@pytest.mark.asyncio
async def test_structured_generation_truncated_and_invalid_json() -> None:
    def truncated(request: httpx.Request) -> httpx.Response:
        return _response(content='{"answer":"yes"', finish_reason="length")

    async with httpx.AsyncClient(transport=httpx.MockTransport(truncated)) as client:
        provider = DeepSeekProvider(api_key="sk-test", http_client=client)
        with pytest.raises(ProviderStructuredOutputError) as exc_info:
            await provider.generate_structured(_request(), Answer)
    assert exc_info.value.details["reason"] == "truncated"
    assert exc_info.value.raw_content == '{"answer":"yes"'

    def invalid(request: httpx.Request) -> httpx.Response:
        return _response(content="the answer is yes")

    async with httpx.AsyncClient(transport=httpx.MockTransport(invalid)) as client:
        provider = DeepSeekProvider(api_key="sk-test", http_client=client)
        with pytest.raises(ProviderStructuredOutputError) as invalid_exc:
            await provider.generate_structured(_request(), Answer)
    assert invalid_exc.value.details["reason"] == "invalid_json"
    assert "the answer is yes" not in str(invalid_exc.value)


@pytest.mark.asyncio
async def test_structured_generation_schema_errors_are_safe() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _response(content='{"answer": 5, "confidence": 2, "secret": "sk-should-not-leak"}')

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(api_key="sk-test", http_client=client)
        with pytest.raises(ProviderStructuredOutputError) as exc_info:
            await provider.generate_structured(_request(), Answer)
    error = exc_info.value
    assert error.details["errors"]
    assert "sk-should-not-leak" not in str(error)
    assert "sk-should-not-leak" not in json.dumps(error.details)


@pytest.mark.asyncio
async def test_structured_generation_json_mode_empty_response_is_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _response(content="   ")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(api_key="sk-test", http_client=client)
        with pytest.raises(ProviderStructuredOutputError) as exc_info:
            await provider.generate_structured(_request(), Answer)
    assert exc_info.value.details["reason"] == "empty"


@pytest.mark.asyncio
async def test_plain_text_empty_response_is_an_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _response(content="")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(api_key="sk-test", http_client=client)
        with pytest.raises(ProviderResponseError):
            await provider.generate(_request())


@pytest.mark.asyncio
async def test_retry_on_rate_limit_honours_retry_after() -> None:
    calls = 0
    sleeper = SleepRecorder()

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"retry-after": "0.25"}, json={"error": "slow down"})
        return _response(request_id="after-retry")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(
            api_key="sk-test",
            http_client=client,
            sleep=sleeper,
            retry_base_delay_seconds=5.0,
        )
        response = await provider.generate(_request())

    assert calls == 2
    assert sleeper.delays == [0.25]
    assert response.retry_count == 1
    assert response.provider_request_id == "after-retry"


@pytest.mark.asyncio
async def test_rate_limit_exhaustion_exposes_retry_after() -> None:
    sleeper = SleepRecorder()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"retry-after": "7"}, json={"error": "rate limited"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(
            api_key="sk-test", http_client=client, sleep=sleeper, max_retries=1
        )
        with pytest.raises(ProviderRateLimitError) as exc_info:
            await provider.generate(_request())

    assert sleeper.delays == [7.0]
    assert exc_info.value.details["retry_after_seconds"] == 7.0
    assert exc_info.value.status_code == 503


@pytest.mark.asyncio
async def test_exponential_backoff_and_server_error_exhaustion() -> None:
    calls = 0
    sleeper = SleepRecorder()

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503, json={"error": "unavailable"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(
            api_key="sk-test",
            http_client=client,
            sleep=sleeper,
            max_retries=2,
            retry_base_delay_seconds=0.25,
            retry_max_delay_seconds=1.0,
        )
        with pytest.raises(ProviderUnavailableError) as exc_info:
            await provider.generate(_request())

    assert calls == 3
    assert sleeper.delays == [0.25, 0.5]
    assert exc_info.value.details["status_code"] == 503
    assert exc_info.value.status_code == 503


@pytest.mark.asyncio
async def test_timeout_is_retried_then_raised() -> None:
    calls = 0
    sleeper = SleepRecorder()

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ReadTimeout("slow upstream", request=request)
        return _response(content="recovered")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(
            api_key="sk-test", http_client=client, sleep=sleeper, max_retries=1
        )
        response = await provider.generate(_request())
    assert response.content == "recovered"
    assert response.retry_count == 1
    assert len(sleeper.delays) == 1

    async def always_timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow upstream", request=request)

    sleeper2 = SleepRecorder()
    async with httpx.AsyncClient(transport=httpx.MockTransport(always_timeout)) as client:
        provider = DeepSeekProvider(
            api_key="sk-test", http_client=client, sleep=sleeper2, max_retries=1
        )
        with pytest.raises(ProviderTimeoutError) as exc_info:
            await provider.generate(_request())
    assert exc_info.value.status_code == 504
    assert len(sleeper2.delays) == 1


@pytest.mark.asyncio
async def test_auth_error_is_not_retried_and_body_is_not_leaked() -> None:
    calls = 0
    sleeper = SleepRecorder()

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            401,
            json={"error": {"message": "bad key sk-unit-test-secret and internal details"}},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(
            api_key="sk-unit-test-secret", http_client=client, sleep=sleeper
        )
        with pytest.raises(ProviderAuthenticationError) as exc_info:
            await provider.generate(_request())

    assert calls == 1
    assert sleeper.delays == []
    assert "sk-unit-test-secret" not in str(exc_info.value)
    assert "internal details" not in str(exc_info.value)
    assert exc_info.value.status_code == 502


@pytest.mark.asyncio
async def test_client_request_error_is_not_retried() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(400, json={"error": "bad request"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(api_key="sk-test", http_client=client, sleep=SleepRecorder())
        with pytest.raises(ProviderRequestError) as exc_info:
            await provider.generate(_request())
    assert calls == 1
    assert exc_info.value.details["status_code"] == 400


@pytest.mark.asyncio
async def test_malformed_success_body_is_not_retried() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, content=b"not-json", headers={"content-type": "text/plain"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(api_key="sk-test", http_client=client, sleep=SleepRecorder())
        with pytest.raises(ProviderResponseError):
            await provider.generate(_request())
    assert calls == 1


@pytest.mark.asyncio
async def test_success_without_choices_or_usage() -> None:
    def no_choices(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": "x", "choices": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(no_choices)) as client:
        provider = DeepSeekProvider(api_key="sk-test", http_client=client)
        with pytest.raises(ProviderResponseError):
            await provider.generate(_request())

    def no_usage(request: httpx.Request) -> httpx.Response:
        return _response(content="ok", omit_usage=True)

    async with httpx.AsyncClient(transport=httpx.MockTransport(no_usage)) as client:
        provider = DeepSeekProvider(api_key="sk-test", http_client=client)
        response = await provider.generate(_request())
    assert response.usage.has_usage is False
    assert response.usage.total_tokens is None


@pytest.mark.asyncio
async def test_retry_after_http_date_is_parsed_and_capped() -> None:
    sleeper = SleepRecorder()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429,
            headers={"retry-after": "Wed, 21 Oct 2015 07:28:00 GMT"},
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = DeepSeekProvider(
            api_key="sk-test",
            http_client=client,
            sleep=sleeper,
            max_retries=1,
            max_retry_after_seconds=0.0,
        )
        with pytest.raises(ProviderRateLimitError):
            await provider.generate(_request())
    assert sleeper.delays == [0.0]


@pytest.mark.asyncio
async def test_provider_error_is_subclass_of_core_provider_error() -> None:
    assert issubclass(ProviderUnavailableError, ProviderError)
    assert issubclass(ProviderStructuredOutputError, ProviderResponseError)
