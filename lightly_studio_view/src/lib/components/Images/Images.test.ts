import { render, screen } from '@testing-library/svelte';
import { readable, writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useTileFields } from '$lib/hooks';
import Images from './Images.svelte';

vi.mock('$lib/hooks/useSettings', () => ({
    useSettings: () => ({
        gridViewSampleRenderingStore: readable('contain'),
        showSampleFilenamesStore: readable(false)
    })
}));

vi.mock('$lib/hooks/useImagesInfinite/useImagesInfinite', () => ({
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

vi.mock('$lib/hooks/useScrollRestoration/useScrollRestoration', () => ({
    useScrollRestoration: () => ({
        initialize: vi.fn(),
        savePosition: vi.fn(),
        getRestoredPosition: () => 0
    })
}));

vi.mock('$app/navigation', () => ({ goto: vi.fn() }));

vi.mock('$lib/api/lightly_studio_local/sdk.gen', async (importOriginal) => ({
    ...(await importOriginal<typeof import('$lib/api/lightly_studio_local/sdk.gen')>()),
    readCollection: vi.fn().mockResolvedValue({ data: { updated_at: new Date() } })
}));

vi.mock('$lib/components/GridContainer', async () => ({
    GridContainer: (await import('../GridContainer/GridContainer.mock.svelte')).default
}));

vi.mock('$lib/components/Grid', async () => ({
    Grid: (await import('../Grid/Grid.mock.svelte')).default
}));

vi.mock('$lib/components/GridItem', async () => ({
    GridItem: (await import('../GridItem/GridItem.mock.svelte')).default
}));

vi.mock('$lib/components/SampleImageGridItem/SampleImageGridItem.svelte', async () => ({
    default: (await import('./SampleImageGridItemStub.test.svelte')).default
}));

vi.mock(
    '$lib/components/BulkClassificationPanel/BulkClassificationPanelContainer.svelte',
    async () => ({
        default: (await import('../SampleImageGridItem/Empty.mock.svelte')).default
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
});
