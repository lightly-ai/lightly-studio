"""Resolvers for video database operations."""

from lightly_studio.resolvers.video_resolver.count_unannotated_videos import (
    count_unannotated_videos,
)
from lightly_studio.resolvers.video_resolver.count_video_frame_annotations_by_collection import (
    count_video_frame_annotations_by_video_collection,
)
from lightly_studio.resolvers.video_resolver.create_many import create_many
from lightly_studio.resolvers.video_resolver.delete_with_frames import delete_with_frames
from lightly_studio.resolvers.video_resolver.get_adjacent_videos import get_adjacent_videos
from lightly_studio.resolvers.video_resolver.get_all_by_collection_id import (
    get_all_by_collection_id,
    get_all_by_collection_id_with_frames,
)
from lightly_studio.resolvers.video_resolver.get_by_id import get_by_id
from lightly_studio.resolvers.video_resolver.get_many_by_id import get_many_by_id
from lightly_studio.resolvers.video_resolver.get_sample_ids import (
    build_sample_ids_query,
    get_sample_ids,
)
from lightly_studio.resolvers.video_resolver.get_sample_ids_by_stems import get_sample_ids_by_stems
from lightly_studio.resolvers.video_resolver.get_table_fields_bounds import (
    get_table_fields_bounds,
)
from lightly_studio.resolvers.video_resolver.get_unembedded_sample_ids import (
    get_unembedded_sample_ids,
)
from lightly_studio.resolvers.video_resolver.get_view_by_id import get_view_by_id
from lightly_studio.resolvers.video_resolver.resolve_embedding_region import (
    resolve_embedding_region,
)

__all__ = [
    "build_sample_ids_query",
    "count_unannotated_videos",
    "count_video_frame_annotations_by_video_collection",
    "create_many",
    "delete_with_frames",
    "get_adjacent_videos",
    "get_all_by_collection_id",
    "get_all_by_collection_id_with_frames",
    "get_by_id",
    "get_many_by_id",
    "get_sample_ids",
    "get_sample_ids_by_stems",
    "get_table_fields_bounds",
    "get_unembedded_sample_ids",
    "get_view_by_id",
    "resolve_embedding_region",
]
