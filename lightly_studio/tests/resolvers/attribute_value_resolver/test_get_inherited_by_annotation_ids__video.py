from __future__ import annotations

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


def test_get_inherited_by_annotation_ids__nearest_earlier_value(db_session: Session) -> None:
    dataset = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # The video has 5 frames. The track is not on frame 3.
    video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(duration_s=5.0, fps=1.0),
    )
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=1)],
    )
    frame_0, frame_1, frame_2, frame_4 = create_annotations(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        annotations=[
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
            AnnotationDetails(
                sample_id=video.frame_sample_ids[2],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[4],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
        ],
    )
    visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.commit()
    fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=1)
    db_session.add_all([fair, good])
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=frame_0.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=frame_2.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=good.attribute_option_id,
        )
    )
    db_session.commit()

    values = attribute_value_resolver.get_inherited_by_annotation_ids(
        session=db_session,
        annotation_ids=[
            frame_0.sample_id,
            frame_1.sample_id,
            frame_2.sample_id,
            frame_4.sample_id,
        ],
    )

    # Frame 0 has no earlier frame. Frame 2 also has an own value, which the caller prefers.
    assert set(values) == {
        InheritedAttributeValue(
            annotation_id=frame_1.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        ),
        InheritedAttributeValue(
            annotation_id=frame_2.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        ),
        InheritedAttributeValue(
            annotation_id=frame_4.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=good.attribute_option_id,
        ),
    }


def test_get_inherited_by_annotation_ids__attributes_from_different_frames(
    db_session: Session,
) -> None:
    dataset = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # The video has 3 frames.
    video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(duration_s=3.0, fps=1.0),
    )
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=1)],
    )
    frame_0, frame_1, frame_2 = create_annotations(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        annotations=[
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
            AnnotationDetails(
                sample_id=video.frame_sample_ids[2],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
        ],
    )
    parked = AttributeTable(dataset_id=dataset.dataset_id, name="parked")
    visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
    db_session.add_all([parked, visibility])
    db_session.commit()
    yes = AttributeOptionTable(attribute_id=parked.attribute_id, name="yes", position=0)
    fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
    db_session.add_all([yes, fair])
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=frame_0.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=frame_1.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        )
    )
    db_session.commit()

    values = attribute_value_resolver.get_inherited_by_annotation_ids(
        session=db_session, annotation_ids=[frame_2.sample_id]
    )

    assert set(values) == {
        InheritedAttributeValue(
            annotation_id=frame_2.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        ),
        InheritedAttributeValue(
            annotation_id=frame_2.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        ),
    }


def test_get_inherited_by_annotation_ids__other_track_and_same_frame(db_session: Session) -> None:
    dataset = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # The video has 2 frames.
    video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(duration_s=2.0, fps=1.0),
    )
    track_id, other_track_id = object_track_resolver.create_many(
        session=db_session,
        tracks=[
            ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=1),
            ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=2),
        ],
    )
    other_track, earlier_untracked, same_frame, annotation, untracked = create_annotations(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video.frame_sample_ids[0],
                annotation_label_id=label.annotation_label_id,
                object_track_id=other_track_id,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[0],
                annotation_label_id=label.annotation_label_id,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=label.annotation_label_id,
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
            sample_id=other_track.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=earlier_untracked.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=same_frame.sample_id,
            attribute_id=parked.attribute_id,
            attribute_option_id=yes.attribute_option_id,
        )
    )
    db_session.commit()

    values = attribute_value_resolver.get_inherited_by_annotation_ids(
        session=db_session, annotation_ids=[annotation.sample_id, untracked.sample_id]
    )

    assert values == []


def test_get_inherited_by_annotation_ids__other_video(db_session: Session) -> None:
    dataset = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # Each video has 2 frames.
    video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(path="/first.mp4", duration_s=2.0, fps=1.0),
    )
    other_video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(path="/second.mp4", duration_s=2.0, fps=1.0),
    )
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=1)],
    )
    with_value, annotation = create_annotations(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video.frame_sample_ids[0],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
            AnnotationDetails(
                sample_id=other_video.frame_sample_ids[1],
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

    values = attribute_value_resolver.get_inherited_by_annotation_ids(
        session=db_session, annotation_ids=[annotation.sample_id]
    )

    assert values == []


def test_get_inherited_by_annotation_ids__video_frames_in_sequence(db_session: Session) -> None:
    dataset = create_collection(session=db_session, sample_type=SampleType.VIDEO)
    label = create_annotation_label(session=db_session, root_collection_id=dataset.collection_id)
    # The video has 3 frames.
    video = create_video_with_frames(
        session=db_session,
        collection_id=dataset.collection_id,
        video=VideoStub(duration_s=3.0, fps=1.0),
    )
    image_dataset = create_collection(session=db_session, collection_name="images")
    sequence = create_image(session=db_session, collection_id=image_dataset.collection_id)
    db_session.add(SequenceTable(sample_id=sequence.sample_id))
    db_session.commit()
    # Frame 1 is nearest to frame 2 in the video. Frame 0 is nearest in the sequence.
    sequence_resolver.add_samples(
        session=db_session,
        sequence_sample_id=sequence.sample_id,
        links=[
            SampleSequenceLinkCreate(sample_id=video.frame_sample_ids[1], seq_number=0),
            SampleSequenceLinkCreate(sample_id=video.frame_sample_ids[0], seq_number=1),
            SampleSequenceLinkCreate(sample_id=video.frame_sample_ids[2], seq_number=2),
        ],
    )
    [track_id] = object_track_resolver.create_many(
        session=db_session,
        tracks=[ObjectTrackCreate(dataset_id=dataset.dataset_id, object_track_number=1)],
    )
    frame_0, frame_1, frame_2 = create_annotations(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        annotations=[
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
            AnnotationDetails(
                sample_id=video.frame_sample_ids[2],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
        ],
    )
    visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.commit()
    fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=1)
    db_session.add_all([fair, good])
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=frame_0.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=frame_1.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=good.attribute_option_id,
        )
    )
    db_session.commit()

    values = attribute_value_resolver.get_inherited_by_annotation_ids(
        session=db_session, annotation_ids=[frame_2.sample_id]
    )

    assert values == [
        InheritedAttributeValue(
            annotation_id=frame_2.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        )
    ]
