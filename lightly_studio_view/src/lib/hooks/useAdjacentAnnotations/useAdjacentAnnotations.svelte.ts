import { SampleType } from '#lib/api/lightly_studio_local/index.ts';
import { get } from 'svelte/store';
import { useAdjacentSamples } from '../useAdjacentSamples/useAdjacentSamples';
import { useAnnotationPlotSelection, useAnnotationSortBy } from '#lib/hooks/index.ts';
import { useGlobalStorage } from '../useGlobalStorage';
import { useTags } from '../useTags/useTags';

export const useAdjacentAnnotations = (
    getParams: () => { sampleId: string; collectionId: string; enabled?: boolean }
) => {
    const { selectedAnnotationFilterIds, textEmbedding } = useGlobalStorage();
    const { getSortBy } = useAnnotationSortBy();
    const { annotationPlotRegion, annotationPlotPickedSampleIds } = useAnnotationPlotSelection();

    // One snapshot of the grid state for each sample, so `sortBy` always matches the request.
    const request = $derived.by(() => {
        const { sampleId, collectionId, enabled } = getParams();
        const { tagsSelected } = useTags({ collection_id: collectionId, autoLoad: false });
        const plotPickedSampleIds = get(annotationPlotPickedSampleIds);
        const sortBy = get(textEmbedding) ? undefined : (getSortBy(collectionId) ?? undefined);
        return {
            sampleId,
            enabled,
            body: {
                sample_type: SampleType.ANNOTATION,
                collection_id: collectionId,
                filters: {
                    filter_type: 'annotations' as const,
                    collection_ids: [collectionId],
                    annotation_label_ids:
                        get(selectedAnnotationFilterIds).size > 0
                            ? Array.from(get(selectedAnnotationFilterIds))
                            : undefined,
                    tag_ids: get(tagsSelected).size > 0 ? Array.from(get(tagsSelected)) : undefined,
                    embedding_region: get(annotationPlotRegion) ?? undefined,
                    sample_ids: plotPickedSampleIds.length > 0 ? plotPickedSampleIds : undefined
                },
                annotation_sort_by: sortBy
            }
        };
    });
    const { query } = useAdjacentSamples(() => request);

    return {
        query,
        // The selected sort is not always the applied one, so callers get what the query really used.
        get sortBy() {
            return request.body.annotation_sort_by;
        }
    };
};
