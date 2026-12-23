"""The background jobs that a job runner can start, by name."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from pydantic import ConfigDict, JsonValue, TypeAdapter

from lightly_studio.api.dependencies.authorization import Action
from lightly_studio.jobs import compute_jobs, export_jobs, ingestion_jobs
from lightly_studio.jobs.job_function import JobFunction, JobInput

_JOB_INPUT_ADAPTER: TypeAdapter[JobInput] = TypeAdapter(
    JobInput, config=ConfigDict(allow_inf_nan=False)
)


@dataclass(frozen=True)
class JobDefinition:
    """A job that a job runner can start.

    Attributes:
        name: The name that starts the job.
        action: The action that the route which starts the job requires.
        function: The code of the job.
    """

    name: str
    action: Action
    function: JobFunction


JOB_DEFINITIONS: dict[str, JobDefinition] = {
    definition.name: definition
    for definition in (
        JobDefinition(
            name=compute_jobs.COMPUTE_TYPICALITY,
            action=Action.METADATA_WRITE,
            function=compute_jobs.compute_typicality,
        ),
        JobDefinition(
            name=compute_jobs.COMPUTE_SIMILARITY,
            action=Action.METADATA_WRITE,
            function=compute_jobs.compute_similarity,
        ),
        JobDefinition(
            name=compute_jobs.SAMPLING,
            action=Action.SAMPLING_RUN,
            function=compute_jobs.sampling,
        ),
        JobDefinition(
            name=compute_jobs.EVALUATE,
            action=Action.EVALUATION_WRITE,
            function=compute_jobs.evaluate,
        ),
        JobDefinition(
            name=ingestion_jobs.ADD_IMAGES_FROM_PATH,
            action=Action.SAMPLE_CREATE,
            function=ingestion_jobs.add_images_from_path,
        ),
        JobDefinition(
            name=ingestion_jobs.ADD_VIDEOS_FROM_PATH,
            action=Action.SAMPLE_CREATE,
            function=ingestion_jobs.add_videos_from_path,
        ),
        JobDefinition(
            name=ingestion_jobs.ADD_MCAPS_FROM_PATH,
            action=Action.SAMPLE_CREATE,
            function=ingestion_jobs.add_mcaps_from_path,
        ),
        JobDefinition(
            name=ingestion_jobs.ADD_IMAGES,
            action=Action.SAMPLE_CREATE,
            function=ingestion_jobs.add_images,
        ),
        JobDefinition(
            name=ingestion_jobs.ADD_VIDEOS,
            action=Action.SAMPLE_CREATE,
            function=ingestion_jobs.add_videos,
        ),
        JobDefinition(
            name=ingestion_jobs.EMBED_IMAGES,
            action=Action.EMBEDDING_WRITE,
            function=ingestion_jobs.embed_images,
        ),
        JobDefinition(
            name=ingestion_jobs.EMBED_VIDEOS,
            action=Action.EMBEDDING_WRITE,
            function=ingestion_jobs.embed_videos,
        ),
        JobDefinition(
            name=ingestion_jobs.EMBED_ANNOTATIONS,
            action=Action.EMBEDDING_WRITE,
            function=ingestion_jobs.embed_annotations,
        ),
        JobDefinition(
            name=export_jobs.EXPORT_MCAP_ANNOTATIONS,
            action=Action.EXPORT_WRITE,
            function=export_jobs.export_mcap_annotations,
        ),
    )
}


def get_job_definition(job_name: str) -> JobDefinition:
    """Return the definition of a job.

    Raises:
        ValueError: If no job has the name `job_name`.
    """
    job_definition = JOB_DEFINITIONS.get(job_name)
    if job_definition is None:
        raise ValueError(f"Job '{job_name}' does not exist.")
    return job_definition


def validate_job_input(job_input: Mapping[str, JsonValue]) -> JobInput:
    """Return a validated copy of the job input.

    The copy keeps the job from sharing objects with the caller.

    Raises:
        ValidationError: If a value in the job input is not a JSON value.
    """
    return _JOB_INPUT_ADAPTER.validate_python(job_input)
