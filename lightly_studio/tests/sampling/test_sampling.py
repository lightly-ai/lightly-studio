"""Test user sampling functions."""

from __future__ import annotations

import pytest
from pytest_mock import MockerFixture
from sqlmodel import Session

from lightly_studio.core.dataset_query.dataset_query import DatasetQuery
from lightly_studio.core.video.video_dataset import VideoDataset
from lightly_studio.database import db_manager
from lightly_studio.models.annotation.annotation_base import (
    AnnotationType,
)
from lightly_studio.models.sample_query import SampleQueryRequest
from lightly_studio.resolvers import collection_resolver, image_resolver, tag_resolver
from lightly_studio.sampling import sampling_via_db
from lightly_studio.sampling.mundig import Mundig
from lightly_studio.sampling.sample import Sampling
from lightly_studio.sampling.sampling_config import (
    AnnotationClassBalancingStrategy,
    EmbeddingDiversityStrategy,
    MetadataBalancingStrategy,
    MetadataWeightingStrategy,
    SamplingConfig,
    SubpartDiversityStrategy,
)
from tests import helpers_resolvers
from tests.helpers_resolvers import AnnotationDetails, ImageStub
from tests.resolvers.video.helpers import VideoStub, create_video_with_frames
from tests.sampling import helpers_sampling


class TestSampling:
    def test_diverse__embedding_model_name_unspecified(
        self, persistent_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
            session=persistent_session, n_samples=20, embedding_model_names=["embedding_model_1"]
        )
        collection_table = collection_resolver.get_by_id(persistent_session, collection_id)
        assert collection_table is not None
        query = DatasetQuery(dataset=collection_table)
        spy_sampling_via_db = mocker.spy(sampling_via_db, "sampling_via_database")

        query.sampling().diverse(n_samples_to_select=3, sampling_result_tag_name="diverse_sampling")

        expected_sample_ids = [
            sample.sample_id for sample in DatasetQuery(dataset=collection_table)
        ]
        spy_sampling_via_db.assert_called_once_with(
            session=persistent_session,
            config=SamplingConfig(
                collection_id=collection_id,
                n_samples_to_select=3,
                sampling_result_tag_name="diverse_sampling",
                strategies=[EmbeddingDiversityStrategy(embedding_model_name=None)],
            ),
            input_sample_ids=expected_sample_ids,
        )

    def test_diverse__embedding_model_name_unspecified__video_frames(
        self,
        patch_collection: None,  # noqa: ARG002
        mocker: MockerFixture,
    ) -> None:
        dataset = VideoDataset.create(name="video_dataset")
        create_video_with_frames(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/a.mp4", duration_s=1.0, fps=3.0),
        )
        create_video_with_frames(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/b.mp4", duration_s=1.0, fps=2.0),
        )
        frames = dataset.frames()
        embedding_model = helpers_resolvers.create_embedding_model(
            session=db_manager.persistent_session(),
            collection_id=frames.collection_id,
            embedding_model_name="embedding_model_1",
            set_as_default=True,
        )
        for i, frame in enumerate(frames):
            helpers_resolvers.create_sample_embedding(
                session=db_manager.persistent_session(),
                sample_id=frame.sample_id,
                embedding_model_id=embedding_model.embedding_model_id,
                embedding=[i, i],
            )

        spy_sampling_via_db = mocker.spy(sampling_via_db, "sampling_via_database")

        frames.query().sampling().diverse(
            n_samples_to_select=2,
            sampling_result_tag_name="diverse_frames",
        )

        expected_sample_ids = [frame.sample_id for frame in frames]
        spy_sampling_via_db.assert_called_once_with(
            session=db_manager.persistent_session(),
            config=SamplingConfig(
                collection_id=frames.collection_id,
                n_samples_to_select=2,
                sampling_result_tag_name="diverse_frames",
                strategies=[EmbeddingDiversityStrategy(embedding_model_name=None)],
            ),
            input_sample_ids=expected_sample_ids,
        )

    def test_diverse__selected_sequence_length(
        self,
        patch_collection: None,  # noqa: ARG002
        mocker: MockerFixture,
    ) -> None:
        dataset = VideoDataset.create(name="video_dataset_sequences")
        create_video_with_frames(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/a.mp4", duration_s=1.0, fps=4.0),
        )
        frames = dataset.frames()
        embedding_model = helpers_resolvers.create_embedding_model(
            session=db_manager.persistent_session(),
            collection_id=frames.collection_id,
            embedding_model_name="embedding_model_1",
            set_as_default=True,
        )
        for i, frame in enumerate(frames):
            helpers_resolvers.create_sample_embedding(
                session=db_manager.persistent_session(),
                sample_id=frame.sample_id,
                embedding_model_id=embedding_model.embedding_model_id,
                embedding=[i, i],
            )

        spy_sampling_via_db = mocker.spy(sampling_via_db, "sampling_via_database")

        frames.query().sampling().diverse(
            n_samples_to_select=4,
            sampling_result_tag_name="sequence_frames",
            selected_sequence_length=2,
        )

        expected_sample_ids = [frame.sample_id for frame in frames]
        spy_sampling_via_db.assert_called_once_with(
            session=db_manager.persistent_session(),
            config=SamplingConfig(
                collection_id=frames.collection_id,
                n_samples_to_select=4,
                sampling_result_tag_name="sequence_frames",
                strategies=[EmbeddingDiversityStrategy(embedding_model_name=None)],
                selected_sequence_length=2,
            ),
            input_sample_ids=expected_sample_ids,
        )

    def test_diverse__embedding_model_name_specified(
        self, persistent_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
            session=persistent_session, n_samples=20, embedding_model_names=["embedding_model_1"]
        )
        collection_table = collection_resolver.get_by_id(persistent_session, collection_id)
        assert collection_table is not None
        query = DatasetQuery(dataset=collection_table)
        spy_sampling_via_db = mocker.spy(sampling_via_db, "sampling_via_database")

        query.sampling().diverse(
            n_samples_to_select=3,
            sampling_result_tag_name="diverse_sampling",
            embedding_model_name="embedding_model_1",
        )

        expected_sample_ids = [
            sample.sample_id for sample in DatasetQuery(dataset=collection_table)
        ]
        spy_sampling_via_db.assert_called_once_with(
            session=persistent_session,
            config=SamplingConfig(
                collection_id=collection_id,
                n_samples_to_select=3,
                sampling_result_tag_name="diverse_sampling",
                strategies=[EmbeddingDiversityStrategy(embedding_model_name="embedding_model_1")],
            ),
            input_sample_ids=expected_sample_ids,
        )

    @pytest.mark.usefixtures("both_transports")
    def test_deduplicate(self, persistent_session: Session) -> None:
        collection = helpers_resolvers.create_collection(session=persistent_session)
        embedding_model = helpers_resolvers.create_embedding_model(
            session=persistent_session, collection_id=collection.collection_id, set_as_default=True
        )
        helpers_resolvers.create_samples_with_embeddings(
            session=persistent_session,
            collection_id=collection.collection_id,
            embedding_model_id=embedding_model.embedding_model_id,
            images_and_embeddings=[
                (ImageStub(path="a.jpg"), [0.0, 0.0]),
                (ImageStub(path="a_copy.jpg"), [0.0, 0.0]),
                (ImageStub(path="b.jpg"), [10.0, 0.0]),
            ],
        )

        DatasetQuery(dataset=collection).sampling().deduplicate(
            n_samples_to_select=3,
            sampling_result_tag_name="unique",
            stopping_condition_minimum_distance=1.0,
        )

        tags = [sample.tags for sample in DatasetQuery(dataset=collection)]
        assert tags.count({"unique"}) == 2
        assert tags[2] == {"unique"}

    @pytest.mark.usefixtures("both_transports")
    def test_diverse__preselected_tag_name(self, persistent_session: Session) -> None:
        collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
            session=persistent_session, n_samples=10, embedding_model_names=["embedding_model_1"]
        )
        collection_table = collection_resolver.get_by_id(persistent_session, collection_id)
        assert collection_table is not None
        query = DatasetQuery(dataset=collection_table)

        query.sampling().diverse(
            n_samples_to_select=2,
            sampling_result_tag_name="first_batch",
        )
        query.sampling().diverse(
            n_samples_to_select=2,
            sampling_result_tag_name="second_batch",
            preselected_tag_name="first_batch",
        )
        query.sampling().diverse(
            n_samples_to_select=4,
            sampling_result_tag_name="single_batch",
        )

        tags = {
            tag_name: tag_resolver.get_by_name(
                session=persistent_session,
                tag_name=tag_name,
                collection_id=collection_id,
            )
            for tag_name in ("first_batch", "second_batch", "single_batch")
        }
        assert all(tag is not None for tag in tags.values())
        batches = {
            tag_name: tag_resolver.get_sample_ids_by_tag_id(
                session=persistent_session,
                tag_id=tag.tag_id,
            )
            for tag_name, tag in tags.items()
            if tag is not None
        }

        assert len(batches["first_batch"]) == 2
        assert len(batches["second_batch"]) == 4
        assert set(batches["first_batch"]) < set(batches["second_batch"])
        assert set(batches["second_batch"]) == set(batches["single_batch"])

    @pytest.mark.usefixtures("both_transports")
    def test_annotation_balancing(self, persistent_session: Session, mocker: MockerFixture) -> None:
        collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
            session=persistent_session, n_samples=5, embedding_model_names=["embedding_model_1"]
        )
        collection_table = collection_resolver.get_by_id(persistent_session, collection_id)
        assert collection_table is not None

        dummy_label = helpers_resolvers.create_annotation_label(
            session=persistent_session, root_collection_id=collection_id, label_name="test-label"
        )

        all_samples = image_resolver.get_all_by_collection_id(
            session=persistent_session, pagination=None, collection_id=collection_id
        ).samples

        sample_id = all_samples[0].sample_id

        query = DatasetQuery(dataset=collection_table)

        helpers_resolvers.create_annotations(
            session=persistent_session,
            collection_id=collection_id,
            annotations=[
                AnnotationDetails(
                    sample_id=sample_id,
                    annotation_label_id=dummy_label.annotation_label_id,
                    annotation_type=AnnotationType.CLASSIFICATION,
                )
            ],
        )

        spy_sampling_via_db = mocker.spy(sampling_via_db, "sampling_via_database")

        query.sampling().annotation_balancing(
            n_samples_to_select=5,
            sampling_result_tag_name="balancing_sampling",
            target_distribution="uniform",
        )

        expected_sample_ids = [sample.sample_id for sample in all_samples]

        spy_sampling_via_db.assert_called_once_with(
            session=persistent_session,
            config=SamplingConfig(
                collection_id=collection_id,
                n_samples_to_select=5,
                sampling_result_tag_name="balancing_sampling",
                strategies=[AnnotationClassBalancingStrategy(target_distribution="uniform")],
            ),
            input_sample_ids=expected_sample_ids,
        )

    @pytest.mark.usefixtures("both_transports")
    def test_metadata_balancing(self, persistent_session: Session, mocker: MockerFixture) -> None:
        collection_id = helpers_sampling.fill_db_with_samples_and_metadata(
            session=persistent_session,
            metadata=["sunny", "sunny", "rainy"],
            metadata_key="weather",
        )
        collection_table = collection_resolver.get_by_id(persistent_session, collection_id)
        assert collection_table is not None
        all_samples = image_resolver.get_all_by_collection_id(
            session=persistent_session, pagination=None, collection_id=collection_id
        ).samples
        query = DatasetQuery(dataset=collection_table)
        spy_sampling_via_db = mocker.spy(sampling_via_db, "sampling_via_database")

        query.sampling().metadata_balancing(
            n_samples_to_select=2,
            sampling_result_tag_name="balanced_weather",
            metadata_key="weather",
            target_distribution="uniform",
        )

        spy_sampling_via_db.assert_called_once_with(
            session=persistent_session,
            config=SamplingConfig(
                collection_id=collection_id,
                n_samples_to_select=2,
                sampling_result_tag_name="balanced_weather",
                strategies=[
                    MetadataBalancingStrategy(metadata_key="weather", target_distribution="uniform")
                ],
            ),
            input_sample_ids=[sample.sample_id for sample in all_samples],
        )

    def test_metadata_weighting(self, persistent_session: Session, mocker: MockerFixture) -> None:
        collection_id = helpers_sampling.fill_db_with_samples_and_metadata(
            session=persistent_session, metadata=[16.0, 50.0, 35.0], metadata_key="speed"
        )
        collection_table = collection_resolver.get_by_id(persistent_session, collection_id)
        assert collection_table is not None
        query = DatasetQuery(dataset=collection_table)
        spy_sampling_via_db = mocker.spy(sampling_via_db, "sampling_via_database")
        spy_mundig_add_weighting = mocker.spy(Mundig, "add_weighting")

        query.sampling().metadata_weighting(
            n_samples_to_select=2,
            metadata_key="speed",
            sampling_result_tag_name="weight_sampling",
        )

        expected_sample_ids = [
            sample.sample_id for sample in DatasetQuery(dataset=collection_table)
        ]
        spy_sampling_via_db.assert_called_once_with(
            session=persistent_session,
            config=SamplingConfig(
                collection_id=collection_id,
                n_samples_to_select=2,
                sampling_result_tag_name="weight_sampling",
                strategies=[MetadataWeightingStrategy(metadata_key="speed")],
            ),
            input_sample_ids=expected_sample_ids,
        )
        spy_mundig_add_weighting.assert_called_once_with(
            self=mocker.ANY, weights=[16.0, 50.0, 35.0], strength=1.0
        )

    def test_metadata_weighting__non_numeric_raises(self, persistent_session: Session) -> None:
        collection_id = helpers_sampling.fill_db_with_samples_and_metadata(
            session=persistent_session, metadata=["fast", "slow", "medium"], metadata_key="speed"
        )
        collection_table = collection_resolver.get_by_id(persistent_session, collection_id)
        assert collection_table is not None
        query = DatasetQuery(dataset=collection_table)

        with pytest.raises(ValueError, match="is not a number"):
            query.sampling().metadata_weighting(
                n_samples_to_select=2,
                metadata_key="speed",
                sampling_result_tag_name="weight_sampling",
            )

    def test_metadata_weighting__video_frames(
        self,
        patch_collection: None,  # noqa: ARG002
        mocker: MockerFixture,
    ) -> None:
        dataset = VideoDataset.create(name="video_dataset")
        create_video_with_frames(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/a.mp4", duration_s=1.0, fps=3.0),
        )
        create_video_with_frames(
            session=db_manager.persistent_session(),
            collection_id=dataset.collection_id,
            video=VideoStub(path="/data/b.mp4", duration_s=1.0, fps=2.0),
        )
        frames = dataset.frames()
        query = frames.query()
        for frame in frames:
            frame.metadata["score"] = float(frame.frame_number)

        spy_sampling_via_db = mocker.spy(sampling_via_db, "sampling_via_database")
        spy_mundig_add_weighting = mocker.spy(Mundig, "add_weighting")

        query.sampling().metadata_weighting(
            n_samples_to_select=2,
            metadata_key="score",
            sampling_result_tag_name="weighted_frames",
        )

        expected_sample_ids = [frame.sample_id for frame in frames]
        spy_sampling_via_db.assert_called_once_with(
            session=db_manager.persistent_session(),
            config=SamplingConfig(
                collection_id=frames.collection_id,
                n_samples_to_select=2,
                sampling_result_tag_name="weighted_frames",
                strategies=[MetadataWeightingStrategy(metadata_key="score")],
            ),
            input_sample_ids=expected_sample_ids,
        )
        spy_mundig_add_weighting.assert_called_once_with(
            self=mocker.ANY, weights=[0.0, 1.0, 2.0, 0.0, 1.0], strength=1.0
        )

    def test_multi_strategies(self, persistent_session: Session, mocker: MockerFixture) -> None:
        collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
            session=persistent_session, n_samples=5, embedding_model_names=["model_1", "model_2"]
        )
        helpers_sampling.fill_db_metadata(
            session=persistent_session,
            collection_id=collection_id,
            metadata=[15.0, 47.0, 35.0, 18.0, 29.5],
            metadata_key="speed",
        )
        collection_table = collection_resolver.get_by_id(persistent_session, collection_id)
        assert collection_table is not None
        query = DatasetQuery(dataset=collection_table)
        spy_sampling_via_db = mocker.spy(sampling_via_db, "sampling_via_database")

        query.sampling().multi_strategies(
            n_samples_to_select=3,
            sampling_result_tag_name="multi_strategies_sampling",
            sampling_strategies=[
                EmbeddingDiversityStrategy(embedding_model_name="model_1"),
                EmbeddingDiversityStrategy(embedding_model_name="model_2"),
                MetadataWeightingStrategy(metadata_key="speed"),
            ],
        )

        expected_sample_ids = [
            sample.sample_id for sample in DatasetQuery(dataset=collection_table)
        ]
        spy_sampling_via_db.assert_called_once_with(
            session=persistent_session,
            config=SamplingConfig(
                collection_id=collection_id,
                n_samples_to_select=3,
                sampling_result_tag_name="multi_strategies_sampling",
                strategies=[
                    EmbeddingDiversityStrategy(embedding_model_name="model_1"),
                    EmbeddingDiversityStrategy(embedding_model_name="model_2"),
                    MetadataWeightingStrategy(metadata_key="speed"),
                ],
            ),
            input_sample_ids=expected_sample_ids,
        )

    @pytest.mark.usefixtures("both_transports")
    def test_subpart_diversity(self, persistent_session: Session, mocker: MockerFixture) -> None:
        collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
            session=persistent_session, n_samples=5, embedding_model_names=["crop_model"]
        )
        collection_table = collection_resolver.get_by_id(persistent_session, collection_id)
        assert collection_table is not None
        query = DatasetQuery(dataset=collection_table)
        spy_sampling_via_db = mocker.spy(sampling_via_db, "sampling_via_database")

        query.sampling().subpart_diversity(
            n_samples_to_select=3,
            sampling_result_tag_name="subpart_sampling",
        )

        expected_sample_ids = [
            sample.sample_id for sample in DatasetQuery(dataset=collection_table)
        ]
        spy_sampling_via_db.assert_called_once_with(
            session=persistent_session,
            config=SamplingConfig(
                collection_id=collection_id,
                n_samples_to_select=3,
                sampling_result_tag_name="subpart_sampling",
                strategies=[SubpartDiversityStrategy(annotation_source_id=None)],
            ),
            input_sample_ids=expected_sample_ids,
        )

    def test_subpart_diversity__annotation_source(
        self, persistent_session: Session, mocker: MockerFixture
    ) -> None:
        collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
            session=persistent_session, n_samples=5, embedding_model_names=["crop_model"]
        )
        collection_table = collection_resolver.get_by_id(persistent_session, collection_id)
        assert collection_table is not None
        label = helpers_resolvers.create_annotation_label(
            session=persistent_session,
            root_collection_id=collection_id,
            label_name="obj",
        )
        all_samples = image_resolver.get_all_by_collection_id(
            session=persistent_session, pagination=None, collection_id=collection_id
        ).samples
        annotations = helpers_resolvers.create_annotations(
            session=persistent_session,
            collection_id=collection_id,
            annotations=[
                AnnotationDetails(
                    sample_id=all_samples[0].sample_id,
                    annotation_label_id=label.annotation_label_id,
                    annotation_type=AnnotationType.OBJECT_DETECTION,
                ),
            ],
            collection_name="my_source",
        )
        annotation_source_id = annotations[0].annotation_collection_id
        query = DatasetQuery(dataset=collection_table)
        mock_sampling_via_db = mocker.patch.object(sampling_via_db, "sampling_via_database")

        query.sampling().subpart_diversity(
            n_samples_to_select=3,
            sampling_result_tag_name="subpart_sampling",
            annotation_source="my_source",
        )

        expected_sample_ids = [
            sample.sample_id for sample in DatasetQuery(dataset=collection_table)
        ]
        mock_sampling_via_db.assert_called_once_with(
            session=persistent_session,
            config=SamplingConfig(
                collection_id=collection_id,
                n_samples_to_select=3,
                sampling_result_tag_name="subpart_sampling",
                strategies=[SubpartDiversityStrategy(annotation_source_id=annotation_source_id)],
            ),
            input_sample_ids=expected_sample_ids,
        )

    def test_subpart_diversity__annotation_source_not_found(
        self, persistent_session: Session
    ) -> None:
        collection_id = helpers_resolvers.fill_db_with_samples_and_embeddings(
            session=persistent_session, n_samples=5, embedding_model_names=["crop_model"]
        )
        collection_table = collection_resolver.get_by_id(persistent_session, collection_id)
        assert collection_table is not None
        query = DatasetQuery(dataset=collection_table)

        with pytest.raises(ValueError, match="'nonexistent'"):
            query.sampling().subpart_diversity(
                n_samples_to_select=3,
                sampling_result_tag_name="subpart_sampling",
                annotation_source="nonexistent",
            )

    @pytest.mark.usefixtures("patch_collection")
    def test_subpart_diversity__annotation_source_not_found__transport(self) -> None:
        collection_id = helpers_resolvers.create_collection(
            session=db_manager.persistent_session()
        ).collection_id
        sampling = Sampling(dataset_id=collection_id, samples=SampleQueryRequest(), limit=None)

        with pytest.raises(ValueError, match="'nonexistent'"):
            sampling.subpart_diversity(
                n_samples_to_select=3,
                sampling_result_tag_name="subpart_sampling",
                annotation_source="nonexistent",
            )
