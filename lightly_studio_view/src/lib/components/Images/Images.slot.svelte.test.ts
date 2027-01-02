import { fireEvent, render, screen } from '@testing-library/svelte';
import { flushSync } from 'svelte';
import { get, readable, writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { goto } from '$app/navigation';
import { GRID_PAGE_SIZE } from '#lib/constants.ts';
import type { SlotRegistry } from '#lib/extensions/index.ts';
import { registry } from '#lib/extensions/registry.ts';
import FakeGridItem from '#lib/extensions/SampleGridItemSlot/FakeGridItem.test.svelte';
import { useGlobalStorage } from '#lib/hooks/index.ts';
import Images from './Images.svelte';

const createPage = (pageIndex: number) => ({
    data: Array.from({ length: GRID_PAGE_SIZE }, (_, index) => {
        const imageNumber = pageIndex * GRID_PAGE_SIZE + index;
        return { sample_id: `image-${imageNumber}`, file_name: `${imageNumber}.jpg` };
    }),
    total_count: GRID_PAGE_SIZE * 2
});

const infiniteSamples = $state({
    data: { pages: [createPage(0)] },
    isSuccess: true,
    isPending: false,
    isError: false,
    hasNextPage: false,
    isFetchingNextPage: false
});

vi.mock('#lib/extensions/registry.ts', () => ({ registry: {} as SlotRegistry }));
vi.mock('#lib/hooks/useImagesInfinite/useImagesInfinite.ts', () => ({
    useImagesInfinite: () => ({ samples: infiniteSamples })
}));
vi.mock('#lib/hooks/useSettings.ts', () => ({
    useSettings: () => ({ gridViewSampleRenderingStore: readable('contain') })
}));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
vi.mock('$app/state', () => ({
    page: { params: { dataset_id: 'dataset-1', collection_type: 'image' } }
}));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/api/lightly_studio_local/sdk.gen.ts')>()),
    readCollection: vi.fn().mockResolvedValue({ data: { updated_at: new Date() } })
}));
vi.mock('#lib/components/GridContainer/index.ts', async () => ({
    GridContainer: (await import('#lib/components/GridContainer/GridContainerMock.test.svelte'))
        .default
}));
vi.mock('#lib/components/Grid/index.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/components/Grid/index.ts')>()),
    Grid: (await import('#lib/components/Grid/GridMock.test.svelte')).default
}));
vi.mock('#lib/components/SampleImageGridItem/SampleImageGridItem.svelte', async () => ({
    default: (await import('./SampleImageGridItemStub.test.svelte')).default
}));
vi.mock(
    '#lib/components/BulkClassificationPanel/BulkClassificationPanelContainer.svelte',
    async () => ({
        default: (await import('#lib/components/SampleImageGridItem/EmptyMock.test.svelte')).default
    })
);

const renderImages = () =>
    render(Images, {
        props: { collection_id: 'col-1', sampleWidth: 3, textEmbedding: writable(undefined) }
    });

const getPageSampleIds = (item: HTMLElement) => item.getAttribute('data-page-sample-ids');

// jsdom has no PointerEvent.
const createPointerEvent = (type: string, clientX: number) =>
    Object.assign(new MouseEvent(type, { bubbles: true, clientX }), { pointerId: 1 });

describe('Images with a component in the grid item slot', () => {
    beforeEach(() => {
        registry['sample.grid.item'] = [FakeGridItem];
        infiniteSamples.data.pages = [createPage(0)];
        useGlobalStorage().clearSelectedSamples('col-1');
        vi.mocked(goto).mockReset();
    });

    it('renders no slot when nothing is registered', () => {
        delete registry['sample.grid.item'];
        renderImages();

        expect(screen.getAllByTestId('sample-grid-item')).toHaveLength(GRID_PAGE_SIZE);
        expect(screen.queryByTestId('sample-grid-item-slot')).not.toBeInTheDocument();
    });

    it('renders the component on each card with the slot props', () => {
        renderImages();

        const items = screen.getAllByTestId('fake-grid-item');
        const firstPageIds = createPage(0).data.map((image) => image.sample_id);
        expect(items.map((item) => item.textContent?.trim())).toEqual(firstPageIds);
        expect(new Set(items.map(getPageSampleIds))).toEqual(new Set([firstPageIds.join(',')]));
        // The mocked grid gives each card a width of 200.
        expect(items[0]).toHaveAttribute('data-width', '200');
    });

    it('keeps the page sample ids of the first page when a second page loads', () => {
        renderImages();
        const before = getPageSampleIds(screen.getAllByTestId('fake-grid-item')[0]);

        infiniteSamples.data.pages.push(createPage(1));
        flushSync();

        const items = screen.getAllByTestId('fake-grid-item');
        expect(items).toHaveLength(GRID_PAGE_SIZE * 2);
        expect(getPageSampleIds(items[0])).toBe(before);
        expect(getPageSampleIds(items[GRID_PAGE_SIZE])).toBe(
            createPage(1)
                .data.map((image) => image.sample_id)
                .join(',')
        );
    });

    it('selects a card on a click and opens it on a double click', async () => {
        renderImages();
        const [item] = screen.getAllByTestId('fake-grid-item');

        await fireEvent.click(item);
        expect(get(useGlobalStorage().getSelectedSampleIds('col-1'))).toEqual(new Set(['image-0']));

        await fireEvent.dblClick(item);
        expect(goto).toHaveBeenCalledExactlyOnceWith(
            '/datasets/dataset-1/image/col-1/images/image-0'
        );
    });

    it('drags a card', async () => {
        renderImages();
        const [item] = screen.getAllByTestId('fake-grid-item');

        await fireEvent(item, createPointerEvent('pointerdown', 10));
        await fireEvent(item, createPointerEvent('pointermove', 30));

        expect(screen.getByTestId('grid-item-drag-preview')).toBeInTheDocument();
    });
});
