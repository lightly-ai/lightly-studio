import { beforeEach, describe, expect, it, vi } from 'vitest';
import { toast } from 'svelte-sonner';
import { ApiError } from '$lib/api/ApiError';
import type { TrackCuboidSnapshot, TrackDimensionsView } from '$lib/api/lightly_studio_local';
import type { ReversibleAction } from '$lib/hooks/useReversibleActions';
import { getTickDetailsSequenceQueryKey } from '$lib/hooks/useTickDetails/getTickDetailsOptions';
import { getSequenceTracksSequenceQueryKey } from '../FrameTimeline/sequenceTracksQueryKey';
import { useApplyTrackDimensions } from './useApplyTrackDimensions.svelte';

const {
    mutateAsync,
    invalidateQueries,
    invalidateRedo,
    addReversibleAction,
    getHistoryGeneration,
    trackEvent
} = vi.hoisted(() => ({
    mutateAsync: vi.fn(),
    invalidateQueries: vi.fn(),
    invalidateRedo: vi.fn(),
    addReversibleAction: vi.fn(),
    getHistoryGeneration: vi.fn(),
    trackEvent: vi.fn()
}));

vi.mock('@tanstack/svelte-query', () => ({
    createMutation: () => ({ mutateAsync }),
    useQueryClient: () => ({ invalidateQueries })
}));
vi.mock('$lib/api/lightly_studio_local/@tanstack/svelte-query.gen', () => ({
    applyTrackDimensionsMutation: () => ({}),
    restoreTrackCuboidsMutation: () => ({})
}));
vi.mock('$lib/hooks/useReversibleActions', () => ({
    useReversibleActions: () => ({ invalidateRedo, addReversibleAction, getHistoryGeneration })
}));
vi.mock('$lib/hooks/usePostHog', () => ({ usePostHog: () => ({ trackEvent }) }));
vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn(), success: vi.fn(), info: vi.fn() } }));

const snapshot = (sx: number): TrackCuboidSnapshot => ({
    seq_number: 0,
    cuboid: {
        frame_id: 'odom',
        px: 0,
        py: 0,
        pz: 0,
        qx: 0,
        qy: 0,
        qz: 0,
        qw: 1,
        sx,
        sy: 2,
        sz: 1.5,
        interpolated: false
    }
});

const view = (changedCount: number): TrackDimensionsView => ({
    changed_count: changedCount,
    before: [snapshot(4)],
    after: [snapshot(6)]
});

describe('useApplyTrackDimensions', () => {
    const onApplied = vi.fn();
    const waitForSaves = vi.fn();
    let datasetId: string;
    let sequenceId: string;
    const applyParams = {
        annotationId: 'annotation-1',
        trackId: 'track-1',
        annotationSourceId: 'source-1'
    };

    const setup = () =>
        useApplyTrackDimensions({
            getDatasetId: () => datasetId,
            getSequenceId: () => sequenceId,
            waitForSaves,
            onApplied
        });

    beforeEach(() => {
        vi.resetAllMocks();
        datasetId = 'dataset-1';
        sequenceId = 'sequence-1';
        mutateAsync.mockResolvedValue(view(3));
        onApplied.mockResolvedValue(undefined);
        waitForSaves.mockResolvedValue(true);
        getHistoryGeneration.mockReturnValue(0);
    });

    it('applies the dimensions', async () => {
        const applied = await setup().handleApplyDimensions(applyParams);

        expect(applied).toBe(true);
        expect(mutateAsync).toHaveBeenCalledExactlyOnceWith({
            path: { dataset_id: 'dataset-1', sequence_id: 'sequence-1', track_id: 'track-1' },
            body: {
                source_annotation_id: 'annotation-1',
                annotation_source_id: 'source-1'
            }
        });
        expect(waitForSaves).toHaveBeenCalledWith('annotation-1');
        expect(invalidateRedo).toHaveBeenCalledOnce();
        expect(onApplied).toHaveBeenCalledOnce();
        const sequence = { datasetId: 'dataset-1', sequenceId: 'sequence-1' };
        expect(invalidateQueries).toHaveBeenCalledWith({
            queryKey: getTickDetailsSequenceQueryKey(sequence)
        });
        expect(invalidateQueries).toHaveBeenCalledWith({
            queryKey: getSequenceTracksSequenceQueryKey(sequence)
        });
        expect(toast.success).toHaveBeenCalledWith('Dimensions applied to 3 cuboids.');
    });

    it('uses the singular for one cuboid', async () => {
        mutateAsync.mockResolvedValue(view(1));

        await setup().handleApplyDimensions(applyParams);

        expect(toast.success).toHaveBeenCalledWith('Dimensions applied to 1 cuboid.');
    });

    it('does not apply when the pending save fails', async () => {
        waitForSaves.mockResolvedValue(false);

        const applied = await setup().handleApplyDimensions(applyParams);

        expect(applied).toBe(false);
        expect(mutateAsync).not.toHaveBeenCalled();
    });

    it('shows the server error', async () => {
        mutateAsync.mockRejectedValue(
            new ApiError('The source cuboid is not part of the track in this sequence.', 400)
        );

        const applied = await setup().handleApplyDimensions(applyParams);

        expect(applied).toBe(false);
        expect(toast.error).toHaveBeenCalledWith(
            'The source cuboid is not part of the track in this sequence.'
        );
        expect(invalidateRedo).not.toHaveBeenCalled();
        expect(addReversibleAction).not.toHaveBeenCalled();
        expect(trackEvent).not.toHaveBeenCalled();
    });

    it('shows a fallback text for an error without a message', async () => {
        mutateAsync.mockRejectedValue('boom');

        await setup().handleApplyDimensions(applyParams);

        expect(toast.error).toHaveBeenCalledWith(
            'Failed to apply the dimensions. Please try again.'
        );
    });

    it('ignores a second click while applying', async () => {
        let finish!: (value: TrackDimensionsView) => void;
        mutateAsync.mockReturnValue(new Promise((resolve) => (finish = resolve)));
        const { handleApplyDimensions } = setup();

        const first = handleApplyDimensions(applyParams);
        const second = await handleApplyDimensions(applyParams);
        finish(view(3));

        expect(second).toBe(false);
        expect(await first).toBe(true);
        expect(mutateAsync).toHaveBeenCalledOnce();
    });

    it('adds an undo entry for the change', async () => {
        await setup().handleApplyDimensions(applyParams);

        expect(addReversibleAction).toHaveBeenCalledOnce();
        const action: ReversibleAction = addReversibleAction.mock.calls[0][0];
        expect(action.description).toBe('Apply dimensions to track');
        expect(action.groupId).toBe('track-dimensions-change');
    });

    it('adds no undo when nothing changed', async () => {
        mutateAsync.mockResolvedValue(view(0));

        await setup().handleApplyDimensions(applyParams);

        expect(addReversibleAction).not.toHaveBeenCalled();
        expect(trackEvent).not.toHaveBeenCalled();
        expect(toast.info).toHaveBeenCalledWith(
            'All cuboids of this track already have these dimensions.'
        );
    });

    it('adds no undo after the history was cleared', async () => {
        mutateAsync.mockImplementation(async () => {
            getHistoryGeneration.mockReturnValue(1);
            return view(3);
        });

        await setup().handleApplyDimensions(applyParams);

        expect(addReversibleAction).not.toHaveBeenCalled();
    });

    describe('history', () => {
        async function applyAndGetAction(): Promise<ReversibleAction> {
            await setup().handleApplyDimensions(applyParams);
            mutateAsync.mockClear();
            invalidateQueries.mockClear();
            onApplied.mockClear();
            invalidateRedo.mockClear();
            mutateAsync.mockResolvedValue({ restored_count: 1 });
            return addReversibleAction.mock.calls[0][0];
        }

        it('undo restores the cuboids before', async () => {
            const action = await applyAndGetAction();
            datasetId = 'dataset-2';
            sequenceId = 'sequence-2';

            await action.execute();

            expect(mutateAsync).toHaveBeenCalledExactlyOnceWith({
                path: { dataset_id: 'dataset-1', sequence_id: 'sequence-1', track_id: 'track-1' },
                body: { annotation_source_id: 'source-1', cuboids: [snapshot(4)] }
            });
            expect(onApplied).toHaveBeenCalledOnce();
            expect(invalidateQueries).toHaveBeenCalledTimes(2);
            expect(invalidateRedo).not.toHaveBeenCalled();
        });

        it('redo restores the cuboids after', async () => {
            const action = await applyAndGetAction();

            await action.redo?.();

            expect(mutateAsync).toHaveBeenCalledExactlyOnceWith({
                path: { dataset_id: 'dataset-1', sequence_id: 'sequence-1', track_id: 'track-1' },
                body: { annotation_source_id: 'source-1', cuboids: [snapshot(6)] }
            });
            expect(invalidateRedo).not.toHaveBeenCalled();
        });

        it('rejects the undo when the restore fails', async () => {
            const action = await applyAndGetAction();
            mutateAsync.mockRejectedValue(new Error('500'));

            await expect(action.execute()).rejects.toThrow();
        });
    });

    it('tracks one event', async () => {
        await setup().handleApplyDimensions(applyParams);

        expect(trackEvent).toHaveBeenCalledExactlyOnceWith('track_dimensions_applied', {
            dataset_id: 'dataset-1',
            sequence_id: 'sequence-1',
            changed_count: 3
        });
    });
});
