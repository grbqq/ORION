"""Security helpers for API keys and secret redaction."""

from __future__ import annotations

import hashlib
import re
import secrets
from dataclasses import dataclass

API_KEY_PREFIX = "orion_"
API_KEY_PREFIX_DISPLAY_LENGTH = 14

_BEARER_RE = re.compile(r"(?i)\b(bearer\s+)([A-Za-z0-9._~+/=-]{6,})")
_ORION_KEY_RE = re.compile(r"\borion_[A-Za-z0-9_-]{8,}")
_OPENAI_STYLE_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{8,}")
_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|secret|password|token)\b(\s*[=:]\s*)(['\"]?)"
    r"([^\s'\",;]+)"
)


@dataclass(frozen=True, slots=True)
class ApiKeyMaterial:
    """A newly generated API key. ``plaintext`` must only be shown once."""

    plaintext: str
    prefix: str
    key_hash: str


def hash_api_key(plaintext: str) -> str:
    """Return the SHA-256 hex digest used to store an API key."""

    if not plaintext or not plaintext.strip():
        raise ValueError("API key must not be empty")
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


def generate_api_key() -> ApiKeyMaterial:
    """Create a new workspace API key with a display prefix and stored hash."""

    plaintext = f"{API_KEY_PREFIX}{secrets.token_urlsafe(32)}"
    return ApiKeyMaterial(
        plaintext=plaintext,
        prefix=plaintext[:API_KEY_PREFIX_DISPLAY_LENGTH],
        key_hash=hash_api_key(plaintext),
    )


def redact_text(value: str) -> str:
    """Redact common credential shapes from a log or error string."""

    result = _ASSIGNMENT_RE.sub(r"\1\2[REDACTED]", value)
    result = _BEARER_RE.sub(r"\1[REDACTED]", result)
    result = _ORION_KEY_RE.sub("orion_[REDACTED]", result)
    result = _OPENAI_STYLE_KEY_RE.sub("[REDACTED]", result)
    return result


def redact_value(value: object) -> object:
    """Recursively redact string values in JSON-like structures."""

    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {key: redact_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact_value(item) for item in value)
    return value
