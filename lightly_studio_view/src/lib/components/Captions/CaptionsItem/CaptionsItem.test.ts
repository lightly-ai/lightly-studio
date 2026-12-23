import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { toast } from 'svelte-sonner';
import { writable } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { SampleView } from '#lib/api/lightly_studio_local/index.ts';
import { HISTORY_REQUEST, useReversibleActions } from '#lib/hooks/index.ts';
import CaptionsItem from './CaptionsItem.svelte';

const mocks = vi.hoisted(() => ({ createCaption: vi.fn(), deleteCaption: vi.fn() }));

vi.mock('$app/state', () => ({
    page: { data: { globalStorage: { isEditingMode: writable(true) } } }
}));
vi.mock('@tanstack/svelte-query', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    createQuery: () => ({ data: undefined })
}));
vi.mock('#lib/hooks/useGlobalStorage.ts', () => ({
    useGlobalStorage: () => ({ isEditingMode: writable(true), ...useReversibleActions() })
}));
vi.mock('#lib/hooks/useCaption/useCaption.ts', () => ({
    useCaption: () => ({ updateCaptionText: vi.fn() })
}));
vi.mock('#lib/hooks/useCreateCaption/useCreateCaption.ts', () => ({
    useCreateCaption: () => ({ createCaption: mocks.createCaption })
}));
vi.mock('#lib/hooks/useDeleteCaption/useDeleteCaption.ts', () => ({
    useDeleteCaption: () => ({ deleteCaption: mocks.deleteCaption })
}));
vi.mock('svelte-sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const item = {
    sample_id: 'sample-1',
    collection_id: 'collection-1',
    captions: [{ parent_sample_id: 'sample-1', sample_id: 'caption-1', text: 'a cat' }]
} as SampleView;

describe('CaptionsItem', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mocks.createCaption.mockReset().mockResolvedValue({ sample_id: 'caption-2' });
        mocks.deleteCaption.mockReset().mockResolvedValue(undefined);
        useReversibleActions().clearReversibleActions();
    });

    afterEach(() => {
        vi.restoreAllMocks();
    });

    describe('undo of a caption delete', () => {
        const undoEarlierEdit = vi.fn();
        const { addReversibleAction, clearReversibleActions, undo } = useReversibleActions();

        beforeEach(() => {
            undoEarlierEdit.mockReset();
            addReversibleAction({
                id: 'earlier-edit',
                description: 'Earlier edit',
                execute: undoEarlierEdit,
                timestamp: new Date(),
                groupId: 'test'
            });
            render(CaptionsItem, { props: { item, onUpdate: vi.fn() } });
        });

        it('creates the caption again', async () => {
            await fireEvent.click(screen.getByTestId('delete-caption-button'));
            await waitFor(() => expect(toast.success).toHaveBeenCalled());
            await undo();

            expect(mocks.createCaption).toHaveBeenCalledWith(
                { parent_sample_id: 'sample-1', text: 'a cat' },
                HISTORY_REQUEST
            );
            expect(undoEarlierEdit).not.toHaveBeenCalled();
        });

        it('undoes the earlier edit when the delete fails', async () => {
            vi.spyOn(console, 'error').mockImplementation(() => undefined);
            mocks.deleteCaption.mockRejectedValue(new Error('refused'));

            await fireEvent.click(screen.getByTestId('delete-caption-button'));
            await waitFor(() => expect(toast.error).toHaveBeenCalled());
            await undo();

            expect(undoEarlierEdit).toHaveBeenCalledOnce();
            expect(mocks.createCaption).not.toHaveBeenCalled();
        });

        it('undoes the earlier edit while the delete runs', async () => {
            mocks.deleteCaption.mockReturnValue(new Promise(() => undefined));

            await fireEvent.click(screen.getByTestId('delete-caption-button'));
            await undo();

            expect(undoEarlierEdit).toHaveBeenCalledOnce();
            expect(mocks.createCaption).not.toHaveBeenCalled();
        });

        it('does nothing when the history was cleared while the delete ran', async () => {
            let finishDelete = () => {};
            mocks.deleteCaption.mockReturnValue(
                new Promise<void>((resolve) => (finishDelete = resolve))
            );

            await fireEvent.click(screen.getByTestId('delete-caption-button'));
            clearReversibleActions();
            finishDelete();
            await waitFor(() => expect(toast.success).toHaveBeenCalled());
            await undo();

            expect(mocks.createCaption).not.toHaveBeenCalled();
        });
    });
});
