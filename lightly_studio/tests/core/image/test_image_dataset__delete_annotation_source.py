from __future__ import annotations

import pytest
from sqlmodel import Session

from lightly_studio import ImageDataset
from lightly_studio.errors import AnnotationSourceInUseError
from lightly_studio.models.collection import SampleType
from lightly_studio.models.evaluation_run import EvaluationRunCreate, EvaluationTaskType
from lightly_studio.resolvers import collection_resolver, evaluation_run_resolver
from tests.helpers_resolvers import (
    AnnotationDetails,
    create_annotation_label,
    create_annotations,
    create_collection,
    create_image,
)


class TestImageDataset:
    @pytest.mark.usefixtures("both_transports")
    def test_delete_annotation_source(self, db_session: Session) -> None:
        collection_id = create_collection(
            session=db_session, collection_name="test_dataset"
        ).collection_id
        image = create_image(session=db_session, collection_id=collection_id)
        label = create_annotation_label(session=db_session, root_collection_id=collection_id)
        details = AnnotationDetails(
            sample_id=image.sample_id, annotation_label_id=label.annotation_label_id
        )
        create_annotations(
            session=db_session,
            collection_id=collection_id,
            annotations=[details, details],
            collection_name="predictions",
        )
        dataset = ImageDataset.load(name="test_dataset")

        deleted_count = dataset.delete_annotation_source(annotation_source="predictions")

        assert deleted_count == 2

        source_id = collection_resolver.get_by_name(
            session=db_session, name="predictions", parent_collection_id=collection_id
        )
        assert source_id is None
        assert [sample.annotations for sample in dataset] == [[]]

    @pytest.mark.usefixtures("both_transports")
    def test_delete_annotation_source__unknown_name(self, db_session: Session) -> None:
        create_collection(session=db_session, collection_name="test_dataset")
        dataset = ImageDataset.load(name="test_dataset")

        with pytest.raises(ValueError, match="no annotation source 'predictions'"):
            dataset.delete_annotation_source(annotation_source="predictions")

    @pytest.mark.usefixtures("both_transports")
    def test_delete_annotation_source__name_of_other_child(self, db_session: Session) -> None:
        collection_id = create_collection(
            session=db_session, collection_name="test_dataset"
        ).collection_id
        create_collection(
            session=db_session,
            collection_name="captions",
            parent_collection_id=collection_id,
            sample_type=SampleType.CAPTION,
        )
        dataset = ImageDataset.load(name="test_dataset")

        with pytest.raises(ValueError, match="no annotation source 'captions'"):
            dataset.delete_annotation_source(annotation_source="captions")

    @pytest.mark.usefixtures("both_transports")
    def test_delete_annotation_source__used_by_evaluation_run(self, db_session: Session) -> None:
        dataset_collection = create_collection(session=db_session, collection_name="test_dataset")
        collection_id = dataset_collection.collection_id
        image = create_image(session=db_session, collection_id=collection_id)
        label = create_annotation_label(session=db_session, root_collection_id=collection_id)
        details = AnnotationDetails(
            sample_id=image.sample_id, annotation_label_id=label.annotation_label_id
        )
        for source_name in ["ground_truth", "predictions"]:
            create_annotations(
                session=db_session,
                collection_id=collection_id,
                annotations=[details],
                collection_name=source_name,
            )
        ground_truth = collection_resolver.get_annotation_source_by_name(
            session=db_session, dataset_collection_id=collection_id, name="ground_truth"
        )
        predictions = collection_resolver.get_annotation_source_by_name(
            session=db_session, dataset_collection_id=collection_id, name="predictions"
        )
        assert ground_truth is not None
        assert predictions is not None
        evaluation_run_resolver.create(
            session=db_session,
            evaluation_run_input=EvaluationRunCreate(
                name="run_a",
                gt_annotation_collection_id=ground_truth.collection_id,
                pred_annotation_collection_id=predictions.collection_id,
                dataset_id=dataset_collection.dataset_id,
                task_type=EvaluationTaskType.OBJECT_DETECTION,
            ),
        )
        dataset = ImageDataset.load(name="test_dataset")

        with pytest.raises(
            AnnotationSourceInUseError,
            match=r"'predictions' is used by the evaluation runs run_a\. Delete these",
        ):
            dataset.delete_annotation_source(annotation_source="predictions")
