"""The bodies of the v1 routes that start compute jobs.

The input of a compute job is the JSON body of its route, with the key `collection_id` added.
"""

from __future__ import annotations

from pydantic import BaseModel


class ComputeTypicalityBody(BaseModel):
    """The body of a request to compute the typicality of each sample.

    Attributes:
        embedding_model_name: The embedding model. None uses the default model.
        metadata_name: The metadata key for the values.
    """

    embedding_model_name: str | None = None
    metadata_name: str = "typicality"
