import { omit } from 'lodash-es';
import type { ImagesInfiniteParams } from '#lib/hooks/useImagesInfinite/useImagesInfinite.ts';
import type { NormalModeFilters } from '#lib/hooks/useImagesInfinite/types.d.ts';

// sample_ids, embedding_region, confusion_cell and named_filters are set externally (plot
// selection / confusion matrix / useNamedFilters), not from the component's filter controls,
// so they are excluded from the base-params comparison and merged back instead of being
// overwritten.
export const paramsWithoutExternalFilters = (params: ImagesInfiniteParams) => {
    return {
        ...params,
        filters:
            params.mode === 'normal'
                ? omit(params.filters, [
                      'sample_ids',
                      'embedding_region',
                      'confusion_cell',
                      'named_filters'
                  ])
                : undefined
    };
};

// Merge externally-set selections from the previous filter params into the new base params.
// These selections belong to a collection and must be dropped when navigating to another one.
export const mergeExternalFilters = (
    baseParams: ImagesInfiniteParams,
    currentParams: ImagesInfiniteParams
): ImagesInfiniteParams => {
    if (currentParams.collection_id !== baseParams.collection_id) {
        return baseParams;
    }

    const externalFilters =
        currentParams.mode === 'normal' ? readExternalFilters(currentParams.filters) : {};
    if (baseParams.mode !== 'normal' || !hasExternalFilters(externalFilters)) {
        return baseParams;
    }
    return {
        ...baseParams,
        filters: { ...(baseParams.filters ?? {}), ...externalFilters }
    };
};

type ExternalFilters = Pick<
    NormalModeFilters,
    'sample_ids' | 'embedding_region' | 'confusion_cell' | 'named_filters'
>;

const readExternalFilters = (filters: NormalModeFilters = {}): ExternalFilters => {
    const sampleIds = filters.sample_ids ?? [];
    return {
        sample_ids: sampleIds.length > 0 ? sampleIds : undefined,
        embedding_region: filters.embedding_region,
        confusion_cell: filters.confusion_cell,
        named_filters: filters.named_filters
    };
};

const hasExternalFilters = (filters: ExternalFilters): boolean =>
    Boolean(
        filters.sample_ids ||
        filters.embedding_region ||
        filters.confusion_cell ||
        filters.named_filters
    );
