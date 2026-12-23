from __future__ import annotations

import pytest

from tests.write_recorder import write_check_plugin_helpers


def test_write_check_plugin__fails_a_request_that_changes_an_unnamed_annotation(
    pytester: pytest.Pytester,
) -> None:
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

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [
            r".*POST /boxes/([0-9a-f-]{36}) writes objects that it does not name: annotation \1$",
            r".*To fix it, wrap each write in `record_writes`\..*",
        ]
    )


def test_write_check_plugin__passes_a_request_that_names_its_changes(
    pytester: pytest.Pytester,
) -> None:
    write_check_plugin_helpers.make_test_file(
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

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_write_check_plugin__fails_a_request_that_changes_an_unnamed_caption(
    pytester: pytest.Pytester,
) -> None:
    write_check_plugin_helpers.make_test_file(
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

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /captions/([0-9a-f-]{36}) writes objects that it does not name: caption \1$"]
    )


def test_write_check_plugin__fails_a_request_that_creates_an_unnamed_annotation(
    pytester: pytest.Pytester,
) -> None:
    write_check_plugin_helpers.make_test_file(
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

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /boxes writes objects that it does not name: annotation [0-9a-f-]{36}$"]
    )


def test_write_check_plugin__fails_a_request_that_deletes_an_unnamed_annotation(
    pytester: pytest.Pytester,
) -> None:
    write_check_plugin_helpers.make_test_file(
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

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*DELETE /boxes/([0-9a-f-]{36}) writes objects that it does not name: annotation \1$"]
    )


def test_write_check_plugin__passes_a_name_without_a_write(
    pytester: pytest.Pytester,
) -> None:
    write_check_plugin_helpers.make_test_file(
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

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_write_check_plugin__passes_a_request_that_names_its_deletes(
    pytester: pytest.Pytester,
) -> None:
    write_check_plugin_helpers.make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.delete("/boxes/{annotation_id}")
            def delete_box(annotation_id: UUID) -> None:
                with recorder.record_writes(
                    session=db_session, action_type=ActionType.ANNOTATION_DELETE
                ) as writes:
                    writes.will_delete(
                        entity_type=EntityType.ANNOTATION, entity_ids=lambda: [annotation_id]
                    )
                    annotation_resolver.delete_annotation(
                        session=db_session, annotation_id=annotation_id
                    )

            TestClient(app).delete(f"/boxes/{box.sample_id}")
        """,
    )

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_write_check_plugin__fails_a_request_that_creates_an_unnamed_manual_cuboid(
    pytester: pytest.Pytester,
) -> None:
    write_check_plugin_helpers.make_test_file(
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

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /cuboids writes objects that it does not name: annotation [0-9a-f-]{36}$"]
    )
