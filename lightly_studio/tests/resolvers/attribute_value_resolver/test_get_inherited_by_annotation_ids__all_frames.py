from __future__ import annotations

from uuid import UUID

from sqlmodel import Session

from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
    AnnotationType,
)
from lightly_studio.models.annotation.object_track import ObjectTrackCreate
from lightly_studio.models.attribute import (
    AttributeOptionTable,
    AttributeTable,
    AttributeValueTable,
)
from lightly_studio.models.collection import SampleType
from lightly_studio.models.sample import SampleTable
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


def test_get_inherited_by_annotation_ids__all_frames_track_twice_on_frame(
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
    [annotation] = create_annotations(
        session=db_session,
        collection_id=video.video_frames_collection_id,
        annotations=[
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=label.annotation_label_id,
                object_track_id=track_id,
            ),
        ],
    )
    # Two annotations of the track are on the first frame. Their IDs are fixed, because the lower
    # ID decides which value the later frame inherits.
    low_id = UUID(int=1)
    high_id = UUID(int=2)
    annotation_collection_id = annotation.sample.collection_id
    db_session.add_all(
        [
            SampleTable(sample_id=low_id, collection_id=annotation_collection_id),
            SampleTable(sample_id=high_id, collection_id=annotation_collection_id),
        ]
    )
    db_session.commit()
    db_session.add_all(
        [
            AnnotationBaseTable(
                sample_id=low_id,
                annotation_type=AnnotationType.OBJECT_DETECTION,
                annotation_label_id=label.annotation_label_id,
                parent_sample_id=video.frame_sample_ids[0],
                object_track_id=track_id,
            ),
            AnnotationBaseTable(
                sample_id=high_id,
                annotation_type=AnnotationType.OBJECT_DETECTION,
                annotation_label_id=label.annotation_label_id,
                parent_sample_id=video.frame_sample_ids[0],
                object_track_id=track_id,
            ),
        ]
    )
    db_session.commit()
    visibility = AttributeTable(dataset_id=dataset.dataset_id, name="visibility")
    db_session.add(visibility)
    db_session.commit()
    fair = AttributeOptionTable(attribute_id=visibility.attribute_id, name="fair", position=0)
    good = AttributeOptionTable(attribute_id=visibility.attribute_id, name="good", position=1)
    db_session.add_all([fair, good])
    db_session.commit()
    db_session.add(
        AttributeValueTable(
            sample_id=low_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=high_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=good.attribute_option_id,
        )
    )
    db_session.commit()

    values = attribute_value_resolver.get_inherited_by_annotation_ids(
        session=db_session,
        annotation_ids=[
            low_id,
            high_id,
            annotation.sample_id,
        ],
    )

    # The annotations on the first frame inherit nothing from each other.
    assert values == [
        InheritedAttributeValue(
            annotation_id=annotation.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        ),
    ]


def test_get_inherited_by_annotation_ids__all_frames_of_two_tracks(db_session: Session) -> None:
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
    first, second, other_first, other_second = create_annotations(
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
                sample_id=video.frame_sample_ids[0],
                annotation_label_id=label.annotation_label_id,
                object_track_id=other_track_id,
            ),
            AnnotationDetails(
                sample_id=video.frame_sample_ids[1],
                annotation_label_id=label.annotation_label_id,
                object_track_id=other_track_id,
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
            sample_id=first.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        )
    )
    db_session.add(
        AttributeValueTable(
            sample_id=other_first.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=good.attribute_option_id,
        )
    )
    db_session.commit()

    values = attribute_value_resolver.get_inherited_by_annotation_ids(
        session=db_session,
        annotation_ids=[
            first.sample_id,
            second.sample_id,
            other_first.sample_id,
            other_second.sample_id,
        ],
    )

    assert set(values) == {
        InheritedAttributeValue(
            annotation_id=second.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=fair.attribute_option_id,
        ),
        InheritedAttributeValue(
            annotation_id=other_second.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=good.attribute_option_id,
        ),
    }


def test_get_inherited_by_annotation_ids__all_video_frames_in_sequence(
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
    image_dataset = create_collection(session=db_session, collection_name="images")
    sequence = create_image(session=db_session, collection_id=image_dataset.collection_id)
    db_session.add(SequenceTable(sample_id=sequence.sample_id))
    db_session.commit()
    # The order in the sequence is frame 1, frame 0, frame 2.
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
        session=db_session,
        annotation_ids=[
            frame_0.sample_id,
            frame_1.sample_id,
            frame_2.sample_id,
        ],
    )

    # Frame 1 is first in the sequence, so it has only the value from the video. For frame 2 the
    # video gives "good" and the sequence gives "fair".
    assert set(values) == {
        InheritedAttributeValue(
            annotation_id=frame_0.sample_id,
            attribute_id=visibility.attribute_id,
            attribute_option_id=good.attribute_option_id,
        ),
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
    }
