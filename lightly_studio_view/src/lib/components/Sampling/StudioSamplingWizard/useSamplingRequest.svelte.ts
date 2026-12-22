import type { StrategyInstance } from '#lib/hooks/useStrategyBuilder/index.ts';
import {
    exampleTagIds,
    numericFieldNames,
    hasMaximum,
    validCombination
} from './WizardAdvanced/combination';
import { getAbortSignal, untrack } from 'svelte';
import { fromStore } from 'svelte/store';
import { useSelectionExtension } from './useSelectionExtension/useSelectionExtension';
import { buildSamplingRequest, useTags } from '#lib/hooks/index.ts';
import type { PanelGoal } from '../samplingGoals';
import { useExampleImages } from './useExampleImages';
import { useExampleTag } from './ExampleTagField/useExampleTag';
import { createSamplingPresets } from './createSamplingPresets';
import { samplingScope, type SamplingView } from './samplingScope';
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
    countKey: 'maximum' | 'count',
    available: number | undefined,
    kept = 0
) {
    if (available === undefined) return undefined;
    const requested = countKey === 'maximum' && count === undefined ? available : count;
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

export function useSamplingRequest(
    collection: () => string,
    view: () => SamplingView,
    settings: PresetSettings
) {
    let custom = $state.raw<StrategyInstance[]>();
    const goal = $derived.by(() => (custom ? ('custom' as const) : settings.goal));
    const options = useStrategyFields(collection);
    const sources = $derived(options.croppableAnnotationSourceOptions);
    const metadata = $derived(metadataOptions(options));
    const fieldValue = $derived.by(() => {
        const { goal } = settings;
        if (isMetadataGoal(goal))
            return metadata.choices[goal].find(({ value }) => value === settings[goal])?.value;
    });
    const tagList = useTags({ collection_id: untrack(collection), autoLoad: false });
    const exampleTag = fromStore(
        useExampleTag(collection, tagList, () =>
            goal === 'similar' ? settings.exampleTagId : undefined
        )
    );
    const examples = $derived(exampleTag.current);
    const presetFor = createSamplingPresets();
    const instances = $derived(custom ?? presetFor(settings, fieldValue));
    const tags = fromStore(tagList.tags);
    const valid = (draft: StrategyInstance[]) => validCombination(draft, options, tags.current);
    const combinationValid = $derived(valid(instances));
    const exampleIds = $derived.by(() => (custom ? exampleTagIds(custom) : []));
    const reference = useExampleImages({ collection, getIds: () => exampleIds });
    const referenceProblem = $derived.by(() => {
        if (!exampleIds.length || reference.status === 'ready') return;
        const sampleType = view().mode === 'video' ? 'video' : 'image';
        if (reference.status === 'loading-images') return `Checking example ${sampleType}s…`;
        if (reference.status === 'images-error')
            return `Could not load the example ${sampleType}s.`;
        return `Choose an example tag with embeddings for at least one ${sampleType}.`;
    });
    const isMaximum = $derived(hasMaximum(instances));
    const grid = observeSamplingGrid(view);
    const available = $derived(grid.data?.pages[0]?.total_count);
    const scope = $derived(samplingScope(collection(), view()));
    const numericFields = $derived.by(() => {
        if (!custom) return goal === 'numeric' && fieldValue ? [fieldValue] : [];
        return numericFieldNames(custom);
    });
    const numericCoverage = useNumericCoverage(view, () => (scope ? numericFields : []));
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
    const countKey = $derived(isMaximum ? 'maximum' : 'count');
    const count = $derived(displayCount(edits[countKey], remaining));
    const kept = $derived(countKey === 'maximum' ? retainedCount : undefined);
    const capacity = $derived(totalCapacity(remaining, kept));
    const additions = $derived(validAdditions(count, countKey, capacity, kept));
    const ready = $derived.by(
        () =>
            combinationValid &&
            numericCoverage.valid &&
            !referenceProblem &&
            (goal !== 'similar' || examples.status === 'ready')
    );
    const body = $derived.by(() => {
        if (!ready || !scope || additions === undefined) return undefined;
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
    const request = $derived.by(() => ({
        body:
            extension.availability.status === 'loading' || numericCoverage.checking
                ? undefined
                : preview.body,
        signal: preview.signal
    }));
    const direct = $derived.by(() =>
        request.body && available !== undefined
            ? { body: request.body, filteredCount: available, goal }
            : undefined
    );
    function draftProblem(draft: StrategyInstance[]) {
        if (!draft.length) return 'Add at least one strategy.';
        if (!valid(draft)) return 'Check the settings for each strategy.';
        if (hasMaximum(draft) === isMaximum || extension.value === undefined) return;
        if (extension.availability.status === 'loading')
            return `Checking the retained ${view().mode === 'video' ? 'video' : 'image'} count…`;
        if (extension.availability.status !== 'eligible')
            return 'Choose an eligible tag before changing deduplication.';
    }

    function applyCombination(strategies: StrategyInstance[]) {
        const nextMaximum = hasMaximum(strategies);
        if (nextMaximum && !isMaximum)
            edits.maximum = count == null ? undefined : count + (retainedCount ?? 0);
        if (!nextMaximum && isMaximum)
            edits.count =
                count === undefined ? remaining : Math.max(0, (count ?? 0) - (retainedCount ?? 0));
        custom = strategies;
    }
    function changeGoal(goal: PanelGoal) {
        custom = undefined;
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
        goal,
        custom,
        instances,
        isMaximum,
        applyCombination,
        draftProblem,
        problem: !combinationValid
            ? 'A strategy is unavailable. Edit the combination in Advanced.'
            : (referenceProblem ?? numericCoverage.reason),
        retry: reference.status === 'images-error' ? reference.retry : numericCoverage.retry,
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
