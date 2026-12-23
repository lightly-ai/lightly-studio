import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { createRawSnippet } from 'svelte';
import { get, writable } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { page } from '$app/state';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { getAdjacentSamples } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import type * as DeleteNavigation from '#lib/hooks/useAnnotationDeleteNavigation/useAnnotationDeleteNavigation.ts';
import { useGlobalStorage } from '#lib/hooks/index.ts';
import type { CardRequest, MaskEditStore } from '#lib/services/maskEditStore/index.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import AnnotationDetailsPanel from './AnnotationDetailsPanel.svelte';

const mocks = vi.hoisted(() => ({
    isEditingMode: { current: undefined as unknown },
    deleteAnnotation: vi.fn(),
    gotoNextAnnotation: vi.fn(),
    useDeleteNavigation: vi.fn(),
    maskEditStore: undefined as unknown
}));

vi.mock('$app/state', async () => {
    const { writable } = await import('svelte/store');
    mocks.isEditingMode.current = writable(true);
    return {
        page: {
            params: { dataset_id: 'dataset', collection_type: 'image' },
            data: { globalStorage: { isEditingMode: mocks.isEditingMode.current } }
        }
    };
});
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    getAdjacentSamples: vi.fn().mockResolvedValue({ data: {} })
}));
vi.mock('#lib/contexts/SampleDetailsToolbar.svelte.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    useSampleDetailsToolbarContext: () => ({ setStatus: vi.fn() })
}));
vi.mock('#lib/contexts/SampleDetailsAnnotation.svelte.ts', () => ({
    useAnnotationLabelContext: () => ({ setAnnotationId: vi.fn() })
}));
vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn(), success: vi.fn() } }));
vi.mock('#lib/hooks/useDeleteAnnotation/useDeleteAnnotation.ts', () => ({
    useDeleteAnnotation: () => ({ deleteAnnotation: mocks.deleteAnnotation })
}));
vi.mock('#lib/contexts/maskEditStore.ts', () => ({
    useMaskEditStore: () => mocks.maskEditStore
}));
vi.mock('#lib/hooks/useAnnotationDeleteNavigation/useAnnotationDeleteNavigation.ts', () => ({
    useAnnotationDeleteNavigation: mocks.useDeleteNavigation
}));
// These create TanStack queries or mutations, which need a query client.
vi.mock('../../SegmentTags/SegmentTags.svelte', async () => ({
    default: (await import('../SampleDetailsPanelStub.test.svelte')).default
}));
vi.mock('./AnnotationMetadata/AnnotationMetadata.svelte', async () => ({
    default: (await import('../SampleDetailsPanelStub.test.svelte')).default
}));

const annotation = {
    sample_id: 'annotation',
    annotation_type: 'polygon'
} as unknown as AnnotationView;

const panelProps = {
    annotation,
    onUpdate: vi.fn(),
    collectionId: 'collection',
    children: createRawSnippet(() => ({ render: () => '<div></div>' }))
};

const renderPanel = () => render(AnnotationDetailsPanel, { props: panelProps });

const useRealDeleteNavigation = async () => {
    const actual = await vi.importActual<typeof DeleteNavigation>(
        '#lib/hooks/useAnnotationDeleteNavigation/useAnnotationDeleteNavigation.ts'
    );
    mocks.useDeleteNavigation.mockImplementation(actual.useAnnotationDeleteNavigation);
};

const pressKey = (key: string, init: KeyboardEventInit = {}, target: Window | Element = window) =>
    fireEvent.keyDown(target, { key, ...init });

const isConfirmationOpen = () => screen.queryByTestId('confirm-delete-annotation') !== null;

const { isSampleDetailsSidePanelCollapsed } = useGlobalStorage();
const isSidePanelCollapsed = () => get(isSampleDetailsSidePanelCollapsed);

describe('AnnotationDetailsPanel Delete key', () => {
    beforeEach(() => {
        isSampleDetailsSidePanelCollapsed.set(true);
        mocks.deleteAnnotation.mockReset().mockResolvedValue(undefined);
        mocks.gotoNextAnnotation.mockReset();
        mocks.useDeleteNavigation.mockReturnValue({ gotoNextAnnotation: mocks.gotoNextAnnotation });
        page.params.annotationId = 'annotation';
        mocks.maskEditStore = undefined;
        (mocks.isEditingMode.current as ReturnType<typeof writable<boolean>>).set(true);
    });

    it.each(['Delete', 'Backspace'])(
        '%s opens the side panel and the confirmation without deleting',
        async (key) => {
            renderPanel();

            await pressKey(key);

            await waitFor(() => expect(isConfirmationOpen()).toBe(true));
            expect(isSidePanelCollapsed()).toBe(false);
            expect(mocks.deleteAnnotation).not.toHaveBeenCalled();
        }
    );

    it('deletes and goes to the next annotation on confirm', async () => {
        renderPanel();
        await pressKey('Delete');

        await fireEvent.click(await screen.findByTestId('confirm-delete-annotation'));

        await waitFor(() => expect(mocks.gotoNextAnnotation).toHaveBeenCalledTimes(1));
        expect(mocks.deleteAnnotation).toHaveBeenCalledWith('annotation', 'polygon', 'collection', {
            trigger: 'keyboard'
        });
        await waitFor(() => expect(isConfirmationOpen()).toBe(false));
    });

    it('stays on the annotation that is open when the delete ends', async () => {
        let finishDelete: () => void = () => {};
        mocks.deleteAnnotation.mockReturnValue(
            new Promise<void>((resolve) => (finishDelete = resolve))
        );
        const { rerender } = renderPanel();
        await pressKey('Delete');
        await fireEvent.click(await screen.findByTestId('confirm-delete-annotation'));

        page.params.annotationId = 'other';
        await rerender({ annotation: { ...annotation, sample_id: 'other' } });
        finishDelete();

        await waitFor(() => expect(toast.success).toHaveBeenCalledOnce());
        expect(mocks.gotoNextAnnotation).not.toHaveBeenCalled();
    });

    it('requests the neighbours of the annotation that it shows', async () => {
        await useRealDeleteNavigation();
        const { rerender } = render(QueryHarness, {
            component: AnnotationDetailsPanel as never,
            childProps: panelProps
        });

        await rerender({
            childProps: { ...panelProps, annotation: { ...annotation, sample_id: 'other' } }
        });

        await waitFor(() =>
            expect(getAdjacentSamples).toHaveBeenLastCalledWith(
                expect.objectContaining({ path: { sample_id: 'other' } })
            )
        );
    });

    it('sends the delete through the mask edit store', async () => {
        const queueRequests = vi.fn((requests: CardRequest<unknown>[]) =>
            requests.map(({ send }) => send())
        );
        mocks.maskEditStore = writable({ queueRequests } as unknown as MaskEditStore);
        renderPanel();

        await fireEvent.click(screen.getByTestId('delete-annotation-trigger'));
        await fireEvent.click(await screen.findByTestId('confirm-delete-annotation'));

        await waitFor(() => expect(mocks.gotoNextAnnotation).toHaveBeenCalledTimes(1));
        expect(queueRequests).toHaveBeenCalledExactlyOnceWith([
            { send: expect.any(Function), deletes: 'annotation' }
        ]);
        expect(mocks.deleteAnnotation).toHaveBeenCalledExactlyOnceWith(
            'annotation',
            'polygon',
            'collection',
            { trigger: 'button' }
        );
    });

    it('sends the delete to the collection of the action', async () => {
        const queued: CardRequest<unknown>[] = [];
        const queueRequests = vi.fn((requests: CardRequest<unknown>[]) => {
            queued.push(...requests);
            return [Promise.resolve()];
        });
        mocks.maskEditStore = writable({ queueRequests } as unknown as MaskEditStore);
        const { rerender } = renderPanel();
        await fireEvent.click(screen.getByTestId('delete-annotation-trigger'));
        await fireEvent.click(await screen.findByTestId('confirm-delete-annotation'));
        await waitFor(() => expect(queued).toHaveLength(1));

        await rerender({ collectionId: 'other' });
        await queued[0].send();

        expect(mocks.deleteAnnotation).toHaveBeenCalledWith('annotation', 'polygon', 'collection', {
            trigger: 'button'
        });
    });

    it('reports the button as the trigger when the button opened the confirmation', async () => {
        renderPanel();

        await fireEvent.click(screen.getByTestId('delete-annotation-trigger'));
        await fireEvent.click(await screen.findByTestId('confirm-delete-annotation'));

        await waitFor(() => expect(mocks.deleteAnnotation).toHaveBeenCalledTimes(1));
        expect(mocks.deleteAnnotation).toHaveBeenCalledWith('annotation', 'polygon', 'collection', {
            trigger: 'button'
        });
    });

    it('closes without deleting on cancel', async () => {
        renderPanel();
        await pressKey('Delete');

        await fireEvent.click(await screen.findByText('Cancel'));

        await waitFor(() => expect(isConfirmationOpen()).toBe(false));
        expect(mocks.deleteAnnotation).not.toHaveBeenCalled();
    });

    it('keeps the confirmation open when Delete is pressed on its button', async () => {
        renderPanel();
        await pressKey('Delete');
        const confirmButton = await screen.findByTestId('confirm-delete-annotation');
        confirmButton.focus();
        isSampleDetailsSidePanelCollapsed.set(true);

        await pressKey('Delete', {}, confirmButton);

        expect(isSidePanelCollapsed()).toBe(true);
        expect(mocks.deleteAnnotation).not.toHaveBeenCalled();
        expect(isConfirmationOpen()).toBe(true);
    });

    it.each([
        {
            name: 'not in edit mode',
            setup: () =>
                (mocks.isEditingMode.current as ReturnType<typeof writable<boolean>>).set(false)
        },
        {
            name: 'already prevented',
            setup: () =>
                window.addEventListener('keydown', (event) => event.preventDefault(), {
                    capture: true,
                    once: true
                }),
            init: { cancelable: true }
        },
        { name: 'repeated', init: { repeat: true } },
        { name: 'typed into an input', target: () => document.createElement('input') }
    ])('ignores Delete when $name', async ({ setup, init, target }) => {
        setup?.();
        renderPanel();
        const eventTarget = target?.();
        if (eventTarget) document.body.appendChild(eventTarget);

        await pressKey('Delete', init, eventTarget);

        expect(isSidePanelCollapsed()).toBe(true);
        expect(isConfirmationOpen()).toBe(false);
    });
});
