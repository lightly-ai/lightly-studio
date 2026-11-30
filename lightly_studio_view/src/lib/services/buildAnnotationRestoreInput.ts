import type {
    AnnotationCollectionView,
    AnnotationCreateInput,
    AnnotationView
} from '$lib/api/lightly_studio_local';

// The backend creates the annotation in the default source when
// annotation_collection_name is omitted, so a re-create must resolve and pass the
// original source's name explicitly to restore it there instead.
const getSourceName = (
    annotation: AnnotationView,
    sources: AnnotationCollectionView[]
): string | undefined =>
    sources.find((source) => source.collection_id === annotation.annotation_collection_id)?.name;

const getRectangle = ({ object_detection_details, segmentation_details }: AnnotationView) => {
    const rectangle = object_detection_details ?? segmentation_details;
    return {
        x: rectangle?.x,
        y: rectangle?.y,
        width: rectangle?.width,
        height: rectangle?.height
    };
};

/** The input that creates the annotation again in its class and source. */
export const buildAnnotationRestoreInput = (
    annotation: AnnotationView,
    annotationLabelId: string,
    sources: AnnotationCollectionView[]
): AnnotationCreateInput => ({
    parent_sample_id: annotation.parent_sample_id,
    annotation_type: annotation.annotation_type,
    annotation_label_id: annotationLabelId,
    annotation_collection_name: getSourceName(annotation, sources),
    ...getRectangle(annotation),
    segmentation_mask: annotation.segmentation_details?.segmentation_mask,
    polygons: annotation.polygon_details?.polygons,
    cuboid_3d: annotation.cuboid_3d_details,
    object_track_id: annotation.object_track_id
});
