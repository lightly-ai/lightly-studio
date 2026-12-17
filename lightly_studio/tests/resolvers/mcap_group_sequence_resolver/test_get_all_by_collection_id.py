"""Tests for get_all_by_collection_id in mcap_group_sequence_resolver."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

import numpy as np
import pytest
from sqlmodel import Session, insert

from lightly_studio.api.routes.api.validators import Paginated
from lightly_studio.models.collection import SampleType
from lightly_studio.models.mcap_group_component_definition import McapDataType
from lightly_studio.models.mcap_group_sequence import McapGroupSequenceTable
from lightly_studio.models.recording import RecordingFormat
from lightly_studio.models.sample import SampleCreate, SampleTable
from lightly_studio.models.sample_embedding import SampleEmbeddingCreate
from lightly_studio.models.sequence import (
    SampleSequenceLinkCreate,
    SampleSequenceLinkTable,
    SequenceTable,
)
from lightly_studio.models.workflow import SampleWorkflowView, WorkflowStatus
from lightly_studio.resolvers import (
    collection_resolver,
    group_resolver,
    mcap_group_component_definition_resolver,
    mcap_group_sequence_resolver,
    recording_resolver,
    sample_embedding_resolver,
    sample_resolver,
    sequence_resolver,
)
from lightly_studio.resolvers.annotations.annotations_filter import AnnotationsFilter
from lightly_studio.resolvers.mcap_group_sequence_resolver.mcap_sequence_filter import (
    McapSequenceFilter,
)
from lightly_studio.resolvers.sample_resolver.sample_filter import SampleFilter
from tests import helpers_workflow
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_embedding_model,
)
from tests.resolvers.mcap_group_sequence_resolver import helpers


def test_get_all_by_collection_id__empty_collection(db_session: Session) -> None:
    """Returns empty result for a collection with no sequences."""
    seq_col = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)

    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=seq_col.collection_id,
        pagination=None,
    )

    assert result.total_count == 0
    assert result.samples == []
    assert result.next_cursor is None


def test_get_all_by_collection_id__returns_mcap_sequences(db_session: Session) -> None:
    """Returns sequences linked to MCAP recordings with correct frame counts."""
    seq_col = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    frame_col = create_collection(session=db_session, sample_type=SampleType.IMAGE)

    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=seq_col.dataset_id,
        uri="/bags/drive_001.mcap",
        format_=RecordingFormat.MCAP,
    )

    frame_ids = sample_resolver.create_many(
        session=db_session,
        samples=[
            SampleCreate(collection_id=frame_col.collection_id),
            SampleCreate(collection_id=frame_col.collection_id),
        ],
    )

    seq_id = mcap_group_sequence_resolver.create(
        session=db_session,
        collection_id=seq_col.collection_id,
        recording_id=recording_id,
    )
    _link_frames_to_sequence(
        session=db_session,
        sequence_sample_id=seq_id,
        frame_sample_ids=frame_ids,
    )

    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=seq_col.collection_id,
        pagination=None,
    )

    assert result.total_count == 1
    assert len(result.samples) == 1
    assert result.samples[0].sample_id == seq_id
    assert result.samples[0].recording_id == recording_id
    assert result.samples[0].sample_count == 2
    assert result.samples[0].sequence_frame is None
    assert result.next_cursor is None


def test_get_all_by_collection_id__scoped_to_collection(db_session: Session) -> None:
    """Sequences from a different collection are not returned."""
    seq_col_a = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    seq_col_b = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)

    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=seq_col_a.dataset_id,
        uri="/bags/drive_001.mcap",
        format_=RecordingFormat.MCAP,
    )

    mcap_group_sequence_resolver.create(
        session=db_session,
        collection_id=seq_col_a.collection_id,
        recording_id=recording_id,
    )

    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=seq_col_b.collection_id,
        pagination=None,
    )

    assert result.total_count == 0
    assert result.samples == []


def test_get_all_by_collection_id__pagination(db_session: Session) -> None:
    """Pagination with tied created_at timestamps is broken by sample_id ascending."""
    seq_col = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)

    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=seq_col.dataset_id,
        uri="/bags/drive_001.mcap",
        format_=RecordingFormat.MCAP,
    )

    # Insert samples with the same created_at to force ties, using deterministic
    # UUIDs so the expected tie-break order (sample_id asc) is predictable.
    fixed_time = datetime(2024, 1, 1, tzinfo=timezone.utc)
    seq_id_a = UUID("00000000-0000-0000-0000-000000000001")
    seq_id_b = UUID("00000000-0000-0000-0000-000000000002")
    seq_id_c = UUID("00000000-0000-0000-0000-000000000003")

    db_session.execute(
        insert(SampleTable).values(
            [
                {
                    "sample_id": seq_id_a,
                    "collection_id": seq_col.collection_id,
                    "created_at": fixed_time,
                    "updated_at": fixed_time,
                },
                {
                    "sample_id": seq_id_b,
                    "collection_id": seq_col.collection_id,
                    "created_at": fixed_time,
                    "updated_at": fixed_time,
                },
                {
                    "sample_id": seq_id_c,
                    "collection_id": seq_col.collection_id,
                    "created_at": fixed_time,
                    "updated_at": fixed_time,
                },
            ]
        )
    )
    db_session.bulk_save_objects(
        [
            SequenceTable(sample_id=seq_id_a),
            SequenceTable(sample_id=seq_id_b),
            SequenceTable(sample_id=seq_id_c),
        ]
    )
    db_session.bulk_save_objects(
        [
            McapGroupSequenceTable(sample_id=seq_id_a, recording_id=recording_id),
            McapGroupSequenceTable(sample_id=seq_id_b, recording_id=recording_id),
            McapGroupSequenceTable(sample_id=seq_id_c, recording_id=recording_id),
        ]
    )
    db_session.commit()

    page_1 = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=seq_col.collection_id,
        pagination=Paginated(offset=0, limit=2),
    )

    assert page_1.total_count == 3
    assert [s.sample_id for s in page_1.samples] == [seq_id_a, seq_id_b]
    assert page_1.next_cursor == 2

    page_2 = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=seq_col.collection_id,
        pagination=Paginated(offset=2, limit=2),
    )

    assert page_2.total_count == 3
    assert [s.sample_id for s in page_2.samples] == [seq_id_c]
    assert page_2.next_cursor is None


def test_get_all_by_collection_id__returns_sequence_frame(db_session: Session) -> None:
    fixture = helpers.create_mcap_sequence(session=db_session, uri="/bags/drive_001.mcap")
    helpers.add_mcap_ticks_to_sequence(
        session=db_session,
        fixture=fixture,
        ticks=[(100, 100), (200, 200)],
    )
    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=fixture.sequence_collection.collection_id,
        pagination=None,
    )
    sequence_frame = result.samples[0].sequence_frame

    assert sequence_frame is not None
    assert (
        sequence_frame.dataset_id,
        sequence_frame.recording_id,
        sequence_frame.channel_id,
        sequence_frame.keyframe_log_time_ns,
    ) == (fixture.sequence_collection.dataset_id, fixture.recording_id, 3, "100")


def test_get_all_by_collection_id__sequence_frame_when_no_tick_is_a_keyframe(
    db_session: Session,
) -> None:
    fixture = helpers.create_mcap_sequence(session=db_session, uri="/bags/drive_001.mcap")
    helpers.add_mcap_ticks_to_sequence(
        session=db_session,
        fixture=fixture,
        ticks=[(100, None), (200, 150), (300, 250)],
    )
    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=fixture.sequence_collection.collection_id,
        pagination=None,
    )
    sequence_frame = result.samples[0].sequence_frame

    assert sequence_frame is not None
    assert sequence_frame.keyframe_log_time_ns == "150"


def test_get_all_by_collection_id__no_sequence_frame_without_camera_frames(
    db_session: Session,
) -> None:
    fixture = helpers.create_mcap_sequence(session=db_session, uri="/bags/lidar_001.mcap")
    helpers.add_mcap_ticks_to_sequence(
        session=db_session,
        fixture=fixture,
        ticks=[(100, None)],
    )
    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=fixture.sequence_collection.collection_id,
        pagination=None,
    )

    assert len(result.samples) == 1
    assert result.samples[0].sequence_frame is None


def test_get_all_by_collection_id__sequence_frame_uses_lowest_index_slot_when_channel_changes(
    db_session: Session,
) -> None:
    """Uses the lowest-indexed VIDEO_FRAME slot instead of its stored channel ID."""
    sequence_collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    group_collection = create_collection(
        session=db_session,
        sample_type=SampleType.GROUP,
        parent_collection_id=sequence_collection.collection_id,
    )
    slots = collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=group_collection.collection_id,
        components=[("front", SampleType.MCAP), ("rear", SampleType.MCAP)],
    )
    mcap_group_component_definition_resolver.create(
        session=db_session,
        collection_id=slots["front"].collection_id,
        mcap_data_type=McapDataType.VIDEO_FRAME,
        channel_id=3,
        frame_id="front",
    )
    mcap_group_component_definition_resolver.create(
        session=db_session,
        collection_id=slots["rear"].collection_id,
        mcap_data_type=McapDataType.VIDEO_FRAME,
        channel_id=5,
        frame_id="rear",
    )
    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=sequence_collection.dataset_id,
        uri="/bags/two_cameras.mcap",
        format_=RecordingFormat.MCAP,
    )
    sample_id = mcap_group_sequence_resolver.create(
        session=db_session,
        collection_id=sequence_collection.collection_id,
        recording_id=recording_id,
    )
    # The front slot's channel ID is from an earlier bag. This recording uses channel 8.
    # Rear has an earlier keyframe, but front has the lower group component index.
    rear_sample_id = helpers.create_mcap_sample(
        session=db_session,
        collection_id=slots["rear"].collection_id,
        channel_id=5,
        log_time_ns=100,
        keyframe_log_time_ns=100,
    )
    front_sample_id = helpers.create_mcap_sample(
        session=db_session,
        collection_id=slots["front"].collection_id,
        channel_id=8,
        log_time_ns=200,
        keyframe_log_time_ns=200,
    )
    group_id = group_resolver.create_many(
        session=db_session,
        collection_id=group_collection.collection_id,
        groups=[{front_sample_id, rear_sample_id}],
    )[0]
    sequence_resolver.add_samples(
        session=db_session,
        sequence_sample_id=sample_id,
        links=[SampleSequenceLinkCreate(sample_id=group_id, seq_number=0, timestamp_ns=100)],
    )

    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=sequence_collection.collection_id,
        pagination=None,
    )
    sequence_frame = result.samples[0].sequence_frame

    assert sequence_frame is not None
    assert sequence_frame.channel_id == 8
    assert sequence_frame.keyframe_log_time_ns == "200"


def test_get_all_by_collection_id__no_sequence_frame_when_resolved_channel_has_no_keyframe(
    db_session: Session,
) -> None:
    """sequence_frame is None when the resolved camera has no keyframe, even if another does."""
    sequence_collection = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    group_collection = create_collection(
        session=db_session,
        sample_type=SampleType.GROUP,
        parent_collection_id=sequence_collection.collection_id,
    )
    slots = collection_resolver.create_group_components(
        session=db_session,
        parent_collection_id=group_collection.collection_id,
        components=[("front", SampleType.MCAP), ("rear", SampleType.MCAP)],
    )
    mcap_group_component_definition_resolver.create(
        session=db_session,
        collection_id=slots["front"].collection_id,
        mcap_data_type=McapDataType.VIDEO_FRAME,
        channel_id=3,
        frame_id="front",
    )
    mcap_group_component_definition_resolver.create(
        session=db_session,
        collection_id=slots["rear"].collection_id,
        mcap_data_type=McapDataType.VIDEO_FRAME,
        channel_id=5,
        frame_id="rear",
    )
    recording_id = recording_resolver.create(
        session=db_session,
        dataset_id=sequence_collection.dataset_id,
        uri="/bags/two_cameras.mcap",
        format_=RecordingFormat.MCAP,
    )
    sample_id = mcap_group_sequence_resolver.create(
        session=db_session,
        collection_id=sequence_collection.collection_id,
        recording_id=recording_id,
    )
    # Only rear has a keyframe.
    front_sample_id = helpers.create_mcap_sample(
        session=db_session,
        collection_id=slots["front"].collection_id,
        channel_id=3,
        log_time_ns=100,
        keyframe_log_time_ns=None,
    )
    rear_sample_id = helpers.create_mcap_sample(
        session=db_session,
        collection_id=slots["rear"].collection_id,
        channel_id=5,
        log_time_ns=100,
        keyframe_log_time_ns=100,
    )
    group_id = group_resolver.create_many(
        session=db_session,
        collection_id=group_collection.collection_id,
        groups=[{front_sample_id, rear_sample_id}],
    )[0]
    sequence_resolver.add_samples(
        session=db_session,
        sequence_sample_id=sample_id,
        links=[SampleSequenceLinkCreate(sample_id=group_id, seq_number=0, timestamp_ns=100)],
    )

    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=sequence_collection.collection_id,
        pagination=None,
    )

    assert result.samples[0].sequence_frame is None


def test_get_all_by_collection_id__filters(db_session: Session) -> None:
    """A sample filter restricts the sequences and the total count."""
    seq_col = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    seq_ids = _create_sequences(session=db_session, collection_id=seq_col.collection_id, count=3)

    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=seq_col.collection_id,
        pagination=None,
        filters=McapSequenceFilter(sample_filter=SampleFilter(sample_ids=[seq_ids[2]])),
    )

    assert result.total_count == 1
    assert [sample.sample_id for sample in result.samples] == [seq_ids[2]]


@pytest.mark.usefixtures("workflow_tables")
def test_get_all_by_collection_id__workflow_states(db_session: Session) -> None:
    """A workflow status filter restricts the sequences and the total count."""
    seq_col = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    seq_ids = _create_sequences(session=db_session, collection_id=seq_col.collection_id, count=3)
    project_id = helpers_workflow.create_project(
        session=db_session, dataset_id=seq_col.collection_id
    )
    helpers_workflow.add_batch_files(
        session=db_session,
        project_id=project_id,
        states={seq_ids[0]: "accepted", seq_ids[1]: "in_progress"},
    )

    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=seq_col.collection_id,
        pagination=None,
        filters=McapSequenceFilter(
            sample_filter=SampleFilter(
                workflow_states=[WorkflowStatus.ACCEPTED, WorkflowStatus.NOT_IN_WORKFLOW]
            )
        ),
    )

    assert result.total_count == 2
    assert [sample.sample_id for sample in result.samples] == [seq_ids[0], seq_ids[2]]


@pytest.mark.usefixtures("workflow_tables")
def test_get_all_by_collection_id__workflow(db_session: Session) -> None:
    """Each batched sequence has its batch and state; the others have none."""
    seq_col = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    seq_ids = _create_sequences(session=db_session, collection_id=seq_col.collection_id, count=3)
    project_id = helpers_workflow.create_project(
        session=db_session, dataset_id=seq_col.collection_id
    )
    batch_id = helpers_workflow.add_batch_files(
        session=db_session,
        project_id=project_id,
        states={seq_ids[0]: "in_review", seq_ids[2]: "accepted"},
    )

    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session, collection_id=seq_col.collection_id, pagination=None
    )

    assert [sample.workflow for sample in result.samples] == [
        SampleWorkflowView(
            project_id=project_id, batch_id=batch_id, state=WorkflowStatus.IN_REVIEW
        ),
        None,
        SampleWorkflowView(project_id=project_id, batch_id=batch_id, state=WorkflowStatus.ACCEPTED),
    ]


@pytest.mark.usefixtures("workflow_tables")
def test_get_all_by_collection_id__workflow_no_project(db_session: Session) -> None:
    """Without a workflow project, no sequence has a batch or state."""
    seq_col = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    _create_sequences(session=db_session, collection_id=seq_col.collection_id, count=2)

    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session, collection_id=seq_col.collection_id, pagination=None
    )

    assert [sample.workflow for sample in result.samples] == [None, None]


def test_get_all_by_collection_id__filters_by_group_annotation_label(db_session: Session) -> None:
    """A sequence matches the annotation filter when one of its groups has the label."""
    sequence_a = helpers.create_mcap_sequence(session=db_session)
    sequence_b = helpers.add_mcap_sequence(session=db_session, fixture=sequence_a)
    [group_a] = helpers.add_mcap_ticks_to_sequence(
        session=db_session, fixture=sequence_a, ticks=[(100, 100)]
    )
    [group_b] = helpers.add_mcap_ticks_to_sequence(
        session=db_session, fixture=sequence_b, ticks=[(200, 200)]
    )
    root_collection_id = sequence_a.sequence_collection.collection_id
    car = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="car"
    )
    person = create_annotation_label(
        session=db_session, root_collection_id=root_collection_id, label_name="person"
    )
    group_collection_id = sequence_a.group_collection.collection_id
    create_annotation(
        session=db_session,
        collection_id=group_collection_id,
        sample_id=group_a,
        annotation_label_id=car.annotation_label_id,
    )
    create_annotation(
        session=db_session,
        collection_id=group_collection_id,
        sample_id=group_b,
        annotation_label_id=person.annotation_label_id,
    )

    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=root_collection_id,
        pagination=None,
        filters=McapSequenceFilter(
            group_annotation_filter=AnnotationsFilter(
                annotation_label_ids=[car.annotation_label_id]
            )
        ),
    )

    assert result.total_count == 1
    assert [sample.sample_id for sample in result.samples] == [sequence_a.sample_id]


def test_get_all_by_collection_id__text_embedding(db_session: Session) -> None:
    """Sequences are ordered by similarity, and sequences without embedding are left out."""
    seq_col = create_collection(session=db_session, sample_type=SampleType.SEQUENCE)
    seq_ids = _create_sequences(session=db_session, collection_id=seq_col.collection_id, count=3)
    model = create_embedding_model(
        session=db_session,
        collection_id=seq_col.collection_id,
        embedding_dimension=3,
        set_as_default=True,
    )
    sample_embedding_resolver.create_many(
        session=db_session,
        sample_embeddings=[
            SampleEmbeddingCreate(
                sample_id=seq_ids[0],
                embedding_model_id=model.embedding_model_id,
                embedding=np.array([1.0, 0.0, 0.0], dtype=np.float32),
            ),
            SampleEmbeddingCreate(
                sample_id=seq_ids[1],
                embedding_model_id=model.embedding_model_id,
                embedding=np.array([0.0, 1.0, 0.0], dtype=np.float32),
            ),
        ],
    )

    result = mcap_group_sequence_resolver.get_all_by_collection_id(
        session=db_session,
        collection_id=seq_col.collection_id,
        pagination=None,
        text_embedding=[0.0, 1.0, 0.0],
    )

    assert result.total_count == 2
    assert [sample.sample_id for sample in result.samples] == [seq_ids[1], seq_ids[0]]
    assert result.samples[0].similarity_score == pytest.approx(1.0)
    assert result.samples[1].similarity_score == pytest.approx(0.0)


def _create_sequences(session: Session, collection_id: UUID, count: int) -> list[UUID]:
    """Create MCAP sequences of one recording, in creation order."""
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    assert collection is not None
    recording_id = recording_resolver.create(
        session=session,
        dataset_id=collection.dataset_id,
        uri="/bags/drive_001.mcap",
        format_=RecordingFormat.MCAP,
    )
    return [
        mcap_group_sequence_resolver.create(
            session=session, collection_id=collection_id, recording_id=recording_id
        )
        for _ in range(count)
    ]


def _link_frames_to_sequence(
    session: Session,
    sequence_sample_id: UUID,
    frame_sample_ids: list[UUID],
) -> None:
    links = [
        SampleSequenceLinkTable(
            sample_id=fid,
            sequence_sample_id=sequence_sample_id,
            seq_number=i,
        )
        for i, fid in enumerate(frame_sample_ids)
    ]
    session.bulk_save_objects(objects=links)
    session.commit()
