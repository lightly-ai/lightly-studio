import { getAbortSignal } from 'svelte';
import { buildSamplingRequest, createStrategyInstance } from '$lib/hooks';
import type { ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite';
import type { PanelGoal } from '../samplingGoals';
import { samplingScope } from './samplingScope';
import { observeSamplingGrid } from './samplingViewCounts';

const DEFAULT_PREVIEW_COUNT = 8;

function validCount(count: number | null | undefined, available = 0) {
    return count != null && Number.isInteger(count) && count > 0 && count <= available;
}

export function useSamplingRequest(
    collection: () => string,
    view: () => ImagesInfiniteParams,
    goal: () => PanelGoal
) {
    const typical = createStrategyInstance('typicality');
    const outliers = structuredClone(typical);
    outliers.params.strength = -1;
    const presets = {
        diverse: [createStrategyInstance('diversity')],
        typical: [typical],
        outliers: [outliers]
    };
    const grid = observeSamplingGrid(view);
    const available = $derived(grid.data?.pages[0]?.total_count);
    let editedCount = $state<number | undefined | null>(null);
    const count = $derived(
        editedCount === null && available ? Math.min(DEFAULT_PREVIEW_COUNT, available) : editedCount
    );
    const scope = $derived(samplingScope(collection(), view()));
    const valid = $derived(validCount(count, available));
    const body = $derived(
        scope && count && valid
            ? buildSamplingRequest({
                  instances: presets[goal()],
                  nSamplesToSelect: count,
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
    return () => ({ grid, available, count, editCount, request, direct });
}
