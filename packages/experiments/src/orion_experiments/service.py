"""Experiment proposal, approval, execution, dataset, and artifact services."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import time
import uuid
from typing import Any

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from orion_core.domain.enums import (
    DatasetFormat,
    ExperimentRunStatus,
    ExperimentStatus,
    HypothesisStatus,
    ResearchStage,
)
from orion_core.domain.state_machines import (
    allowed_hypothesis_transitions,
    validate_experiment_run_transition,
    validate_experiment_transition,
)
from orion_core.errors import (
    ConflictError,
    DomainValidationError,
    NotFoundError,
)
from orion_core.events import (
    EVENT_EXPERIMENT_APPROVED,
    EVENT_EXPERIMENT_PROPOSED,
    EVENT_EXPERIMENT_REJECTED,
    EVENT_EXPERIMENT_RUN_COMPLETED,
    EVENT_EXPERIMENT_RUN_FAILED,
    EVENT_EXPERIMENT_RUN_STARTED,
)
from orion_core.logging import get_logger
from orion_core.schemas import Page
from orion_core.security import redact_text
from orion_core.time import utcnow
from orion_evaluation.service import evaluate_run
from orion_experiments.errors import ExperimentExecutionError
from orion_experiments.registry import (
    DATASET_EXPERIMENT_TYPES,
    LLM_EXPERIMENT_TYPES,
    validate_criteria,
    validate_parameters,
)
from orion_experiments.runners import RunContext, execute_experiment_runner
from orion_experiments.schemas import (
    ArtifactRead,
    DatasetRead,
    ExperimentConfigurationRead,
    ExperimentCreate,
    ExperimentRead,
    ExperimentRunRead,
)
from orion_hypotheses.service import transition_hypothesis
from orion_infrastructure.database.events import record_research_event
from orion_infrastructure.database.models import (
    Artifact,
    Dataset,
    Experiment,
    ExperimentConfiguration,
    ExperimentRun,
    Hypothesis,
    Research,
)
from orion_infrastructure.execution.environment import collect_environment
from orion_providers import ModelProvider, ProviderConfigurationError
from orion_storage import LocalArtifactStore

logger = get_logger("orion_experiments")


def _get_experiment(
    session: Session, workspace_id: uuid.UUID, experiment_id: uuid.UUID
) -> Experiment:
    experiment = session.scalar(
        select(Experiment).where(
            Experiment.id == experiment_id,
            Experiment.workspace_id == workspace_id,
        )
    )
    if experiment is None:
        raise NotFoundError("Experiment not found.")
    return experiment


def _get_hypothesis(
    session: Session, workspace_id: uuid.UUID, hypothesis_id: uuid.UUID
) -> Hypothesis:
    hypothesis = session.scalar(
        select(Hypothesis).where(
            Hypothesis.id == hypothesis_id,
            Hypothesis.workspace_id == workspace_id,
        )
    )
    if hypothesis is None:
        raise NotFoundError("Hypothesis not found.")
    return hypothesis


def _get_research(session: Session, workspace_id: uuid.UUID, research_id: uuid.UUID) -> Research:
    research = session.scalar(
        select(Research).where(Research.id == research_id, Research.workspace_id == workspace_id)
    )
    if research is None:
        raise NotFoundError("Research not found.")
    return research


def _get_dataset(session: Session, workspace_id: uuid.UUID, dataset_id: uuid.UUID) -> Dataset:
    dataset = session.scalar(
        select(Dataset).where(Dataset.id == dataset_id, Dataset.workspace_id == workspace_id)
    )
    if dataset is None:
        raise NotFoundError("Dataset not found.")
    return dataset


def _get_run(session: Session, workspace_id: uuid.UUID, run_id: uuid.UUID) -> ExperimentRun:
    run = session.scalar(
        select(ExperimentRun).where(
            ExperimentRun.id == run_id,
            ExperimentRun.workspace_id == workspace_id,
        )
    )
    if run is None:
        raise NotFoundError("Experiment run not found.")
    return run


def _latest_configuration(
    session: Session, experiment: Experiment
) -> ExperimentConfiguration | None:
    return session.scalar(
        select(ExperimentConfiguration)
        .where(
            ExperimentConfiguration.experiment_id == experiment.id,
            ExperimentConfiguration.workspace_id == experiment.workspace_id,
        )
        .order_by(ExperimentConfiguration.version.desc())
    )


def _config_read(configuration: ExperimentConfiguration) -> ExperimentConfigurationRead:
    return ExperimentConfigurationRead(
        id=configuration.id,
        version=configuration.version,
        parameters=dict(configuration.parameters),
        evaluation_criteria=list(configuration.evaluation_criteria),
        checksum=configuration.checksum,
        created_at=configuration.created_at,
    )


def _experiment_read(session: Session, experiment: Experiment) -> ExperimentRead:
    configuration = _latest_configuration(session, experiment)
    run_count = int(
        session.scalar(
            select(func.count(ExperimentRun.id)).where(
                ExperimentRun.experiment_id == experiment.id,
                ExperimentRun.workspace_id == experiment.workspace_id,
            )
        )
        or 0
    )
    return ExperimentRead(
        id=experiment.id,
        research_id=experiment.research_id,
        hypothesis_id=experiment.hypothesis_id,
        title=experiment.title,
        objective=experiment.objective,
        experiment_type=experiment.experiment_type,
        status=experiment.status,
        protocol=dict(experiment.protocol),
        dataset_id=experiment.dataset_id,
        configuration=_config_read(configuration) if configuration is not None else None,
        approved_by_id=experiment.approved_by_id,
        approved_at=experiment.approved_at,
        rejection_reason=experiment.rejection_reason,
        run_count=run_count,
        created_at=experiment.created_at,
        updated_at=experiment.updated_at,
    )


def _run_read(session: Session, run: ExperimentRun) -> ExperimentRunRead:
    artifacts = session.scalars(
        select(Artifact)
        .where(
            Artifact.experiment_run_id == run.id,
            Artifact.workspace_id == run.workspace_id,
        )
        .order_by(Artifact.created_at.asc())
    ).all()
    return ExperimentRunRead(
        id=run.id,
        experiment_id=run.experiment_id,
        configuration_id=run.configuration_id,
        run_number=run.run_number,
        status=run.status,
        seed=run.seed,
        provider=run.provider,
        model_id=run.model_id,
        prompt_template_versions=dict(run.prompt_template_versions),
        app_version=run.app_version,
        git_commit=run.git_commit,
        environment=dict(run.environment),
        result=run.result,
        error=run.error,
        started_at=run.started_at,
        completed_at=run.completed_at,
        created_at=run.created_at,
        artifacts=[ArtifactRead.model_validate(item) for item in artifacts],
    )


def _checksum(
    experiment_type: str, parameters: dict[str, Any], criteria: list[dict[str, Any]]
) -> str:
    canonical = json.dumps(
        {
            "experiment_type": experiment_type,
            "parameters": parameters,
            "evaluation_criteria": criteria,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def create_experiment(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    hypothesis_id: uuid.UUID,
    data: ExperimentCreate,
    created_by_id: uuid.UUID | None = None,
    actor: str = "user",
    commit: bool = True,
) -> ExperimentRead:
    research = _get_research(session, workspace_id, research_id)
    hypothesis = _get_hypothesis(session, workspace_id, hypothesis_id)
    if hypothesis.research_id != research.id:
        raise DomainValidationError("The hypothesis must belong to the same research.")
    parameters = validate_parameters(data.experiment_type, data.parameters)
    criteria_input = [
        criterion.model_dump(exclude_none=True) for criterion in data.protocol.evaluation_criteria
    ]
    criteria = validate_criteria(data.experiment_type, criteria_input)

    dataset_record: Dataset | None = None
    if data.experiment_type in DATASET_EXPERIMENT_TYPES:
        if data.dataset_id is None:
            raise DomainValidationError(f"{data.experiment_type} requires a registered dataset_id.")
        dataset_record = _get_dataset(session, workspace_id, data.dataset_id)
        target_column = str(parameters.model_dump().get("target_column", ""))
        if target_column not in dataset_record.column_names:
            raise DomainValidationError("The target column is not present in the dataset.")
        feature_columns = parameters.model_dump().get("feature_columns")
        if isinstance(feature_columns, list):
            missing = [
                column for column in feature_columns if column not in dataset_record.column_names
            ]
            if missing:
                raise DomainValidationError("One or more feature columns are not in the dataset.")
    elif data.dataset_id is not None:
        raise DomainValidationError(f"{data.experiment_type} does not use a dataset.")

    protocol = data.protocol.model_dump(mode="json")
    protocol["evaluation_criteria"] = criteria
    parameter_dict = parameters.model_dump(mode="json")
    config_checksum = _checksum(data.experiment_type, parameter_dict, criteria)
    experiment = Experiment(
        workspace_id=workspace_id,
        research_id=research_id,
        hypothesis_id=hypothesis_id,
        title=data.title,
        objective=data.objective,
        experiment_type=data.experiment_type,
        status=ExperimentStatus.PROPOSED,
        protocol=protocol,
        dataset_id=dataset_record.id if dataset_record is not None else None,
    )
    session.add(experiment)
    session.flush()
    configuration = ExperimentConfiguration(
        workspace_id=workspace_id,
        experiment_id=experiment.id,
        version=1,
        parameters=parameter_dict,
        evaluation_criteria=criteria,
        checksum=config_checksum,
        created_by_id=created_by_id,
    )
    session.add(configuration)
    session.flush()
    record_research_event(
        session,
        research_id=research_id,
        workspace_id=workspace_id,
        event_type=EVENT_EXPERIMENT_PROPOSED,
        stage=ResearchStage.EXPERIMENT_DESIGN,
        actor=actor,
        payload={
            "experiment_id": str(experiment.id),
            "hypothesis_id": str(hypothesis_id),
            "experiment_type": data.experiment_type,
            "status": experiment.status.value,
        },
    )
    if commit:
        session.commit()
        session.refresh(experiment)
    return _experiment_read(session, experiment)


def list_experiments(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID | None = None,
    hypothesis_id: uuid.UUID | None = None,
    limit: int = 20,
    offset: int = 0,
) -> Page[ExperimentRead]:
    if limit < 1 or limit > 100:
        raise DomainValidationError("limit must be between 1 and 100.")
    if offset < 0:
        raise DomainValidationError("offset must be greater than or equal to 0.")
    if research_id is None and hypothesis_id is None:
        raise DomainValidationError("research_id or hypothesis_id is required.")
    filters: list[Any] = [Experiment.workspace_id == workspace_id]
    if research_id is not None:
        _get_research(session, workspace_id, research_id)
        filters.append(Experiment.research_id == research_id)
    if hypothesis_id is not None:
        _get_hypothesis(session, workspace_id, hypothesis_id)
        filters.append(Experiment.hypothesis_id == hypothesis_id)
    total = int(session.scalar(select(func.count(Experiment.id)).where(*filters)) or 0)
    rows = session.scalars(
        select(Experiment)
        .where(*filters)
        .order_by(Experiment.created_at.asc(), Experiment.id.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return Page(
        items=[_experiment_read(session, item) for item in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_experiment(
    session: Session, *, workspace_id: uuid.UUID, experiment_id: uuid.UUID
) -> ExperimentRead:
    return _experiment_read(session, _get_experiment(session, workspace_id, experiment_id))


def approve_experiment(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    experiment_id: uuid.UUID,
    user_id: uuid.UUID,
    actor: str = "user",
) -> ExperimentRead:
    experiment = _get_experiment(session, workspace_id, experiment_id)
    if experiment.status not in {ExperimentStatus.PROPOSED, ExperimentStatus.FAILED}:
        raise ConflictError(
            "Only proposed or previously failed experiments can be approved.",
            code="experiment_not_approvable",
        )
    validate_experiment_transition(experiment.status, ExperimentStatus.APPROVED)
    experiment.status = ExperimentStatus.APPROVED
    experiment.approved_by_id = user_id
    experiment.approved_at = utcnow()
    experiment.rejection_reason = None
    experiment.updated_at = utcnow()
    hypothesis = _get_hypothesis(session, workspace_id, experiment.hypothesis_id)
    if hypothesis.status in {HypothesisStatus.PROPOSED, HypothesisStatus.REVIEWED}:
        transition_hypothesis(
            session,
            hypothesis=hypothesis,
            target=HypothesisStatus.READY_FOR_TESTING,
            actor=actor,
            reason="experiment_approved",
            commit=False,
        )
    record_research_event(
        session,
        research_id=experiment.research_id,
        workspace_id=workspace_id,
        event_type=EVENT_EXPERIMENT_APPROVED,
        stage=ResearchStage.AWAITING_APPROVAL,
        actor=actor,
        payload={"experiment_id": str(experiment.id), "hypothesis_id": str(hypothesis.id)},
    )
    session.commit()
    return _experiment_read(session, experiment)


def reject_experiment(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    experiment_id: uuid.UUID,
    reason: str | None = None,
    actor: str = "user",
) -> ExperimentRead:
    experiment = _get_experiment(session, workspace_id, experiment_id)
    if experiment.status != ExperimentStatus.PROPOSED:
        raise ConflictError(
            "Only proposed experiments can be rejected.", code="experiment_not_rejectable"
        )
    validate_experiment_transition(experiment.status, ExperimentStatus.REJECTED)
    experiment.status = ExperimentStatus.REJECTED
    experiment.rejection_reason = reason.strip()[:1_000] if reason and reason.strip() else None
    experiment.updated_at = utcnow()
    record_research_event(
        session,
        research_id=experiment.research_id,
        workspace_id=workspace_id,
        event_type=EVENT_EXPERIMENT_REJECTED,
        stage=ResearchStage.AWAITING_APPROVAL,
        actor=actor,
        payload={
            "experiment_id": str(experiment.id),
            "reason": experiment.rejection_reason,
        },
    )
    hypothesis = _get_hypothesis(session, workspace_id, experiment.hypothesis_id)
    remaining = session.scalars(
        select(Experiment).where(
            Experiment.workspace_id == workspace_id,
            Experiment.hypothesis_id == hypothesis.id,
            Experiment.id != experiment.id,
            Experiment.status != ExperimentStatus.REJECTED,
        )
    ).all()
    if not remaining and HypothesisStatus.REJECTED in allowed_hypothesis_transitions(
        hypothesis.status
    ):
        transition_hypothesis(
            session,
            hypothesis=hypothesis,
            target=HypothesisStatus.REJECTED,
            actor=actor,
            reason="all_experiments_rejected",
            commit=False,
        )
    session.commit()
    return _experiment_read(session, experiment)


def list_runs(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    experiment_id: uuid.UUID,
    limit: int = 20,
    offset: int = 0,
) -> Page[ExperimentRunRead]:
    if limit < 1 or limit > 100:
        raise DomainValidationError("limit must be between 1 and 100.")
    if offset < 0:
        raise DomainValidationError("offset must be greater than or equal to 0.")
    _get_experiment(session, workspace_id, experiment_id)
    filters: list[Any] = [
        ExperimentRun.workspace_id == workspace_id,
        ExperimentRun.experiment_id == experiment_id,
    ]
    total = int(session.scalar(select(func.count(ExperimentRun.id)).where(*filters)) or 0)
    rows = session.scalars(
        select(ExperimentRun)
        .where(*filters)
        .order_by(ExperimentRun.run_number.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return Page(
        items=[_run_read(session, item) for item in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_run(session: Session, *, workspace_id: uuid.UUID, run_id: uuid.UUID) -> ExperimentRunRead:
    return _run_read(session, _get_run(session, workspace_id, run_id))


def _store_artifact(
    session: Session,
    store: LocalArtifactStore,
    *,
    workspace_id: uuid.UUID,
    research_id: uuid.UUID,
    run_id: uuid.UUID,
    kind: str,
    filename: str,
    content_type: str,
    data: bytes,
    suffix: str,
) -> Artifact:
    stored = store.write_bytes(data, suffix=suffix)
    artifact = Artifact(
        workspace_id=workspace_id,
        research_id=research_id,
        experiment_run_id=run_id,
        kind=kind,
        filename=filename,
        content_type=content_type,
        size_bytes=stored.size_bytes,
        sha256=stored.sha256,
        storage_path=stored.storage_path,
    )
    session.add(artifact)
    return artifact


def _predictions_csv(result: dict[str, Any]) -> bytes:
    y_true = result.get("y_true", [])
    y_pred = result.get("y_pred", [])
    oof_predictions = result.get("oof_predictions")
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    if isinstance(oof_predictions, list) and oof_predictions and isinstance(y_true, list):
        writer.writerow(["index", "seed", "y_true", "y_pred"])
        for entry in oof_predictions:
            if not isinstance(entry, dict):
                continue
            seed = entry.get("seed")
            predictions = entry.get("y_pred")
            if not isinstance(predictions, list):
                continue
            for index, (truth, prediction) in enumerate(zip(y_true, predictions, strict=False)):
                writer.writerow([index, seed, truth, prediction])
        return buffer.getvalue().encode("utf-8")
    writer.writerow(["index", "y_true", "y_pred"])
    for index, (truth, prediction) in enumerate(zip(y_true, y_pred, strict=False)):
        writer.writerow([index, truth, prediction])
    return buffer.getvalue().encode("utf-8")


def _fail_run(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    experiment_id: uuid.UUID,
    run_id: uuid.UUID,
    message: str,
    actor: str,
) -> ExperimentRunRead:
    session.rollback()
    run = _get_run(session, workspace_id, run_id)
    experiment = _get_experiment(session, workspace_id, experiment_id)
    safe_message = redact_text(message)[:1_000] or "experiment_execution_failed"
    if run.status == ExperimentRunStatus.RUNNING:
        validate_experiment_run_transition(run.status, ExperimentRunStatus.FAILED)
        run.status = ExperimentRunStatus.FAILED
    run.error = safe_message
    run.completed_at = utcnow()
    if experiment.status == ExperimentStatus.RUNNING:
        validate_experiment_transition(experiment.status, ExperimentStatus.FAILED)
        experiment.status = ExperimentStatus.FAILED
    experiment.updated_at = utcnow()
    record_research_event(
        session,
        research_id=run.research_id,
        workspace_id=workspace_id,
        event_type=EVENT_EXPERIMENT_RUN_FAILED,
        stage=ResearchStage.EXPERIMENT_EXECUTION,
        actor=actor,
        payload={
            "experiment_id": str(experiment.id),
            "run_id": str(run.id),
            "error_code": "experiment_execution_failed",
        },
    )
    session.commit()
    return _run_read(session, run)


async def run_experiment(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    experiment_id: uuid.UUID,
    provider: ModelProvider | None,
    store: LocalArtifactStore,
    actor: str = "user",
) -> ExperimentRunRead:
    experiment = _get_experiment(session, workspace_id, experiment_id)
    if experiment.status != ExperimentStatus.APPROVED:
        raise ConflictError(
            "Only approved experiments can be run. Approve the experiment first.",
            code="experiment_not_approved",
        )
    configuration = _latest_configuration(session, experiment)
    if configuration is None:
        raise ConflictError(
            "The experiment has no configuration snapshot.", code="experiment_not_configured"
        )
    parameters = validate_parameters(experiment.experiment_type, configuration.parameters)
    dataset_record: Dataset | None = None
    if experiment.experiment_type in DATASET_EXPERIMENT_TYPES:
        if experiment.dataset_id is None:
            raise ExperimentExecutionError("The experiment has no dataset.")
        dataset_record = _get_dataset(session, workspace_id, experiment.dataset_id)
    elif experiment.experiment_type in LLM_EXPERIMENT_TYPES and provider is None:
        raise ProviderConfigurationError(
            f"A model provider is required for {experiment.experiment_type}."
        )

    hypothesis = _get_hypothesis(session, workspace_id, experiment.hypothesis_id)
    if hypothesis.status not in {
        HypothesisStatus.READY_FOR_TESTING,
        HypothesisStatus.TESTING,
    }:
        raise ConflictError(
            "The hypothesis is not in a testable state.",
            code="hypothesis_not_testable",
        )

    validate_experiment_transition(experiment.status, ExperimentStatus.RUNNING)
    if hypothesis.status == HypothesisStatus.READY_FOR_TESTING:
        transition_hypothesis(
            session,
            hypothesis=hypothesis,
            target=HypothesisStatus.TESTING,
            actor=actor,
            reason="experiment_run_started",
            commit=False,
        )
    experiment.status = ExperimentStatus.RUNNING
    experiment.updated_at = utcnow()
    run_number = (
        int(
            session.scalar(
                select(func.coalesce(func.max(ExperimentRun.run_number), 0)).where(
                    ExperimentRun.experiment_id == experiment.id,
                    ExperimentRun.workspace_id == workspace_id,
                )
            )
            or 0
        )
        + 1
    )
    environment = collect_environment()
    seed: int | None = 0
    if experiment.experiment_type == "dataset_classification":
        seed = int(getattr(parameters, "seed", 42))
    elif experiment.experiment_type == "dataset_classification_cv":
        configured_seeds = getattr(parameters, "seeds", None)
        seed = (
            int(configured_seeds[0])
            if isinstance(configured_seeds, list) and configured_seeds
            else 42
        )
    run = ExperimentRun(
        workspace_id=workspace_id,
        research_id=experiment.research_id,
        experiment_id=experiment.id,
        configuration_id=configuration.id,
        run_number=run_number,
        status=ExperimentRunStatus.RUNNING,
        seed=seed,
        provider=provider.provider_name if provider is not None else None,
        model_id=provider.model_id if provider is not None else None,
        prompt_template_versions={},
        app_version=str(environment.get("orion_version") or ""),
        git_commit=environment.get("git_commit"),
        environment=environment,
        started_at=utcnow(),
    )
    session.add(run)
    session.flush()
    record_research_event(
        session,
        research_id=experiment.research_id,
        workspace_id=workspace_id,
        event_type=EVENT_EXPERIMENT_RUN_STARTED,
        stage=ResearchStage.EXPERIMENT_EXECUTION,
        actor=actor,
        payload={
            "experiment_id": str(experiment.id),
            "run_id": str(run.id),
            "run_number": run_number,
        },
    )
    session.commit()

    context = RunContext(
        experiment_id=str(experiment.id),
        research_id=str(experiment.research_id),
        workspace_id=str(workspace_id),
        experiment_type=experiment.experiment_type,
        parameters=parameters,
        dataset=dataset_record,
        run_number=run_number,
        provider=provider,
        store=store,
    )
    started = time.monotonic()
    try:
        output = await execute_experiment_runner(experiment.experiment_type, context)
    except ExperimentExecutionError as exc:
        return _fail_run(
            session,
            workspace_id=workspace_id,
            experiment_id=experiment.id,
            run_id=run.id,
            message=exc.message,
            actor=actor,
        )
    except Exception as exc:  # unexpected: log and mark failed, never leave a run running
        logger.exception("experiment_runner_unexpected_error", extra={"run_id": str(run.id)})
        return _fail_run(
            session,
            workspace_id=workspace_id,
            experiment_id=experiment.id,
            run_id=run.id,
            message=f"internal_experiment_error: {type(exc).__name__}",
            actor=actor,
        )

    try:
        result_payload = json.dumps(
            output.result, ensure_ascii=False, sort_keys=True, indent=2
        ).encode("utf-8")
        logs_payload = "\n".join(output.logs).encode("utf-8")
        _store_artifact(
            session,
            store,
            workspace_id=workspace_id,
            research_id=experiment.research_id,
            run_id=run.id,
            kind="run_result",
            filename=f"run-{run_number}-result.json",
            content_type="application/json",
            data=result_payload,
            suffix=".json",
        )
        _store_artifact(
            session,
            store,
            workspace_id=workspace_id,
            research_id=experiment.research_id,
            run_id=run.id,
            kind="run_log",
            filename=f"run-{run_number}-log.txt",
            content_type="text/plain",
            data=logs_payload,
            suffix=".txt",
        )
        if experiment.experiment_type in DATASET_EXPERIMENT_TYPES:
            _store_artifact(
                session,
                store,
                workspace_id=workspace_id,
                research_id=experiment.research_id,
                run_id=run.id,
                kind="predictions",
                filename=f"run-{run_number}-predictions.csv",
                content_type="text/csv",
                data=_predictions_csv(output.result),
                suffix=".csv",
            )

        run.status = ExperimentRunStatus.COMPLETED
        run.result = output.result
        run.seed = output.seed
        run.prompt_template_versions = dict(output.prompt_template_versions)
        run.completed_at = utcnow()
        experiment.status = ExperimentStatus.COMPLETED
        experiment.updated_at = utcnow()
        session.flush()
        evaluate_run(
            session,
            run=run,
            experiment_type=experiment.experiment_type,
            commit=False,
        )
        record_research_event(
            session,
            research_id=experiment.research_id,
            workspace_id=workspace_id,
            event_type=EVENT_EXPERIMENT_RUN_COMPLETED,
            stage=ResearchStage.EXPERIMENT_EXECUTION,
            actor=actor,
            payload={
                "experiment_id": str(experiment.id),
                "run_id": str(run.id),
                "run_number": run_number,
                "duration_ms": round((time.monotonic() - started) * 1000.0, 3),
            },
        )
        session.commit()
        return _run_read(session, run)
    except Exception as exc:
        logger.exception("experiment_result_finalisation_failed", extra={"run_id": str(run.id)})
        return _fail_run(
            session,
            workspace_id=workspace_id,
            experiment_id=experiment.id,
            run_id=run.id,
            message=f"experiment_finalisation_failed: {type(exc).__name__}",
            actor=actor,
        )


def register_dataset(
    session: Session,
    store: LocalArtifactStore,
    *,
    workspace_id: uuid.UUID,
    name: str,
    version: str,
    csv_bytes: bytes,
    description: str | None = None,
    license: str | None = None,
    source: str | None = None,
    is_synthetic: bool = False,
    created_by_id: uuid.UUID | None = None,
    max_bytes: int = 10 * 1024 * 1024,
    max_rows: int = 50_000,
) -> DatasetRead:
    dataset_name = name.strip()
    dataset_version = version.strip()
    if not dataset_name or len(dataset_name) > 160:
        raise DomainValidationError("Dataset name must be 1-160 characters.")
    if not dataset_version or len(dataset_version) > 40:
        raise DomainValidationError("Dataset version must be 1-40 characters.")
    if not isinstance(csv_bytes, (bytes, bytearray)) or not csv_bytes:
        raise DomainValidationError("Dataset file must not be empty.")
    if len(csv_bytes) > max_bytes:
        raise DomainValidationError("Dataset file exceeds the allowed size.")
    existing = session.scalar(
        select(Dataset).where(
            Dataset.workspace_id == workspace_id,
            Dataset.name == dataset_name,
            Dataset.version == dataset_version,
        )
    )
    if existing is not None:
        raise ConflictError(
            "A dataset with this name and version already exists.", code="dataset_exists"
        )
    try:
        frame = pd.read_csv(io.BytesIO(bytes(csv_bytes)))
    except Exception as exc:
        raise DomainValidationError("Dataset is not a valid CSV file.") from exc
    if len(frame) == 0:
        raise DomainValidationError("Dataset has no data rows.")
    if len(frame) > max_rows:
        raise DomainValidationError(f"Dataset exceeds {max_rows} rows.")
    stored = store.write_bytes(bytes(csv_bytes), suffix=".csv")
    dataset = Dataset(
        workspace_id=workspace_id,
        name=dataset_name,
        version=dataset_version,
        description=description.strip() if description and description.strip() else None,
        format=DatasetFormat.CSV.value,
        storage_path=stored.storage_path,
        checksum=stored.sha256,
        size_bytes=stored.size_bytes,
        row_count=len(frame),
        column_names=[str(column) for column in frame.columns],
        license=license.strip() if license and license.strip() else None,
        source=source.strip() if source and source.strip() else None,
        is_synthetic=is_synthetic,
        created_by_id=created_by_id,
    )
    session.add(dataset)
    session.commit()
    session.refresh(dataset)
    return DatasetRead.model_validate(dataset)


def list_datasets(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> Page[DatasetRead]:
    if limit < 1 or limit > 100:
        raise DomainValidationError("limit must be between 1 and 100.")
    if offset < 0:
        raise DomainValidationError("offset must be greater than or equal to 0.")
    filters: list[Any] = [Dataset.workspace_id == workspace_id]
    total = int(session.scalar(select(func.count(Dataset.id)).where(*filters)) or 0)
    rows = session.scalars(
        select(Dataset)
        .where(*filters)
        .order_by(Dataset.created_at.desc(), Dataset.name.asc())
        .limit(limit)
        .offset(offset)
    ).all()
    return Page(
        items=[DatasetRead.model_validate(item) for item in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
