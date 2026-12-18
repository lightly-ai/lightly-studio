from __future__ import annotations

import textwrap

import pytest
from fastapi.routing import APIRoute

from lightly_studio.api import app as app_module
from tests.write_recorder.coverage_plugin import EXEMPT_ROUTES

# Each test runs a test file of its own with the option on. The file shares this header.
_HEADER = """
from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import AnnotationBaseTable
from lightly_studio.models.caption import CaptionTable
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


def test_coverage_plugin__fails_a_request_that_changes_an_unnamed_annotation(
    pytester: pytest.Pytester,
) -> None:
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.post("/boxes/{annotation_id}")
            def move_box(annotation_id: UUID) -> None:
                annotation_resolver.update_bounding_box(
                    session=db_session, annotation_id=annotation_id, coordinates=NEW_BOX
                )

            TestClient(app).post(f"/boxes/{box.sample_id}")
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [
            r".*POST /boxes/([0-9a-f-]{36}) writes objects that it does not name: annotation \1$",
            r".*To fix it, wrap each write in `record_writes`\..*",
        ]
    )


def test_coverage_plugin__passes_a_request_that_names_its_changes(
    pytester: pytest.Pytester,
) -> None:
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.post("/boxes/{annotation_id}")
            def move_box(annotation_id: UUID) -> None:
                with recorder.record_writes(
                    session=db_session, action_type=ActionType.ANNOTATION_UPDATE_GEOMETRY
                ) as writes:
                    writes.will_change(
                        entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id]
                    )
                    annotation_resolver.update_bounding_box(
                        session=db_session, annotation_id=annotation_id, coordinates=NEW_BOX
                    )

            TestClient(app).post(f"/boxes/{box.sample_id}")
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_coverage_plugin__fails_a_request_that_changes_an_unnamed_caption(
    pytester: pytest.Pytester,
) -> None:
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            caption = create_image_caption(session=db_session)
            app = FastAPI()

            @app.post("/captions/{caption_id}")
            def edit_caption(caption_id: UUID) -> None:
                caption_resolver.update(session=db_session, sample_id=caption_id, text="new")

            TestClient(app).post(f"/captions/{caption.sample_id}")
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /captions/([0-9a-f-]{36}) writes objects that it does not name: caption \1$"]
    )


def test_coverage_plugin__fails_a_request_that_creates_an_unnamed_annotation(
    pytester: pytest.Pytester,
) -> None:
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.post("/boxes")
            def add_box() -> None:
                create_annotation(
                    session=db_session,
                    collection_id=box.parent_sample.collection_id,
                    sample_id=box.parent_sample_id,
                    annotation_label_id=box.annotation_label_id,
                )

            TestClient(app).post("/boxes")
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /boxes writes objects that it does not name: annotation [0-9a-f-]{36}$"]
    )


def test_coverage_plugin__fails_a_request_that_deletes_an_unnamed_annotation(
    pytester: pytest.Pytester,
) -> None:
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.delete("/boxes/{annotation_id}")
            def delete_box(annotation_id: UUID) -> None:
                annotation_resolver.delete_annotation(
                    session=db_session, annotation_id=annotation_id
                )

            TestClient(app).delete(f"/boxes/{box.sample_id}")
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*DELETE /boxes/([0-9a-f-]{36}) writes objects that it does not name: annotation \1$"]
    )


def test_coverage_plugin__fails_a_request_that_names_a_change_after_the_write(
    pytester: pytest.Pytester,
) -> None:
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.post("/boxes/{annotation_id}")
            def move_box(annotation_id: UUID) -> None:
                with recorder.record_writes(
                    session=db_session, action_type=ActionType.ANNOTATION_UPDATE_GEOMETRY
                ) as writes:
                    annotation_resolver.update_bounding_box(
                        session=db_session, annotation_id=annotation_id, coordinates=NEW_BOX
                    )
                    writes.will_change(
                        entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id]
                    )

            TestClient(app).post(f"/boxes/{box.sample_id}")
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /boxes/([0-9a-f-]{36}) names objects after it writes them: annotation \1$"]
    )
    result.stdout.no_re_match_line(r".*writes objects that it does not name.*")


def test_coverage_plugin__passes_a_second_name_after_the_write(
    pytester: pytest.Pytester,
) -> None:
    # The first name decides. A service can name an object again after it wrote the object.
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.post("/boxes/{annotation_id}")
            def move_box(annotation_id: UUID) -> None:
                with recorder.record_writes(
                    session=db_session, action_type=ActionType.ANNOTATION_UPDATE_GEOMETRY
                ) as writes:
                    writes.will_change(
                        entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id]
                    )
                    annotation_resolver.update_bounding_box(
                        session=db_session, annotation_id=annotation_id, coordinates=NEW_BOX
                    )
                    writes.will_change(
                        entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id]
                    )

            TestClient(app).post(f"/boxes/{box.sample_id}")
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_coverage_plugin__passes_a_name_before_the_create_ends(
    pytester: pytest.Pytester,
) -> None:
    # The block creates a box, changes it, and only then names it as created. The box did not
    # exist before the request, so the change is not late.
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.post("/boxes")
            def add_box() -> None:
                with recorder.record_writes(
                    session=db_session, action_type=ActionType.ANNOTATION_CREATE
                ) as writes:
                    new_box = create_annotation(
                        session=db_session,
                        collection_id=box.parent_sample.collection_id,
                        sample_id=box.parent_sample_id,
                        annotation_label_id=box.annotation_label_id,
                    )
                    writes.will_change(
                        entity_type=EntityType.ANNOTATION, entity_ids=[new_box.sample_id]
                    )
                    annotation_resolver.update_bounding_box(
                        session=db_session, annotation_id=new_box.sample_id, coordinates=NEW_BOX
                    )
                    writes.did_create(
                        entity_type=EntityType.ANNOTATION, entity_ids=[new_box.sample_id]
                    )

            TestClient(app).post("/boxes")
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_coverage_plugin__passes_a_name_in_a_joined_block(
    pytester: pytest.Pytester,
) -> None:
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.post("/boxes/{annotation_id}")
            def move_box(annotation_id: UUID) -> None:
                with recorder.record_writes(
                    session=db_session, action_type=ActionType.ANNOTATION_UPDATE
                ), recorder.record_writes(
                    session=db_session, action_type=ActionType.ANNOTATION_UPDATE_GEOMETRY
                ) as writes:
                    writes.will_change(
                        entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id]
                    )
                    annotation_resolver.update_bounding_box(
                        session=db_session, annotation_id=annotation_id, coordinates=NEW_BOX
                    )

            TestClient(app).post(f"/boxes/{box.sample_id}")
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_coverage_plugin__passes_a_name_without_a_write(
    pytester: pytest.Pytester,
) -> None:
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.post("/boxes/{annotation_id}")
            def keep_box(annotation_id: UUID) -> None:
                with recorder.record_writes(
                    session=db_session, action_type=ActionType.ANNOTATION_UPDATE_GEOMETRY
                ) as writes:
                    writes.will_change(
                        entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id]
                    )

            TestClient(app).post(f"/boxes/{box.sample_id}")
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_coverage_plugin__fails_a_committed_write_of_a_block_that_raised(
    pytester: pytest.Pytester,
) -> None:
    # A recorder keeps nothing of a block that raises, so the name in the block does not count.
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.post("/boxes/{annotation_id}")
            def move_box(annotation_id: UUID) -> None:
                try:
                    with recorder.record_writes(
                        session=db_session, action_type=ActionType.ANNOTATION_UPDATE_GEOMETRY
                    ) as writes:
                        writes.will_change(
                            entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id]
                        )
                        annotation_resolver.update_bounding_box(
                            session=db_session, annotation_id=annotation_id, coordinates=NEW_BOX
                        )
                        raise ValueError("The block fails after the write is committed.")
                except ValueError:
                    pass

            TestClient(app).post(f"/boxes/{box.sample_id}")
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /boxes/([0-9a-f-]{36}) writes objects that it does not name: annotation \1$"]
    )


def test_coverage_plugin__ignores_writes_outside_requests(pytester: pytest.Pytester) -> None:
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            app = FastAPI()

            @app.get("/boxes")
            def count_boxes() -> int:
                return len(annotation_resolver.get_all(session=db_session).annotations)

            client = TestClient(app)
            client.get("/boxes")
            box = create_box(session=db_session)
            annotation_resolver.update_bounding_box(
                session=db_session, annotation_id=box.sample_id, coordinates=NEW_BOX
            )
            client.get("/boxes")
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_coverage_plugin__ignores_cuboids(pytester: pytest.Pytester) -> None:
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.post("/cuboids")
            def add_cuboid() -> None:
                annotation_resolver.create_many(
                    session=db_session,
                    parent_collection_id=box.sample.collection_id,
                    annotations=[
                        cuboid_create(
                            parent_sample_id=box.parent_sample_id,
                            annotation_label_id=box.annotation_label_id,
                        )
                    ],
                )

            TestClient(app).post("/cuboids")
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_coverage_plugin__skips_exempt_routes(pytester: pytest.Pytester) -> None:
    # The first route is in `EXEMPT_ROUTES`. The other two differ from it in the method or in
    # the path.
    _make_test_file(
        pytester=pytester,
        test="""
        import pytest

        @pytest.mark.parametrize(
            ("method", "path"),
            [
                ("POST", "/api/collections/{annotation_id}/deep-copy"),
                ("PUT", "/api/collections/{annotation_id}/deep-copy"),
                ("POST", "/api/collections/{annotation_id}/deep-copy/again"),
            ],
        )
        def test_request(db_session: Session, method: str, path: str) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.api_route(path, methods=[method])
            def move_box(annotation_id: UUID) -> None:
                annotation_resolver.update_bounding_box(
                    session=db_session, annotation_id=annotation_id, coordinates=NEW_BOX
                )

            url = path.format(annotation_id=box.sample_id)
            TestClient(app).request(method=method, url=url)
        """,
    )

    result = _run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1, failed=2)
    result.stdout.re_match_lines_random(
        [
            r".*PUT /api/collections/[0-9a-f-]{36}/deep-copy writes objects .*",
            r".*POST /api/collections/[0-9a-f-]{36}/deep-copy/again writes objects .*",
        ]
    )


def test_coverage_plugin__is_off_by_default(pytester: pytest.Pytester) -> None:
    _make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.post("/boxes/{annotation_id}")
            def move_box(annotation_id: UUID) -> None:
                annotation_resolver.update_bounding_box(
                    session=db_session, annotation_id=annotation_id, coordinates=NEW_BOX
                )

            TestClient(app).post(f"/boxes/{box.sample_id}")
        """,
    )

    result = pytester.runpytest("-p", "tests.conftest")

    result.assert_outcomes(passed=1)


def test_exempt_routes__exist() -> None:
    routes = {
        (method, route.path)
        for route in app_module.create_app().routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }

    assert EXEMPT_ROUTES.keys() - routes == set()


def _make_test_file(pytester: pytest.Pytester, test: str) -> None:
    pytester.makepyfile(_HEADER + textwrap.dedent(test))


def _run_with_check(pytester: pytest.Pytester) -> pytest.RunResult:
    # The file runs on DuckDB, so that it needs no second Postgres container.
    return pytester.runpytest("-p", "tests.conftest", "--check-recorded-writes")
