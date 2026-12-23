import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { SlotRegistry } from '#lib/extensions/index.ts';
import { registry } from '#lib/extensions/registry.ts';
import { useImageFilters, useMcapSequenceFilters } from '#lib/hooks/index.ts';
import FakeNamedFilter from './FakeNamedFilter.test.svelte';
import NamedFiltersSlot from './NamedFiltersSlot.svelte';

vi.mock('#lib/extensions/registry.ts', () => ({ registry: {} as SlotRegistry }));

const { imageFilter, updateFilterParams } = useImageFilters();
const { mcapSequenceFilter, setCollectionId } = useMcapSequenceFilters();

const grids = [
    {
        grid: 'image',
        isMcapSequences: false,
        showCollection: (id: string) => updateFilterParams({ collection_id: id, mode: 'normal' }),
        getNamedFilters: () => get(imageFilter)?.sample_filter?.named_filters
    },
    {
        grid: 'MCAP sequence',
        isMcapSequences: true,
        showCollection: setCollectionId,
        getNamedFilters: () => get(mcapSequenceFilter)?.sample_filter?.named_filters
    }
];

describe('NamedFiltersSlot', () => {
    beforeEach(() => {
        registry['grid.filter-panel'] = [FakeNamedFilter];
    });

    it('renders nothing when nothing is registered', () => {
        delete registry['grid.filter-panel'];
        const { container } = render(NamedFiltersSlot, {
            props: { collectionId: 'collection-1', isMcapSequences: false }
        });

        expect(container.children).toHaveLength(0);
    });

    it.each(grids)(
        'follows the $grid grid to another collection',
        async ({ isMcapSequences, showCollection, getNamedFilters }) => {
            showCollection('collection-1');
            const { rerender } = render(NamedFiltersSlot, {
                props: { collectionId: 'collection-1', isMcapSequences }
            });
            const filter = screen.getByTestId('fake-named-filter');

            showCollection('collection-2');
            await rerender({ collectionId: 'collection-2', isMcapSequences });
            await fireEvent.click(filter);

            expect(filter).toHaveAttribute('data-collection-id', 'collection-2');
            expect(filter).toHaveTextContent('even');
            expect(getNamedFilters()).toEqual({ parity: ['even'] });
        }
    );
});
