import { getAbortSignal } from 'svelte';
import { buildSamplingRequest } from '$lib/hooks';
import type { StrategyInstance } from '$lib/hooks/useStrategyBuilder';
import type { ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite';
import type { PanelGoal } from '../samplingGoals';
import { samplingScope } from './samplingScope';
import { observeSamplingGrid } from './samplingViewCounts';

const DEFAULT_PREVIEW_COUNT = 8;

function validCount(count: number | null | undefined, available = 0) {
    return count != null && Number.isInteger(count) && count > 0 && count <= available
        ? count
        : undefined;
}

export function useSamplingRequest(
    collection: () => string,
    view: () => ImagesInfiniteParams,
    goal: () => PanelGoal,
    strategies: () => StrategyInstance[]
) {
    const grid = observeSamplingGrid(view);
    const available = $derived(grid.data?.pages[0]?.total_count);
    let editedCount = $state<number | undefined | null>(null);
    const count = $derived(
        editedCount === null && available ? Math.min(DEFAULT_PREVIEW_COUNT, available) : editedCount
    );
    const scope = $derived(samplingScope(collection(), view()));
    const requestedCount = $derived(validCount(count, available));
    const body = $derived(
        scope && requestedCount && strategies().length
            ? buildSamplingRequest({
                  instances: strategies(),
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
    return () => ({ grid, available, count, editCount, request, direct });
}
