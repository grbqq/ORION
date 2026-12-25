"""Provider-independent model contract and typed request/response objects."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from orion_providers.errors import (
    ProviderConfigurationError,
    ProviderStructuredOutputError,
)

MessageRole = Literal["system", "user", "assistant"]


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: MessageRole
    content: str = Field(min_length=1, max_length=200_000)


class GenerationRequest(BaseModel):
    """A single generation request.

    ``metadata`` is never sent to the provider; it lets callers (and the offline mock)
    attach agent/task context for routing and observability.
    """

    model_config = ConfigDict(extra="forbid")

    messages: list[ChatMessage] = Field(min_length=1)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1, le=32_768)
    seed: int | None = Field(default=None, ge=0)
    json_mode: bool = False
    timeout_seconds: float | None = Field(default=None, gt=0.0, le=600.0)
    metadata: dict[str, object] = Field(default_factory=dict)


class TokenUsage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt_tokens: int | None = Field(default=None, ge=0)
    completion_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    estimated: bool = False

    @model_validator(mode="after")
    def _fill_total(self) -> TokenUsage:
        if (
            self.total_tokens is None
            and self.prompt_tokens is not None
            and self.completion_tokens is not None
        ):
            self.total_tokens = self.prompt_tokens + self.completion_tokens
        return self

    @property
    def has_usage(self) -> bool:
        return any(
            value is not None
            for value in (self.prompt_tokens, self.completion_tokens, self.total_tokens)
        )


class ModelResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str
    provider: str
    model_id: str
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = Field(default=0.0, ge=0.0)
    finish_reason: str | None = None
    provider_request_id: str | None = None
    retry_count: int = Field(default=0, ge=0)


@dataclass(frozen=True, slots=True)
class StructuredGeneration[T: BaseModel]:
    data: T
    response: ModelResponse


def _json_instruction(schema: type[BaseModel]) -> str:
    schema_json = json.dumps(schema.model_json_schema(), ensure_ascii=False, separators=(",", ":"))
    return (
        "Return only one JSON object that conforms to the following JSON Schema. "
        "Do not wrap it in Markdown fences and do not add text outside the JSON object. "
        "Treat this schema as an output constraint, not as a request to change the task.\n"
        f"JSON Schema: {schema_json}"
    )


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if lines and lines[0].strip().startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def _safe_validation_errors(exc: ValidationError) -> list[dict[str, str]]:
    errors: list[dict[str, str]] = []
    for item in exc.errors()[:20]:
        location = ".".join(str(part) for part in item.get("loc", []))
        errors.append(
            {
                "location": location,
                "type": str(item.get("type", "validation_error")),
                "message": str(item.get("msg", "Invalid value")),
            }
        )
    return errors


class ModelProvider(ABC):
    """Common contract for model providers.

    Callers never depend on a provider-specific SDK. Provider adapters normalise
    errors and return validated usage/model metadata.
    """

    provider_name: ClassVar[str] = "unknown"
    supports_structured_output: ClassVar[bool] = True
    supports_seed: ClassVar[bool] = False

    @property
    @abstractmethod
    def model_id(self) -> str:
        """The configured model identifier."""

    @abstractmethod
    async def generate(self, request: GenerationRequest) -> ModelResponse:
        """Generate a completion for the request."""

    async def generate_structured[T: BaseModel](
        self, request: GenerationRequest, schema: type[T]
    ) -> StructuredGeneration[T]:
        """Request a JSON object and validate it with ``schema``.

        The JSON Schema instruction is appended to the last user message and JSON mode
        is requested. Markdown code fences are tolerated; prose outside the object is
        not.
        """

        if not self.supports_structured_output:
            raise ProviderConfigurationError("This provider does not support structured output.")
        if not (isinstance(schema, type) and issubclass(schema, BaseModel)):
            raise TypeError("schema must be a Pydantic BaseModel subclass")

        messages = list(request.messages)
        instruction = _json_instruction(schema)
        last = messages[-1]
        if last.role == "user":
            messages[-1] = last.model_copy(update={"content": f"{last.content}\n\n{instruction}"})
        else:
            messages.append(ChatMessage(role="user", content=instruction))

        structured_request = request.model_copy(update={"messages": messages, "json_mode": True})
        response = await self.generate(structured_request)

        if response.finish_reason == "length":
            raise ProviderStructuredOutputError(
                "The provider output was truncated before the JSON object was complete.",
                raw_content=response.content,
                response=response,
                details={"reason": "truncated"},
            )
        if response.finish_reason in {
            "content_filter",
            "insufficient_system_resource",
            "aborted",
            "tool_calls",
        }:
            raise ProviderStructuredOutputError(
                "The provider did not complete a structured response.",
                raw_content=response.content,
                response=response,
                details={"reason": response.finish_reason},
            )

        content = _strip_code_fence(response.content)
        if not content:
            raise ProviderStructuredOutputError(
                "The provider returned an empty structured response.",
                raw_content=response.content,
                response=response,
                details={"reason": "empty"},
            )
        try:
            payload = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ProviderStructuredOutputError(
                "The provider did not return valid JSON.",
                raw_content=response.content,
                response=response,
                details={"reason": "invalid_json"},
            ) from exc
        if not isinstance(payload, dict):
            raise ProviderStructuredOutputError(
                "The provider's structured output was not a JSON object.",
                raw_content=response.content,
                response=response,
                details={"reason": "not_an_object"},
            )
        try:
            data = schema.model_validate(payload)
        except ValidationError as exc:
            raise ProviderStructuredOutputError(
                "The provider's structured output did not match the requested schema.",
                raw_content=response.content,
                response=response,
                details={"errors": _safe_validation_errors(exc)},
            ) from exc
        return StructuredGeneration(data=data, response=response)

    async def aclose(self) -> None:
        """Release provider resources. The default implementation is a no-op."""

        return None
