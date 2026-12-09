"""v1 routes that create evaluation runs as background jobs and read evaluation runs."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from lightly_studio.api.dependencies import jobs
from lightly_studio.api.dependencies.jobs import JobRunnerDep
from lightly_studio.api.routes.api.status import HTTP_STATUS_ACCEPTED
from lightly_studio.database.db_manager import SessionDep
from lightly_studio.jobs import compute_jobs
from lightly_studio.models.compute_job import EvaluateBody
from lightly_studio.models.evaluation_confusion_matrix import ConfusionMatrix
from lightly_studio.models.evaluation_metrics import EvaluationMetrics
from lightly_studio.models.evaluation_run import EvaluationRunView
from lightly_studio.models.evaluation_sample_metric import EvaluationSampleMetricView
from lightly_studio.models.job import JobStartedView
from lightly_studio.services import evaluation_service

evaluation_runs_router = APIRouter()


@evaluation_runs_router.post(
    "/collections/{collection_id}/evaluation_runs",
    status_code=HTTP_STATUS_ACCEPTED,
    dependencies=[Depends(jobs.require_job_action(job_name=compute_jobs.EVALUATE))],
)
def v1_create_evaluation_run(
    session: SessionDep, collection_id: UUID, body: EvaluateBody, runner: JobRunnerDep
) -> JobStartedView:
    """Start a job that creates an evaluation run on the matching image samples.

    The job stores the metrics of the run. The job result is the `EvaluationResult` of the run.
    A collection that is not an image collection, or an annotation source that is not valid
    for the task, gives status 400.
    """
    evaluation_service.check_evaluation_task(
        session=session, collection_id=collection_id, task=body.task
    )
    return jobs.start_job(
        runner=runner, job_name=compute_jobs.EVALUATE, collection_id=collection_id, body=body
    )


@evaluation_runs_router.get("/collections/{collection_id}/evaluation_runs")
def v1_list_evaluation_runs(session: SessionDep, collection_id: UUID) -> list[EvaluationRunView]:
    """List the evaluation runs of the dataset of a collection, newest first.

    A collection that does not exist gives status 404.
    """
    evaluation = evaluation_service.get_dataset_evaluation(
        session=session, collection_id=collection_id
    )
    return evaluation.list_runs()


@evaluation_runs_router.get(
    "/collections/{collection_id}/evaluation_runs/{run_id}/confusion_matrix"
)
def v1_get_evaluation_confusion_matrix(
    session: SessionDep, collection_id: UUID, run_id: UUID
) -> ConfusionMatrix:
    """Get the confusion matrix of an evaluation run of the dataset of a collection.

    A collection or a run that does not exist in the dataset gives status 404. A task type
    without a confusion matrix gives status 501.
    """
    evaluation = evaluation_service.get_dataset_evaluation(
        session=session, collection_id=collection_id
    )
    return evaluation.confusion_matrix(run_id=run_id)


@evaluation_runs_router.get("/collections/{collection_id}/evaluation_runs/{run_id}/metrics")
def v1_get_evaluation_metrics(
    session: SessionDep, collection_id: UUID, run_id: UUID
) -> EvaluationMetrics:
    """Get the aggregate metrics of an evaluation run of the dataset of a collection.

    A collection or a run that does not exist in the dataset gives status 404. A task type
    without a confusion matrix gives status 501.
    """
    evaluation = evaluation_service.get_dataset_evaluation(
        session=session, collection_id=collection_id
    )
    return evaluation.metrics(run_id=run_id)


@evaluation_runs_router.get("/collections/{collection_id}/evaluation_runs/{run_id}/sample_metrics")
def v1_get_evaluation_sample_metrics(
    session: SessionDep, collection_id: UUID, run_id: UUID
) -> list[EvaluationSampleMetricView]:
    """Get the per-sample metrics of an evaluation run of the dataset of a collection.

    A collection or a run that does not exist in the dataset gives status 404.
    """
    evaluation = evaluation_service.get_dataset_evaluation(
        session=session, collection_id=collection_id
    )
    return evaluation.sample_metrics(run_id=run_id)
