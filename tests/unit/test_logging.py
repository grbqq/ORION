from __future__ import annotations

import json
import logging
import sys

from orion_core.config import Settings
from orion_core.logging import (
    JsonFormatter,
    TextFormatter,
    configure_logging,
    current_request_id,
    get_log_context,
    log_context,
)


def test_context_binds_and_resets() -> None:
    assert current_request_id() is None
    with log_context(request_id="req-12345678", research_id="research-1"):
        assert current_request_id() == "req-12345678"
        assert get_log_context()["research_id"] == "research-1"
    assert current_request_id() is None
    assert get_log_context()["research_id"] is None


def test_json_formatter_includes_context_and_redacts() -> None:
    record = logging.LogRecord(
        "orion_core.test",
        logging.INFO,
        __file__,
        1,
        "Authorization: Bearer abcdef123456789 token=topsecret",
        (),
        None,
    )
    with log_context(request_id="req-abcdefgh", research_id="res-1"):
        output = json.loads(JsonFormatter().format(record))
    assert output["level"] == "INFO"
    assert output["logger"] == "orion_core.test"
    assert output["module"] == "test_logging"
    assert output["request_id"] == "req-abcdefgh"
    assert output["research_id"] == "res-1"
    assert "abcdef123456789" not in output["message"]
    assert "topsecret" not in output["message"]
    assert "timestamp" in output


def test_json_formatter_redacts_exception_text() -> None:
    try:
        raise RuntimeError("provider failed with sk-abcdef1234567890")
    except RuntimeError:
        exc_info = sys.exc_info()
    record = logging.LogRecord(
        "orion_core.test",
        logging.ERROR,
        __file__,
        1,
        "operation failed",
        (),
        exc_info,
    )
    output = json.loads(JsonFormatter().format(record))
    assert "sk-abcdef1234567890" not in output["exception"]
    assert "[REDACTED]" in output["exception"]


def test_text_formatter_redacts_and_includes_context() -> None:
    record = logging.LogRecord(
        "orion_core.test",
        logging.WARNING,
        __file__,
        1,
        "token=supersecret",
        (),
        None,
    )
    with log_context(request_id="req-text-1234"):
        text = TextFormatter().format(record)
    assert "supersecret" not in text
    assert "request_id=req-text-1234" in text
    assert "WARNING" in text


def test_configure_logging_is_idempotent_and_replaces_only_orion_handler() -> None:
    root = logging.getLogger()
    original_handlers = list(root.handlers)
    original_level = root.level
    try:
        settings = Settings(_env_file=None, log_json=True, log_level="INFO")
        configure_logging(settings)
        configure_logging(settings)
        orion_handlers = [
            handler for handler in root.handlers if getattr(handler, "_orion_handler", False)
        ]
        assert len(orion_handlers) == 1
        assert isinstance(orion_handlers[0].formatter, JsonFormatter)
        assert root.level == logging.INFO
    finally:
        for handler in list(root.handlers):
            if getattr(handler, "_orion_handler", False):
                root.removeHandler(handler)
        for handler in original_handlers:
            if handler not in root.handlers:
                root.addHandler(handler)
        root.setLevel(original_level)
