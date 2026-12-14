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

function validAdditions(
    count: number | null | undefined,
    goal: PanelGoal,
    available: number | undefined,
    kept = 0
) {
    if (available === undefined) return undefined;
    const requested = goal === 'deduplicate' && count === undefined ? available : count;
    return requested != null &&
        Number.isInteger(requested) &&
        requested >= Math.max(1, kept) &&
        requested <= available
        ? requested - kept
        : undefined;
}

function totalCapacity(remaining: number | undefined, kept = 0) {
    return remaining === undefined ? undefined : remaining + kept;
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
    const { remaining, retainedCount, tagId: preselectedTagId } = $derived(extension);
    const edits = $state<{ count: number | null | undefined; maximum?: number }>({ count: null });
    const countKey = $derived(settings.goal === 'deduplicate' ? 'maximum' : 'count');
    const count = $derived(displayCount(edits[countKey], remaining));
    const kept = $derived(countKey === 'maximum' ? retainedCount : undefined);
    const capacity = $derived(totalCapacity(remaining, kept));
    const additions = $derived(validAdditions(count, settings.goal, capacity, kept));
    const body = $derived.by(() => {
        if (!scope || additions === undefined || !instances.length) return undefined;
        return buildSamplingRequest({
            instances,
            preselectedTagId,
            expectedPreselectedCount: kept,
            nSamplesToSelect: additions,
            selectionFilter: scope.filter,
            similaritySearch: scope.similarity_search
        });
    });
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
    const field = $derived.by(() => ({
        count,
        kept,
        available: kept !== undefined ? capacity : available,
        isError: grid.isError
    }));
    return () => ({ sources, field, extension, editCount, changeGoal, request, direct });
}
