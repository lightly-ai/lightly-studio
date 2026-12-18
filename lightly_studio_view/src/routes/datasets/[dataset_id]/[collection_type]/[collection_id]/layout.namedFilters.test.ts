import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import * as appState from '$app/state';
import { SampleType } from '#lib/api/lightly_studio_local/index.ts';
import type { SlotRegistry } from '#lib/extensions/index.ts';
import FakeNamedFilter from '#lib/extensions/NamedFiltersSlot/FakeNamedFilter.test.svelte';
import { registry } from '#lib/extensions/registry.ts';
import { useImageFilters, useMcapSequenceFilters } from '#lib/hooks/index.ts';
import { APP_ROUTES } from '#lib/routes.ts';
import type { LayoutLoadResult } from './+layout';
import LayoutWorkspaceTestWrapper from './LayoutWorkspaceTestWrapper.test.svelte';

vi.mock('$app/navigation', () => ({ afterNavigate: vi.fn() }));
vi.mock('#lib/extensions/registry.ts', () => ({ registry: {} as SlotRegistry }));

const collectionId = 'collection-1';
const { imageFilter, updateFilterParams } = useImageFilters();
const { mcapSequenceFilter, setCollectionId } = useMcapSequenceFilters();

const layoutProps = {
    data: {
        collection: {
            collection_id: collectionId,
            dataset_id: 'dataset-1',
            name: 'Collection',
            sample_type: SampleType.IMAGE,
            total_sample_count: 10
        },
        collectionHierarchy: [],
        globalStorage: {
            setLastGridType: vi.fn(),
            clearSelectedSamples: vi.fn(),
            clearSelectedSampleAnnotationCrops: vi.fn()
        }
    } as unknown as LayoutLoadResult
};

describe('named filters in the layout', () => {
    beforeEach(() => {
        registry['grid.filter-panel'] = [FakeNamedFilter];
        // No server: each request stays pending.
        vi.stubGlobal('fetch', () => new Promise(() => {}));
    });

    it.each([
        {
            grid: 'image',
            route: APP_ROUTES.images,
            // The grid page sets the collection of its filter. The tests do not render the page.
            showCollection: () =>
                updateFilterParams({ collection_id: collectionId, mode: 'normal' }),
            getNamedFilters: () => get(imageFilter)?.sample_filter?.named_filters
        },
        {
            grid: 'MCAP sequence',
            route: APP_ROUTES.mcapSequences,
            showCollection: () => setCollectionId(collectionId),
            getNamedFilters: () => get(mcapSequenceFilter)?.sample_filter?.named_filters
        }
    ])(
        'sets the values in the $grid filter until the clear button removes them',
        async ({ route, showCollection, getNamedFilters }) => {
            vi.spyOn(appState, 'page', 'get').mockReturnValue({
                route: { id: route },
                params: { dataset_id: 'dataset-1', collection_id: collectionId }
            } as unknown as typeof appState.page);
            showCollection();
            render(LayoutWorkspaceTestWrapper, { props: layoutProps });
            const filter = screen.getByTestId('fake-named-filter');
            expect(screen.queryByTestId('clear-all-filters')).not.toBeInTheDocument();

            await fireEvent.click(filter);

            expect(getNamedFilters()).toEqual({ parity: ['even'] });
            expect(filter).toHaveTextContent('even');

            await fireEvent.click(screen.getByTestId('clear-all-filters'));

            expect(getNamedFilters()).toBeUndefined();
            expect(filter).toHaveTextContent('no values');
            expect(screen.queryByTestId('clear-all-filters')).not.toBeInTheDocument();
        }
    );
});
