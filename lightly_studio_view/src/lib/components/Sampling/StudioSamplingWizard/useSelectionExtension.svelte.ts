import { untrack } from 'svelte';
import { useTags } from '$lib/hooks';
import { fromStore } from 'svelte/store';
import type { SamplingScope } from '$lib/api/lightly_studio_local';
import { useSamplingAvailability } from '../useSamplingCombinationDialog/useSamplingAvailability';
import type { PresetSettings } from './useSamplingRequest.svelte';

export function useSelectionExtension(
    collection: () => string,
    scope: () => SamplingScope | null,
    available: () => number | undefined,
    settings: PresetSettings
) {
    const tagList = useTags({ collection_id: untrack(collection), autoLoad: false });
    const supported = $derived(settings.goal !== 'deduplicate');
    const tagId = $derived(supported && scope() ? settings.retained || undefined : undefined);
    const counts = useSamplingAvailability(
        collection,
        () => scope() ?? {},
        () => tagId,
        () => available() ?? 0
    );
    const availability = fromStore(counts);
    const remaining = $derived(
        settings.retained === undefined
            ? available()
            : availability.current.status === 'eligible'
              ? availability.current.count
              : undefined
    );
    return () => ({
        tagList,
        supported,
        value: settings.retained,
        availability: availability.current,
        retry: counts.retry,
        available: available(),
        remaining,
        tagId
    });
}

export type SelectionExtensionState = ReturnType<ReturnType<typeof useSelectionExtension>>;
