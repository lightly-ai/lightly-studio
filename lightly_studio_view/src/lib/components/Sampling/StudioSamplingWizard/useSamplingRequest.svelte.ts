import { getAbortSignal } from 'svelte';
import { fromStore } from 'svelte/store';
import { useSelectionExtension } from './useSelectionExtension/useSelectionExtension';
import { buildSamplingRequest, useAnnotationCollections } from '$lib/hooks';
import type { ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite';
import type { PanelGoal } from '../samplingGoals';
import { croppableAnnotationSources } from '../croppableAnnotationSources';
import { createSamplingPresets } from './createSamplingPresets';
import { samplingScope } from './samplingScope';
import { observeSamplingGrid } from './samplingViewCounts';

export interface PresetSettings {
    retained?: string | null;
    goal: PanelGoal;
    objectSource?: string;
    minimumDistance: number;
}

const DEFAULT_MINIMUM_DISTANCE = 0.2;
export const defaultPresetSettings: PresetSettings = {
    goal: 'diverse',
    minimumDistance: DEFAULT_MINIMUM_DISTANCE
};

const DEFAULT_PREVIEW_COUNT = 8;

function displayCount(edited: number | null | undefined, available?: number) {
    return edited === null && available ? Math.min(DEFAULT_PREVIEW_COUNT, available) : edited;
}

function validCount(count: number | null | undefined, goal: PanelGoal, available = 0) {
    const requested = goal === 'deduplicate' && count === undefined ? available : count;
    return requested != null &&
        Number.isInteger(requested) &&
        requested > 0 &&
        requested <= available
        ? requested
        : undefined;
}

function hasObjectSource(sources: ReturnType<typeof croppableAnnotationSources>, source?: string) {
    return source ? sources.some(({ id }) => id === source) : sources.length > 0;
}

export function useSamplingRequest(
    collection: () => string,
    view: () => ImagesInfiniteParams,
    settings: PresetSettings
) {
    const collections = useAnnotationCollections(() => ({ collectionId: collection() }));
    const sources = $derived(croppableAnnotationSources(collections.data));
    const eligible = $derived(hasObjectSource(sources, settings.objectSource));
    const presetFor = createSamplingPresets();
    const instances = $derived(
        presetFor(settings.goal, settings.objectSource, eligible, settings.minimumDistance)
    );
    const grid = observeSamplingGrid(view);
    const available = $derived(grid.data?.pages[0]?.total_count);
    const scope = $derived(samplingScope(collection(), view()));
    const stored = fromStore(
        useSelectionExtension(
            collection,
            () => scope,
            () => available,
            settings
        )
    );
    const extension = $derived(stored.current);
    const { remaining, tagId: preselectedTagId } = $derived(extension);
    const edits = $state<{ count: number | null | undefined; maximum?: number }>({ count: null });
    const countKey = $derived(settings.goal === 'deduplicate' ? 'maximum' : 'count');
    const count = $derived(displayCount(edits[countKey], remaining));
    const requestedCount = $derived(validCount(count, settings.goal, remaining));
    const body = $derived(
        scope && requestedCount && instances.length
            ? buildSamplingRequest({
                  instances,
                  preselectedTagId,
                  nSamplesToSelect: requestedCount,
                  selectionFilter: scope.filter,
                  similaritySearch: scope.similarity_search
              })
            : undefined
    );
    const preview = $derived({ body, signal: getAbortSignal() });
    const request = $derived({
        body: extension.availability.status === 'loading' ? undefined : preview.body,
        signal: preview.signal
    });
    const direct = $derived(
        request.body && available !== undefined
            ? { body: request.body, filteredCount: available, goal: settings.goal }
            : undefined
    );
    function changeGoal(goal: PanelGoal) {
        if (Number.isNaN(edits.count)) edits.count = null;
        if (Number.isNaN(edits.maximum)) edits.maximum = undefined;
        settings.goal = goal;
    }
    function editCount(value: number | undefined) {
        edits[countKey] = value;
    }
    const field = $derived({ count, available, isError: grid.isError });
    return () => ({ sources, field, extension, editCount, changeGoal, request, direct });
}
