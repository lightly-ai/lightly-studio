"""Helper module for exporting datasets in COCO captions format."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, TypedDict

from sqlmodel import Session

from lightly_studio.export.lightly_studio_label_input import SampleToImage
from lightly_studio.resolvers import caption_resolver

if TYPE_CHECKING:
    from lightly_studio.core.sample import Sample


class CocoCaptionImage(TypedDict):
    """Image schema for COCO captions format."""

    id: int
    file_name: str
    width: int
    height: int


class CocoCaptionAnnotation(TypedDict):
    """Annotation schema for COCO captions format."""

    id: int
    image_id: int
    caption: str


class CocoCaptionsJson(TypedDict):
    """COCO captions JSON schema."""

    images: list[CocoCaptionImage]
    annotations: list[CocoCaptionAnnotation]


def to_coco_captions_dict(
    session: Session,
    samples: Iterable[Sample],
    sample_to_image: SampleToImage,
) -> CocoCaptionsJson:
    """Convert samples with captions to a COCO captions dictionary.

    Args:
        session: The database session that reads the captions.
        samples: The samples to export.
        sample_to_image: Strategy mapping a sample to a labelformat `Image` (used for the
            file name and dimensions).

    Returns:
        A dictionary in COCO captions format.
    """
    coco_images: list[CocoCaptionImage] = []
    coco_annotations: list[CocoCaptionAnnotation] = []
    annotation_id = 0

    for image_id, sample in enumerate(samples):
        image = sample_to_image(sample=sample, image_id=image_id, use_relative_filename=False)
        coco_images.append(
            {
                "id": image_id,
                "file_name": image.filename,
                "width": image.width,
                "height": image.height,
            }
        )
        captions = caption_resolver.get_by_parent_sample_ids(
            session=session, parent_sample_ids=[sample.sample_id]
        )
        for caption in captions:
            coco_annotations.append(
                {
                    "id": annotation_id,
                    "image_id": image_id,
                    "caption": caption.text,
                }
            )
            annotation_id += 1

    return {
        "images": coco_images,
        "annotations": coco_annotations,
    }
