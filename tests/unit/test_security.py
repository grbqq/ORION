from __future__ import annotations

import pytest

from orion_core.security import (
    API_KEY_PREFIX,
    generate_api_key,
    hash_api_key,
    redact_text,
    redact_value,
)


def test_generated_key_is_prefixed_and_hashed() -> None:
    material = generate_api_key()
    assert material.plaintext.startswith(API_KEY_PREFIX)
    assert len(material.plaintext) > 40
    assert material.prefix == material.plaintext[:14]
    assert material.key_hash == hash_api_key(material.plaintext)
    assert material.key_hash != material.plaintext
    assert len(material.key_hash) == 64


def test_keys_are_unique() -> None:
    first = generate_api_key()
    second = generate_api_key()
    assert first.plaintext != second.plaintext
    assert first.key_hash != second.key_hash


def test_empty_key_cannot_be_hashed() -> None:
    with pytest.raises(ValueError):
        hash_api_key("   ")


@pytest.mark.parametrize(
    ("raw", "secret"),
    [
        ("Authorization: Bearer abcdef123456789", "abcdef123456789"),
        ("token=super-secret-token", "super-secret-token"),
        ("api_key: sk-abcdef1234567890", "sk-abcdef1234567890"),
        ("key is orion_abcdefghijklmnopqrstuvwxyz", "orion_abcdefghijklmnopqrstuvwxyz"),
        ("password=hunter2", "hunter2"),
    ],
)
def test_redaction_removes_secret_shapes(raw: str, secret: str) -> None:
    redacted = redact_text(raw)
    assert secret not in redacted
    assert "[REDACTED]" in redacted


def test_redaction_leaves_plain_text_unchanged() -> None:
    text = "The experiment completed with 12 samples and a valid response rate of 0.9."
    assert redact_text(text) == text


def test_recursive_redaction() -> None:
    payload = {"note": "Bearer abcdef123456", "values": ["token=xyz12345", 3]}
    redacted = redact_value(payload)
    assert "abcdef123456" not in str(redacted)
    assert "xyz12345" not in str(redacted)
    assert redacted["values"][1] == 3  # type: ignore[index]
