import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { page } from '$app/state';
import type { AnnotationView, ImageView } from '#lib/api/lightly_studio_local/index.ts';
import { deleteAnnotation, readImage } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import { useGlobalStorage } from '#lib/hooks/index.ts';
import { APP_ROUTES } from '#lib/routes.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import Page from './+page.svelte';

const mocks = vi.hoisted(() => ({
    goto: vi.fn(),
    trackEvent: vi.fn(),
    previousRouteId: null as string | null
}));

vi.mock('$app/state', () => import('#lib/testing/mockPage.test.svelte'));
vi.mock('$app/navigation', async () => {
    const { onMount } = await import('svelte');
    return {
        goto: mocks.goto,
        onNavigate: vi.fn(),
        preloadData: vi.fn(),
        // The app also runs the callback when the page mounts.
        afterNavigate: (callback: (navigation: unknown) => void) =>
            onMount(() =>
                callback({
                    from: mocks.previousRouteId && { route: { id: mocks.previousRouteId } }
                })
            )
    };
});
vi.mock('#lib/hooks/usePostHog.ts', () => ({
    usePostHog: () => ({ trackEvent: mocks.trackEvent })
}));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    readImage: vi.fn(),
    deleteAnnotation: vi.fn(),
    readAnnotationLabels: vi.fn(async () => ({
        data: [{ annotation_label_id: 'label-cat', annotation_label_name: 'cat' }]
    })),
    readAnnotationCollections: vi.fn(async () => ({
        data: [{ collection_id: 'source-1', name: 'Ground truth' }]
    })),
    readCollectionHierarchy: vi.fn(async () => ({ data: [] })),
    getAdjacentSamples: vi.fn(async () => ({
        data: {
            previous_sample_id: null,
            sample_id: 'image-1',
            next_sample_id: 'image-2',
            current_sample_position: 1,
            total_count: 2
        }
    })),
    getGroupComponentsByGroupId: vi.fn(async () => ({
        data: ['image-1', 'image-2'].map((sampleId, index) => ({
            collection: { group_component_name: `camera ${index + 1}` },
            details: { type: 'image', sample_id: sampleId }
        }))
    }))
}));

// jsdom has no SVGAnimatedRect, which the d3 zoom of the image reads.
Object.defineProperty(SVGSVGElement.prototype, 'viewBox', {
    value: { baseVal: { x: 0, y: 0, width: 1920, height: 80 } },
    configurable: true
});

const annotation: AnnotationView = {
    sample_id: 'annotation-1',
    parent_sample_id: 'image-1',
    annotation_collection_id: 'source-1',
    annotation_type: 'object_detection',
    annotation_label: { annotation_label_name: 'cat' },
    object_detection_details: { x: 0, y: 0, width: 10, height: 10 },
    created_at: new Date('2026-01-01')
};
const image: ImageView = {
    sample_id: 'image-1',
    file_name: 'street.png',
    file_path_abs: '/data/street.png',
    width: 1920,
    height: 80,
    annotations: [annotation],
    sample: {
        sample_id: 'image-1',
        created_at: new Date('2026-01-01'),
        updated_at: new Date('2026-01-01'),
        tags: [],
        captions: []
    },
    tags: [],
    metadata_dict: { data: { weather: 'rain' } }
};

const openPage = async (collectionType = 'image', search = '') => {
    page.params = {
        dataset_id: 'dataset-1',
        collection_type: collectionType,
        collection_id: 'collection-1',
        sampleId: 'image-1'
    };
    page.url = new URL(`http://localhost/images/image-1${search}`) as typeof page.url;
    render(QueryHarness, { component: Page as never });
    await screen.findByTestId('sample-metadata-filename');
};

describe('image details page', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mocks.previousRouteId = null;
        const globalStorage = useGlobalStorage();
        globalStorage.setIsEditingMode(false);
        page.data = {
            collection: { collection_id: 'collection-1', name: 'Streets' },
            globalStorage
        } as unknown as typeof page.data;
        vi.mocked(readImage).mockImplementation((async () => ({ data: image })) as never);
    });

    it('loads the image and shows its position, details and metadata', async () => {
        await openPage();

        expect(readImage).toHaveBeenCalledWith(
            expect.objectContaining({ path: { sample_id: 'image-1' } })
        );
        expect(await screen.findByText('Sample 1 of 2')).toBeInTheDocument();
        expect(screen.getByTestId('sample-metadata-filename')).toHaveTextContent('street.png');
        expect(screen.getByTestId('sample-metadata-filepath')).toHaveTextContent(
            '/data/street.png'
        );
        expect(screen.getByTestId('sample-metadata-width')).toHaveTextContent('1,920px');
        expect(screen.getByTestId('sample-metadata-height')).toHaveTextContent('80px');
        expect(screen.getByTestId('sample-metadata-metadata_weather')).toHaveTextContent('rain');
        expect(screen.queryByText('camera 1')).not.toBeInTheDocument();
    });

    it('shows the components of the group next to a group sample', async () => {
        await openPage('group', '?group_id=group-1');

        await fireEvent.click(await screen.findByText('camera 2'));

        expect(mocks.goto).toHaveBeenCalledExactlyOnceWith(
            '/datasets/dataset-1/group/collection-1/images/image-2?group_id=group-1',
            { refreshAll: true }
        );
    });

    it('returns to the grid on Escape', async () => {
        await openPage();

        await fireEvent.keyDown(window, { key: 'Escape' });

        expect(mocks.goto).toHaveBeenCalledExactlyOnceWith(
            '/datasets/dataset-1/image/collection-1/images'
        );
    });

    it('reloads the image after an annotation is deleted', async () => {
        vi.mocked(deleteAnnotation).mockImplementation((async () => {
            vi.mocked(readImage).mockImplementation((async () => ({
                data: { ...image, annotations: [], metadata_dict: { data: { weather: 'snow' } } }
            })) as never);
            return { data: { status: 'deleted' } };
        }) as never);
        useGlobalStorage().setIsEditingMode(true);
        await openPage();
        await fireEvent.click(screen.getByRole('button', { name: 'Select cat annotation' }));

        await fireEvent.keyDown(window, { key: 'Delete' });

        await waitFor(() =>
            expect(
                screen.queryByRole('button', { name: 'Select cat annotation' })
            ).not.toBeInTheDocument()
        );
        expect(deleteAnnotation).toHaveBeenCalledOnce();
        // The row disappears without a reload, so check a value that only the reload returns.
        await waitFor(() =>
            expect(screen.getByTestId('sample-metadata-metadata_weather')).toHaveTextContent('snow')
        );
    });

    it.each([
        { from: 'the image grid', previousRouteId: APP_ROUTES.images, openedFrom: 'grid' },
        { from: 'its URL', previousRouteId: null, openedFrom: 'direct_url' }
    ])('tracks an image opened from $from', async ({ previousRouteId, openedFrom }) => {
        mocks.previousRouteId = previousRouteId;
        await openPage();

        expect(mocks.trackEvent).toHaveBeenCalledWith('sample_inspected', {
            collection_id: 'collection-1',
            sample_type: 'image',
            opened_from: openedFrom
        });
    });
});
