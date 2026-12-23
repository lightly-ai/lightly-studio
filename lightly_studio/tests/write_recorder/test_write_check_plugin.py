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
