import { derived, get, type Readable } from 'svelte/store';
import type { SampleFilter } from '#lib/api/lightly_studio_local/index.ts';
import { useImageFilters, useMcapSequenceFilters } from '#lib/hooks/index.ts';
import type { NamedFilters } from '#lib/utils/gridFilter/index.ts';

interface UseNamedFiltersParams {
    collectionId: string;
    isMcapSequences: boolean;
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
    const updateNamedFilter = isMcapSequences
        ? sequences.updateNamedFilter
        : images.updateNamedFilter;

    // `null` while the store holds another collection.
    const gridFilters: Readable<Pick<SampleFilter, 'named_filters'> | null> = isMcapSequences
        ? derived(sequences.filterParams, ($params) =>
              $params?.collection_id === collectionId ? $params : null
          )
        : derived(images.filterParams, ($params) =>
              $params.collection_id === collectionId && $params.mode === 'normal'
                  ? ($params.filters ?? {})
                  : null
          );
    const namedFilters = derived(gridFilters, ($filters) => $filters?.named_filters ?? {});

    const setNamedFilter = (name: string, values: string[]) => {
        if (get(gridFilters)) updateNamedFilter(name, values);
    };

    return {
        namedFilters,
        setNamedFilter,
        clearNamedFilters: () =>
            Object.keys(get(namedFilters)).forEach((name) => setNamedFilter(name, []))
    };
}
