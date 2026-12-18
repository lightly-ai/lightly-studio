import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { createRawSnippet } from 'svelte';
import { get, writable } from 'svelte/store';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { useGlobalStorage } from '#lib/hooks/index.ts';
import AnnotationDetailsPanel from './AnnotationDetailsPanel.svelte';

const mocks = vi.hoisted(() => ({
    isEditingMode: { current: undefined as unknown },
    deleteAnnotation: vi.fn(),
    gotoNextAnnotation: vi.fn()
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
vi.mock('#lib/hooks/useDeleteAnnotation/useDeleteAnnotation.ts', () => ({
    useDeleteAnnotation: () => ({ deleteAnnotation: mocks.deleteAnnotation })
}));
vi.mock('#lib/hooks/useAnnotationDeleteNavigation/useAnnotationDeleteNavigation.ts', () => ({
    useAnnotationDeleteNavigation: () => ({ gotoNextAnnotation: mocks.gotoNextAnnotation })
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

const renderPanel = () =>
    render(AnnotationDetailsPanel, {
        props: {
            annotation,
            onUpdate: vi.fn(),
            collectionId: 'collection',
            children: createRawSnippet(() => ({ render: () => '<div></div>' }))
        }
    });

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
        expect(mocks.deleteAnnotation).toHaveBeenCalledWith('annotation', 'polygon', undefined, {
            trigger: 'keyboard'
        });
        await waitFor(() => expect(isConfirmationOpen()).toBe(false));
    });

    it('reports the button as the trigger when the button opened the confirmation', async () => {
        renderPanel();

        await fireEvent.click(screen.getByTestId('delete-annotation-trigger'));
        await fireEvent.click(await screen.findByTestId('confirm-delete-annotation'));

        await waitFor(() => expect(mocks.deleteAnnotation).toHaveBeenCalledTimes(1));
        expect(mocks.deleteAnnotation).toHaveBeenCalledWith('annotation', 'polygon', undefined, {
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
