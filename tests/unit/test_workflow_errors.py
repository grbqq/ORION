from __future__ import annotations

from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from orion_research.workflow import _safe_workflow_error


def test_workflow_errors_redact_database_details() -> None:
    """A failed stage must not persist SQL statements, prompts, or driver details."""

    exc = SQLAlchemyError("SELECT secrets FROM prompt_templates WHERE content = 'prompt body'")
    message = _safe_workflow_error(exc)
    assert "SELECT" not in message
    assert "prompt body" not in message
    assert "database error" in message.lower()

    integrity = IntegrityError("INSERT", {}, Exception("constraint detail"))
    message = _safe_workflow_error(integrity)
    assert "INSERT" not in message
    assert "constraint" not in message
    assert "database error" in message.lower()
