"""Run the ORION durable workflow worker.

The worker shares the same database and artifact store as the API. It is optional for
local development because the API can embed a worker (`ORION_WORKFLOW_INLINE_WORKER`),
but it is the recommended process for production and can be scaled independently.
"""

from __future__ import annotations

import argparse
import asyncio
import signal
import sys
import uuid
from contextlib import suppress

from sqlalchemy.orm import Session

from orion_core.config import Settings, get_settings
from orion_core.logging import configure_logging, get_logger
from orion_infrastructure.database.session import create_database
from orion_literature.factory import build_literature_service
from orion_providers import ModelProvider
from orion_research.providers import build_workspace_provider
from orion_research.worker import WorkflowWorker
from orion_storage import LocalArtifactStore

logger = get_logger("orion_worker")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="orion-worker", description="ORION durable workflow worker"
    )
    parser.add_argument(
        "--once", action="store_true", help="Claim and run at most one queued job, then exit"
    )
    parser.add_argument(
        "--worker-id", default=None, help="Stable worker identifier for logs and leases"
    )
    parser.add_argument(
        "--poll-seconds", type=float, default=None, help="Override the idle poll interval"
    )
    parser.add_argument(
        "--lease-seconds", type=int, default=None, help="Override the job lease duration"
    )
    return parser


async def _run(settings: Settings, args: argparse.Namespace) -> int:
    database = create_database(settings)
    literature_service = build_literature_service(settings)
    store = LocalArtifactStore(settings.storage_root)

    def provider_factory(session: Session, workspace_id: uuid.UUID) -> ModelProvider:
        return build_workspace_provider(session, workspace_id, settings)

    worker = WorkflowWorker(
        database.session,
        provider_factory=provider_factory,
        literature_service=literature_service,
        store=store,
        worker_id=args.worker_id,
        poll_seconds=args.poll_seconds or settings.workflow_worker_poll_seconds,
        lease_seconds=args.lease_seconds or settings.workflow_job_lease_seconds,
    )
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signal_name in (signal.SIGINT, signal.SIGTERM):
        with suppress(NotImplementedError, RuntimeError):
            loop.add_signal_handler(signal_name, stop.set)
    try:
        if args.once:
            worked = await worker.run_once()
            print("Processed one workflow job." if worked else "No queued workflow job.")
            return 0
        logger.info("worker_started", extra={"worker_id": worker.worker_id})
        await worker.run_forever(stop)
        return 0
    except KeyboardInterrupt:  # pragma: no cover - interactive terminals
        return 130
    finally:
        await literature_service.aclose()
        database.dispose()


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = get_settings()
        configure_logging(settings)
        return asyncio.run(_run(settings, args))
    except KeyboardInterrupt:  # pragma: no cover
        return 130
    except Exception as exc:
        print(f"Worker failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
