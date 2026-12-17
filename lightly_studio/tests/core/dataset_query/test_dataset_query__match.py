from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlmodel import Session

from lightly_studio.core.dataset_query.boolean_expression import AND, NOT, OR
from lightly_studio.core.dataset_query.classification_query import ClassificationField
from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.dataset_query.image_sample_field import ImageSampleField
from lightly_studio.core.dataset_query.match_expression import MatchExpression
from lightly_studio.core.dataset_query.object_detection_query import (
    ObjectDetectionField,
    ObjectDetectionQuery,
)
from lightly_studio.core.dataset_query.polygon_query import PolygonField, PolygonQuery
from lightly_studio.core.dataset_query.sample_evaluation_query import SampleEvaluationQuery
from lightly_studio.core.dataset_query.segmentation_mask_query import SegmentationMaskField
from lightly_studio.core.dataset_query.video_event_query import VideoEventField, VideoEventQuery
from lightly_studio.core.dataset_query.video_frame_query import VideoFrameQuery
from lightly_studio.resolvers import tag_resolver
from tests.helpers_resolvers import create_collection, create_image, create_tag

pytestmark = pytest.mark.usefixtures("both_transports")


class TestDatasetQueryMatch:
    def test_match__width_less_than(self, persistent_session: Session) -> None:
        """Test filtering samples with width less than 600."""
        # Arrange
        dataset = create_collection(session=persistent_session)
        image1 = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/small.jpg",
            width=500,
            height=400,
        )
        create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/large.jpg",
            width=800,
            height=600,
        )

        # Act
        query = DatasetQuery(dataset=dataset)
        result_samples = query.match(ImageSampleField.width < 600).to_list()

        # Assert
        assert len(result_samples) == 1
        assert result_samples[0].sample_id == image1.sample_id

    def test_match__file_name_equals(self, persistent_session: Session) -> None:
        """Test filtering samples by file name equal to 'target.jpg'."""
        # Arrange
        dataset = create_collection(session=persistent_session)
        image1 = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/target.jpg",
            width=100,
            height=100,
        )
        create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/other.jpg",
            width=200,
            height=200,
        )

        # Act
        query = DatasetQuery(dataset=dataset)
        result_samples = query.match(ImageSampleField.file_name == "target.jpg").to_list()

        # Assert
        assert len(result_samples) == 1
        assert result_samples[0].sample_id == image1.sample_id

    def test_match__created_at_newer(self, persistent_session: Session) -> None:
        """Test filtering samples by created_at field newer than a specific datetime."""
        # Arrange
        dataset = create_collection(session=persistent_session)
        cutoff_time = datetime(2024, 1, 1, 12, 0, 0, tzinfo=timezone.utc)

        # Create older sample
        older_image = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/old.jpg",
            width=100,
            height=100,
        )
        # Update created_at to be older
        older_image.created_at = datetime(2023, 12, 31, 10, 0, 0, tzinfo=timezone.utc)
        persistent_session.add(older_image)
        persistent_session.commit()
        persistent_session.refresh(older_image)

        # Create newer sample
        newer_image = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/new.jpg",
            width=200,
            height=200,
        )
        # Update created_at to be newer
        newer_image.created_at = datetime(2024, 1, 2, 14, 0, 0, tzinfo=timezone.utc)
        persistent_session.add(newer_image)
        persistent_session.commit()
        persistent_session.refresh(newer_image)

        # Act
        query = DatasetQuery(dataset=dataset)
        result_samples = query.match(ImageSampleField.created_at > cutoff_time).to_list()

        # Assert
        assert len(result_samples) == 1
        assert result_samples[0].sample_id == newer_image.sample_id

    def test_match__boolean_combo_flat(self, persistent_session: Session) -> None:
        """Test filtering samples with a flat boolean combination."""
        dataset = create_collection(session=persistent_session)
        create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/target.jpg",
            height=10,
        )
        image2 = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/other.jpg",
            height=11,
        )

        create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/more.jpg",
            height=20,
        )

        # Act
        query = DatasetQuery(dataset=dataset)
        result_samples = query.match(
            AND(ImageSampleField.height < 20, ImageSampleField.height > 10)
        ).to_list()

        # Assert
        assert len(result_samples) == 1
        assert result_samples[0].sample_id == image2.sample_id

    def test_match__boolean_combo_nested(self, persistent_session: Session) -> None:
        """Test filtering samples with a nested boolean combination."""
        dataset = create_collection(session=persistent_session)
        create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/target.jpg",
            height=10,
        )
        image2 = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/other.jpg",
            height=11,
        )

        image3 = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/more.jpg",
            height=20,
        )

        image4 = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/more_2.jpg",
            height=1,
        )

        image5 = create_image(
            session=persistent_session,
            collection_id=dataset.collection_id,
            file_path_abs="/path/to/more_3.jpg",
            height=50,
        )

        # Act
        query = DatasetQuery(dataset=dataset)
        result_samples = query.match(
            OR(
                ImageSampleField.file_name == "more.jpg",  # sample3
                AND(  # sample2
                    ImageSampleField.height < 20, ImageSampleField.height > 10
                ),
                NOT(  # sample4 & sample 5
                    AND(ImageSampleField.height > 2, ImageSampleField.height < 49),
                ),
            )
        ).to_list()

        sample_ids_in_result = {sample.sample_id for sample in result_samples}

        # Assert
        assert len(result_samples) == 4
        assert image2.sample_id in sample_ids_in_result
        assert image3.sample_id in sample_ids_in_result
        assert image4.sample_id in sample_ids_in_result
        assert image5.sample_id in sample_ids_in_result

    def test_match__multiple_calls_raises_error(self, persistent_session: Session) -> None:
        """Test that calling match() twice raises ValueError."""
        # Arrange
        dataset = create_collection(session=persistent_session)
        query = DatasetQuery(dataset=dataset)
        query.match(ImageSampleField.width < 500)

        # Act & Assert
        with pytest.raises(
            ValueError, match="match\\(\\) can only be called once per DatasetQuery instance"
        ):
            query.match(ImageSampleField.width > 500)

    @pytest.mark.parametrize(
        "match_expression",
        [
            PolygonField.width > 20,
            PolygonField.class_name == "cat",
            PolygonField.source == "model",
            PolygonField.confidence > 0.5,
            ObjectDetectionField.width > 20,
            SegmentationMaskField.width > 20,
            ClassificationField.class_name == "cat",
            AND(ImageSampleField.width > 20, PolygonField.width > 20),
            OR(ImageSampleField.width > 20, PolygonField.width > 20),
            NOT(PolygonField.width > 20),
            VideoFrameQuery(ObjectDetectionField.width > 20),
            SampleEvaluationQuery("run", ObjectDetectionField.width > 20),
        ],
    )
    def test_match__annotation_field_outside_annotation_query(
        self, persistent_session: Session, match_expression: MatchExpression
    ) -> None:
        dataset = create_collection(session=persistent_session)
        query = DatasetQuery(dataset=dataset, session=persistent_session)

        with pytest.raises(ValueError, match="requires its annotation query"):
            query.match(match_expression)

    @pytest.mark.parametrize(
        "match_expression",
        [
            PolygonQuery(PolygonField.width > 20),
            VideoEventQuery(VideoEventField.start_time_s > 1),
            VideoEventQuery(VideoEventField.confidence > 0.5),
            VideoFrameQuery(ObjectDetectionQuery(ObjectDetectionField.width > 20)),
        ],
    )
    def test_match__annotation_field_inside_annotation_query(
        self, persistent_session: Session, match_expression: MatchExpression
    ) -> None:
        dataset = create_collection(session=persistent_session)
        query = DatasetQuery(dataset=dataset, session=persistent_session)

        query.match(match_expression)

        assert query.match_expression is match_expression

    def test_match__tags_contains(self, persistent_session: Session) -> None:
        """Test tag contains expression with three samples and two tags."""
        # Arrange
        dataset = create_collection(session=persistent_session)
        collection_id = dataset.collection_id

        # Create three samples
        _image1 = create_image(
            session=persistent_session,
            collection_id=collection_id,
            file_path_abs="/path/to/sample1.jpg",
        )  # no tags
        image2 = create_image(
            session=persistent_session,
            collection_id=collection_id,
            file_path_abs="/path/to/sample2.jpg",
        )  # dog only
        image3 = create_image(
            session=persistent_session,
            collection_id=collection_id,
            file_path_abs="/path/to/sample3.jpg",
        )  # dog and cat

        # Create two tags
        dog_tag = create_tag(
            session=persistent_session, collection_id=collection_id, tag_name="dog"
        )
        cat_tag = create_tag(
            session=persistent_session, collection_id=collection_id, tag_name="cat"
        )

        # Assign tags
        tag_resolver.add_tag_to_sample(
            session=persistent_session, tag_id=dog_tag.tag_id, sample=image2.sample
        )
        tag_resolver.add_tag_to_sample(
            session=persistent_session, tag_id=dog_tag.tag_id, sample=image3.sample
        )
        tag_resolver.add_tag_to_sample(
            session=persistent_session, tag_id=cat_tag.tag_id, sample=image3.sample
        )

        # Test dog tag
        query = DatasetQuery(dataset=dataset)
        result_samples = query.match(ImageSampleField.tags.contains("dog")).to_list()
        assert len(result_samples) == 2
        assert {result_samples[0].sample_id, result_samples[1].sample_id} == {
            image2.sample_id,
            image3.sample_id,
        }

        # Test cat tag
        query = DatasetQuery(dataset=dataset)
        result_samples = query.match(ImageSampleField.tags.contains("cat")).to_list()
        assert len(result_samples) == 1
        assert result_samples[0].sample_id == image3.sample_id
