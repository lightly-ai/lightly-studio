from __future__ import annotations

from uuid import UUID

import pytest
from pydantic import ValidationError

from lightly_studio.jobs import job_function
from lightly_studio.models.compute_job import ComputeTypicalityBody


def test_parse_body() -> None:
    body = job_function.parse_body(
        body_class=ComputeTypicalityBody,
        job_input={"collection_id": str(UUID(int=1)), "metadata_name": "my_typicality"},
    )

    assert body == ComputeTypicalityBody(metadata_name="my_typicality")


def test_parse_body__invalid_value() -> None:
    with pytest.raises(ValidationError, match="metadata_name"):
        job_function.parse_body(
            body_class=ComputeTypicalityBody,
            job_input={"collection_id": str(UUID(int=1)), "metadata_name": 1},
        )
