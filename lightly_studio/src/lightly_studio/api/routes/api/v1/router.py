"""The router of the stable v1 API. Routes stay compatible within a major version."""

from __future__ import annotations

from fastapi import APIRouter

from lightly_studio.api.routes.api.v1 import (
    annotation_labels,
    attributes,
    captions,
    collections,
    embeddings,
    evaluation_runs,
    exports,
    group_samples,
    ingestion,
    jobs,
    labeling_models,
    mcap_components,
    mcap_recordings,
    metadata,
    object_tracks,
    samples,
    tags,
)
from lightly_studio.api.routes.api.v1 import annotations as annotations_routes

v1_router = APIRouter(prefix="/v1", tags=["v1"])
v1_router.include_router(annotation_labels.annotation_labels_router)
v1_router.include_router(annotations_routes.annotations_router)
v1_router.include_router(attributes.attributes_router)
v1_router.include_router(captions.captions_router)
v1_router.include_router(collections.collections_router)
v1_router.include_router(embeddings.embeddings_router)
v1_router.include_router(evaluation_runs.evaluation_runs_router)
v1_router.include_router(exports.exports_router)
v1_router.include_router(group_samples.group_samples_router)
v1_router.include_router(ingestion.ingestion_router)
v1_router.include_router(jobs.jobs_router)
v1_router.include_router(labeling_models.labeling_models_router)
v1_router.include_router(mcap_components.mcap_components_router)
v1_router.include_router(mcap_recordings.mcap_recordings_router)
v1_router.include_router(metadata.metadata_router)
v1_router.include_router(object_tracks.object_tracks_router)
v1_router.include_router(samples.samples_router)
v1_router.include_router(tags.tags_router)
