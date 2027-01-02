import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import type { ComponentProps } from 'svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { goto } from '$app/navigation';
import { page } from '$app/state';
import { getAdjacentSamples } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import AnnotationDetailsBreadcrumb from '#lib/components/AnnotationDetails/AnnotationDetailsBreadcrumb/AnnotationDetailsBreadcrumb.svelte';
import AnnotationDetailsNavigation from '#lib/components/AnnotationDetails/AnnotationDetailsNavigation/AnnotationDetailsNavigation.svelte';
import FrameDetailsBreadcrumb from '#lib/components/FrameDetailsBreadcrumb/FrameDetailsBreadcrumb.svelte';
import FrameDetailsNavigation from '#lib/components/FrameDetailsNavigation/FrameDetailsNavigation.svelte';
import SampleDetailsBreadcrumb from '#lib/components/SampleDetails/SampleDetailsBreadcrumb/SampleDetailsBreadcrumb.svelte';
import SampleDetailsNavigation from '#lib/components/SampleDetails/SampleDetailsNavigation/SampleDetailsNavigation.svelte';
import VideoDetailsBreadcrumb from '#lib/components/VideoDetailsBreadcrumb/VideoDetailsBreadcrumb.svelte';
import VideoDetailsNavigation from '#lib/components/VideoDetailsNavigation/VideoDetailsNavigation.svelte';

vi.mock('$app/state', () => import('#lib/testing/mockPage.test.svelte'));
vi.mock('$app/navigation', () => ({ goto: vi.fn(), preloadData: vi.fn() }));
vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', () => ({
    useAnnotationLabelContext: () => ({ context: { isDrawing: false } })
}));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    getAdjacentSamples: vi.fn()
}));

const TOTAL_COUNT = 9;

// The ID of a sample is its position.
const openSample = (position: number) => {
    const id = String(position);
    page.params = {
        dataset_id: 'dataset-1',
        collection_type: 'image',
        collection_id: 'collection-1',
        sampleId: id,
        sample_id: id,
        annotationId: id
    };
    return {
        sampleId: id,
        collectionId: 'collection-1',
        collectionDatasetId: 'dataset-1',
        datasetId: 'dataset-1',
        collectionType: 'image',
        rootCollection: { collection_id: 'collection-1', name: 'Root' }
    };
};

const renderAt = (component: unknown, position: number) =>
    render(QueryHarness, {
        component: component as ComponentProps<typeof QueryHarness>['component'],
        childProps: openSample(position)
    });

describe('neighbours of the open sample', () => {
    beforeEach(() => {
        vi.mocked(goto).mockReset();
        vi.mocked(getAdjacentSamples).mockImplementation((async ({ path }) => {
            const position = Number(path.sample_id);
            return {
                data: {
                    previous_sample_id: `id-${position - 1}`,
                    next_sample_id: `id-${position + 1}`,
                    current_sample_position: position,
                    total_count: TOTAL_COUNT
                }
            };
        }) as typeof getAdjacentSamples);
    });

    it.each([
        ['annotation', AnnotationDetailsBreadcrumb],
        ['frame', FrameDetailsBreadcrumb],
        ['image', SampleDetailsBreadcrumb],
        ['video', VideoDetailsBreadcrumb]
    ])('updates the position in the %s breadcrumb in place', async (_name, breadcrumb) => {
        const { rerender } = renderAt(breadcrumb, 2);
        await screen.findByText(/ 2 of 9/);

        await rerender({ childProps: openSample(5) });

        await screen.findByText(/ 5 of 9/);
    });

    it('requests no grid order while the image navigation has its own hrefs', async () => {
        const { rerender } = render(QueryHarness, {
            component: SampleDetailsNavigation as ComponentProps<typeof QueryHarness>['component'],
            childProps: { ...openSample(2), hrefs: { previousHref: null, nextHref: '/next' } }
        });
        await screen.findByRole('button', { name: 'Next sample' });
        expect(getAdjacentSamples).not.toHaveBeenCalled();

        await rerender({ childProps: { ...openSample(2), hrefs: undefined } });

        await waitFor(() => expect(getAdjacentSamples).toHaveBeenCalledOnce());
    });

    it.each([
        ['annotation', AnnotationDetailsNavigation],
        ['frame', FrameDetailsNavigation],
        ['image', SampleDetailsNavigation],
        ['video', VideoDetailsNavigation]
    ])('steps from the new sample in the %s navigation', async (_name, navigation) => {
        const { rerender } = renderAt(navigation, 2);
        await screen.findByRole('button', { name: 'Next sample' });

        await rerender({ childProps: openSample(5) });
        await waitFor(async () => {
            await fireEvent.keyDown(window, { key: 'ArrowRight' });
            expect(vi.mocked(goto).mock.lastCall?.[0]).toContain('id-6');
        });
        await fireEvent.keyDown(window, { key: 'ArrowLeft' });

        expect(vi.mocked(goto).mock.lastCall?.[0]).toContain('id-4');
        expect(JSON.stringify(vi.mocked(goto).mock.calls)).not.toContain('id-3');
    });
});
