import { derived, get, writable } from 'svelte/store';
import type {
    EmbeddingRegion,
    McapSequenceFilter,
    SampleFilter
} from '#lib/api/lightly_studio_local/index.ts';
import { getAnnotationsFilter, withNamedFilter } from '#lib/utils/gridFilter/index.ts';

export type McapSequenceFilterParams = {
    collection_id: string;
    embedding_region?: EmbeddingRegion;
    tag_ids?: string[];
    annotation_label_ids?: string[];
    named_filters?: SampleFilter['named_filters'];
};

const filterParams = writable<McapSequenceFilterParams | null>(null);

export const buildMcapSequenceFilter = (
    params: McapSequenceFilterParams | null
): McapSequenceFilter | null => {
    if (!params?.collection_id) {
        return null;
    }

    const sampleFilter: SampleFilter = {};
    if (params.embedding_region) {
        sampleFilter.embedding_region = params.embedding_region;
    }
    if (params.tag_ids && params.tag_ids.length > 0) {
        sampleFilter.tag_ids = params.tag_ids;
    }
    if (params.named_filters) {
        sampleFilter.named_filters = params.named_filters;
    }

    const filter: McapSequenceFilter = { filter_type: 'mcap_sequence' };
    if (Object.keys(sampleFilter).length > 0) {
        filter.sample_filter = sampleFilter;
    }
    const groupAnnotationFilter = getAnnotationsFilter({
        annotation_label_ids: params.annotation_label_ids
    });
    if (groupAnnotationFilter) {
        filter.group_annotation_filter = groupAnnotationFilter;
    }
    return filter;
};

const mcapSequenceFilter = derived(filterParams, ($filterParams) =>
    buildMcapSequenceFilter($filterParams)
);

/**
 * Filter state of the MCAP sequence grid. The filter panel writes the selected tags and labels
 * here and the embedding plot the selected region. The grid and the plot read the filter.
 */
export const useMcapSequenceFilters = () => {
    // Resets the filter when the grid shows another collection.
    const setCollectionId = (collectionId: string) => {
        if (get(filterParams)?.collection_id === collectionId) {
            return;
        }
        filterParams.set({ collection_id: collectionId });
    };

    const updateTagIds = (tagIds: string[]) => {
        const params = get(filterParams);
        if (!params) {
            return;
        }
        filterParams.set({ ...params, tag_ids: tagIds.length > 0 ? tagIds : undefined });
    };

    const updateAnnotationLabelIds = (labelIds: string[]) => {
        const params = get(filterParams);
        if (!params) {
            return;
        }
        filterParams.set({
            ...params,
            annotation_label_ids: labelIds.length > 0 ? labelIds : undefined
        });
    };

    const updateEmbeddingRegion = (embeddingRegion: EmbeddingRegion | null) => {
        const params = get(filterParams);
        if (!params) {
            return;
        }
        filterParams.set({ ...params, embedding_region: embeddingRegion ?? undefined });
    };

    const updateNamedFilter = (name: string, values: string[]) => {
        const params = get(filterParams);
        if (!params) {
            return;
        }
        filterParams.set({
            ...params,
            named_filters: withNamedFilter(params.named_filters, name, values)
        });
    };

    return {
        filterParams,
        mcapSequenceFilter,
        setCollectionId,
        updateAnnotationLabelIds,
        updateEmbeddingRegion,
        updateNamedFilter,
        updateTagIds
    };
};
