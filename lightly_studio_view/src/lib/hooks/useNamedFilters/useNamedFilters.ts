import { derived, get, type Readable } from 'svelte/store';
import type { SampleFilter } from '#lib/api/lightly_studio_local/index.ts';
import { toParamGetter, toParamStore, type HookParam } from '#lib/hooks/hookParam/index.ts';
import { useImageFilters, useMcapSequenceFilters } from '#lib/hooks/index.ts';
import type { NamedFilters } from '#lib/utils/gridFilter/index.ts';

interface UseNamedFiltersParams {
    collectionId: HookParam<string>;
    isMcapSequences: HookParam<boolean>;
}

interface UseNamedFiltersReturn {
    namedFilters: Readable<NamedFilters>;
    setNamedFilter: (name: string, values: string[]) => void;
    clearNamedFilters: () => void;
}

/**
 * Chosen values of the named filters of the image grid or the MCAP sequence grid, by filter name.
 *
 * While the grid filter belongs to another collection, there are no values and changes are ignored.
 */
export function useNamedFilters({
    collectionId,
    isMcapSequences
}: UseNamedFiltersParams): UseNamedFiltersReturn {
    const images = useImageFilters();
    const sequences = useMcapSequenceFilters();
    const getIsMcapSequences = toParamGetter(isMcapSequences);

    // `null` while the store holds another collection.
    const gridFilters: Readable<Pick<SampleFilter, 'named_filters'> | null> = derived(
        [
            toParamStore(collectionId),
            toParamStore(isMcapSequences),
            sequences.filterParams,
            images.filterParams
        ],
        ([$collectionId, $isMcapSequences, $sequenceParams, $imageParams]) => {
            if ($isMcapSequences) {
                return $sequenceParams?.collection_id === $collectionId ? $sequenceParams : null;
            }
            return $imageParams.collection_id === $collectionId && $imageParams.mode === 'normal'
                ? ($imageParams.filters ?? {})
                : null;
        }
    );
    const namedFilters = derived(gridFilters, ($filters) => $filters?.named_filters ?? {});

    const setNamedFilter = (name: string, values: string[]) => {
        if (!get(gridFilters)) return;
        const grid = getIsMcapSequences() ? sequences : images;
        grid.updateNamedFilter(name, values);
    };

    return {
        namedFilters,
        setNamedFilter,
        clearNamedFilters: () =>
            Object.keys(get(namedFilters)).forEach((name) => setNamedFilter(name, []))
    };
}
