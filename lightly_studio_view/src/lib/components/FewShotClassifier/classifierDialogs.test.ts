import { fireEvent, render, screen } from '@testing-library/svelte';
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

// A dialog restores the body style in an animation frame after it closes.
const waitForBodyStyleRestore = () => new Promise((resolve) => setTimeout(resolve, 100));

describe('classifier dialogs', () => {
    beforeEach(() => {
        vi.spyOn(appState, 'page', 'get').mockReturnValue({
            params: { collection_id: 'collection-1' }
        } as unknown as typeof appState.page);
    });

    afterEach(() => {
        document.body.removeAttribute('style');
    });

    it('keeps the page clickable when the refine dialog replaces the create dialog', async () => {
        useCreateClassifiersPanel().openCreateClassifiersPanel();
        const createDialog = render(CreateClassifierDialog);
        await screen.findByTestId('classifier-dialog-cancel');

        createDialog.unmount();
        useCreateClassifiersPanel().closeCreateClassifiersPanel();
        useRefineClassifiersPanel().openRefineClassifiersPanel('temp', 'id', 'name', ['positive']);
        render(RefineClassifierDialog);
        await fireEvent.click(await screen.findByTestId('refine-dialog-cancel'));
        await waitForBodyStyleRestore();

        expect(document.body.style.pointerEvents).not.toBe('none');
    });

    it('keeps the page clickable when the create dialog replaces the classifier menu', async () => {
        useClassifiersMenu().openClassifiersMenu();
        const menu = render(ClassifiersMenu);
        await screen.findByRole('dialog');

        menu.unmount();
        useCreateClassifiersPanel().openCreateClassifiersPanel();
        render(CreateClassifierDialog);
        await fireEvent.click(await screen.findByTestId('classifier-dialog-cancel'));
        await waitForBodyStyleRestore();

        expect(document.body.style.pointerEvents).not.toBe('none');
    });
});
