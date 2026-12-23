"""Helper functions for tests."""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar
from uuid import UUID

import numpy as np
from sqlalchemy import Select
from sqlmodel import Session, col, func, select

from lightly_studio.core.image.image_sample import ImageSample
from lightly_studio.core.sample import Sample
from lightly_studio.models.annotation.annotation_base import (
    AnnotationBaseTable,
    AnnotationCreate,
    AnnotationType,
)
from lightly_studio.models.annotation.cuboid_3d import Cuboid3DCreate
from lightly_studio.models.annotation.polygon import Polygons
from lightly_studio.models.annotation_label import (
    AnnotationLabelCreate,
    AnnotationLabelTable,
)
from lightly_studio.models.caption import CaptionCreate, CaptionTable
from lightly_studio.models.collection import CollectionCreate, CollectionTable, SampleType
from lightly_studio.models.embedding_model import (
    EmbeddingModelCreate,
    EmbeddingModelTable,
)
from lightly_studio.models.embedding_plot import EmbeddingPlotTable
from lightly_studio.models.image import ImageCreate, ImageTable
from lightly_studio.models.mcap import McapCreate, McapTable
from lightly_studio.models.sample_embedding import (
    SampleEmbeddingCreate,
    SampleEmbeddingTable,
)
from lightly_studio.models.tag import TagCreate, TagTable
from lightly_studio.resolvers import (
    annotation_label_resolver,
    annotation_resolver,
    caption_resolver,
    collection_embedding_model_resolver,
    collection_resolver,
    embedding_model_resolver,
    embedding_plot_resolver,
    group_resolver,
    image_resolver,
    mcap_resolver,
    metadata_resolver,
    sample_embedding_resolver,
    tag_resolver,
)
from lightly_studio.resolvers.sample_resolver.get_rows_by_ids import SampleRow
from lightly_studio.services.sample_services import sample_records
from lightly_studio.type_definitions import PathLike
from tests.resolvers.video import helpers as video_helpers

SampleT = TypeVar("SampleT", bound=Sample)


def create_collection(
    session: Session,
    collection_name: str | None = None,
    parent_collection_id: UUID | None = None,
    sample_type: SampleType = SampleType.IMAGE,
) -> CollectionTable:
    """Helper function to create a collection."""
    if collection_name is None:
        collection_name = f"test_collection_{uuid.uuid4().hex[:8]}"
    return collection_resolver.create(
        session=session,
        collection=CollectionCreate(
            name=collection_name,
            parent_collection_id=parent_collection_id,
            sample_type=sample_type,
        ),
    )


def create_groups(session: Session, count: int = 1) -> tuple[UUID, list[UUID]]:
    """Creates a group collection with image-backed groups."""
    group_collection = create_collection(session=session, sample_type=SampleType.GROUP)
    components = collection_resolver.create_group_components(
        session=session,
        parent_collection_id=group_collection.collection_id,
        components=[("front", SampleType.IMAGE)],
    )
    images = create_images(
        db_session=session,
        collection_id=components["front"].collection_id,
        images=[ImageStub(path=f"front_{index}.jpg") for index in range(count)],
    )
    group_ids = group_resolver.create_many(
        session=session,
        collection_id=group_collection.collection_id,
        groups=[{image.sample_id} for image in images],
    )
    return group_collection.collection_id, group_ids


def cuboid_create(
    parent_sample_id: UUID,
    annotation_label_id: UUID,
    object_track_id: UUID | None = None,
    px: float = 1.0,
    sx: float = 2.0,
) -> AnnotationCreate:
    """Creates a cuboid annotation input for resolver tests."""
    return AnnotationCreate(
        annotation_label_id=annotation_label_id,
        annotation_type=AnnotationType.CUBOID_3D,
        parent_sample_id=parent_sample_id,
        object_track_id=object_track_id,
        cuboid_3d=Cuboid3DCreate(
            frame_id="odom",
            px=px,
            py=0.0,
            pz=0.5,
            qx=0.0,
            qy=0.0,
            qz=0.0,
            qw=1.0,
            sx=sx,
            sy=1.0,
            sz=1.5,
            interpolated=False,
        ),
    )


def create_tag(
    session: Session,
    collection_id: UUID,
    tag_name: str = "example_tag",
) -> TagTable:
    """Helper function to create a tag."""
    return tag_resolver.create(
        session=session,
        tag=TagCreate(
            collection_id=collection_id,
            name=tag_name,
            description="example description",
        ),
    )


def create_image(
    session: Session,
    collection_id: UUID,
    file_path_abs: str = "/path/to/sample1.png",
    width: int = 1920,
    height: int = 1080,
) -> ImageTable:
    """Helper function to create a sample."""
    sample_ids = image_resolver.create_many(
        session=session,
        collection_id=collection_id,
        samples=[
            ImageCreate(
                file_path_abs=file_path_abs,
                file_name=Path(file_path_abs).name,
                width=width,
                height=height,
            )
        ],
    )
    image = image_resolver.get_by_id(session=session, sample_id=sample_ids[0])
    assert image is not None
    return image


def create_image_with_metadata(  # noqa: PLR0913
    session: Session,
    collection_id: UUID,
    metadata: Mapping[str, Any],
    file_path_abs: str = "/path/to/sample1.png",
    width: int = 1920,
    height: int = 1080,
) -> ImageSample:
    """Create an image sample and set its metadata."""
    image = create_image(
        session=session,
        collection_id=collection_id,
        file_path_abs=file_path_abs,
        width=width,
        height=height,
    )
    metadata_resolver.bulk_update_metadata(
        session=session, sample_metadata=[(image.sample_id, metadata)]
    )
    return to_image_sample(session=session, image=image)


def to_image_sample(session: Session, image: ImageTable) -> ImageSample:
    """Create the image sample of an image row, without the related data."""
    return to_sample(session=session, row=image, sample_class=ImageSample)


def to_sample(session: Session, row: SampleRow, sample_class: type[SampleT]) -> SampleT:
    """Create the sample of a sample row, without the related data."""
    records = sample_records.to_records(session=session, rows=[row], include=[])
    return sample_class(record=records[0])


def create_mcap(  # noqa: PLR0913
    session: Session,
    collection_id: UUID,
    channel_id: int = 0,
    log_time_ns: int = 0,
    capture_timestamp_ns: int = 0,
    keyframe_log_time_ns: int | None = 0,
) -> McapTable:
    """Helper function to create an mcap sample."""
    sample_ids = mcap_resolver.create_many(
        session=session,
        collection_id=collection_id,
        samples=[
            McapCreate(
                channel_id=channel_id,
                log_time_ns=log_time_ns,
                capture_timestamp_ns=capture_timestamp_ns,
                keyframe_log_time_ns=keyframe_log_time_ns,
            )
        ],
    )
    mcap = mcap_resolver.get_by_id(session=session, sample_id=sample_ids[0])
    assert mcap is not None
    return mcap


@dataclass
class ImageStub:
    """Helper class to represent a sample image for testing.

    Attributes:
        path: Location of the image file.
        width: Width of the image in pixels.
        height: Height of the image in pixels.
    """

    path: PathLike = "test_image.jpg"
    width: int = 640
    height: int = 480


def create_images(
    db_session: Session,
    collection_id: UUID,
    images: list[ImageStub],
) -> list[ImageTable]:
    """Creates samples in the database for a given collection.

    Args:
        db_session: The database session.
        collection_id: The ID of the collection to add samples to.
        images: A list of SampleImage objects representing the samples to create.

    Returns:
        A list of the created ImageTable objects.
    """
    return [
        create_image(
            session=db_session,
            collection_id=collection_id,
            file_path_abs=str(image.path),
            width=image.width,
            height=image.height,
        )
        for image in images
    ]


# TODO(lukas, 04/2026): change the signature to accept `dataset_id`
def create_annotation_label(
    session: Session,
    root_collection_id: UUID,
    label_name: str = "cat",
) -> AnnotationLabelTable:
    """Helper function to insert an annotation label."""
    collection = collection_resolver.get_by_id(session=session, collection_id=root_collection_id)
    if collection is None:
        raise ValueError(f"Collection {root_collection_id} doesn't exist")
    dataset_id = collection.dataset_id

    return annotation_label_resolver.create(
        session=session,
        label=AnnotationLabelCreate(
            dataset_id=dataset_id,
            annotation_label_name=label_name,
        ),
    )


def get_annotation_by_type(
    annotations: Sequence[AnnotationBaseTable],
    annotation_type: AnnotationType,
) -> AnnotationBaseTable:
    """Retrieve the first annotation matching the given type."""
    return next(
        annotation for annotation in annotations if annotation.annotation_type == annotation_type
    )


def create_annotation(  # noqa: PLR0913
    session: Session,
    collection_id: UUID,
    sample_id: UUID,
    annotation_label_id: UUID,
    annotation_data: dict[str, Any] | None = None,
    annotation_type: AnnotationType = AnnotationType.OBJECT_DETECTION,
    annotation_collection_name: str | None = None,
    polygons: Polygons | None = None,
) -> AnnotationBaseTable:
    """Helper function to create an annotation."""
    annotation_data_default = {
        "x": 50,
        "y": 50,
        "width": 20,
        "height": 20,
    }

    annotation_data = annotation_data or {}
    annotation_data = {**annotation_data_default, **annotation_data}

    annotation_ids = annotation_resolver.create_many(
        session=session,
        parent_collection_id=collection_id,
        annotations=[
            AnnotationCreate(
                parent_sample_id=sample_id,
                annotation_label_id=annotation_label_id,
                annotation_type=annotation_type,
                polygons=polygons,
                **(annotation_data),
            )
        ],
        collection_name=annotation_collection_name,
    )
    assert len(annotation_ids) == 1
    annotation = annotation_resolver.get_by_id(session=session, annotation_id=annotation_ids[0])
    assert annotation is not None, "Failed to retrieve the created annotation."
    return annotation


@dataclass
class AnnotationDetails:
    """Helper class to represent a annotation for testing.

    Attributes:
        sample_id: ID of the sample.
        annotation_label_id: ID of the annotation label.
        annotation_type: Type of the annotation.
        confidence: Confidence score of the annotation.
        x: X coordinate of the annotation.
        y: Y coordinate of the annotation.
        width: Width of the annotation.
        height: Height of the annotation.
        segmentation_mask: Segmentation mask for segmentation annotations.
        polygons: Polygon parts for polygon annotations.
        object_track_id: Optional object track id.
        start_time_s: Optional temporal span start time in seconds.
        end_time_s: Optional temporal span end time in seconds.
    """

    sample_id: UUID
    annotation_label_id: UUID
    annotation_type: AnnotationType = AnnotationType.OBJECT_DETECTION
    confidence: float | None = None
    x: int = 10
    y: int = 10
    width: int = 20
    height: int = 20
    segmentation_mask: list[int] | None = None
    polygons: Polygons | None = None
    object_track_id: UUID | None = None
    start_time_s: float | None = None
    end_time_s: float | None = None


def create_annotations(
    session: Session,
    collection_id: UUID,
    annotations: list[AnnotationDetails],
    collection_name: str | None = None,
) -> list[AnnotationBaseTable]:
    """Create annotations.

    Args:
        session: Database session.
        collection_id: ID of the collection.
        annotations: List of AnnotationDetails objects to create.
        collection_name: Optional name of the annotation collection to create.

    Returns:
        List of AnnotationBaseTable objects.
    """
    annotations_to_create = [
        AnnotationCreate(
            parent_sample_id=annotation.sample_id,
            annotation_label_id=annotation.annotation_label_id,
            annotation_type=annotation.annotation_type,
            object_track_id=annotation.object_track_id,
            segmentation_mask=annotation.segmentation_mask,
            polygons=annotation.polygons,
            confidence=annotation.confidence,
            x=annotation.x,
            y=annotation.y,
            width=annotation.width,
            height=annotation.height,
            start_time_s=annotation.start_time_s,
            end_time_s=annotation.end_time_s,
        )
        for annotation in annotations
    ]
    annotation_ids = annotation_resolver.create_many(
        session=session,
        parent_collection_id=collection_id,
        annotations=annotations_to_create,
        collection_name=collection_name,
    )
    return list(annotation_resolver.get_by_ids(session=session, annotation_ids=annotation_ids))


def create_source_annotations(
    session: Session, image: ImageTable, source_name: str, count: int
) -> list[AnnotationBaseTable]:
    """Create count boxes on the image in the named annotation source.

    The boxes get a new annotation class with the name of the source.
    """
    collection_id = image.sample.collection_id
    label = create_annotation_label(
        session=session, root_collection_id=collection_id, label_name=source_name
    )
    details = AnnotationDetails(
        sample_id=image.sample_id, annotation_label_id=label.annotation_label_id
    )
    return create_annotations(
        session=session,
        collection_id=collection_id,
        annotations=[details] * count,
        collection_name=source_name,
    )


def create_embedding_model(
    session: Session,
    collection_id: UUID,
    embedding_model_name: str = "example_embedding_model",
    embedding_dimension: int = 128,
    set_as_default: bool = False,
) -> EmbeddingModelTable:
    """Helper function to create a embedding model.

    The model is linked to the collection, so it resolves through ``get_model_id_by_name`` and
    ``get_all_by_collection_id``, matching production where every registered model is linked.
    With ``set_as_default`` it is also recorded as the collection default, so
    ``get_default_by_collection_id`` resolves to it.
    """
    collection = collection_resolver.get_by_id(session=session, collection_id=collection_id)
    if collection is None:
        raise ValueError(f"Collection with id {collection_id} not found.")

    # TODO(Michal, 08/2026): Make collection_id optional here: link only when it is given, so
    # unlinked models become expressible. The collection_embedding_model link is then the sole
    # source of collection membership.
    model = embedding_model_resolver.get_or_create(
        session=session,
        embedding_model=EmbeddingModelCreate(
            dataset_id=collection.dataset_id,
            name=embedding_model_name,
            embedding_dimension=embedding_dimension,
        ),
    )
    collection_embedding_model_resolver.get_or_add_collection_model(
        session=session,
        collection_id=collection_id,
        embedding_model_id=model.embedding_model_id,
    )
    if set_as_default:
        collection_embedding_model_resolver.set_default(
            session=session,
            collection_id=collection_id,
            embedding_model_id=model.embedding_model_id,
        )
    return model


def create_sample_embedding(
    session: Session,
    sample_id: UUID,
    embedding_model_id: UUID,
    embedding: list[float],
) -> SampleEmbeddingTable:
    """Helper function to create a sample embedding."""
    return sample_embedding_resolver.create(
        session=session,
        sample_embedding=SampleEmbeddingCreate(
            sample_id=sample_id,
            embedding_model_id=embedding_model_id,
            embedding=np.asarray(embedding, dtype=np.float32),
        ),
    )


def count_sample_embeddings(session: Session, sample_id: UUID) -> int:
    """Counts the embeddings of a sample over all embedding models."""
    statement = (
        select(func.count())
        .select_from(SampleEmbeddingTable)
        .where(col(SampleEmbeddingTable.sample_id) == sample_id)
    )
    return session.exec(statement).one()


def create_samples_with_embeddings(
    session: Session,
    collection_id: UUID,
    embedding_model_id: UUID,
    images_and_embeddings: list[tuple[ImageStub, list[float]]],
) -> list[ImageTable]:
    """Creates samples with embeddings in the database.

    Args:
        session: The database session.
        collection_id: The ID of the collection to add samples to.
        embedding_model_id: The ID of the embedding model.
        images_and_embeddings: A list of tuples, where each tuple contains a
            SampleImage object and its corresponding embedding.

    Returns:
        A list of the created ImageTable objects.
    """
    result = []
    for sample_image, embedding in images_and_embeddings:
        image = create_image(
            session=session,
            collection_id=collection_id,
            file_path_abs=str(sample_image.path),
            width=sample_image.width,
            height=sample_image.height,
        )
        create_sample_embedding(
            session=session,
            sample_id=image.sample_id,
            embedding_model_id=embedding_model_id,
            embedding=embedding,
        )
        result.append(image)
    return result


def create_caption(
    session: Session,
    # TODO(Michal, 12/2025): Get collection_id from the parent sample and remove it from here.
    collection_id: UUID,
    parent_sample_id: UUID,
    text: str = "test caption",
) -> CaptionTable:
    """Helper function to create a caption."""
    sample_ids = caption_resolver.create_many(
        session=session,
        parent_collection_id=collection_id,
        captions=[
            CaptionCreate(
                parent_sample_id=parent_sample_id,
                text=text,
            )
        ],
    )
    caption = caption_resolver.get_by_ids(session=session, sample_ids=sample_ids)
    assert len(caption) == 1
    return caption[0]


def fill_db_with_samples_and_embeddings(
    session: Session,
    n_samples: int,
    embedding_model_names: list[str],
    embedding_dimension: int = 2,
) -> UUID:
    """Creates a collection and fills it with sample and embeddings."""
    collection = create_collection(session)
    embedding_models = []
    for index, embedding_model_name in enumerate(embedding_model_names):
        embedding_model = create_embedding_model(
            session=session,
            collection_id=collection.collection_id,
            embedding_model_name=embedding_model_name,
            # The first model is the collection default, matching production and the
            # queries that resolve the default embedding space (e.g. embeddings2d).
            set_as_default=index == 0,
        )
        embedding_models.append(embedding_model)
    for i in range(n_samples):
        image = create_image(
            session=session,
            collection_id=collection.collection_id,
            file_path_abs=f"sample_{i}.jpg",
        )
        for embedding_model in embedding_models:
            create_sample_embedding(
                session=session,
                sample_id=image.sample_id,
                embedding_model_id=embedding_model.embedding_model_id,
                embedding=[i] * embedding_dimension,
            )
    return collection.collection_id


def fill_db_with_video_samples_and_embeddings(
    session: Session,
    n_samples: int,
    embedding_model_names: list[str],
    embedding_dimension: int = 2,
) -> UUID:
    """Create a video collection and fill it with video samples and embeddings.

    Args:
        session: Database session for the test.
        n_samples: Number of video samples to create.
        embedding_model_names: Names of embedding models to create and attach to each sample.
        embedding_dimension: Dimension of each embedding vector. Defaults to 2.

    Returns:
        The collection_id of the created video collection.
    """
    collection = create_collection(session=session, sample_type=SampleType.VIDEO)
    embedding_models = []
    for index, embedding_model_name in enumerate(embedding_model_names):
        embedding_model = create_embedding_model(
            session=session,
            collection_id=collection.collection_id,
            embedding_model_name=embedding_model_name,
            # The first model is the collection default, matching production and the
            # queries that resolve the default embedding space (e.g. embeddings2d).
            set_as_default=index == 0,
        )
        embedding_models.append(embedding_model)
    for i in range(n_samples):
        video = video_helpers.create_video(
            session=session,
            collection_id=collection.collection_id,
            video=video_helpers.VideoStub(path=f"/path/to/sample_{i}.mp4"),
        )
        for embedding_model in embedding_models:
            create_sample_embedding(
                session=session,
                sample_id=video.sample_id,
                embedding_model_id=embedding_model.embedding_model_id,
                embedding=[i] * embedding_dimension,
            )
    return collection.collection_id


def create_saved_plot(
    session: Session,
    collection_id: UUID,
    embedding_model_id: UUID,
    coordinates: dict[UUID, tuple[float, float]],
) -> list[UUID]:
    """Save fixed plot coordinates and return their aligned sample IDs."""
    sample_ids = list(coordinates)
    x, y = zip(*coordinates.values())
    session.merge(
        EmbeddingPlotTable(
            collection_id=collection_id,
            embedding_model_id=embedding_model_id,
            is_dirty=False,
            data=embedding_plot_resolver.encode(x=x, y=y, sample_ids=sample_ids),
        )
    )
    session.commit()
    return sample_ids


def explain_query(session: Session, query: Select[Any]) -> str:
    """Return the PostgreSQL plan of a query as text. PostgreSQL only."""
    compiled = query.compile(
        dialect=session.get_bind().dialect, compile_kwargs={"render_postcompile": True}
    )
    rows = session.connection().exec_driver_sql(f"EXPLAIN {compiled}", compiled.params)
    return "\n".join(row[0] for row in rows)


def explain_query_json(session: Session, query: Select[Any]) -> dict[str, Any]:
    """Return the root node of the PostgreSQL plan of a query as JSON. PostgreSQL only."""
    compiled = query.compile(
        dialect=session.get_bind().dialect, compile_kwargs={"render_postcompile": True}
    )
    rows = session.connection().exec_driver_sql(
        f"EXPLAIN (FORMAT JSON) {compiled}", compiled.params
    )
    plan: dict[str, Any] = rows.scalar_one()[0]["Plan"]
    return plan
