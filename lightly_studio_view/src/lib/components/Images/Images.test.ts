import { render, screen } from '@testing-library/svelte';
import { tick } from 'svelte';
import { readable, writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { IMAGE_TILE_FIELD_GRID } from '#lib/components/TileFieldsMenu/index.ts';
import { useImageFilters, useTileFields } from '#lib/hooks/index.ts';
import { TILE_FIELD_FILENAME } from '#lib/utils/index.ts';
import { getImagePreviewOrder, ImagePreviewOrder } from '#lib/contexts/ImagePreviewOrder.ts';
import Images from './Images.svelte';

vi.mock('#lib/contexts/ImagePreviewOrder.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/contexts/ImagePreviewOrder.ts')>()),
    getImagePreviewOrder: vi.fn()
}));

vi.mock('#lib/hooks/useSettings.ts', () => ({
    useSettings: () => ({ gridViewSampleRenderingStore: readable('contain') })
}));

vi.mock('#lib/hooks/useImagesInfinite/useImagesInfinite.ts', () => ({
    useImagesInfinite: () => ({
        samples: {
            data: {
                pages: [
                    {
                        data: [
                            {
                                sample_id: 'image-1',
                                file_name: 'cat.jpg'
                            }
                        ],
                        total_count: 1
                    }
                ]
            },
            isSuccess: true,
            isPending: false,
            isError: false,
            hasNextPage: false,
            isFetchingNextPage: false
        }
    })
}));

vi.mock('#lib/hooks/useScrollRestoration/useScrollRestoration.ts', () => ({
    useScrollRestoration: () => ({
        initialize: vi.fn(),
        savePosition: vi.fn(),
        getRestoredPosition: () => 120
    })
}));

vi.mock('$app/navigation', () => ({ goto: vi.fn() }));

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/api/lightly_studio_local/sdk.gen.ts')>()),
    readCollection: vi.fn().mockResolvedValue({ data: { updated_at: new Date() } })
}));

vi.mock('#lib/components/GridContainer/index.ts', async () => ({
    GridContainer: (await import('../GridContainer/GridContainerMock.test.svelte')).default
}));

vi.mock('#lib/components/Grid/index.ts', async () => ({
    Grid: (await import('../Grid/GridMock.test.svelte')).default
}));

vi.mock('#lib/components/GridItem/index.ts', async () => ({
    GridItem: (await import('../GridItem/GridItemMock.test.svelte')).default
}));

vi.mock('#lib/components/SampleImageGridItem/SampleImageGridItem.svelte', async () => ({
    default: (await import('./SampleImageGridItemStub.test.svelte')).default
}));

vi.mock(
    '#lib/components/BulkClassificationPanel/BulkClassificationPanelContainer.svelte',
    async () => ({
        default: (await import('../SampleImageGridItem/EmptyMock.test.svelte')).default
    })
);

const renderImages = () =>
    render(Images, {
        props: { collection_id: 'col-1', sampleWidth: 3, textEmbedding: writable(undefined) }
    });

describe('Images', () => {
    beforeEach(() => {
        useTileFields().tileFields.set({});
    });

    it('resets the grid scroll key when a sampling preview starts and ends', async () => {
        const order = new ImagePreviewOrder();
        vi.mocked(getImagePreviewOrder).mockReturnValueOnce(order);
        renderImages();
        const key = screen.getByTestId('mock-grid-scroll-reset-key');
        const original = key.textContent;
        const scroll = screen.getByTestId('mock-grid-initial-scroll');
        expect(scroll).toHaveTextContent('120');
        order.preview.set({ collectionId: 'col-1', ids: ['image-1'] });
        await tick();
        expect(key.textContent).not.toBe(original);
        expect(scroll).toHaveTextContent(/^0$/);
        order.preview.set(undefined);
        await tick();
        expect(key.textContent).toBe(original);
        expect(scroll).toHaveTextContent('120');
    });

    it('resets the grid scroll key when a named filter changes', async () => {
        renderImages();
        const key = screen.getByTestId('mock-grid-scroll-reset-key');
        const original = key.textContent;
        const { updateNamedFilter } = useImageFilters();

        updateNamedFilter('parity', ['even']);
        await tick();
        expect(key.textContent).not.toBe(original);

        updateNamedFilter('parity', []);
        await tick();
        expect(key.textContent).toBe(original);
    });

    it('passes the classifications to each tile until the user picks fields', () => {
        renderImages();

        expect(screen.getByTestId('mock-sample-image-grid-item')).toHaveAttribute(
            'data-tile-fields',
            'classifications'
        );
    });

    it('passes the fields picked for the collection to each tile', () => {
        useTileFields().tileFields.set({ 'col-1': ['tags', 'classes'] });

        renderImages();

        expect(screen.getByTestId('mock-sample-image-grid-item')).toHaveAttribute(
            'data-tile-fields',
            'tags,classes'
        );
    });

    it('shows the filename on the tiles only while the filename field is ticked', async () => {
        renderImages();
        const tile = screen.getByTestId('mock-sample-image-grid-item');
        expect(tile).not.toHaveAttribute('data-display-text');

        useTileFields().toggleTileField(
            'col-1',
            TILE_FIELD_FILENAME,
            IMAGE_TILE_FIELD_GRID.defaultFieldIds
        );
        await tick();

        expect(screen.getByTestId('mock-sample-image-grid-item')).toHaveAttribute(
            'data-display-text',
            'cat.jpg'
        );
    });
});
