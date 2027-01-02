from __future__ import annotations

from sqlmodel import Session, select

from lightly_studio.models.image import ImageTable
from lightly_studio.resolvers import similarity_utils
from lightly_studio.resolvers.similarity_utils import (
    distance_to_similarity,
    get_distance_expression,
)
from tests.helpers_resolvers import (
    create_collection,
    create_embedding_model,
    create_image,
    create_sample_embedding,
)


class TestDistanceToSimilarity:
    """Tests for distance_to_similarity function."""

    def test_zero_distance(self) -> None:
        """Zero distance should return 1.0 similarity."""
        assert distance_to_similarity(0.0) == 1.0

    def test_max_distance(self) -> None:
        """Distance of 1.0 should return 0.0 similarity."""
        assert distance_to_similarity(1.0) == 0.0

    def test_half_distance(self) -> None:
        """Distance of 0.5 should return 0.5 similarity."""
        assert distance_to_similarity(0.5) == 0.5


class TestGetDistanceExpression:
    """Tests for get_distance_expression function."""

    def test_no_embedding__returns_none(self, db_session: Session) -> None:
        """When no text_embedding is provided, returns (None, None)."""
        collection = create_collection(session=db_session)

        embedding_model_id, distance_expr = get_distance_expression(
            session=db_session,
            collection_id=collection.collection_id,
            text_embedding=None,
        )

        assert embedding_model_id is None
        assert distance_expr is None

    def test_no_embedding_model__returns_none(self, db_session: Session) -> None:
        """When no embedding model exists for collection, returns (None, None)."""
        collection = create_collection(session=db_session)

        embedding_model_id, distance_expr = get_distance_expression(
            session=db_session,
            collection_id=collection.collection_id,
            text_embedding=[1.0, 0.0, 0.0],
        )

        assert embedding_model_id is None
        assert distance_expr is None

    def test_embedding_model_without_default__returns_none(self, db_session: Session) -> None:
        """When a model exists but no default is set, returns (None, None)."""
        collection = create_collection(session=db_session)
        create_embedding_model(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="test_model",
            embedding_dimension=3,
        )

        embedding_model_id, distance_expr = get_distance_expression(
            session=db_session,
            collection_id=collection.collection_id,
            text_embedding=[1.0, 0.0, 0.0],
        )

        assert embedding_model_id is None
        assert distance_expr is None

    def test_with_embedding_model__returns_expression(self, db_session: Session) -> None:
        """When embedding model exists, returns the model ID and distance expression."""
        collection = create_collection(session=db_session)
        embedding_model = create_embedding_model(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="test_model",
            embedding_dimension=3,
            set_as_default=True,
        )

        embedding_model_id, distance_expr = get_distance_expression(
            session=db_session,
            collection_id=collection.collection_id,
            text_embedding=[1.0, 0.0, 0.0],
        )

        assert embedding_model_id == embedding_model.embedding_model_id
        assert distance_expr is not None

    def test_multiple_models__returns_default(self, db_session: Session) -> None:
        """With several models, returns the one marked as the collection's default."""
        collection = create_collection(session=db_session)
        create_embedding_model(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="other_model",
            embedding_dimension=3,
        )
        default_model = create_embedding_model(
            session=db_session,
            collection_id=collection.collection_id,
            embedding_model_name="default_model",
            embedding_dimension=3,
            set_as_default=True,
        )

        embedding_model_id, distance_expr = get_distance_expression(
            session=db_session,
            collection_id=collection.collection_id,
            text_embedding=[1.0, 0.0, 0.0],
        )

        assert embedding_model_id == default_model.embedding_model_id
        assert distance_expr is not None


class TestApplySimilarityJoin:
    def test_apply_similarity_join(self, db_session: Session) -> None:
        collection_id = create_collection(session=db_session).collection_id
        model_a = create_embedding_model(
            session=db_session,
            collection_id=collection_id,
            embedding_model_name="model_a",
            embedding_dimension=2,
        )
        model_b = create_embedding_model(
            session=db_session,
            collection_id=collection_id,
            embedding_model_name="model_b",
            embedding_dimension=2,
        )
        image_a = create_image(
            session=db_session, collection_id=collection_id, file_path_abs="/path/a.png"
        )
        image_b = create_image(
            session=db_session, collection_id=collection_id, file_path_abs="/path/b.png"
        )
        create_image(session=db_session, collection_id=collection_id, file_path_abs="/path/c.png")
        for image, model in [(image_a, model_a), (image_b, model_b)]:
            create_sample_embedding(
                session=db_session,
                sample_id=image.sample_id,
                embedding_model_id=model.embedding_model_id,
                embedding=[1.0, 0.0],
            )

        query = similarity_utils.apply_similarity_join(
            query=select(ImageTable),
            sample_id_column=ImageTable.sample_id,
            embedding_model_id=model_a.embedding_model_id,
        )

        images = db_session.exec(query).all()
        assert [image.sample_id for image in images] == [image_a.sample_id]

    def test_apply_similarity_join__no_embedding_model(self) -> None:
        query = select(ImageTable)

        result = similarity_utils.apply_similarity_join(
            query=query, sample_id_column=ImageTable.sample_id, embedding_model_id=None
        )

        assert result is query
