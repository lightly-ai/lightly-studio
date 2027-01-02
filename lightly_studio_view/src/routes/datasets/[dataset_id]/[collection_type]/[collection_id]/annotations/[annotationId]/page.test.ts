import { render, screen } from '@testing-library/svelte';
import { expect, it, vi } from 'vitest';
import { page } from '$app/state';
import { getAnnotationWithPayload } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import Page from './+page.svelte';

vi.mock('$app/state', () => import('#lib/testing/mockPage.test.svelte'));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    getAnnotationWithPayload: vi.fn(async ({ path }) => ({
        data: { parent_sample_type: 'image', annotation: { sample_id: path.sample_id } }
    }))
}));
vi.mock(
    '#lib/components/AnnotationDetails/ImageAnnotationDetails/ImageAnnotationDetails.svelte',
    async () => ({ default: (await import('./AnnotationDetailsProbe.test.svelte')).default })
);

it('shows the next annotation when the route changes in place', async () => {
    page.params = { collection_id: 'collection-1', annotationId: 'annotation-1' };
    render(QueryHarness, {
        component: Page as never,
        childProps: { data: { collection: { collection_id: 'collection-1' } } }
    });
    await screen.findByText('annotation-1');

    page.params = { collection_id: 'collection-1', annotationId: 'annotation-2' };

    await screen.findByText('annotation-2');
    expect(getAnnotationWithPayload).toHaveBeenCalledTimes(2);
});

it('closes without an error when the route changes in the same update', async () => {
    page.params = { collection_id: 'collection-1', annotationId: 'annotation-1' };
    const { unmount } = render(QueryHarness, {
        component: Page as never,
        childProps: { data: { collection: { collection_id: 'collection-1' } } }
    });
    await screen.findByText('annotation-1');

    page.params = { collection_id: 'collection-1', annotationId: 'annotation-2' };

    expect(unmount).not.toThrow();
});
