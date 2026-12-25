"""Structured report generation, read, and export routes."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from orion_api.auth import CurrentPrincipal
from orion_api.dependencies import SessionDep
from orion_core.schemas import Page
from orion_reporting import (
    ReportDetail,
    ReportRead,
    export_report,
    generate_report,
    get_report,
    list_reports,
)

router = APIRouter(tags=["reports"])


@router.post(
    "/research/{research_id}/reports",
    response_model=ReportDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a structured research report",
    description=(
        "Builds a deterministic report from recorded sources, claims, hypotheses, "
        "experiments, runs, metrics, and the latest audit. Model-written narrative is "
        "added by the workflow's Report Writer stage and labelled separately."
    ),
)
def generate_research_report(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ReportDetail:
    return generate_report(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        actor="user",
        commit=True,
    )


@router.get(
    "/research/{research_id}/reports",
    response_model=Page[ReportRead],
    summary="List reports for a research investigation",
)
def list_research_reports(
    research_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ReportRead]:
    return list_reports(
        session,
        workspace_id=principal.workspace_id,
        research_id=research_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/reports/{report_id}",
    response_model=ReportDetail,
    summary="Get a report with all provenance-labelled sections",
)
def get_report_detail(
    report_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
) -> ReportDetail:
    return get_report(session, workspace_id=principal.workspace_id, report_id=report_id)


@router.get(
    "/reports/{report_id}/export",
    summary="Export a report as Markdown, HTML, JSON, or PDF",
)
def export_report_file(
    report_id: uuid.UUID,
    principal: CurrentPrincipal,
    session: SessionDep,
    format: Annotated[str, Query()] = "markdown",
) -> Response:
    filename, media_type, data = export_report(
        session,
        workspace_id=principal.workspace_id,
        report_id=report_id,
        format=format,
    )
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
