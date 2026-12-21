"""Writes the annotation MCAPs of an MCAP dataset for an export request."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID

from sqlmodel import Session

from lightly_studio.errors import ExportError
from lightly_studio.export import mcap_scene_update_export
from lightly_studio.models.collection import CollectionTable
from lightly_studio.models.export_task import ExportMcapAnnotationsBody
from lightly_studio.resolvers import collection_resolver


def write_dataset_annotation_files(
    session: Session, group_collection_id: UUID, body: ExportMcapAnnotationsBody, local_dir: Path
) -> list[Path]:
    """Write one SceneUpdate annotation file per sequence into `local_dir`, in sequence order.

    A `target_frame_id` of None selects the first frame of `export_frame_ids`.

    Raises:
        ValueError: If the dataset has no annotation source of that name.
        ExportError: If the files cannot be written, or no `target_frame_id` is given and the
            recordings share no frame.
    """
    annotation_collection_id = get_annotation_collection(
        session=session,
        group_collection_id=group_collection_id,
        annotation_source=body.annotation_source,
    ).collection_id
    target_frame_id = body.target_frame_id
    if target_frame_id is None:
        frame_ids = mcap_scene_update_export.export_frame_ids(
            session=session,
            sequence_ids=body.sequence_ids,
            annotation_collection_id=annotation_collection_id,
        )
        if not frame_ids:
            raise ExportError(
                "The recordings share no coordinate frame. Pass `target_frame_id` explicitly."
            )
        target_frame_id = frame_ids[0]
    return mcap_scene_update_export.write_annotation_files(
        session=session,
        sequence_ids=body.sequence_ids,
        annotation_collection_id=annotation_collection_id,
        target_frame_id=target_frame_id,
        local_dir=local_dir,
        topic=body.topic,
        suffix=body.suffix,
    )


def get_annotation_collection(
    session: Session, group_collection_id: UUID, annotation_source: str
) -> CollectionTable:
    """Return the annotation collection of the annotation source.

    Raises:
        ValueError: If the dataset has no annotation source of that name.
    """
    collections = collection_resolver.get_annotation_collections(
        session=session, parent_collection_id=group_collection_id
    )
    for collection in collections:
        if collection.name == annotation_source:
            return collection
    names = sorted(collection.name for collection in collections)
    available = ", ".join(f"'{name}'" for name in names)
    raise ValueError(f"Annotation source '{annotation_source}' not found. Available: {available}.")
