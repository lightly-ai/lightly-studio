import { fireEvent, render, screen } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import '@testing-library/jest-dom';
import { tick } from 'svelte';
import { writable, type Writable } from 'svelte/store';
import type { ImageView } from '#lib/api/lightly_studio_local/index.ts';
import type { ImagesInfiniteParams } from '#lib/hooks/useImagesInfinite/useImagesInfinite.ts';
import { IMAGE_TILE_FIELD_GRID } from '#lib/components/TileFieldsMenu/index.ts';
import { useTileFields } from '#lib/hooks/index.ts';
import { routeHelpers } from '#lib/routes.ts';
import { TILE_FIELD_FILENAME } from '#lib/utils/index.ts';
import { getImagePreviewOrder, ImagePreviewOrder } from '#lib/contexts/ImagePreviewOrder.ts';
import Images from './Images.svelte';

const COLLECTION_ID = 'col-1';

const mocks = vi.hoisted(() => ({
    goto: vi.fn(),
    samples: [] as unknown[],
    hasNextPage: false,
    fetchNextPage: vi.fn(),
    getCollectionVersion: vi.fn(),
    setfilteredSampleCount: vi.fn(),
    toggleSampleSelection: vi.fn(),
    setRangeSelectionForCollection: vi.fn(),
    selectedSampleIds: null as unknown as Writable<Set<string>>,
    filterParams: null as unknown as Writable<unknown>,
    updateFilterParams: vi.fn(),
    clearPlotSelectionForCollection: vi.fn(),
    savePosition: vi.fn(),
    openFirstSampleHandler: undefined as (() => void) | undefined,
    cleanupOnboarding: vi.fn(),
    dispatchOpeningSample: vi.fn(),
    imagesQueryParams: undefined as unknown,
    tagsSelected: null as unknown as Writable<Set<string>>,
    annotationLabelIds: null as unknown as Writable<string[]>
}));

vi.mock('$app/navigation', () => ({ goto: mocks.goto }));

vi.mock('#lib/contexts/ImagePreviewOrder.ts', async (importOriginal) => ({
    ...(await importOriginal<typeof import('#lib/contexts/ImagePreviewOrder.ts')>()),
    getImagePreviewOrder: vi.fn()
}));

vi.mock('$app/state', () => ({
    page: { params: { dataset_id: 'ds-1', collection_type: 'image' } }
}));

vi.mock('#lib/hooks/index.ts', async (importOriginal) => {
    const { writable } = await import('svelte/store');
    return {
        ...(await importOriginal<typeof import('#lib/hooks/index.ts')>()),
        useAnnotationCollectionsFilter: () => ({
            selectedCollectionIds: writable<string[]>([]),
            allSourcesHidden: writable(false)
        }),
        useUnannotatedSamplesFilter: () => ({ includeUnannotatedSamples: writable(false) }),
        useOnboarding: () => ({
            registerOpenFirstSampleHandler: (handler: () => void) => {
                mocks.openFirstSampleHandler = handler;
                return mocks.cleanupOnboarding;
            },
            dispatchOpeningSample: mocks.dispatchOpeningSample
        })
    };
});

vi.mock('#lib/hooks/useDimensions/useDimensions.ts', async () => {
    const { writable } = await import('svelte/store');
    return { useDimensions: () => ({ dimensionsValues: writable(null) }) };
});

vi.mock('#lib/hooks/useGlobalStorage.ts', async () => {
    const { writable } = await import('svelte/store');
    mocks.selectedSampleIds = writable(new Set<string>());
    return {
        useGlobalStorage: () => ({
            getCollectionVersion: mocks.getCollectionVersion,
            setfilteredSampleCount: mocks.setfilteredSampleCount,
            getSelectedSampleIds: () => mocks.selectedSampleIds,
            setRangeSelectionForCollection: mocks.setRangeSelectionForCollection,
            toggleSampleSelection: mocks.toggleSampleSelection,
            sampleSize: writable({ width: 4, height: 4 })
        })
    };
});

vi.mock('#lib/hooks/useMetadataFilters/useMetadataFilters.ts', async () => {
    const { writable } = await import('svelte/store');
    return {
        useMetadataFilters: () => ({
            metadataValues: writable({}),
            categoricalMetadataValues: writable({})
        }),
        createMetadataFilters: () => []
    };
});

vi.mock('#lib/hooks/useSettings.ts', async () => {
    const { writable } = await import('svelte/store');
    return {
        useSettings: () => ({ gridViewSampleRenderingStore: writable('contain') })
    };
});

vi.mock('#lib/hooks/useAnnotationsFilter/useAnnotationsFilter.ts', async () => {
    const { writable } = await import('svelte/store');
    mocks.annotationLabelIds = writable<string[]>([]);
    return {
        useSelectedAnnotationsFilter: () => ({
            selectedAnnotationFilterIdsArray: mocks.annotationLabelIds
        })
    };
});

vi.mock('#lib/hooks/useTags/useTags.ts', async () => {
    const { writable } = await import('svelte/store');
    mocks.tagsSelected = writable(new Set<string>());
    return { useTags: () => ({ tagsSelected: mocks.tagsSelected }) };
});

vi.mock('#lib/hooks/useImagesInfinite/useImagesInfinite.ts', () => ({
    useImagesInfinite: (getParams: () => unknown) => ({
        queryParams: (mocks.imagesQueryParams = getParams()),
        samples: {
            data: { pages: [{ data: mocks.samples, total_count: mocks.samples.length }] },
            isSuccess: true,
            isPending: false,
            isError: false,
            hasNextPage: mocks.hasNextPage,
            isFetchingNextPage: false,
            fetchNextPage: mocks.fetchNextPage
        }
    })
}));

vi.mock('#lib/hooks/useScrollRestoration/useScrollRestoration.ts', () => ({
    useScrollRestoration: () => ({
        initialize: vi.fn(),
        savePosition: mocks.savePosition,
        getRestoredPosition: () => 120
    })
}));

vi.mock('#lib/hooks/useImageFilters/useImageFilters.ts', async () => {
    const { writable } = await import('svelte/store');
    mocks.filterParams = writable({});
    return {
        useImageFilters: () => ({
            filterParams: mocks.filterParams,
            updateFilterParams: mocks.updateFilterParams,
            imageQueryExpression: writable(null),
            imageSortBy: writable(null)
        })
    };
});

vi.mock('#lib/hooks/useEmbeddingFilter/useEmbeddingPlotSelection.ts', async (importOriginal) => ({
    ...(await importOriginal<
        typeof import('#lib/hooks/useEmbeddingFilter/useEmbeddingPlotSelection.ts')
    >()),
    clearPlotSelectionForCollection: mocks.clearPlotSelectionForCollection
}));

vi.mock('#lib/components/GridContainer/index.ts', async () => {
    const { default: GridContainer } = await import('./ImagesGridContainerMock.test.svelte');
    return { GridContainer };
});

vi.mock('#lib/components/Grid/index.ts', async () => {
    const { default: Grid } = await import('./ImagesGridMock.test.svelte');
    return { Grid };
});

vi.mock('#lib/components/SampleImageGridItem/SampleImageGridItem.svelte', async () => ({
    default: (await import('./SampleImageGridItemStub.test.svelte')).default
}));

vi.mock(
    '#lib/components/BulkClassificationPanel/BulkClassificationPanelContainer.svelte',
    async () => ({
        default: (await import('../SampleImageGridItem/EmptyMock.test.svelte')).default
    })
);

function buildSample(sampleId: string): ImageView {
    return { sample_id: sampleId, file_name: `${sampleId}.jpg` } as ImageView;
}

function renderImages() {
    return render(Images, {
        props: {
            collection_id: COLLECTION_ID,
            sampleWidth: 4,
            textEmbedding: writable(undefined)
        }
    });
}

async function renderReadyImages() {
    const result = renderImages();
    await screen.findByTestId('images-grid');
    return result;
}

function sampleRoute(sampleId: string): string {
    return routeHelpers.toSample({
        sampleId,
        datasetId: 'ds-1',
        collectionType: 'image',
        collectionId: COLLECTION_ID
    });
}

describe('Images', () => {
    beforeEach(() => {
        vi.resetAllMocks();
        mocks.samples = [buildSample('s1'), buildSample('s2'), buildSample('s3')];
        mocks.hasNextPage = false;
        mocks.openFirstSampleHandler = undefined;
        mocks.getCollectionVersion.mockResolvedValue('v1');
        mocks.selectedSampleIds.set(new Set());
        mocks.filterParams.set({});
        mocks.imagesQueryParams = undefined;
        mocks.tagsSelected.set(new Set());
        mocks.annotationLabelIds.set([]);
        useTileFields().tileFields.set({});
    });

    it('renders one tile for each image and reports the image count', async () => {
        await renderReadyImages();

        const tiles = screen.getAllByTestId('sample-grid-item');
        expect(tiles).toHaveLength(3);
        expect(tiles[0]).toHaveAccessibleName('View image: s1.jpg');
        expect(mocks.setfilteredSampleCount).toHaveBeenCalledWith(3);
    });

    it('resets the grid scroll key when a sampling preview starts and ends', async () => {
        const order = new ImagePreviewOrder();
        vi.mocked(getImagePreviewOrder).mockReturnValueOnce(order);
        await renderReadyImages();
        const grid = screen.getByTestId('images-grid');
        const originalKey = grid.getAttribute('data-scroll-reset-key');
        expect(grid).toHaveAttribute('data-initial-scroll-position', '120');

        order.preview.set({ collectionId: COLLECTION_ID, ids: ['s1'] });
        await tick();
        expect(grid.getAttribute('data-scroll-reset-key')).not.toBe(originalKey);
        expect(grid).toHaveAttribute('data-initial-scroll-position', '0');

        order.preview.set(undefined);
        await tick();
        expect(grid).toHaveAttribute('data-scroll-reset-key', originalKey);
        expect(grid).toHaveAttribute('data-initial-scroll-position', '120');
    });

    it('resets the grid scroll key when a named filter changes', async () => {
        await renderReadyImages();
        const grid = screen.getByTestId('images-grid');
        const originalKey = grid.getAttribute('data-scroll-reset-key');

        mocks.filterParams.set({
            mode: 'normal',
            filters: { named_filters: { parity: ['even'] } }
        });
        await tick();
        expect(grid.getAttribute('data-scroll-reset-key')).not.toBe(originalKey);

        mocks.filterParams.set({ mode: 'normal', filters: {} });
        await tick();
        expect(grid).toHaveAttribute('data-scroll-reset-key', originalKey);
    });

    it('shows each image in the stored fit and size', async () => {
        await renderReadyImages();

        const [firstTile] = screen.getAllByTestId('mock-sample-image-grid-item');
        expect(firstTile).toHaveAttribute('data-object-fit', 'contain');
        expect(firstTile).toHaveAttribute('data-size', '200x150');
    });

    it('passes the classifications to each tile until the user picks fields', async () => {
        await renderReadyImages();

        const [firstTile] = screen.getAllByTestId('mock-sample-image-grid-item');
        expect(firstTile).toHaveAttribute('data-tile-fields', 'classifications');
    });

    it('passes the fields picked for the collection to each tile', async () => {
        useTileFields().tileFields.set({ [COLLECTION_ID]: ['tags', 'classes'] });

        await renderReadyImages();

        const [firstTile] = screen.getAllByTestId('mock-sample-image-grid-item');
        expect(firstTile).toHaveAttribute('data-tile-fields', 'tags,classes');
    });

    it('shows the filename on the tiles only while the filename field is ticked', async () => {
        await renderReadyImages();
        expect(screen.getAllByTestId('mock-sample-image-grid-item')[0]).not.toHaveAttribute(
            'data-display-text'
        );

        useTileFields().toggleTileField(
            COLLECTION_ID,
            TILE_FIELD_FILENAME,
            IMAGE_TILE_FIELD_GRID.defaultFieldIds
        );
        await tick();

        expect(screen.getAllByTestId('mock-sample-image-grid-item')[0]).toHaveAttribute(
            'data-display-text',
            's1.jpg'
        );
    });

    it('lays out the grid with the stored column count and scroll position', async () => {
        await renderReadyImages();

        const grid = screen.getByTestId('images-grid');
        expect(grid).toHaveAttribute('data-column-count', '4');
        expect(grid).toHaveAttribute('data-initial-scroll-position', '120');
        expect(grid.getAttribute('data-scroll-reset-key')).toContain('[]');
    });

    it('requests the images of the collection without a sort order when none is set', () => {
        renderImages();

        expect(mocks.imagesQueryParams).toMatchObject({
            collection_id: COLLECTION_ID,
            query_expr: undefined,
            sort_by: undefined
        });
    });

    it('opens the image on Enter and on double-click', async () => {
        await renderReadyImages();
        const [firstTile, secondTile] = screen.getAllByTestId('sample-grid-item');

        await fireEvent.keyDown(firstTile, { key: 'Enter' });
        await fireEvent.dblClick(secondTile);

        expect(mocks.goto).toHaveBeenNthCalledWith(1, sampleRoute('s1'));
        expect(mocks.goto).toHaveBeenNthCalledWith(2, sampleRoute('s2'));
        expect(mocks.dispatchOpeningSample).toHaveBeenCalledWith(COLLECTION_ID);
        expect(mocks.toggleSampleSelection).not.toHaveBeenCalled();
    });

    it('selects the image on click and on Space', async () => {
        await renderReadyImages();
        const [firstTile, secondTile] = screen.getAllByTestId('sample-grid-item');

        await fireEvent.click(firstTile);
        await fireEvent.keyDown(secondTile, { key: ' ' });

        expect(mocks.toggleSampleSelection).toHaveBeenNthCalledWith(1, 's1', COLLECTION_ID);
        expect(mocks.toggleSampleSelection).toHaveBeenNthCalledWith(2, 's2', COLLECTION_ID);
        expect(mocks.goto).not.toHaveBeenCalled();
    });

    it('selects the range from the last selected image on shift-click', async () => {
        await renderReadyImages();
        const tiles = screen.getAllByTestId('sample-grid-item');

        await fireEvent.click(tiles[0]);
        mocks.selectedSampleIds.set(new Set(['s1']));
        await fireEvent.click(tiles[2], { shiftKey: true });

        expect(mocks.toggleSampleSelection.mock.calls).toEqual([
            ['s1', COLLECTION_ID],
            ['s2', COLLECTION_ID],
            ['s3', COLLECTION_ID]
        ]);
    });

    it('opens the first image from the onboarding and unregisters on unmount', () => {
        const { unmount } = renderImages();

        mocks.openFirstSampleHandler?.();
        unmount();

        expect(mocks.goto).toHaveBeenCalledWith(sampleRoute('s1'));
        expect(mocks.cleanupOnboarding).toHaveBeenCalledOnce();
    });

    it('does not open an image from the onboarding when the grid is empty', () => {
        mocks.samples = [];
        renderImages();

        mocks.openFirstSampleHandler?.();

        expect(mocks.goto).not.toHaveBeenCalled();
    });

    it('sends the local filters to the global filters', () => {
        mocks.tagsSelected.set(new Set(['tag-1']));
        mocks.annotationLabelIds.set(['label-1']);

        renderImages();

        expect(mocks.updateFilterParams).toHaveBeenCalledWith(
            expect.objectContaining({
                collection_id: COLLECTION_ID,
                mode: 'normal',
                filters: expect.objectContaining({
                    tag_ids: ['tag-1'],
                    annotation_label_ids: ['label-1']
                })
            })
        );
    });

    it('clears the plot selection of the previous collection', () => {
        mocks.filterParams.set({ collection_id: 'other-col', mode: 'normal', filters: {} });

        renderImages();

        expect(mocks.clearPlotSelectionForCollection).toHaveBeenCalledWith(
            'other-col',
            mocks.setRangeSelectionForCollection
        );
    });

    it('does not send the filters again when the global filters match them', async () => {
        mocks.updateFilterParams.mockImplementation((params: ImagesInfiniteParams) =>
            mocks.filterParams.set(params)
        );

        renderImages();
        await tick();

        expect(mocks.updateFilterParams).toHaveBeenCalledOnce();
    });

    it('saves the scroll position for the current filters', async () => {
        await renderReadyImages();

        await fireEvent.scroll(screen.getByTestId('images-grid'), { target: { scrollTop: 120 } });

        expect(mocks.savePosition).toHaveBeenCalledWith(120, expect.any(String));
    });

    it('loads the next page when there is one', async () => {
        mocks.hasNextPage = true;
        await renderReadyImages();

        await fireEvent.click(screen.getByTestId('images-load-more'));

        expect(mocks.fetchNextPage).toHaveBeenCalledOnce();
    });

    it('shows the grid only after the collection version is loaded', async () => {
        let resolveVersion: (version: string) => void = () => {};
        mocks.getCollectionVersion.mockReturnValue(
            new Promise<string>((resolve) => (resolveVersion = resolve))
        );
        renderImages();

        expect(screen.queryByTestId('images-grid')).not.toBeInTheDocument();

        resolveVersion('v1');

        expect(await screen.findByTestId('images-grid-ready')).toHaveTextContent('3 images');
        expect(screen.getByTestId('images-grid')).toBeInTheDocument();
    });
});
