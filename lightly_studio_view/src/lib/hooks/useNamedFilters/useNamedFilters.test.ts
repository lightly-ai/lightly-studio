import { get } from 'svelte/store';
import { describe, expect, it } from 'vitest';
import { useImageFilters } from '$lib/hooks';
import { useMcapSequenceFilters } from '$lib/hooks';
import { useNamedFilters } from '$lib/hooks';

const showImages = (collectionId: string) =>
    useImageFilters().updateFilterParams({ collection_id: collectionId, mode: 'normal' });
const showSequences = (collectionId: string) =>
    useMcapSequenceFilters().setCollectionId(collectionId);

describe('useNamedFilters', () => {
    it.each([
        { isMcapSequences: false, showCollection: showImages },
        { isMcapSequences: true, showCollection: showSequences }
    ])(
        'reads and changes only the collection of the grid (MCAP: $isMcapSequences)',
        ({ isMcapSequences, showCollection }) => {
            const shown = useNamedFilters({ collectionId: 'shown', isMcapSequences });
            const other = useNamedFilters({ collectionId: 'other', isMcapSequences });
            showCollection('shown');

            shown.setNamedFilter('parity', ['even']);
            other.setNamedFilter('parity', ['odd']);
            other.clearNamedFilters();

            expect(get(shown.namedFilters)).toEqual({ parity: ['even'] });
            expect(get(other.namedFilters)).toEqual({});

            shown.clearNamedFilters();
            expect(get(shown.namedFilters)).toEqual({});
        }
    );
});
