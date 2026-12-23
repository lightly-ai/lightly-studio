from __future__ import annotations

import pytest

from tests.write_recorder import write_check_plugin_helpers


def test_write_check_plugin__fails_a_request_that_names_a_change_after_the_write(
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
                    annotation_resolver.update_bounding_box(
                        session=db_session, annotation_id=annotation_id, coordinates=NEW_BOX
                    )
                    writes.will_change(
                        entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id]
                    )

            TestClient(app).post(f"/boxes/{box.sample_id}")
        """,
    )

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /boxes/([0-9a-f-]{36}) names objects after it writes them: annotation \1$"]
    )
    result.stdout.no_re_match_line(r".*writes objects that it does not name.*")


def test_write_check_plugin__fails_a_late_name_of_a_change_that_is_not_flushed(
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
                with recorder.record_writes(
                    session=db_session, action_type=ActionType.CAPTION_UPDATE
                ) as writes:
                    [row] = caption_resolver.get_by_ids(
                        session=db_session, sample_ids=[caption_id]
                    )
                    row.text = "new"
                    writes.will_change(entity_type=EntityType.CAPTION, entity_ids=[caption_id])

            TestClient(app).post(f"/captions/{caption.sample_id}")
        """,
    )

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /captions/([0-9a-f-]{36}) names objects after it writes them: caption \1$"]
    )


def test_write_check_plugin__passes_a_second_name_after_the_write(
    pytester: pytest.Pytester,
) -> None:
    # The first name decides. A service can name an object again after it wrote the object.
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
                    writes.will_change(
                        entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id]
                    )

            TestClient(app).post(f"/boxes/{box.sample_id}")
        """,
    )

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_write_check_plugin__passes_a_name_before_the_create_ends(
    pytester: pytest.Pytester,
) -> None:
    # The block creates a box, changes it, and only then names it as created. The box did not
    # exist before the request, so the change is not late.
    write_check_plugin_helpers.make_test_file(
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

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_write_check_plugin__fails_a_delete_that_is_named_as_a_change(
    pytester: pytest.Pytester,
) -> None:
    write_check_plugin_helpers.make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.delete("/boxes/{annotation_id}")
            def edit_box(annotation_id: UUID) -> None:
                with recorder.record_writes(
                    session=db_session, action_type=ActionType.ANNOTATION_DELETE
                ) as writes:
                    writes.will_change(
                        entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id]
                    )
                    annotation_resolver.delete_annotation(
                        session=db_session, annotation_id=annotation_id
                    )

            TestClient(app).delete(f"/boxes/{box.sample_id}")
        """,
    )

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*DELETE /boxes/([0-9a-f-]{36}) names objects with the wrong method: annotation \1$"]
    )


def test_write_check_plugin__fails_a_change_that_is_named_as_a_delete(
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
                    writes.will_delete(
                        entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id]
                    )
                    annotation_resolver.update_bounding_box(
                        session=db_session, annotation_id=annotation_id, coordinates=NEW_BOX
                    )

            TestClient(app).post(f"/boxes/{box.sample_id}")
        """,
    )

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /boxes/([0-9a-f-]{36}) names objects with the wrong method: annotation \1$"]
    )


def test_write_check_plugin__fails_a_change_that_is_named_as_a_create(
    pytester: pytest.Pytester,
) -> None:
    write_check_plugin_helpers.make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            box = create_box(session=db_session)
            app = FastAPI()

            @app.post("/boxes/{annotation_id}")
            def edit_box(annotation_id: UUID) -> None:
                with recorder.record_writes(
                    session=db_session, action_type=ActionType.ANNOTATION_UPDATE_GEOMETRY
                ) as writes:
                    writes.did_create(
                        entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id]
                    )
                    annotation_resolver.update_bounding_box(
                        session=db_session, annotation_id=annotation_id, coordinates=NEW_BOX
                    )

            TestClient(app).post(f"/boxes/{box.sample_id}")
        """,
    )

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /boxes/([0-9a-f-]{36}) names objects with the wrong method: annotation \1$"]
    )


@pytest.mark.parametrize("method", ["will_change", "will_delete"])
def test_write_check_plugin__fails_a_create_that_is_not_named_as_a_create(
    pytester: pytest.Pytester, method: str
) -> None:
    write_check_plugin_helpers.make_test_file(
        pytester=pytester,
        test=f"""
        METHOD = "{method}"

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
                    getattr(writes, METHOD)(
                        entity_type=EntityType.ANNOTATION, entity_ids=[new_box.sample_id]
                    )

            TestClient(app).post("/boxes")
        """,
    )

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /boxes names objects with the wrong method: annotation [0-9a-f-]{36}$"]
    )
