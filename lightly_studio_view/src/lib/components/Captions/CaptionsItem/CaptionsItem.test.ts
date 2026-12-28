import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { QueryClient } from '@tanstack/svelte-query';
import { toast } from 'svelte-sonner';
import { writable } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
    SampleType,
    type SampleView,
    type VideoView
} from '#lib/api/lightly_studio_local/index.ts';
import { getVideoById, readCollection } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import { HISTORY_REQUEST, useReversibleActions } from '#lib/hooks/index.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import CaptionsItem from './CaptionsItem.svelte';

const mocks = vi.hoisted(() => ({ createCaption: vi.fn(), deleteCaption: vi.fn() }));

vi.mock('$app/env/public', () => ({
    PUBLIC_SAMPLES_URL: 'http://mock-url.com/images',
    PUBLIC_VIDEOS_FRAMES_MEDIA_URL: 'http://mock-url.com/frames',
    PUBLIC_VIDEOS_MEDIA_URL: 'http://mock-url.com/videos'
}));
vi.mock('$app/state', () => ({
    page: { data: { globalStorage: { isEditingMode: writable(true) } }, params: {} }
}));
vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    readCollection: vi.fn(),
    getVideoById: vi.fn()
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

const mockSampleType = (sampleType: SampleType) =>
    vi.mocked(readCollection).mockResolvedValue({ data: { sample_type: sampleType } } as never);

const renderItem = () => {
    const onUpdate = vi.fn();
    render(QueryHarness, {
        component: CaptionsItem as never,
        childProps: { item, onUpdate },
        // A retry delays the error state.
        queryClient: new QueryClient({ defaultOptions: { queries: { retry: false } } })
    });
    return { onUpdate };
};

const createCaptionFromInput = async (text: string) => {
    await fireEvent.click(screen.getByTestId('add-caption-button'));
    await fireEvent.input(screen.getByTestId('new-caption-input'), { target: { value: text } });
    await fireEvent.click(screen.getByTestId('save-new-caption-button'));
};

describe('CaptionsItem', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mocks.createCaption.mockReset().mockResolvedValue({ sample_id: 'caption-2' });
        mocks.deleteCaption.mockReset().mockResolvedValue(undefined);
        useReversibleActions().clearReversibleActions();
        mockSampleType(SampleType.IMAGE);
    });

    afterEach(() => {
        vi.restoreAllMocks();
    });

    describe('preview', () => {
        it('shows the image of an image sample', async () => {
            renderItem();

            const image = await screen.findByRole('img');
            expect(image).toHaveAttribute('src', expect.stringContaining('images/sample/sample-1'));
            expect(getVideoById).not.toHaveBeenCalled();
        });

        it('shows the frame of a video frame sample', async () => {
            mockSampleType(SampleType.VIDEO_FRAME);
            renderItem();

            const frame = await screen.findByTestId('video-frame-image');
            expect(frame).toHaveAttribute('src', expect.stringContaining('frames/sample-1'));
        });

        it('shows the video of a video sample after it loads', async () => {
            mockSampleType(SampleType.VIDEO);
            let finishLoading!: (response: { data: VideoView }) => void;
            vi.mocked(getVideoById).mockReturnValue(
                new Promise((resolve) => (finishLoading = resolve)) as never
            );
            renderItem();
            expect(await screen.findByText('Loading...')).toBeInTheDocument();

            finishLoading({ data: { sample_id: 'sample-1', sample: {} } as VideoView });

            await waitFor(() => expect(document.querySelector('video')).toBeInTheDocument());
            expect(screen.queryByText('Loading...')).not.toBeInTheDocument();
        });

        it('shows a message when the video is missing', async () => {
            mockSampleType(SampleType.VIDEO);
            vi.mocked(getVideoById).mockRejectedValue(new Error('not found'));
            renderItem();

            expect(await screen.findByText('No video available')).toBeInTheDocument();
        });
    });

    describe('create', () => {
        it('saves the new caption and closes the input', async () => {
            const { onUpdate } = renderItem();

            await createCaptionFromInput('a dog');

            await waitFor(() =>
                expect(screen.queryByTestId('new-caption-input')).not.toBeInTheDocument()
            );
            expect(mocks.createCaption).toHaveBeenCalledWith({
                parent_sample_id: 'sample-1',
                text: 'a dog'
            });
            expect(toast.success).toHaveBeenCalledWith('Caption created successfully');
            expect(onUpdate).toHaveBeenCalledOnce();
        });

        it('keeps the typed text when the create fails', async () => {
            vi.spyOn(console, 'error').mockImplementation(() => undefined);
            mocks.createCaption.mockRejectedValue(new Error('refused'));
            const { onUpdate } = renderItem();

            await createCaptionFromInput('a dog');

            await waitFor(() =>
                expect(toast.error).toHaveBeenCalledWith(
                    'Failed to create caption. Please try again.'
                )
            );
            expect(screen.getByTestId('new-caption-input')).toHaveValue('a dog');
            expect(onUpdate).not.toHaveBeenCalled();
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
            renderItem();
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
