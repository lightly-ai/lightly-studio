import type { AnnotationsFilter } from '#lib/api/lightly_studio_local/types.gen.ts';
import { withoutUndefined } from './withoutUndefined';

type AnnotationsFilterInput = Pick<
    AnnotationsFilter,
    'annotation_label_ids' | 'collection_ids' | 'include_unannotated_samples'
>;

export const getAnnotationsFilter = (
    filters: AnnotationsFilterInput
): AnnotationsFilter | undefined => {
    const activeFilters = withoutUndefined({
        annotation_label_ids: nonEmptyOrUndefined(filters.annotation_label_ids),
        collection_ids: nonEmptyOrUndefined(filters.collection_ids),
        include_unannotated_samples: filters.include_unannotated_samples || undefined
    });
    if (Object.keys(activeFilters).length === 0) return undefined;
    return { filter_type: 'annotations', ...activeFilters };
};

const nonEmptyOrUndefined = (ids: string[] | null | undefined): string[] | undefined =>
    ids?.length ? ids : undefined;
