import { SampleType } from '$lib/api/lightly_studio_local';
import { get } from 'svelte/store';
import { useAdjacentSamples } from '../useAdjacentSamples/useAdjacentSamples';
import { useAnnotationSortBy } from '$lib/hooks';
import { useGlobalStorage } from '../useGlobalStorage';
import { useTags } from '../useTags/useTags';
import { useAnnotationPlotSelection } from '../useEmbeddingFilter/useEmbeddingFilterForAnnotations';

export const useAdjacentAnnotations = ({
    sampleId,
    collectionId
}: {
    sampleId: string;
    collectionId: string;
}) => {
    const { selectedAnnotationFilterIds, textEmbedding } = useGlobalStorage();
    const { tagsSelected } = useTags({ collection_id: collectionId });
    const { getSortBy } = useAnnotationSortBy();
    const { annotationPlotRegion, annotationPlotPickedSampleIds } = useAnnotationPlotSelection();
    const plotPickedSampleIds = get(annotationPlotPickedSampleIds);
    const embedding = get(textEmbedding);
    const sortBy = embedding ? undefined : (getSortBy(collectionId) ?? undefined);

    const adjacentSamples = useAdjacentSamples({
        params: {
            sampleId,
            body: {
                sample_type: SampleType.ANNOTATION,
                collection_id: collectionId,
                filters: {
                    filter_type: 'annotations',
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
        }
    });

    // The selected sort is not always the applied one, so callers get what the query really used.
    return { ...adjacentSamples, sortBy };
};
