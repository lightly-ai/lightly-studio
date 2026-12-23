from __future__ import annotations

import textwrap

import pytest
from pytest_mock import MockerFixture

from tests.write_recorder import write_check_plugin

# Each test runs a test file of its own with the check on. The route body is the part that differs.
_TEST_FILE = """
import contextlib
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.resolvers import annotation_resolver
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
)


def test_request(db_session: Session) -> None:
    collection_id = create_collection(session=db_session).collection_id
    image = create_image(session=db_session, collection_id=collection_id)
    label = create_annotation_label(session=db_session, root_collection_id=collection_id)

    def create_box():
        return create_annotation(
            session=db_session,
            collection_id=collection_id,
            sample_id=image.sample_id,
            annotation_label_id=label.annotation_label_id,
        )

    def add_caption():
        create_caption(
            session=db_session, collection_id=collection_id, parent_sample_id=image.sample_id
        )

    def move_box():
        annotation_resolver.update_bounding_box(
            session=db_session,
            annotation_id=box_id,
            coordinates=BoundingBoxCoordinates(x=1, y=2, width=3, height=4),
        )

    def delete_box():
        annotation_resolver.delete_annotation(
            session=db_session, annotation_id=box_id, delete_sample=True
        )

    def record():
        return recorder.record_writes(
            session=db_session, action_type=ActionType.ANNOTATION_UPDATE
        )

    box_id = create_box().sample_id
    app = FastAPI()

    @app.api_route("/boxes", methods=["GET", "POST"])
    def route() -> None:
{route_body}

    TestClient(app).request("{method}", "/boxes")
"""

_NAMED_CHANGE = """
with record() as writes:
    writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[box_id])
    move_box()
"""
_NAMED_DELETE = """
with record() as writes:
    writes.will_delete(entity_type=EntityType.ANNOTATION, entity_ids=lambda: [box_id])
    delete_box()
"""
_NAMED_CREATE = """
with record() as writes:
    writes.did_create(entity_type=EntityType.ANNOTATION, entity_ids=[create_box().sample_id])
"""
_NAMED_TWICE = _NAMED_CHANGE + _NAMED_CHANGE
_NAMED_AFTER_THE_WRITE = """
with record() as writes:
    move_box()
    writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[box_id])
"""
_NAMED_IN_A_BLOCK_THAT_RAISES = """
with contextlib.suppress(ValueError), record() as writes:
    writes.will_change(entity_type=EntityType.ANNOTATION, entity_ids=[box_id])
    move_box()
    raise ValueError("The block fails after the write is committed.")
"""


@pytest.mark.parametrize(
    "route_body", ["move_box()", "create_box()", "delete_box()", "add_caption()"]
)
def test_write_check_plugin__fails_an_unnamed_write(
    pytester: pytest.Pytester, route_body: str
) -> None:
    result = _run_with_check(pytester=pytester, route_body=route_body)

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*POST /boxes writes objects that it does not name: *"])


@pytest.mark.parametrize("route_body", [_NAMED_CHANGE, _NAMED_DELETE, _NAMED_CREATE, _NAMED_TWICE])
def test_write_check_plugin__passes_a_named_write(
    pytester: pytest.Pytester, route_body: str
) -> None:
    result = _run_with_check(pytester=pytester, route_body=route_body)

    result.assert_outcomes(passed=1)


def test_write_check_plugin__fails_a_name_after_the_write(pytester: pytest.Pytester) -> None:
    result = _run_with_check(pytester=pytester, route_body=_NAMED_AFTER_THE_WRITE)

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*POST /boxes names objects after it writes them: *"])


def test_write_check_plugin__fails_a_committed_write_of_a_block_that_raises(
    pytester: pytest.Pytester,
) -> None:
    result = _run_with_check(pytester=pytester, route_body=_NAMED_IN_A_BLOCK_THAT_RAISES)

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*POST /boxes writes objects that it does not name: *"])


def test_write_check_plugin__skips_read_only_requests(pytester: pytest.Pytester) -> None:
    result = _run_with_check(pytester=pytester, route_body="move_box()", method="GET")

    result.assert_outcomes(passed=1)


def test_write_check_plugin__fails_a_test_with_too_many_rows(
    pytester: pytest.Pytester, mocker: MockerFixture
) -> None:
    mocker.patch.object(write_check_plugin, "_MAX_ROWS", 1)

    # The test has one box, and the request adds a second one.
    result = _run_with_check(pytester=pytester, route_body=_NAMED_CREATE)

    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*reads at most 1 rows of a table*`annotation_base` has more*"])


def _run_with_check(
    pytester: pytest.Pytester, route_body: str, method: str = "POST"
) -> pytest.RunResult:
    pytester.makepyfile(
        _TEST_FILE.format(route_body=textwrap.indent(route_body, " " * 8), method=method)
    )
    # The file runs on DuckDB, so that it needs no second Postgres container.
    return pytester.runpytest("-p", "tests.conftest", "--check-recorded-writes")
