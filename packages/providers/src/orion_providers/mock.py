"""Deterministic offline provider for tests and explicitly labelled mock runs.

``MockProvider`` makes no network calls. Scripted responses can be supplied as a
queue (consumed in order) or via a callable that inspects the request. Usage values
are estimated and flagged with ``estimated=True``; they are not real token counts.
"""

from __future__ import annotations

import inspect
import json
import time
from collections import deque
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from pydantic import BaseModel

from orion_core.errors import ProviderError
from orion_providers.base import (
    GenerationRequest,
    ModelProvider,
    ModelResponse,
    TokenUsage,
)
from orion_providers.config import ProviderConfig

type MockResult = str | dict[str, Any] | list[Any] | BaseModel | BaseException
type MockResponder = Callable[[GenerationRequest], MockResult | Awaitable[MockResult]]

_DEFAULT_MOCK_MODEL = "mock-orion-v1"


def _estimate_tokens(text: str) -> int:
    # A deterministic, clearly rough estimate for tests; never used as real usage.
    return max(1, (len(text) + 3) // 4)


class MockProvider(ModelProvider):
    """Offline provider with explicit, deterministic scripts."""

    provider_name = "mock"
    supports_structured_output = True
    supports_seed = False

    def __init__(
        self,
        model_id: str = _DEFAULT_MOCK_MODEL,
        *,
        responses: Sequence[MockResult] | None = None,
        responder: MockResponder | None = None,
    ) -> None:
        if responses is not None and responder is not None:
            raise ValueError("Provide either responses or responder, not both.")
        validated = ProviderConfig(provider="mock", model=model_id)
        self._model_id = validated.model
        self._responses: deque[MockResult] | None = (
            deque(responses) if responses is not None else None
        )
        self._responder = responder

    @property
    def model_id(self) -> str:
        return self._model_id

    def __repr__(self) -> str:
        return f"MockProvider(model={self._model_id!r})"

    async def generate(self, request: GenerationRequest) -> ModelResponse:
        started = time.perf_counter()
        if self._responder is not None:
            result = self._responder(request)
            if inspect.isawaitable(result):
                result = await result
        elif self._responses is not None and self._responses:
            result = self._responses.popleft()
        else:
            raise ProviderError(
                "The mock provider has no scripted response available.",
                code="mock_response_exhausted",
                status_code=500,
            )

        if isinstance(result, BaseException):
            raise result
        if isinstance(result, BaseModel):
            content = result.model_dump_json()
        elif isinstance(result, (dict, list)):
            content = json.dumps(result, ensure_ascii=False)
        elif isinstance(result, str):
            content = result
        else:
            raise ProviderError(
                "The mock provider received an unsupported scripted response.",
                code="mock_invalid_response",
                status_code=500,
            )

        prompt_text = "\n".join(message.content for message in request.messages)
        prompt_tokens = _estimate_tokens(prompt_text)
        completion_tokens = _estimate_tokens(content)
        return ModelResponse(
            content=content,
            provider=self.provider_name,
            model_id=self._model_id,
            usage=TokenUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
                estimated=True,
            ),
            latency_ms=(time.perf_counter() - started) * 1000.0,
            finish_reason="stop",
            provider_request_id=None,
            retry_count=0,
        )

    async def aclose(self) -> None:
        return None
