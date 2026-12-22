import { fireEvent, render } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import SampleDetailsNavigation from './SampleDetailsNavigation.svelte';

const { gotoMock, preloadDataMock, useAdjacentImagesMock, mockPage } = vi.hoisted(() => ({
    gotoMock: vi.fn(),
    preloadDataMock: vi.fn(),
    useAdjacentImagesMock: vi.fn<(getParams: () => { enabled?: boolean }) => object>(() => ({
        query: { data: { previous_sample_id: 'sample-2', next_sample_id: 'sample-4' } }
    })),
    mockPage: {
        params: {
            dataset_id: 'dataset-1',
            collection_type: 'images',
            collection_id: 'collection-1',
            sampleId: 'sample-3'
        }
    }
}));

vi.mock('$app/navigation', () => ({
    goto: gotoMock,
    preloadData: preloadDataMock
}));

vi.mock('$app/state', () => ({
    page: mockPage
}));

vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', () => ({
    useAnnotationLabelContext: () => ({
        context: { isDrawing: false }
    })
}));

vi.mock('#lib/hooks/useAdjacentImages/useAdjacentImages.ts', () => ({
    useAdjacentImages: useAdjacentImagesMock
}));

describe('SampleDetailsNavigation', () => {
    beforeEach(() => {
        gotoMock.mockReset();
    });

    it('navigates once when pressing ArrowRight', async () => {
        render(SampleDetailsNavigation);

        await fireEvent.keyDown(window, { key: 'ArrowRight' });

        expect(gotoMock).toHaveBeenCalledTimes(1);
        expect(gotoMock).toHaveBeenCalledWith(
            '/datasets/dataset-1/images/collection-1/images/sample-4'
        );
    });

    it('uses the given hrefs in place of the image grid order', async () => {
        const { queryByRole } = render(SampleDetailsNavigation, {
            props: { hrefs: { previousHref: '/other-previous', nextHref: null } }
        });

        await fireEvent.keyDown(window, { key: 'ArrowLeft' });

        expect(gotoMock).toHaveBeenCalledExactlyOnceWith('/other-previous');
        expect(queryByRole('button', { name: 'Next sample' })).not.toBeInTheDocument();
        // The grid order query does not run while hrefs replace it.
        expect(useAdjacentImagesMock.mock.lastCall?.[0]().enabled).toBe(false);
    });
});
