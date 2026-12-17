import { describe, it, expect, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/svelte';
import { writable } from 'svelte/store';
import '@testing-library/jest-dom';
import { useEditLock } from '$lib/hooks/useEditLock/useEditLock';
import type { ReversibleAction } from '$lib/hooks/useReversibleActions';
import BreadcrumbHeaderActions from './BreadcrumbHeaderActions.svelte';
import type { useWorkflowFileContext } from '$lib/contexts/WorkflowFile.svelte';
import { TEST_EDIT_LOCK_HOLDER } from '$lib/hooks/useEditLock/testEditLockHolder';

const mocks = vi.hoisted(() => ({
    setIsEditingMode: vi.fn(),
    undo: vi.fn(),
    redo: vi.fn(),
    openOperatorsDialog: vi.fn(),
    openSettingsDialog: vi.fn(),
    trackEvent: vi.fn(),
    userRole: 'labeler' as string | undefined,
    workflow: undefined as
        | Partial<NonNullable<ReturnType<typeof useWorkflowFileContext>>>
        | undefined
}));

const isEditingMode = writable(false);
const reversibleActions = writable<ReversibleAction[]>([]);
const redoableActions = writable<ReversibleAction[]>([]);

vi.mock('$lib/hooks/useGlobalStorage', () => ({
    useGlobalStorage: () => ({
        isEditingMode,
        setIsEditingMode: mocks.setIsEditingMode,
        reversibleActions,
        redoableActions,
        undo: mocks.undo,
        redo: mocks.redo
    })
}));
vi.mock('$lib/hooks/useOperatorsDialog/useOperatorsDialog', () => ({
    useOperatorsDialog: () => ({ openOperatorsDialog: mocks.openOperatorsDialog })
}));
vi.mock('$lib/hooks/useSettingsDialog/useSettingsDialog', () => ({
    useSettingsDialog: () => ({ openSettingsDialog: mocks.openSettingsDialog })
}));
vi.mock('$lib/hooks/useSettings', () => ({
    useSettings: () => ({ settingsStore: writable({ key_toggle_edit_mode: 'e' }) })
}));
vi.mock('$lib/hooks/usePostHog', () => ({
    usePostHog: () => ({ trackEvent: mocks.trackEvent })
}));
vi.mock('$lib/hooks/useAuth/useAuth', () => ({
    default: () => ({ user: mocks.userRole ? { role: mocks.userRole } : undefined })
}));
vi.mock('$lib/contexts/WorkflowFile.svelte', () => ({
    useWorkflowFileContext: () => mocks.workflow
}));

const createAction = (id: string, description: string): ReversibleAction => ({
    id,
    description,
    execute: vi.fn(),
    redo: vi.fn(),
    timestamp: new Date(),
    groupId: 'group-1'
});

describe('BreadcrumbHeaderActions', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        useEditLock().setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        mocks.userRole = 'labeler';
        mocks.workflow = undefined;
        isEditingMode.set(false);
        reversibleActions.set([]);
        redoableActions.set([]);
    });

    it('turns edit mode on and tracks the event when Edit is clicked', async () => {
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.click(screen.getByTestId('breadcrumb-edit-button'));

        expect(mocks.setIsEditingMode).toHaveBeenCalledWith(true);
        expect(mocks.trackEvent).toHaveBeenCalledWith('edit_mode_started', {
            collection_id: 'collection-1',
            triggered_by: 'click'
        });
    });

    it('turns edit mode off when Finish Editing is clicked', async () => {
        isEditingMode.set(true);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.click(screen.getByTestId('breadcrumb-finish-editing-button'));

        expect(mocks.setIsEditingMode).toHaveBeenCalledWith(false);
        expect(mocks.trackEvent).not.toHaveBeenCalled();
    });

    it('runs the latest reversible action when Undo is clicked', async () => {
        isEditingMode.set(true);
        reversibleActions.set([
            {
                id: 'action-2',
                description: 'Delete annotation',
                execute: vi.fn(),
                timestamp: new Date(),
                groupId: 'group-1'
            },
            {
                id: 'action-1',
                description: 'Add annotation',
                execute: vi.fn(),
                timestamp: new Date(),
                groupId: 'group-1'
            }
        ]);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.click(screen.getByTestId('breadcrumb-undo-button'));

        expect(mocks.undo).toHaveBeenCalledOnce();
        expect(mocks.trackEvent).toHaveBeenCalledWith('edit_undo', {
            collection_id: 'collection-1',
            triggered_by: 'click'
        });
    });

    it('disables Undo when there is no reversible action', () => {
        isEditingMode.set(true);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        expect(screen.getByTestId('breadcrumb-undo-button')).toBeDisabled();
    });

    it('disables Undo while an undo runs', async () => {
        isEditingMode.set(true);
        reversibleActions.set([
            {
                id: 'action-1',
                description: 'Delete annotation',
                execute: vi.fn(),
                timestamp: new Date(),
                groupId: 'group-1'
            }
        ]);
        let finishUndo = () => {};
        mocks.undo.mockReturnValueOnce(new Promise<void>((resolve) => (finishUndo = resolve)));
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });
        const undoButton = screen.getByTestId('breadcrumb-undo-button');

        await fireEvent.click(undoButton);
        try {
            expect(undoButton).toBeDisabled();
        } finally {
            finishUndo();
        }
        await vi.waitFor(() => expect(undoButton).not.toBeDisabled());
    });

    it('toggles edit mode when the edit shortcut is pressed', async () => {
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.keyDown(window, { key: 'e' });

        expect(mocks.setIsEditingMode).toHaveBeenCalledWith(true);
        expect(mocks.trackEvent).toHaveBeenCalledWith('edit_mode_started', {
            collection_id: 'collection-1',
            triggered_by: 'keyboard_shortcut'
        });
    });

    it('runs undo when Ctrl+Z is pressed', async () => {
        reversibleActions.set([
            {
                id: 'action-1',
                description: 'Add annotation',
                execute: vi.fn(),
                timestamp: new Date(),
                groupId: 'group-1'
            }
        ]);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.keyDown(window, { key: 'z', ctrlKey: true });

        expect(mocks.undo).toHaveBeenCalledOnce();
        expect(mocks.redo).not.toHaveBeenCalled();
    });

    it('runs undo when Cmd+Z is pressed', async () => {
        reversibleActions.set([
            {
                id: 'action-1',
                description: 'Add annotation',
                execute: vi.fn(),
                timestamp: new Date(),
                groupId: 'group-1'
            }
        ]);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.keyDown(window, { key: 'Z', metaKey: true });

        expect(mocks.undo).toHaveBeenCalledOnce();
    });

    it('ignores shortcuts typed in an input element', async () => {
        reversibleActions.set([
            {
                id: 'action-1',
                description: 'Add annotation',
                execute: vi.fn(),
                timestamp: new Date(),
                groupId: 'group-1'
            }
        ]);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });
        const input = document.createElement('input');
        document.body.appendChild(input);

        await fireEvent.keyDown(input, { key: 'e' });
        await fireEvent.keyDown(input, { key: 'z', ctrlKey: true });

        expect(mocks.setIsEditingMode).not.toHaveBeenCalled();
        expect(mocks.undo).not.toHaveBeenCalled();
        input.remove();
    });

    it('hides Edit and Undo and ignores shortcuts for a user below labeler', async () => {
        mocks.userRole = 'viewer';
        reversibleActions.set([
            {
                id: 'action-1',
                description: 'Add annotation',
                execute: vi.fn(),
                timestamp: new Date(),
                groupId: 'group-1'
            }
        ]);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.keyDown(window, { key: 'e' });
        await fireEvent.keyDown(window, { key: 'z', ctrlKey: true });

        expect(screen.queryByTestId('breadcrumb-edit-button')).not.toBeInTheDocument();
        expect(screen.queryByTestId('breadcrumb-undo-button')).not.toBeInTheDocument();
        expect(mocks.setIsEditingMode).not.toHaveBeenCalled();
        expect(mocks.undo).not.toHaveBeenCalled();
    });

    it('runs the latest undone action when Redo is clicked', async () => {
        isEditingMode.set(true);
        redoableActions.set([createAction('action-1', 'Delete annotation')]);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.click(screen.getByTestId('breadcrumb-redo-button'));

        expect(mocks.redo).toHaveBeenCalledOnce();
        expect(mocks.trackEvent).toHaveBeenCalledWith('edit_redo', {
            collection_id: 'collection-1',
            triggered_by: 'click'
        });
    });

    it('disables Redo when there is no undone action', () => {
        isEditingMode.set(true);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        expect(screen.getByTestId('breadcrumb-redo-button')).toBeDisabled();
    });

    it('disables Undo and Redo while an undo runs', async () => {
        isEditingMode.set(true);
        let finishUndo!: () => void;
        mocks.undo.mockReturnValue(new Promise<void>((resolve) => (finishUndo = resolve)));
        reversibleActions.set([createAction('action-1', 'Add annotation')]);
        redoableActions.set([createAction('action-2', 'Delete annotation')]);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.click(screen.getByTestId('breadcrumb-undo-button'));

        expect(screen.getByTestId('breadcrumb-undo-button')).toBeDisabled();
        expect(screen.getByTestId('breadcrumb-redo-button')).toBeDisabled();
        finishUndo();
        await vi.waitFor(() =>
            expect(screen.getByTestId('breadcrumb-redo-button')).not.toBeDisabled()
        );
    });

    it('runs redo once when Ctrl+Shift+Z is pressed', async () => {
        isEditingMode.set(true);
        redoableActions.set([createAction('action-1', 'Delete annotation')]);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.keyDown(window, { key: 'Z', ctrlKey: true, shiftKey: true });

        expect(mocks.redo).toHaveBeenCalledOnce();
        expect(mocks.undo).not.toHaveBeenCalled();
    });

    it('runs redo when Ctrl+Y is pressed but not when Cmd+Y is pressed', async () => {
        isEditingMode.set(true);
        redoableActions.set([createAction('action-1', 'Delete annotation')]);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.keyDown(window, { key: 'y', metaKey: true });
        expect(mocks.redo).not.toHaveBeenCalled();

        await fireEvent.keyDown(window, { key: 'y', ctrlKey: true });
        expect(mocks.redo).toHaveBeenCalledOnce();
    });

    it('ignores the redo shortcuts when edit mode is off', async () => {
        redoableActions.set([createAction('action-1', 'Delete annotation')]);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.keyDown(window, { key: 'Z', ctrlKey: true, shiftKey: true });
        await fireEvent.keyDown(window, { key: 'y', ctrlKey: true });

        expect(mocks.redo).not.toHaveBeenCalled();
    });

    it('opens the Plugins dialog when Plugins is clicked', async () => {
        mocks.userRole = 'admin';
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.click(screen.getByTestId('breadcrumb-plugins-button'));

        expect(mocks.openOperatorsDialog).toHaveBeenCalled();
    });

    it('opens the Settings dialog when Settings is clicked', async () => {
        mocks.userRole = 'admin';
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        await fireEvent.click(screen.getByTestId('breadcrumb-settings-button'));

        expect(mocks.openSettingsDialog).toHaveBeenCalled();
    });

    it('hides Plugins and Settings from a labeler', () => {
        mocks.userRole = 'labeler';
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        expect(screen.getByTestId('breadcrumb-edit-button')).toBeInTheDocument();
        expect(screen.queryByTestId('breadcrumb-plugins-button')).not.toBeInTheDocument();
        expect(screen.queryByTestId('breadcrumb-settings-button')).not.toBeInTheDocument();
    });

    it('shows Plugins and Settings to an editor', () => {
        mocks.userRole = 'editor';
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        expect(screen.getByTestId('breadcrumb-plugins-button')).toBeInTheDocument();
        expect(screen.getByTestId('breadcrumb-settings-button')).toBeInTheDocument();
    });

    it('disables editing when it is not the user’s turn on a batch file', async () => {
        mocks.workflow = { active: true, canEdit: false, locked: true };
        isEditingMode.set(true);

        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        const edit = screen.getByTestId('breadcrumb-edit-button');
        expect(edit).toBeDisabled();
        expect(edit).toHaveAccessibleName('Read-only: you can’t edit this file now');
        expect(mocks.setIsEditingMode).toHaveBeenCalledWith(false);
        mocks.setIsEditingMode.mockClear();
        await fireEvent.keyDown(window, { key: 'e' });
        expect(mocks.setIsEditingMode).not.toHaveBeenCalled();
    });

    it('keeps edit mode while the next batch file is still loading', () => {
        mocks.workflow = { active: true, canEdit: false, locked: false };
        isEditingMode.set(true);

        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        expect(mocks.setIsEditingMode).not.toHaveBeenCalled();
    });

    it('disables Edit and its shortcut while the edit lock is not open', async () => {
        useEditLock().setEditLock('locked', TEST_EDIT_LOCK_HOLDER);
        render(BreadcrumbHeaderActions, { props: { collectionId: 'collection-1' } });

        expect(screen.getByTestId('breadcrumb-edit-button')).toBeDisabled();
        await fireEvent.keyDown(window, { key: 'e' });

        expect(mocks.setIsEditingMode).not.toHaveBeenCalled();
    });
});
