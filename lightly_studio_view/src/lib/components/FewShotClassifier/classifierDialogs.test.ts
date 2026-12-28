import { render, screen, waitFor } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { writable } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as appState from '$app/state';
import { useClassifiersMenu } from '#lib/hooks/useClassifiers/useClassifiersMenu.ts';
import { useCreateClassifiersPanel } from '#lib/hooks/useClassifiers/useCreateClassifiersPanel.ts';
import { useRefineClassifiersPanel } from '#lib/hooks/useClassifiers/useRefineClassifiersPanel.ts';
import ClassifiersMenu from './ClassifiersMenu.svelte';
import CreateClassifierDialog from './CreateClassifierDialog.svelte';
import RefineClassifierDialog from './RefineClassifierDialog.svelte';

vi.mock('@tanstack/svelte-query', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    useQueryClient: () => ({ invalidateQueries: vi.fn() })
}));

vi.mock('./ClassifierSamplesGrid.svelte', () => ({ default: () => {} }));

vi.mock('#lib/hooks/useClassifiers/useClassifiers.ts', () => ({
    useClassifiers: () => ({
        error: writable(null),
        classifiers: writable([]),
        classifiersSelected: writable(new Set()),
        isLoading: writable(false),
        clearClassifiersSelected: vi.fn()
    })
}));

const openMenu = () => useClassifiersMenu().openClassifiersMenu();
const openCreateDialog = () => useCreateClassifiersPanel().openCreateClassifiersPanel();
const openRefineDialog = () =>
    useRefineClassifiersPanel().openRefineClassifiersPanel('temp', 'id', 'name', ['positive']);

// bits-ui restores the body style in the animation frame after a dialog closes.
const waitForBodyStyleRestore = () => new Promise(requestAnimationFrame);

describe('classifier dialogs', () => {
    beforeEach(() => {
        vi.spyOn(appState, 'page', 'get').mockReturnValue({
            params: { collection_id: 'collection-1' }
        } as unknown as typeof appState.page);
    });

    afterEach(() => {
        useClassifiersMenu().closeClassifiersMenu();
        useCreateClassifiersPanel().closeCreateClassifiersPanel();
        useRefineClassifiersPanel().closeRefineClassifiersPanel();
        document.body.replaceChildren();
        document.body.removeAttribute('style');
    });

    it.each([
        { name: 'classifier menu', open: openMenu, component: ClassifiersMenu },
        { name: 'create dialog', open: openCreateDialog, component: CreateClassifierDialog },
        { name: 'refine dialog', open: openRefineDialog, component: RefineClassifierDialog }
    ])('does not lock the page while the $name is open', async ({ open, component }) => {
        open();
        render(component);
        await screen.findByRole('dialog');

        expect(document.body.style.pointerEvents).not.toBe('none');
    });

    it('keeps the page clickable after the classifier menu replaces the refine dialog', async () => {
        const onPageClick = vi.fn();
        const pageButton = document.body.appendChild(document.createElement('button'));
        pageButton.addEventListener('click', onPageClick);

        render(ClassifiersMenu);
        openRefineDialog();
        const refineDialog = render(RefineClassifierDialog);
        await screen.findByTestId('refine-dialog-cancel');
        refineDialog.unmount();
        useRefineClassifiersPanel().closeRefineClassifiersPanel();
        openMenu();
        await screen.findByText('Classifier');
        await userEvent.keyboard('{Escape}');

        await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
        await waitForBodyStyleRestore();

        // userEvent.click throws while the page has `pointer-events: none`.
        await userEvent.click(pageButton);
        expect(onPageClick).toHaveBeenCalled();
    });
});
