import {
    AnnotationType,
    type AnnotationCollectionView
} from '#lib/api/lightly_studio_local/types.gen.ts';

const croppableTypes = new Set<string>([
    AnnotationType.OBJECT_DETECTION,
    AnnotationType.SEGMENTATION_MASK,
    AnnotationType.POLYGON
]);

export function croppableAnnotationSources(collections: AnnotationCollectionView[] = []) {
    return collections
        .filter((source) => source.annotation_types?.some((type) => croppableTypes.has(type)))
        .map((source) => ({ id: source.collection_id, name: source.name }));
}
