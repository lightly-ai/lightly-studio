import type { AnnotationCreateInput, AnnotationView } from '#lib/api/lightly_studio_local/index.ts';

/** The input that sets the shown attribute values on a new annotation. */
export const buildAttributeValuesInput = (
    attributeValues: AnnotationView['attribute_values']
): AnnotationCreateInput['attribute_values'] =>
    attributeValues?.map(({ attribute, option }) => ({
        attribute_id: attribute.attribute_id,
        attribute_option_id: option.attribute_option_id
    }));
