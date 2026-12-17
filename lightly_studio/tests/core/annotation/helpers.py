from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from pytest_mock import MockerFixture, MockType
from sqlmodel import Session

from lightly_studio import ImageDataset
from lightly_studio.core.annotation import Annotation
from lightly_studio.models.annotation.annotation_base import AnnotationType, AnnotationView
from lightly_studio.models.annotation.polygon import Polygons
from lightly_studio.transport import active_transport
from tests.helpers_resolvers import (
    create_annotation,
    create_annotation_label,
    create_collection,
    create_image,
)

ANNOTATION_ID = UUID("00000000-0000-0000-0000-000000000001")
ANNOTATION_COLLECTION_ID = UUID("00000000-0000-0000-0000-000000000002")


def annotation_view(
    annotation_type: AnnotationType,
    class_name: str = "cat",
    confidence: float | None = None,
    **details: Any,
) -> AnnotationView:
    """Create the data of an annotation."""
    return AnnotationView(
        parent_sample_id=UUID("00000000-0000-0000-0000-000000000003"),
        sample_id=ANNOTATION_ID,
        annotation_collection_id=ANNOTATION_COLLECTION_ID,
        annotation_type=annotation_type,
        annotation_label=AnnotationView.AnnotationLabel(annotation_label_name=class_name),
        confidence=confidence,
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        **details,
    )


def patch_transport(mocker: MockerFixture) -> MockType:
    """Replace the active transport with a mock and return the mock."""
    transport: MockType = mocker.MagicMock()
    mocker.patch.object(active_transport._active, "transport", transport)
    return transport


def load_stored_annotation(
    session: Session,
    annotation_type: AnnotationType,
    annotation_data: dict[str, Any],
    polygons: Polygons | None = None,
) -> Annotation:
    """Store an annotation of an image in a new dataset. Load it with the dataset."""
    collection_id = create_collection(session=session, collection_name="dataset").collection_id
    image = create_image(session=session, collection_id=collection_id)
    label = create_annotation_label(session=session, root_collection_id=collection_id)
    create_annotation(
        session=session,
        collection_id=collection_id,
        sample_id=image.sample_id,
        annotation_label_id=label.annotation_label_id,
        annotation_type=annotation_type,
        annotation_data=annotation_data,
        polygons=polygons,
    )
    (sample,) = ImageDataset.load(name="dataset")
    (annotation,) = sample.annotations
    return annotation
