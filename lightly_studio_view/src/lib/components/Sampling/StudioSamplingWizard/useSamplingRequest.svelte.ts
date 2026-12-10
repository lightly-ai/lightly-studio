import { getAbortSignal } from 'svelte';
import { buildSamplingRequest, useAnnotationCollections } from '$lib/hooks';
import type { ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite';
import type { PanelGoal } from '../samplingGoals';
import { croppableAnnotationSources } from '../croppableAnnotationSources';
import { createSamplingPresets } from './createSamplingPresets';
import { samplingScope } from './samplingScope';
import { observeSamplingGrid } from './samplingViewCounts';

const DEFAULT_PREVIEW_COUNT = 8;

function validCount(count: number | null | undefined, available = 0) {
    return count != null && Number.isInteger(count) && count > 0 && count <= available
        ? count
        : undefined;
}

function hasObjectSource(sources: ReturnType<typeof croppableAnnotationSources>, source?: string) {
    return source ? sources.some(({ id }) => id === source) : sources.length > 0;
}

export function useSamplingRequest(
    collection: () => string,
    view: () => ImagesInfiniteParams,
    goal: () => PanelGoal,
    objectSource: () => string | undefined
) {
    const collections = useAnnotationCollections(() => ({ collectionId: collection() }));
    const sources = $derived(croppableAnnotationSources(collections.data));
    const eligible = $derived(hasObjectSource(sources, objectSource()));
    const presetFor = createSamplingPresets();
    const instances = $derived(presetFor(goal(), objectSource(), eligible));
    const grid = observeSamplingGrid(view);
    const available = $derived(grid.data?.pages[0]?.total_count);
    let editedCount = $state<number | undefined | null>(null);
    const count = $derived(
        editedCount === null && available ? Math.min(DEFAULT_PREVIEW_COUNT, available) : editedCount
    );
    const scope = $derived(samplingScope(collection(), view()));
    const requestedCount = $derived(validCount(count, available));
    const body = $derived(
        scope && requestedCount && instances.length
            ? buildSamplingRequest({
                  instances,
                  nSamplesToSelect: requestedCount,
                  selectionFilter: scope.filter,
                  similaritySearch: scope.similarity_search
              })
            : undefined
    );
    const request = $derived({ body, signal: getAbortSignal() });
    const direct = $derived(
        body && available !== undefined
            ? { body, filteredCount: available, goal: goal() }
            : undefined
    );
    function editCount(value: number | undefined) {
        editedCount = value;
    }
    return () => ({ sources, grid, available, count, editCount, request, direct });
}
