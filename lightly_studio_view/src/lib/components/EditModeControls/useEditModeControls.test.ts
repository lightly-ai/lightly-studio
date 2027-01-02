import { get, writable } from 'svelte/store';
import { toast } from 'svelte-sonner';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useEditLock } from '#lib/hooks/useEditLock/useEditLock.ts';
import type { ReversibleAction } from '#lib/hooks/useReversibleActions.ts';
import { useEditModeControls } from './useEditModeControls';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';

vi.mock('svelte-sonner', () => ({ toast: Object.assign(vi.fn(), { error: vi.fn() }) }));

const mocks = vi.hoisted(() => ({
    undo: vi.fn(),
    redo: vi.fn(),
    setIsEditingMode: vi.fn(),
    trackEvent: vi.fn()
}));

const reversibleActions = writable<ReversibleAction[]>([]);
const redoableActions = writable<ReversibleAction[]>([]);

vi.mock('#lib/hooks/useGlobalStorage.ts', () => ({
    useGlobalStorage: () => ({
        isEditingMode: writable(true),
        setIsEditingMode: mocks.setIsEditingMode,
        reversibleActions,
        redoableActions,
        undo: mocks.undo,
        redo: mocks.redo
    })
}));
vi.mock('#lib/hooks/usePostHog.ts', () => ({
    usePostHog: () => ({ trackEvent: mocks.trackEvent })
}));

const createAction = (id: string): ReversibleAction => ({
    id,
    description: `Action ${id}`,
    execute: vi.fn(),
    redo: vi.fn(),
    timestamp: new Date(),
    groupId: 'group-1'
});

describe('useEditModeControls', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        useEditLock().setEditLock('open', TEST_EDIT_LOCK_HOLDER);
        mocks.undo.mockResolvedValue(undefined);
        mocks.redo.mockResolvedValue(undefined);
        reversibleActions.set([createAction('undoable')]);
        redoableActions.set([createAction('redoable')]);
    });

    it('redo runs the latest undone action and tracks edit_redo', async () => {
        const { redo } = useEditModeControls(() => 'collection-1');

        await redo('keyboard_shortcut');

        expect(mocks.redo).toHaveBeenCalledOnce();
        expect(mocks.trackEvent).toHaveBeenCalledWith('edit_redo', {
            collection_id: 'collection-1',
            triggered_by: 'keyboard_shortcut'
        });
    });

    it('tracks the collection that was open when the redo started', async () => {
        let collectionId = 'collection-a';
        mocks.redo.mockImplementation(async () => {
            collectionId = 'collection-b';
        });
        const { redo } = useEditModeControls(() => collectionId);

        await redo('click');

        expect(mocks.trackEvent).toHaveBeenCalledWith('edit_redo', {
            collection_id: 'collection-a',
            triggered_by: 'click'
        });
    });

    it('names the undone action after an undo', async () => {
        const { undo } = useEditModeControls(() => 'collection-1');

        await undo('click');

        expect(mocks.undo).toHaveBeenCalledOnce();
        expect(toast).toHaveBeenCalledWith('Undone: Action undoable');
    });

    it('names the redone action after a redo', async () => {
        const { redo } = useEditModeControls(() => 'collection-1');

        await redo('click');

        expect(toast).toHaveBeenCalledWith('Redone: Action redoable');
    });

    it('undo does nothing when there is no action to undo', async () => {
        reversibleActions.set([]);
        const { undo } = useEditModeControls(() => 'collection-1');

        await undo('click');

        expect(mocks.undo).not.toHaveBeenCalled();
        expect(toast).not.toHaveBeenCalled();
    });

    it('redo does nothing when there is no undone action', async () => {
        redoableActions.set([]);
        const { redo } = useEditModeControls(() => 'collection-1');

        await redo('click');

        expect(mocks.redo).not.toHaveBeenCalled();
        expect(mocks.trackEvent).not.toHaveBeenCalled();
    });

    it('redo shows "Failed to redo. Please try again." and keeps the entry when it fails', async () => {
        mocks.redo.mockRejectedValue(new Error('failed'));
        const { redo, isBusy } = useEditModeControls(() => 'collection-1');

        await redo('click');

        expect(toast.error).toHaveBeenCalledWith('Failed to redo. Please try again.');
        expect(get(isBusy)).toBe(false);
        expect(mocks.trackEvent).not.toHaveBeenCalled();
    });

    it('a failed undo does not track edit_undo', async () => {
        mocks.undo.mockRejectedValue(new Error('failed'));
        const { undo } = useEditModeControls(() => 'collection-1');

        await undo('click');

        expect(toast.error).toHaveBeenCalledWith('Failed to undo. Please try again.');
        expect(toast).not.toHaveBeenCalled();
        expect(mocks.trackEvent).not.toHaveBeenCalled();
    });

    it('a second redo or an undo is ignored while a redo runs', async () => {
        let finishRedo!: () => void;
        mocks.redo.mockReturnValue(new Promise<void>((resolve) => (finishRedo = resolve)));
        const { redo, undo, isBusy } = useEditModeControls(() => 'collection-1');

        const firstRedo = redo('click');
        await redo('click');
        await undo('click');

        expect(get(isBusy)).toBe(true);
        expect(mocks.redo).toHaveBeenCalledOnce();
        expect(mocks.undo).not.toHaveBeenCalled();

        finishRedo();
        await firstRedo;
        expect(get(isBusy)).toBe(false);
    });

    it('a redo is ignored while an undo runs', async () => {
        let finishUndo!: () => void;
        mocks.undo.mockReturnValue(new Promise<void>((resolve) => (finishUndo = resolve)));
        const { redo, undo } = useEditModeControls(() => 'collection-1');

        const firstUndo = undo('click');
        await redo('click');

        expect(mocks.redo).not.toHaveBeenCalled();

        finishUndo();
        await firstUndo;
    });

    it.each(['pending', 'locked'] as const)(
        'ignores undo, redo and the start of edit mode while the edit lock is %s',
        async (lock) => {
            useEditLock().setEditLock(lock, TEST_EDIT_LOCK_HOLDER);
            const { undo, redo, setEditMode } = useEditModeControls(() => 'collection-1');

            await undo('keyboard_shortcut');
            await redo('keyboard_shortcut');
            setEditMode(true, 'keyboard_shortcut');

            expect(mocks.undo).not.toHaveBeenCalled();
            expect(mocks.redo).not.toHaveBeenCalled();
            expect(mocks.setIsEditingMode).not.toHaveBeenCalled();
            expect(mocks.trackEvent).not.toHaveBeenCalled();
        }
    );
});
