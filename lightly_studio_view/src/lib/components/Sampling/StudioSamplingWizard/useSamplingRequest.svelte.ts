import { getAbortSignal, untrack } from 'svelte';
import { fromStore } from 'svelte/store';
import { useSelectionExtension } from './useSelectionExtension/useSelectionExtension';
import { buildSamplingRequest, useTags } from '$lib/hooks';
import type { ImagesInfiniteParams } from '$lib/hooks/useImagesInfinite';
import type { PanelGoal } from '../samplingGoals';
import type { croppableAnnotationSources } from '../croppableAnnotationSources';
import { useExampleTag } from './ExampleTagField/useExampleTag';
import { createSamplingPresets } from './createSamplingPresets';
import { samplingScope } from './samplingScope';
import { observeSamplingGrid } from './samplingViewCounts';
import { useNumericCoverage } from './useNumericCoverage';
import {
    metadataOptions,
    isMetadataGoal,
    type MetadataSettings
} from './MetadataGoalSettings/metadataGoals';
import { useStrategyFields } from '../useSamplingCombinationDialog/useStrategyOptions.svelte';

export type SamplingTagList = Pick<
    ReturnType<typeof useTags>,
    'tags' | 'isLoading' | 'error' | 'loadTags'
>;

export interface PresetSettings extends MetadataSettings {
    retained?: string | null;
    exampleTagId?: string;
    goal: PanelGoal;
    objectSource?: string;
    minimumDistance: number;
}

const DEFAULT_MINIMUM_DISTANCE = 0.2;
export const defaultPresetSettings: PresetSettings = {
    goal: 'diverse',
    numericStrength: 1,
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
    const options = useStrategyFields(collection);
    const sources = $derived(options.croppableAnnotationSourceOptions);
    const metadata = $derived(metadataOptions(options));
    const fieldValue = $derived.by(() => {
        const { goal } = settings;
        if (isMetadataGoal(goal))
            return metadata.choices[goal].find(({ value }) => value === settings[goal])?.value;
    });
    const eligible = $derived(hasObjectSource(sources, settings.objectSource));
    const tagList = useTags({ collection_id: untrack(collection), autoLoad: false });
    const exampleTag = fromStore(
        useExampleTag(collection, tagList, () =>
            settings.goal === 'similar' ? settings.exampleTagId : undefined
        )
    );
    const examples = $derived(exampleTag.current);
    const validExampleId = $derived(examples.status === 'ready' ? examples.value : undefined);
    const presetFor = createSamplingPresets();
    const instances = $derived(presetFor(settings, eligible, validExampleId, fieldValue));
    const grid = observeSamplingGrid(view);
    const available = $derived(grid.data?.pages[0]?.total_count);
    const scope = $derived(samplingScope(collection(), view()));
    const numericCoverage = useNumericCoverage(view, () =>
        settings.goal === 'numeric' && scope && fieldValue ? [fieldValue] : []
    );
    const stored = fromStore(
        useSelectionExtension(
            collection,
            () => scope,
            () => available,
            settings,
            tagList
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
    const fieldIsCovered = $derived(numericCoverage.valid);
    const body = $derived.by(() => {
        if (!fieldIsCovered || !scope || additions === undefined || !instances.length)
            return undefined;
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
        body:
            extension.availability.status === 'loading' || numericCoverage.checking
                ? undefined
                : preview.body,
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
        if (isMetadataGoal(goal)) settings[goal] ??= metadata.choices[goal][0]?.value;
        settings.goal = goal;
        if (goal === 'similar') void tagList.loadTags();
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
    return () => ({
        metadata,
        numericCoverage,
        sources,
        field,
        extension,
        examples,
        editCount,
        changeGoal,
        request,
        direct
    });
}
