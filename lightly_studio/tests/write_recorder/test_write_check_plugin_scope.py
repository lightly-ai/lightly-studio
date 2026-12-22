from __future__ import annotations

import pytest
from fastapi.routing import APIRoute

from lightly_studio.api import app as app_module
from tests.write_recorder import write_check_plugin_helpers
from tests.write_recorder.write_check_plugin import EXEMPT_ROUTES


def test_write_check_plugin__skips_read_only_requests(pytester: pytest.Pytester) -> None:
    write_check_plugin_helpers.make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.get("/boxes/{annotation_id}")
            def move_box(annotation_id: UUID) -> None:
                annotation_resolver.update_bounding_box(
                    session=db_session, annotation_id=annotation_id, coordinates=NEW_BOX
                )

            TestClient(app).get(f"/boxes/{box.sample_id}")
        """,
    )

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_write_check_plugin__ignores_writes_outside_requests(pytester: pytest.Pytester) -> None:
    write_check_plugin_helpers.make_test_file(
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

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_write_check_plugin__ignores_interpolated_cuboids(pytester: pytest.Pytester) -> None:
    write_check_plugin_helpers.make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.post("/cuboids")
            def add_cuboid() -> None:
                cuboid = cuboid_create(
                    parent_sample_id=box.parent_sample_id,
                    annotation_label_id=box.annotation_label_id,
                )
                cuboid.cuboid_3d.interpolated = True
                annotation_resolver.create_many(
                    session=db_session,
                    parent_collection_id=box.sample.collection_id,
                    annotations=[cuboid],
                )

            TestClient(app).post("/cuboids")
        """,
    )

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_write_check_plugin__skips_exempt_routes(pytester: pytest.Pytester) -> None:
    # The first route is in `EXEMPT_ROUTES`. The other two differ from it in the method or in
    # the path.
    write_check_plugin_helpers.make_test_file(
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

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1, failed=2)
    result.stdout.re_match_lines_random(
        [
            r".*PUT /api/collections/[0-9a-f-]{36}/deep-copy writes objects .*",
            r".*POST /api/collections/[0-9a-f-]{36}/deep-copy/again writes objects .*",
        ]
    )


def test_write_check_plugin__is_off_by_default(pytester: pytest.Pytester) -> None:
    write_check_plugin_helpers.make_test_file(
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
