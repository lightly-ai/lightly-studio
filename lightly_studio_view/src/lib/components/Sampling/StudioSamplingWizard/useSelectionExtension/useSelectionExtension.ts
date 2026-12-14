import { untrack } from 'svelte';
import { useTags } from '$lib/hooks';
import { derived, toStore, type Readable } from 'svelte/store';
import type { SamplingScope } from '$lib/api/lightly_studio_local';
import {
    useSamplingAvailability,
    type Availability
} from '../../useSamplingCombinationDialog/useSamplingAvailability';
import type { PresetSettings } from '../useSamplingRequest.svelte';

export function useSelectionExtension(
    collection: () => string,
    scope: () => SamplingScope | null,
    available: () => number | undefined,
    settings: PresetSettings
) {
    const { tags, isLoading, error, loadTags } = useTags({
        collection_id: untrack(collection),
        autoLoad: false
    });
    const tagId = () => (scope() ? settings.retained || undefined : undefined);
    const counts = useSamplingAvailability(
        collection,
        () => scope() ?? {},
        tagId,
        () => available() ?? 0
    );
    const selection = toStore(() => ({
        value: settings.retained,
        tagId: tagId(),
        available: available()
    }));
    type Capacity = Extract<Availability, { status: 'eligible' }> & { tagId: string | undefined };
    // A refresh suspends submission until the server confirms the new capacity.
    const capacity = derived(counts, (availability, set: (value: Capacity | undefined) => void) => {
        if (availability.status !== 'loading') {
            set(
                availability.status === 'eligible' ? { ...availability, tagId: tagId() } : undefined
            );
        }
    });
    return derived([selection, counts, capacity], ([state, availability, lastCapacity]) => {
        const current = lastCapacity?.tagId === state.tagId ? lastCapacity : undefined;
        return {
            ...state,
            tagList: { tags, isLoading, error, loadTags },
            availability,
            retry: counts.retry,
            retainedCount: current?.retained,
            remaining:
                state.value === undefined || state.available === undefined
                    ? state.available
                    : current?.count
        };
    });
}

export type SelectionExtensionState =
    ReturnType<typeof useSelectionExtension> extends Readable<infer State> ? State : never;
