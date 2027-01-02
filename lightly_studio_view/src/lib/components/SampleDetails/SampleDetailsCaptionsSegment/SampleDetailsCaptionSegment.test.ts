import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { HISTORY_REQUEST, useReversibleActions } from '#lib/hooks/index.ts';
import { useEditLock } from '#lib/hooks/useEditLock/useEditLock.ts';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { toast } from 'svelte-sonner';
import type { CaptionView } from '#lib/api/lightly_studio_local/index.ts';
import SampleDetailsCaptionSegment from './SampleDetailsCaptionSegment.svelte';
import { TEST_EDIT_LOCK_HOLDER } from '#lib/hooks/useEditLock/editLockHolder.testHelpers.ts';

const mocks = vi.hoisted(() => ({
    createCaption: vi.fn(),
    deleteCaption: vi.fn(),
    refetchRootCollection: vi.fn(),
    isEditingMode: undefined as unknown as { set: (value: boolean) => void },
    userRole: 'labeler' as string | undefined
}));

vi.mock('$app/state', () => ({
    page: {
        data: {
            globalStorage: {
                get isEditingMode() {
                    return mocks.isEditingMode;
                }
            }
        },
        params: {
            dataset_id: 'dataset-1'
        }
    }
}));

vi.mock('#lib/hooks/useAuth/useAuth.ts', () => ({
    default: () => ({ user: mocks.userRole ? { role: mocks.userRole } : undefined })
}));

vi.mock('#lib/hooks/useGlobalStorage.ts', async () => {
    const { writable } = await import('svelte/store');
    const { useReversibleActions } = await import('#lib/hooks/useReversibleActions.ts');
    const isEditingMode = writable(false);
    mocks.isEditingMode = isEditingMode;
    return {
        useGlobalStorage: () => ({
            isEditingMode,
            ...useReversibleActions()
        })
    };
});

vi.mock('#lib/hooks/useDeleteCaption/useDeleteCaption.ts', () => ({
    useDeleteCaption: () => ({
        deleteCaption: mocks.deleteCaption
    })
}));

vi.mock('#lib/hooks/useCaption/useCaption.ts', () => ({
    useCaption: () => ({ updateCaptionText: vi.fn() })
}));

vi.mock('#lib/hooks/useCreateCaption/useCreateCaption.ts', () => ({
    useCreateCaption: () => ({
        createCaption: mocks.createCaption
    })
}));

vi.mock('#lib/hooks/useCollection/useCollection.ts', () => ({
    useCollectionWithChildren: () => ({
        refetch: mocks.refetchRootCollection
    })
}));

vi.mock('svelte-sonner', () => ({
    toast: {
        success: vi.fn(),
        error: vi.fn()
    }
}));

const defaultProps = {
    captions: [],
    sampleId: 'sample-1',
    refetch: vi.fn()
};

const existingCaption = {
    parent_sample_id: 'sample-1',
    sample_id: 'caption-1',
    text: 'a cat'
} as CaptionView;

const createCaptionFromInput = async (text: string) => {
    await fireEvent.click(screen.getByTestId('add-caption-button'));
    await fireEvent.input(screen.getByTestId('new-caption-input'), { target: { value: text } });
    await fireEvent.click(screen.getByTestId('save-new-caption-button'));
};

describe('SampleDetailsCaptionSegment', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mocks.createCaption.mockReset();
        mocks.createCaption.mockResolvedValue({});
        mocks.deleteCaption.mockReset();
        useReversibleActions().clearReversibleActions();
        mocks.userRole = 'labeler';
        mocks.isEditingMode.set(false);
    });

    it('does not create a caption immediately when add button is clicked', async () => {
        mocks.isEditingMode.set(true);
        render(SampleDetailsCaptionSegment, { props: defaultProps });

        await fireEvent.click(screen.getByTestId('add-caption-button'));

        expect(mocks.createCaption).not.toHaveBeenCalled();
        expect(screen.getByTestId('new-caption-input')).toBeInTheDocument();
        expect(screen.getByTestId('new-caption-input')).toHaveFocus();
    });

    describe('create', () => {
        beforeEach(() => {
            mocks.isEditingMode.set(true);
        });

        it('saves the first caption and refreshes the collection', async () => {
            render(SampleDetailsCaptionSegment, { props: defaultProps });

            await createCaptionFromInput('a dog');

            await waitFor(() =>
                expect(screen.queryByTestId('new-caption-input')).not.toBeInTheDocument()
            );
            expect(mocks.createCaption).toHaveBeenCalledWith({
                parent_sample_id: 'sample-1',
                text: 'a dog'
            });
            expect(toast.success).toHaveBeenCalledWith('Caption created successfully');
            expect(defaultProps.refetch).toHaveBeenCalledOnce();
            expect(mocks.refetchRootCollection).toHaveBeenCalledOnce();
        });

        it('does not refresh the collection when the sample already has a caption', async () => {
            render(SampleDetailsCaptionSegment, {
                props: { ...defaultProps, captions: [existingCaption] }
            });

            await createCaptionFromInput('a dog');

            await waitFor(() => expect(defaultProps.refetch).toHaveBeenCalledOnce());
            expect(mocks.refetchRootCollection).not.toHaveBeenCalled();
        });

        it('keeps the typed text when the create fails', async () => {
            vi.spyOn(console, 'error').mockImplementation(() => undefined);
            mocks.createCaption.mockRejectedValue(new Error('refused'));
            render(SampleDetailsCaptionSegment, { props: defaultProps });

            await createCaptionFromInput('a dog');

            await waitFor(() =>
                expect(toast.error).toHaveBeenCalledWith(
                    'Failed to create caption. Please try again.'
                )
            );
            expect(screen.getByTestId('new-caption-input')).toHaveValue('a dog');
            expect(defaultProps.refetch).not.toHaveBeenCalled();
        });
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
            mocks.isEditingMode.set(true);
            render(SampleDetailsCaptionSegment, {
                props: { ...defaultProps, captions: [existingCaption] }
            });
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

    it('shows edit guidance for users who can edit when there are no captions', () => {
        mocks.userRole = 'labeler';
        render(SampleDetailsCaptionSegment, { props: defaultProps });

        expect(screen.getByTestId('empty-state-message')).toHaveTextContent(
            'No captions. Click Edit annotations to add one.'
        );
    });

    it('shows plain "No captions." without edit guidance for viewer role', () => {
        mocks.userRole = 'viewer';
        render(SampleDetailsCaptionSegment, { props: defaultProps });

        expect(screen.getByTestId('empty-state-message')).toHaveTextContent('No captions.');
    });

    it('shows plain "No captions." without edit guidance while the edit lock is not open', () => {
        useEditLock().setEditLock('locked', TEST_EDIT_LOCK_HOLDER);
        render(SampleDetailsCaptionSegment, { props: defaultProps });

        expect(screen.getByTestId('empty-state-message')).toHaveTextContent(/^No captions\.$/);
    });

    afterEach(() => {
        vi.restoreAllMocks();
        useEditLock().setEditLock('open', TEST_EDIT_LOCK_HOLDER);
    });
});
