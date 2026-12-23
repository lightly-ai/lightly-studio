"""Runs a test file of its own with the write check of `write_check_plugin` on."""

from __future__ import annotations

import textwrap

import pytest

# Each test runs a test file of its own with the option on. The file shares this header.
HEADER = """
import contextlib
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.caption import CaptionTable
from lightly_studio.models.sample import SampleTable
from lightly_studio.resolvers import annotation_resolver, caption_resolver
from lightly_studio.resolvers.annotation_resolver.update_bounding_box import (
    BoundingBoxCoordinates,
)
from lightly_studio.write_recorder import recorder
from lightly_studio.write_recorder.action_type import ActionType
from lightly_studio.write_recorder.entity_type import EntityType
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_caption,
    create_collection,
    create_image,
    cuboid_create,
)
from tests.write_recorder import helpers

NEW_BOX = BoundingBoxCoordinates(x=1, y=2, width=3, height=4)


def create_box(session: Session) -> AnnotationBaseTable:
    collection = create_collection(session=session)
    image = create_image(session=session, collection_id=collection.collection_id)
    label = create_annotation_label(
        session=session, root_collection_id=collection.collection_id
    )
    return create_annotation(
        session=session,
        collection_id=collection.collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
    )


def create_image_caption(session: Session) -> CaptionTable:
    collection = create_collection(session=session)
    image = create_image(session=session, collection_id=collection.collection_id)
    return create_caption(
        session=session,
        collection_id=collection.collection_id,
        parent_sample_id=image.sample_id,
    )
"""


def make_test_file(pytester: pytest.Pytester, test: str) -> None:
    """Writes a test file with `HEADER` and the given test."""
    pytester.makepyfile(HEADER + textwrap.dedent(test))


def run_with_check(pytester: pytest.Pytester) -> pytest.RunResult:
    """Runs the test file with the check on."""
    # The file runs on DuckDB, so that it needs no second Postgres container.
    return pytester.runpytest("-p", "tests.conftest", "--check-recorded-writes")
