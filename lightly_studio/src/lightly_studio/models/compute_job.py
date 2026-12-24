"""The bodies of the v1 routes that start compute jobs.

The input of a compute job is the JSON body of its route, with the key `collection_id` added.
The sampling job uses `SamplingJobBody`.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from lightly_studio.errors import CollectionMismatchError
from lightly_studio.models.evaluation_task import EvaluationTask
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.sampling.sampling_config import SamplingConfig


class ComputeTypicalityBody(BaseModel):
    """The body of a request to compute the typicality of each sample.

    Attributes:
        embedding_model_name: The embedding model. None uses the default model.
        metadata_name: The metadata key for the values.
    """

    model_config = ConfigDict(extra="forbid")

    embedding_model_name: str | None = None
    metadata_name: str = "typicality"


class ComputeSimilarityBody(BaseModel):
    """The body of a request to compute the similarity of each sample to the tagged samples.

    Attributes:
        query_tag_name: The tag of the query samples.
        embedding_model_name: The embedding model. None uses the default model.
        metadata_name: The metadata key for the values. None makes a new key.
    """

    model_config = ConfigDict(extra="forbid")

    query_tag_name: str
    embedding_model_name: str | None = None
    metadata_name: str | None = None


class SamplingBody(BaseModel):
    """The body of a request to sample from the matching image samples.

    Attributes:
        config: The sampling config. Its collection is the collection of the route.
        request: The filter, the sort and the offset of the samples to sample from. The
            `cursor` and the `limit` of the request are not used.
        limit: The maximum number of samples to sample from. None uses all.
    """

    model_config = ConfigDict(extra="forbid")

    config: SamplingConfig
    request: SampleQueryRequest
    limit: int | None = Field(default=None, ge=0)

    def check_collection(self, collection_id: UUID) -> None:
        """Make sure that the config is for the collection `collection_id`.

        Raises:
            CollectionMismatchError: If the config is for another collection.
        """
        if self.config.collection_id != collection_id:
            raise CollectionMismatchError(
                "The sampling config must have the collection of the path."
            )


class SamplingJobBody(SamplingBody):
    """The body of the sampling job. The server makes it from the body of the request.

    Attributes:
        checked_sample_ids: The samples that the user may tag. The job samples only from them
            and does not use `request` and `limit`. None if the deployment has no check.
    """

    checked_sample_ids: list[UUID] | None = None


class EvaluateBody(BaseModel):
    """The body of a request to create an evaluation run on the matching image samples.

    Attributes:
        request: The filter, the sort and the offset of the samples to evaluate. The `cursor`
            and the `limit` of the request are not used.
        limit: The maximum number of samples to evaluate. None uses all.
        task: The evaluation run to create.
    """

    model_config = ConfigDict(extra="forbid")

    request: SampleQueryRequest
    limit: int | None = Field(default=None, ge=0)
    task: EvaluationTask
