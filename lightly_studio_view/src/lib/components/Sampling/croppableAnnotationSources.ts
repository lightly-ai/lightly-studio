import type { AnnotationCollectionView } from '$lib/api/lightly_studio_local';

export function croppableAnnotationSources(collections: AnnotationCollectionView[]) {
    return collections
        .filter((source) =>
            source.annotation_types?.some((type) =>
                ['object_detection', 'segmentation_mask', 'polygon'].includes(type)
            )
        )
        .map((source) => ({ id: source.collection_id, name: source.name }));
}
