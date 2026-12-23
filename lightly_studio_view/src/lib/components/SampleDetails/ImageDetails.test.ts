import { fireEvent, render, screen } from '@testing-library/svelte';
import { createRawSnippet } from 'svelte';
import { get } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { onNavigate } from '$app/navigation';
import type { SlotRegistry } from '#lib/extensions/index.ts';
import type { Collection } from '#lib/services/types.ts';
import { registry } from '#lib/extensions/registry.ts';
import FakeHeaderActionsItem from '#lib/extensions/ExtensionSlot/FakeHeaderActionsItem.test.svelte';
import FakeSlotItem from '#lib/extensions/ExtensionSlot/FakeSlotItem.test.svelte';
import FakeSlotWrapper, {
    resetFakeSlotWrapper,
    setFakeSlotWrapper
} from '#lib/extensions/ExtensionSlot/FakeSlotWrapper.test.svelte';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';
import { useEditLock } from '#lib/hooks/useEditLock/useEditLock.ts';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import ImageDetails from './ImageDetails.svelte';

const { gotoMock } = vi.hoisted(() => ({ gotoMock: vi.fn() }));

// The annotations cache needs a QueryClient, and the test has no provider.
vi.mock('@tanstack/svelte-query', async (importOriginal) => {
    const original = await importOriginal<typeof import('@tanstack/svelte-query')>();
    return { ...original, useQueryClient: () => new original.QueryClient() };
});
vi.mock('#lib/extensions/registry.ts', () => ({ registry: {} as SlotRegistry }));
vi.mock('$app/navigation', () => ({ goto: gotoMock, onNavigate: vi.fn(), preloadData: vi.fn() }));
vi.mock('$app/state', () => ({
    page: {
        params: {
            dataset_id: 'dataset-1',
            collection_type: 'images',
            collection_id: 'collection-1',
            sampleId: 'sample-1'
        }
    }
}));
vi.mock('./SampleDetailsPanel.svelte', async () => ({
    default: (await import('./ImageDetailsPanelStub.test.svelte')).default
}));
vi.mock('#lib/hooks/useImage/useImage.ts', () => ({
    useImage: () => ({
        image: { data: { sample: { sample_id: 'sample-1' }, width: 1, height: 1 } },
        refetch: vi.fn()
    })
}));
vi.mock('#lib/hooks/useAdjacentImages/useAdjacentImages.ts', () => ({
    useAdjacentImages: () => ({
        query: { data: { previous_sample_id: 'sample-0', next_sample_id: 'sample-2' } }
    })
}));
vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', () => ({
    useAnnotationLabelContext: () => ({ context: { isDrawing: false } })
}));

const defaultProps = {
    sampleId: 'sample-1',
    collection: { collection_id: 'collection-1' } as Collection,
    children: createRawSnippet(() => ({ render: () => '<div></div>' }))
};

describe('ImageDetails extension slots', () => {
    beforeEach(() => {
        delete registry['sample.details.breadcrumb'];
        delete registry['sample.details.navigation'];
        delete registry['sample.details.side-panel'];
        delete registry['sample.details.notice'];
        delete registry['sample.details.header-actions'];
        resetFakeSlotWrapper();
        gotoMock.mockReset();
    });

    it('renders the breadcrumb and both arrows when nothing is registered', () => {
        render(ImageDetails, { props: defaultProps });

        expect(screen.getByTestId('sample-details-breadcrumb')).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Previous sample' })).toBeInTheDocument();
        expect(screen.getByRole('button', { name: 'Next sample' })).toBeInTheDocument();
    });

    it('lets a registered breadcrumb component replace the breadcrumb', () => {
        registry['sample.details.breadcrumb'] = FakeSlotWrapper;
        setFakeSlotWrapper({ rendersFallback: false });
        render(ImageDetails, { props: defaultProps });

        expect(screen.getByTestId('fake-slot-wrapper')).toHaveTextContent('sample-1');
        expect(screen.queryByTestId('sample-details-breadcrumb')).not.toBeInTheDocument();
    });

    it('renders the components registered in the side panel slot', () => {
        registry['sample.details.side-panel'] = [FakeSlotItem];
        render(ImageDetails, { props: defaultProps });

        expect(screen.getByTestId('fake-slot-item')).toHaveTextContent('sample-1');
    });

    it('renders the components registered in the notice slot', () => {
        registry['sample.details.notice'] = [FakeSlotItem];
        render(ImageDetails, { props: defaultProps });

        expect(screen.getByTestId('fake-slot-item')).toHaveTextContent('sample-1');
    });

    it('mounts the notice again for another sample', async () => {
        registry['sample.details.notice'] = [FakeSlotItem];
        const { rerender } = render(ImageDetails, { props: defaultProps });
        const firstNotice = screen.getByTestId('fake-slot-item');

        await rerender({ ...defaultProps, sampleId: 'sample-2' });

        const secondNotice = screen.getByTestId('fake-slot-item');
        expect(secondNotice).toHaveTextContent('sample-2');
        expect(secondNotice).not.toBe(firstNotice);
    });

    it('renders the components registered in the header actions slot with the sample href', () => {
        registry['sample.details.header-actions'] = [FakeHeaderActionsItem];
        render(ImageDetails, { props: defaultProps });

        const item = screen.getByTestId('fake-header-actions-item');
        expect(item).toHaveTextContent('sample-1');
        expect(item).toHaveAttribute(
            'data-href',
            '/datasets/dataset-1/images/collection-1/images/x'
        );
    });

    it('sends previous and next to the hrefs of a registered navigation component', async () => {
        registry['sample.details.navigation'] = FakeSlotWrapper;
        setFakeSlotWrapper({ hrefs: { previousHref: null, nextHref: '/other-next' } });
        render(ImageDetails, { props: defaultProps });

        await fireEvent.click(screen.getByRole('button', { name: 'Next sample' }));

        expect(gotoMock).toHaveBeenCalledExactlyOnceWith('/other-next');
        expect(screen.getByTestId('fake-slot-wrapper')).toHaveAttribute(
            'data-target-href',
            '/datasets/dataset-1/images/collection-1/images/target-sample'
        );
        expect(screen.queryByRole('button', { name: 'Previous sample' })).not.toBeInTheDocument();
    });
});

describe('ImageDetails edit mode', () => {
    it('ends edit mode when a locked image is left for the grid', () => {
        const { setEditLock } = useEditLock();
        const { isEditingMode, setIsEditingMode } = useGlobalStorage();
        setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        setIsEditingMode(true);
        render(ImageDetails, { props: defaultProps });
        setEditLock('locked', TEST_EDIT_LOCK_HOLDER);

        const [endEditMode] = vi.mocked(onNavigate).mock.calls[0];
        endEditMode({
            from: { route: { id: '/images/[sampleId]' } },
            to: { route: { id: '/images' } }
        } as unknown as Parameters<typeof endEditMode>[0]);

        setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        expect(get(isEditingMode)).toBe(false);
    });
});
