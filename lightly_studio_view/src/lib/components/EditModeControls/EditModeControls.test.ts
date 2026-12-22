import { fireEvent, render, screen } from '@testing-library/svelte';
import { writable } from 'svelte/store';
import '@testing-library/jest-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import userEvent from '@testing-library/user-event';
import { useEditLock } from '#lib/hooks/useEditLock/useEditLock.ts';
import type { ReversibleAction } from '#lib/hooks/useReversibleActions.ts';
import EditModeControls from './EditModeControls.svelte';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';

vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn() } }));

const mocks = vi.hoisted(() => ({ undo: vi.fn(), redo: vi.fn() }));

const isEditingMode = writable(true);

const reversibleActions = writable<ReversibleAction[]>([]);
const redoableActions = writable<ReversibleAction[]>([]);

vi.mock('#lib/hooks/useGlobalStorage.ts', () => ({
    useGlobalStorage: () => ({
        isEditingMode,
        setIsEditingMode: vi.fn(),
        reversibleActions,
        redoableActions,
        undo: mocks.undo,
        redo: mocks.redo
    })
}));
vi.mock('#lib/hooks/usePostHog.ts', () => ({
    usePostHog: () => ({ trackEvent: vi.fn() })
}));

const createAction = (description: string): ReversibleAction => ({
    id: description,
    description,
    execute: vi.fn(),
    redo: vi.fn(),
    timestamp: new Date(),
    groupId: 'group-1'
});

describe('EditModeControls', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        isEditingMode.set(true);
        useEditLock().setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        mocks.undo.mockResolvedValue(undefined);
        mocks.redo.mockResolvedValue(undefined);
        reversibleActions.set([]);
        redoableActions.set([]);
    });

    it('disables Redo when nothing was undone', () => {
        render(EditModeControls, { props: { collectionId: 'c', testIdPrefix: 'test' } });

        const redoButton = screen.getByTestId('test-redo-button');
        expect(redoButton).toBeDisabled();
        expect(redoButton).toHaveAttribute('title', 'No action to redo');
    });

    it('titles Redo and Undo with the next action to run', () => {
        reversibleActions.set([createAction('Add annotation')]);
        redoableActions.set([createAction('Delete annotation')]);
        render(EditModeControls, { props: { collectionId: 'c', testIdPrefix: 'test' } });

        expect(screen.getByTestId('test-redo-button')).toHaveAttribute(
            'title',
            'Redo: Delete annotation'
        );
        expect(screen.getByTestId('test-reverse-action-button')).toHaveAttribute(
            'title',
            'Undo: Add annotation'
        );
    });

    it('calls redo when Redo is clicked', async () => {
        redoableActions.set([createAction('Delete annotation')]);
        render(EditModeControls, { props: { collectionId: 'c', testIdPrefix: 'test' } });

        await fireEvent.click(screen.getByTestId('test-redo-button'));

        expect(mocks.redo).toHaveBeenCalledOnce();
    });

    it('disables Undo and Redo while a redo runs', async () => {
        let finishRedo!: () => void;
        mocks.redo.mockReturnValue(new Promise<void>((resolve) => (finishRedo = resolve)));
        reversibleActions.set([createAction('Add annotation')]);
        redoableActions.set([createAction('Delete annotation')]);
        render(EditModeControls, { props: { collectionId: 'c', testIdPrefix: 'test' } });

        await fireEvent.click(screen.getByTestId('test-redo-button'));

        expect(screen.getByTestId('test-redo-button')).toBeDisabled();
        expect(screen.getByTestId('test-reverse-action-button')).toBeDisabled();
        finishRedo();
        await vi.waitFor(() => expect(screen.getByTestId('test-redo-button')).not.toBeDisabled());
    });

    it('shows the progress on Redo, not Undo, while a redo runs', async () => {
        let finishRedo!: () => void;
        mocks.redo.mockReturnValue(new Promise<void>((resolve) => (finishRedo = resolve)));
        reversibleActions.set([createAction('Add annotation')]);
        redoableActions.set([createAction('Delete annotation')]);
        render(EditModeControls, { props: { collectionId: 'c', testIdPrefix: 'test' } });

        await fireEvent.click(screen.getByTestId('test-redo-button'));

        expect(screen.getByTestId('test-redo-button')).toHaveAttribute('aria-busy', 'true');
        expect(screen.getByTestId('test-reverse-action-button')).toHaveAttribute(
            'aria-busy',
            'false'
        );
        finishRedo();
        await vi.waitFor(() =>
            expect(screen.getByTestId('test-redo-button')).toHaveAttribute('aria-busy', 'false')
        );
    });

    it('shows the progress on Undo, not Redo, while an undo runs', async () => {
        let finishUndo!: () => void;
        mocks.undo.mockReturnValue(new Promise<void>((resolve) => (finishUndo = resolve)));
        reversibleActions.set([createAction('Add annotation')]);
        redoableActions.set([createAction('Delete annotation')]);
        render(EditModeControls, { props: { collectionId: 'c', testIdPrefix: 'test' } });

        await fireEvent.click(screen.getByTestId('test-reverse-action-button'));

        expect(screen.getByTestId('test-reverse-action-button')).toHaveAttribute(
            'aria-busy',
            'true'
        );
        expect(screen.getByTestId('test-redo-button')).toHaveAttribute('aria-busy', 'false');
        finishUndo();
        await vi.waitFor(() =>
            expect(screen.getByTestId('test-reverse-action-button')).toHaveAttribute(
                'aria-busy',
                'false'
            )
        );
    });

    it('disables Edit annotations and shows the reason on focus while locked', async () => {
        isEditingMode.set(false);
        useEditLock().setEditLock('locked', TEST_EDIT_LOCK_HOLDER);
        const user = userEvent.setup();
        render(EditModeControls, { props: { collectionId: 'c', testIdPrefix: 'test' } });

        expect(screen.getByTestId('test-editing-mode-button')).toBeDisabled();
        await user.tab();
        expect(screen.getAllByRole('tooltip').map((tooltip) => tooltip.textContent)).toEqual([
            'Editing is locked for this sample'
        ]);
    });
});
