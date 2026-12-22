import {
    AttributeValueSource,
    type AnnotationCollectionView,
    type AnnotationCreateInput,
    type AnnotationView
} from '#lib/api/lightly_studio_local/index.ts';
import { buildAnnotationShapeInput } from '#lib/services/buildAnnotationShapeInput.ts';

// The backend creates the annotation in the default source when
// annotation_collection_name is omitted, so a re-create must resolve and pass the
// original source's name explicitly to restore it there instead.
const getSourceName = (
    annotation: AnnotationView,
    sources: AnnotationCollectionView[]
): string | undefined =>
    sources.find((source) => source.collection_id === annotation.annotation_collection_id)?.name;

/**
 * The attribute values that are set on the annotation. A value from an earlier frame is left out,
 * because the annotation gets it from its object track again.
 */
export const getSetAttributeValues = (
    annotation: AnnotationView
): AnnotationCreateInput['attribute_values'] =>
    annotation.attribute_values
        ?.filter(({ source }) => source === AttributeValueSource.SET)
        .map(({ attribute, option }) => ({
            attribute_id: attribute.attribute_id,
            attribute_option_id: option.attribute_option_id
        }));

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
    ...buildAnnotationShapeInput(annotation),
    object_track_id: annotation.object_track_id,
    attribute_values: getSetAttributeValues(annotation)
});
