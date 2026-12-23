from __future__ import annotations

import pytest

from tests.write_recorder import write_check_plugin_helpers


def test_write_check_plugin__passes_a_name_in_a_joined_block(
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

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(passed=1)


def test_write_check_plugin__fails_a_committed_write_of_a_block_that_raised(
    pytester: pytest.Pytester,
) -> None:
    # A recorder keeps nothing of a block that raises, so the name in the block does not count.
    write_check_plugin_helpers.make_test_file(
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

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /boxes/([0-9a-f-]{36}) writes objects that it does not name: annotation \1$"]
    )


@pytest.mark.parametrize("method", ["did_create", "will_change"])
def test_write_check_plugin__fails_a_create_before_the_block_that_names_it(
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
                new_box = create_annotation(
                    session=db_session,
                    collection_id=box.parent_sample.collection_id,
                    sample_id=box.parent_sample_id,
                    annotation_label_id=box.annotation_label_id,
                )
                with recorder.record_writes(
                    session=db_session, action_type=ActionType.ANNOTATION_CREATE
                ) as writes:
                    getattr(writes, METHOD)(
                        entity_type=EntityType.ANNOTATION, entity_ids=[new_box.sample_id]
                    )

            TestClient(app).post("/boxes")
        """,
    )

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /boxes writes objects that it does not name: annotation [0-9a-f-]{36}$"]
    )


def test_write_check_plugin__fails_a_pending_create_before_the_block_that_names_it(
    pytester: pytest.Pytester,
) -> None:
    write_check_plugin_helpers.make_test_file(
        pytester=pytester,
        test="""
        def test_request(db_session: Session) -> None:
            caption = create_image_caption(session=db_session)
            collection_id = caption.sample.collection_id
            app = FastAPI()

            @app.post("/captions")
            def add_caption() -> None:
                sample = SampleTable(collection_id=collection_id)
                db_session.add(sample)
                db_session.flush()
                db_session.add(
                    CaptionTable(
                        sample_id=sample.sample_id,
                        parent_sample_id=caption.parent_sample_id,
                        text="new",
                    )
                )
                with recorder.record_writes(
                    session=db_session, action_type=ActionType.CAPTION_CREATE
                ) as writes:
                    writes.did_create(
                        entity_type=EntityType.CAPTION, entity_ids=[sample.sample_id]
                    )

            TestClient(app).post("/captions")
        """,
    )

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /captions writes objects that it does not name: caption [0-9a-f-]{36}$"]
    )


def test_write_check_plugin__fails_a_write_whose_recorder_raises(
    pytester: pytest.Pytester,
) -> None:
    # `record_writes` logs the error and commits the write, so the write has no record.
    write_check_plugin_helpers.make_test_file(
        pytester=pytester,
        test="""
        class RaisingRecorder(recorder.WriteRecorder):
            @contextlib.contextmanager
            def record(self, session, action_type):
                with recorder.NoRecorder().record(
                    session=session, action_type=action_type
                ) as writes:
                    yield writes
                raise ValueError("The recorder fails after the block.")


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

            with helpers.use_recorder(write_recorder=RaisingRecorder()):
                TestClient(app).post(f"/boxes/{box.sample_id}")
        """,
    )

    result = write_check_plugin_helpers.run_with_check(pytester=pytester)

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /boxes/([0-9a-f-]{36}) writes objects that it does not name: annotation \1$"]
    )


def test_write_check_plugin__fails_a_write_after_the_block_that_names_it(
    pytester: pytest.Pytester,
) -> None:
    # The recorder reads the object when the block ends, so it misses the later write.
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

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /boxes/([0-9a-f-]{36}) writes objects that it does not name: annotation \1$"]
    )


def test_write_check_plugin__fails_a_write_between_two_blocks_that_name_it(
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
                    writes.will_change(
                        entity_type=EntityType.ANNOTATION, entity_ids=[annotation_id]
                    )
                annotation_resolver.update_bounding_box(
                    session=db_session, annotation_id=annotation_id, coordinates=NEW_BOX
                )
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

    result.assert_outcomes(failed=1)
    result.stdout.re_match_lines(
        [r".*POST /boxes/([0-9a-f-]{36}) names objects after it writes them: annotation \1$"]
    )
