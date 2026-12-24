from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueTable,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sequence import SampleSequenceLinkCreate, SequenceTable
from lightly_studio.resolvers import (
    attribute_value_resolver,
    object_track_resolver,
    sequence_resolver,
)
from lightly_studio.resolvers.attribute_value_resolver import InheritedAttributeValue
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
)
from tests.resolvers.video.helpers import VideoStub, create_video_with_frames


def test_get_inherited_by_annotation_ids__sequences(db_session: Session) -> None:
    dataset = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # The creation order of the samples differs from their order in the sequence.
    last = create_image(
        session=db_session, collection_id=dataset.collection_id, file_path_abs="/last.png"
    )
    first = create_image(
        session=db_session, collection_id=dataset.collection_id, file_path_abs="/first.png"
    )
    middle = create_image(
        session=db_session, collection_id=dataset.collection_id, file_path_abs="/middle.png"
    )
    in_other_sequence = create_image(
        session=db_session, collection_id=dataset.collection_id, file_path_abs="/other.png"
    )
    sequence = create_image(
        session=db_session, collection_id=dataset.collection_id, file_path_abs="/sequence.png"
    )
    other_sequence = create_image(
        session=db_session, collection_id=dataset.collection_id, file_path_abs="/sequence2.png"
    )
    db_session.add(SequenceTable(sample_id=sequence.sample_id))
    db_session.add(SequenceTable(sample_id=other_sequence.sample_id))
    db_session.commit()
    sequence_resolver.add_samples(
        session=db_session,
        sequence_sample_id=sequence.sample_id,
        links=[
            SampleSequenceLinkCreate(sample_id=first.sample_id, seq_number=0),
            SampleSequenceLinkCreate(sample_id=middle.sample_id, seq_number=1),
            SampleSequenceLinkCreate(sample_id=last.sample_id, seq_number=2),
        ],
    )
    sequence_resolver.add_samples(
        session=db_session,
        sequence_sample_id=other_sequence.sample_id,
        links=[SampleSequenceLinkCreate(sample_id=in_other_sequence.sample_id, seq_number=5)],
    )
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=1)],
    )
    on_first, on_middle, on_last, on_other = create_annotations(
        session=db_session,
        collection_id=dataset.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=first.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=middle.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=last.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=in_other_sequence.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
        ],
    )
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    no = AttributeOptionTable(attribute_id=parked.attribute_id, name="no", position=0)
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=1)
    db_session.add_all([no, yes])
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=on_first.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=no.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=on_middle.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.commit()

    values = attribute_value_resolver.get_inherited_by_annotation_ids(
        session=db_session,
        annotation_ids=[on_first.sample_id, on_last.sample_id, on_other.sample_id],
    )

    # The first frame has no earlier frame. The other sequence has no value.
    assert values == [
        InheritedAttributeValue(
            annotation_id=on_last.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    ]


def test_get_inherited_by_annotation_ids__track_twice_on_earlier_frame(
    db_session: Session,
) -> None:
    dataset = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # The video has 2 frames.
    video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(duration_s=2.0, fps=1.0),
    )
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=1)],
    )
    twin_a, twin_b, annotation = create_annotations(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video.frame_sample_ids[0],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[0],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
        ],
    )
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    no = AttributeOptionTable(attribute_id=parked.attribute_id, name="no", position=1)
    db_session.add_all([yes, no])
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=twin_a.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=twin_b.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=no.attribute_option_id,
        )
    )
    db_session.commit()

    values = attribute_value_resolver.get_inherited_by_annotation_ids(
        session=db_session, annotation_ids=[annotation.sample_id]
    )

    # The value of the annotation with the lower ID wins.
    option_id_by_annotation_id: dict[UUID, UUID] = {
        twin_a.sample_id: yes.attribute_option_id,
        twin_b.sample_id: no.attribute_option_id,
    }
    assert values == [
        InheritedAttributeValue(
            annotation_id=annotation.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=option_id_by_annotation_id[min(twin_a.sample_id, twin_b.sample_id)],
        )
    ]


def test_get_inherited_by_annotation_ids__other_annotation_source(db_session: Session) -> None:
    dataset = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # The video has 2 frames.
    video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(duration_s=2.0, fps=1.0),
    )
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=1)],
    )
    [with_value] = create_annotations(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video.frame_sample_ids[0],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            )
        ],
        collection_name="first_source",
    )
    [annotation] = create_annotations(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            )
        ],
        collection_name="second_source",
    )
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=with_value.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.commit()

    values = attribute_value_resolver.get_inherited_by_annotation_ids(
        session=db_session, annotation_ids=[annotation.sample_id]
    )

    # The object track decides, not the annotation source.
    assert values == [
        InheritedAttributeValue(
            annotation_id=annotation.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    ]


def test_get_inherited_by_annotation_ids__track_without_frames(db_session: Session) -> None:
    dataset = create_collection(session=db_session)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # The images are in no video and no sequence, so they have no frame position.
    first_image = create_image(
        session=db_session, collection_id=dataset.collection_id, file_path_abs="/first.png"
    )
    second_image = create_image(
        session=db_session, collection_id=dataset.collection_id, file_path_abs="/second.png"
    )
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=1)],
    )
    with_value, without_value = create_annotations(
        session=db_session,
        collection_id=dataset.collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=first_image.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=second_image.sample_id,
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
        ],
    )
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    db_session.add(parked)
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    db_session.add(yes)
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=with_value.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.commit()

    assert (
        attribute_value_resolver.get_inherited_by_annotation_ids(
            session=db_session, annotation_ids=[with_value.sample_id, without_value.sample_id]
        )
        == []
    )


def test_get_inherited_by_annotation_ids__no_annotations(db_session: Session) -> None:
    assert (
        attribute_value_resolver.get_inherited_by_annotation_ids(
            session=db_session, annotation_ids=[]
        )
        == []
    )
