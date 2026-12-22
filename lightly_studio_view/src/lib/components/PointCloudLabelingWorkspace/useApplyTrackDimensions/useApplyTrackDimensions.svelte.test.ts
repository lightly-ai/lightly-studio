import { beforeEach, describe, expect, it, vi } from 'vitest';
import { toast } from 'svelte-sonner';
import { writable } from 'svelte/store';
import { ApiError } from '#lib/api/ApiError.ts';
import type {
    TrackCuboidSnapshot,
    TrackDimensionsView
} from '#lib/api/lightly_studio_local/index.ts';
import type { ReversibleAction } from '#lib/hooks/useReversibleActions.ts';
import { createAnnotationIdMap } from '#lib/services/annotationIdMap.ts';
import { getTickDetailsSequenceQueryKey } from '#lib/hooks/useTickDetails/getTickDetailsOptions.ts';
import { getSequenceTracksSequenceQueryKey } from '../FrameTimeline/sequenceTracksQueryKey';
import { useApplyTrackDimensions } from './useApplyTrackDimensions.svelte';

const {
    applyMutateAsync,
    restoreMutateAsync,
    reversibleActions,
    invalidateQueries,
    invalidateRedo,
    addReversibleAction,
    getHistoryGeneration,
    trackEvent
} = vi.hoisted(() => ({
    applyMutateAsync: vi.fn(),
    restoreMutateAsync: vi.fn(),
    reversibleActions: { current: undefined as unknown },
    invalidateQueries: vi.fn(),
    invalidateRedo: vi.fn(),
    addReversibleAction: vi.fn(),
    getHistoryGeneration: vi.fn(),
    trackEvent: vi.fn()
}));

vi.mock('@tanstack/svelte-query', () => ({
    createMutation: (getOptions: () => { endpoint: string }) => ({
        mutateAsync: getOptions().endpoint === 'apply' ? applyMutateAsync : restoreMutateAsync
    }),
    useQueryClient: () => ({ invalidateQueries })
}));
vi.mock('#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts', () => ({
    applyTrackDimensionsMutation: () => ({ endpoint: 'apply' }),
    restoreTrackCuboidsMutation: () => ({ endpoint: 'restore' })
}));
vi.mock('#lib/hooks/useReversibleActions.ts', () => ({
    useReversibleActions: () => ({
        reversibleActions: reversibleActions.current,
        invalidateRedo,
        addReversibleAction,
        getHistoryGeneration
    })
}));
vi.mock('#lib/hooks/usePostHog.ts', () => ({ usePostHog: () => ({ trackEvent }) }));
vi.mock('svelte-sonner', () => ({ toast: { error: vi.fn(), success: vi.fn(), info: vi.fn() } }));

const snapshot = (
    annotationId: string,
    seqNumber: number,
    px: number,
    sx: number
): TrackCuboidSnapshot => ({
    annotation_id: annotationId,
    seq_number: seqNumber,
    cuboid: {
        frame_id: 'odom',
        px,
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

// Two frames: the cuboid of the first frame changes, the source cuboid of the second does not.
const BEFORE = [snapshot('annotation-0', 0, 0, 4), snapshot('annotation-1', 1, 5, 6)];
const AFTER = [snapshot('annotation-0', 0, 0, 6), snapshot('annotation-1', 1, 5, 6)];

const view = (changedCount: number): TrackDimensionsView => ({
    changed_count: changedCount,
    before: BEFORE,
    after: AFTER
});

describe('useApplyTrackDimensions', () => {
    const onApplied = vi.fn();
    const waitForAllSaves = vi.fn();
    let annotationIds = createAnnotationIdMap();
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
            waitForAllSaves,
            annotationIds,
            onApplied
        });

    beforeEach(() => {
        vi.resetAllMocks();
        reversibleActions.current = writable<ReversibleAction[]>([]);
        annotationIds = createAnnotationIdMap();
        datasetId = 'dataset-1';
        sequenceId = 'sequence-1';
        applyMutateAsync.mockResolvedValue(view(1));
        restoreMutateAsync.mockResolvedValue({ restored_count: 2 });
        onApplied.mockResolvedValue(undefined);
        waitForAllSaves.mockResolvedValue(true);
        getHistoryGeneration.mockReturnValue(0);
    });

    it('applies the dimensions', async () => {
        const applied = await setup().handleApplyDimensions(applyParams);

        expect(applied).toBe(true);
        expect(applyMutateAsync).toHaveBeenCalledExactlyOnceWith({
            path: { dataset_id: 'dataset-1', sequence_id: 'sequence-1', track_id: 'track-1' },
            body: {
                source_annotation_id: 'annotation-1',
                annotation_source_id: 'source-1'
            }
        });
        expect(waitForAllSaves).toHaveBeenCalledOnce();
        expect(restoreMutateAsync).not.toHaveBeenCalled();
        expect(invalidateRedo).toHaveBeenCalledOnce();
        expect(onApplied).toHaveBeenCalledOnce();
        const sequence = { datasetId: 'dataset-1', sequenceId: 'sequence-1' };
        expect(invalidateQueries).toHaveBeenCalledWith({
            queryKey: getTickDetailsSequenceQueryKey(sequence)
        });
        expect(invalidateQueries).toHaveBeenCalledWith({
            queryKey: getSequenceTracksSequenceQueryKey(sequence)
        });
        expect(toast.success).toHaveBeenCalledWith('Dimensions applied to 1 cuboid.');
    });

    it('uses the plural for several cuboids', async () => {
        applyMutateAsync.mockResolvedValue(view(3));

        await setup().handleApplyDimensions(applyParams);

        expect(toast.success).toHaveBeenCalledWith('Dimensions applied to 3 cuboids.');
    });

    it('does not apply when a pending save fails', async () => {
        waitForAllSaves.mockResolvedValue(false);

        const applied = await setup().handleApplyDimensions(applyParams);

        expect(applied).toBe(false);
        expect(applyMutateAsync).not.toHaveBeenCalled();
        expect(toast.error).toHaveBeenCalledWith(
            'A cuboid could not be saved, so the dimensions were not applied.'
        );
    });

    it('uses the sequence of the click when the workspace moves during a save', async () => {
        waitForAllSaves.mockImplementation(async () => {
            datasetId = 'dataset-2';
            sequenceId = 'sequence-2';
            return true;
        });

        await setup().handleApplyDimensions(applyParams);

        expect(applyMutateAsync).toHaveBeenCalledWith(
            expect.objectContaining({
                path: { dataset_id: 'dataset-1', sequence_id: 'sequence-1', track_id: 'track-1' }
            })
        );
    });

    it('adds no undo when the history is cleared during a save', async () => {
        waitForAllSaves.mockImplementation(async () => {
            getHistoryGeneration.mockReturnValue(1);
            return true;
        });

        await setup().handleApplyDimensions(applyParams);

        expect(addReversibleAction).not.toHaveBeenCalled();
    });

    it('shows the server error', async () => {
        applyMutateAsync.mockRejectedValue(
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
        applyMutateAsync.mockRejectedValue('boom');

        await setup().handleApplyDimensions(applyParams);

        expect(toast.error).toHaveBeenCalledWith(
            'Failed to apply the dimensions. Please try again.'
        );
    });

    it('ignores a second click while applying', async () => {
        let finish!: (value: TrackDimensionsView) => void;
        applyMutateAsync.mockReturnValue(new Promise((resolve) => (finish = resolve)));
        const { handleApplyDimensions } = setup();

        const first = handleApplyDimensions(applyParams);
        const second = await handleApplyDimensions(applyParams);
        finish(view(3));

        expect(second).toBe(false);
        expect(await first).toBe(true);
        expect(applyMutateAsync).toHaveBeenCalledOnce();
    });

    it('adds an undo entry for the change', async () => {
        await setup().handleApplyDimensions(applyParams);

        expect(addReversibleAction).toHaveBeenCalledOnce();
        const action: ReversibleAction = addReversibleAction.mock.calls[0][0];
        expect(action.description).toBe('Apply dimensions to track');
        expect(action.groupId).toBe('track-dimensions-change');
    });

    it('keeps edits that complete during the request above the undo entry', async () => {
        const olderEdit = { id: 'older' } as ReversibleAction;
        const newerEdit = { id: 'newer' } as ReversibleAction;
        const store = writable([olderEdit]);
        reversibleActions.current = store;
        let finish!: (value: TrackDimensionsView) => void;
        applyMutateAsync.mockReturnValue(new Promise((resolve) => (finish = resolve)));

        const applying = setup().handleApplyDimensions(applyParams);
        await vi.waitFor(() => expect(applyMutateAsync).toHaveBeenCalledOnce());
        store.set([olderEdit, newerEdit]);
        finish(view(1));
        await applying;

        // The undo entry goes on top of the stack from before the request, below `newerEdit`.
        expect(addReversibleAction.mock.calls[0][1]).toEqual([olderEdit]);
    });

    it('adds no undo when nothing changed', async () => {
        applyMutateAsync.mockResolvedValue(view(0));

        await setup().handleApplyDimensions(applyParams);

        expect(addReversibleAction).not.toHaveBeenCalled();
        expect(trackEvent).not.toHaveBeenCalled();
        expect(toast.info).toHaveBeenCalledWith(
            'All cuboids of this track already have these dimensions.'
        );
    });

    it('changes no history after the history was cleared', async () => {
        applyMutateAsync.mockImplementation(async () => {
            getHistoryGeneration.mockReturnValue(1);
            return view(3);
        });

        await setup().handleApplyDimensions(applyParams);

        expect(addReversibleAction).not.toHaveBeenCalled();
        expect(invalidateRedo).not.toHaveBeenCalled();
    });

    it('is applying until the workspace refreshed', async () => {
        let finishRefresh!: () => void;
        onApplied.mockReturnValue(new Promise<void>((resolve) => (finishRefresh = resolve)));
        const { handleApplyDimensions, isApplying } = setup();

        const applying = handleApplyDimensions(applyParams);
        expect(isApplying()).toBe(true);
        await vi.waitFor(() => expect(onApplied).toHaveBeenCalled());
        expect(isApplying()).toBe(true);
        finishRefresh();
        await applying;

        expect(isApplying()).toBe(false);
    });

    describe('history', () => {
        async function applyAndGetAction(): Promise<ReversibleAction> {
            await setup().handleApplyDimensions(applyParams);
            applyMutateAsync.mockClear();
            invalidateQueries.mockClear();
            onApplied.mockClear();
            invalidateRedo.mockClear();
            return addReversibleAction.mock.calls[0][0];
        }

        it('undo restores the cuboids before', async () => {
            const action = await applyAndGetAction();
            datasetId = 'dataset-2';
            sequenceId = 'sequence-2';

            await action.execute();

            expect(restoreMutateAsync).toHaveBeenCalledExactlyOnceWith({
                path: { dataset_id: 'dataset-1', sequence_id: 'sequence-1', track_id: 'track-1' },
                body: { annotation_source_id: 'source-1', cuboids: BEFORE }
            });
            expect(applyMutateAsync).not.toHaveBeenCalled();
            expect(onApplied).toHaveBeenCalledOnce();
            expect(invalidateQueries).toHaveBeenCalledTimes(2);
            expect(invalidateRedo).not.toHaveBeenCalled();
        });

        it('redo restores the cuboids after', async () => {
            const action = await applyAndGetAction();

            await action.redo?.();

            expect(restoreMutateAsync).toHaveBeenCalledExactlyOnceWith({
                path: { dataset_id: 'dataset-1', sequence_id: 'sequence-1', track_id: 'track-1' },
                body: { annotation_source_id: 'source-1', cuboids: AFTER }
            });
            expect(applyMutateAsync).not.toHaveBeenCalled();
            expect(invalidateRedo).not.toHaveBeenCalled();
        });

        it('undo uses the current ID of a re-created cuboid', async () => {
            const action = await applyAndGetAction();
            annotationIds.replace('annotation-0', 'annotation-0-new');

            await action.execute();

            expect(restoreMutateAsync).toHaveBeenCalledWith(
                expect.objectContaining({
                    body: {
                        annotation_source_id: 'source-1',
                        cuboids: [snapshot('annotation-0-new', 0, 0, 4), BEFORE[1]]
                    }
                })
            );
        });

        it('rejects the undo when the restore fails', async () => {
            const action = await applyAndGetAction();
            restoreMutateAsync.mockRejectedValue(new Error('500'));

            await expect(action.execute()).rejects.toThrow();
        });

        it('warns without claiming an apply when the refresh after an undo fails', async () => {
            const action = await applyAndGetAction();
            onApplied.mockRejectedValue(new Error('refetch'));

            await action.execute();

            expect(toast.error).toHaveBeenCalledExactlyOnceWith(
                'Saved, but the workspace could not refresh. Please try again.'
            );
        });
    });

    it('tracks one event', async () => {
        await setup().handleApplyDimensions(applyParams);

        expect(trackEvent).toHaveBeenCalledExactlyOnceWith('track_dimensions_applied', {
            dataset_id: 'dataset-1',
            sequence_id: 'sequence-1',
            changed_count: 1
        });
    });
});
