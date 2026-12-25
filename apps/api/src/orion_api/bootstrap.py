"""Bootstrap CLI: create the local workspace and print the first API key once.

Usage:
    python -m orion_api.bootstrap [--workspace-name NAME] [--email EMAIL]
    orion-bootstrap

The schema must already be migrated (``alembic upgrade head``). This command never
prints or stores provider credentials.
"""

from __future__ import annotations

import argparse
import sys

from pydantic import ValidationError
from sqlalchemy.exc import OperationalError, ProgrammingError

from orion_api.startup import ensure_local_directories
from orion_core.config import get_settings
from orion_core.errors import OrionError
from orion_core.logging import configure_logging
from orion_infrastructure.database.session import create_database
from orion_research.auth import BootstrapResult, bootstrap_workspace


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="orion-bootstrap",
        description="Create or reuse the local ORION workspace and issue an API key.",
    )
    parser.add_argument("--workspace-name", default="Default Workspace")
    parser.add_argument("--email", default="local@orion.invalid")
    parser.add_argument("--display-name", default="Local Researcher")
    parser.add_argument("--api-key-name", default="local")
    parser.add_argument(
        "--provider",
        choices=["deepseek", "mock"],
        default=None,
        help="Provider for a newly created default configuration (defaults to ORION_DEFAULT_PROVIDER).",
    )
    return parser


def _print_result(result: BootstrapResult, *, deepseek_key_configured: bool) -> None:
    print("ORION bootstrap complete.")
    print(f"  Workspace: {result.workspace_name} ({result.workspace_id})")
    print(f"  User: {result.email} ({result.user_id})")
    print(
        "  Provider configuration: "
        f"{result.provider} / {result.model} ({result.provider_configuration_id})"
    )
    print(f"  API key name: {result.api_key_name}")
    print()
    print("  API key (shown once; store it securely):")
    print(f"    {result.api_key}")
    print()
    print("Only a SHA-256 hash of this key is stored. It cannot be recovered.")
    if result.provider == "deepseek" and not deepseek_key_configured:
        print(
            "Warning: no DeepSeek credential is configured. Set DEEPSEEK_API_KEY in the "
            "environment before starting a DeepSeek research workflow.",
            file=sys.stderr,
        )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = get_settings()
    except ValidationError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1
    configure_logging(settings)
    ensure_local_directories(settings)
    database = create_database(settings)
    try:
        if not database.check_connection():
            print("Database is not reachable. Check ORION_DATABASE_URL.", file=sys.stderr)
            return 1
        session = database.session()
        try:
            result = bootstrap_workspace(
                session,
                settings,
                workspace_name=args.workspace_name,
                email=args.email,
                display_name=args.display_name,
                api_key_name=args.api_key_name,
                provider=args.provider,
            )
        except (OperationalError, ProgrammingError):
            print(
                "Database schema not found. Run 'alembic upgrade head' first.",
                file=sys.stderr,
            )
            return 2
        except OrionError as exc:
            print(f"Bootstrap failed: {exc.message}", file=sys.stderr)
            return 1
        finally:
            session.close()
    finally:
        database.dispose()
    _print_result(result, deepseek_key_configured=settings.deepseek_key_configured)
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI entrypoint
    raise SystemExit(main())
