import {
    applyTrackDimensionsMutation,
    restoreTrackCuboidsMutation
} from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import type { TrackCuboidSnapshot } from '#lib/api/lightly_studio_local/index.ts';
import { getErrorMessage } from '#lib/api/ApiError.ts';
import { usePostHog } from '#lib/hooks/usePostHog.ts';
import { getTickDetailsSequenceQueryKey } from '#lib/hooks/useTickDetails/getTickDetailsOptions.ts';
import { useReversibleActions } from '#lib/hooks/useReversibleActions.ts';
import type { AnnotationIdMap } from '#lib/services/annotationIdMap.ts';
import { createMutation, useQueryClient } from '@tanstack/svelte-query';
import { toast } from 'svelte-sonner';
import { get } from 'svelte/store';
import { getSequenceTracksSequenceQueryKey } from '../FrameTimeline/sequenceTracksQueryKey';

const TRACK_DIMENSIONS_GROUP_ID = 'track-dimensions-change';

interface Params {
    getDatasetId: () => string;
    getSequenceId: () => string;
    /** Resolves to false when a pending save of a cuboid failed. */
    waitForAllSaves: () => Promise<boolean>;
    annotationIds: AnnotationIdMap;
    /** Refreshes the active tick. */
    onApplied: () => Promise<unknown>;
}

export interface ApplyParams {
    annotationId: string;
    trackId: string;
    annotationSourceId: string;
}

/** Gives all cuboids of an object track the dimensions of one cuboid, with undo and redo. */
export function useApplyTrackDimensions({
    getDatasetId,
    getSequenceId,
    waitForAllSaves,
    annotationIds,
    onApplied
}: Params) {
    const applyMutation = createMutation(() => applyTrackDimensionsMutation());
    const restoreMutation = createMutation(() => restoreTrackCuboidsMutation());
    const queryClient = useQueryClient();
    const { reversibleActions, invalidateRedo, addReversibleAction, getHistoryGeneration } =
        useReversibleActions();
    const { trackEvent } = usePostHog();
    let isApplying = $state(false);

    async function refresh(sequence: { datasetId: string; sequenceId: string }): Promise<void> {
        // Prefetched ticks hold annotation data too, so refresh every tick of the sequence.
        void queryClient.invalidateQueries({
            queryKey: getSequenceTracksSequenceQueryKey(sequence)
        });
        void queryClient.invalidateQueries({ queryKey: getTickDetailsSequenceQueryKey(sequence) });
        try {
            await onApplied();
        } catch {
            toast.error('Saved, but the workspace could not refresh. Please try again.');
        }
    }

    async function handleApplyDimensions(params: ApplyParams): Promise<boolean> {
        if (isApplying) return false;
        isApplying = true;
        try {
            return await apply(params);
        } finally {
            isApplying = false;
        }
    }

    async function apply(params: ApplyParams): Promise<boolean> {
        // The request, the undo and the redo use the sequence of the click, also after the
        // workspace moves.
        const path = {
            dataset_id: getDatasetId(),
            sequence_id: getSequenceId(),
            track_id: params.trackId
        };
        const sequence = { datasetId: path.dataset_id, sequenceId: path.sequence_id };
        const historyGeneration = getHistoryGeneration();
        // Pending saves write the full geometry. If they complete after the apply, they put
        // back the old size.
        if (!(await waitForAllSaves())) {
            toast.error('A cuboid could not be saved, so the dimensions were not applied.');
            return false;
        }
        // Edits can continue while the request runs. They are newer than the apply.
        const undoStackBefore = get(reversibleActions);
        let view;
        try {
            view = await applyMutation.mutateAsync({
                path,
                body: {
                    source_annotation_id: params.annotationId,
                    annotation_source_id: params.annotationSourceId
                }
            });
        } catch (error) {
            toast.error(
                getErrorMessage(error, 'Failed to apply the dimensions. Please try again.')
            );
            return false;
        }
        if (view.changed_count === 0) {
            toast.info('All cuboids of this track already have these dimensions.');
            return true;
        }
        const restore = async (snapshots: TrackCuboidSnapshot[]) => {
            // An undo of a delete gives the cuboid a new ID.
            const cuboids = snapshots.map((snapshot) => ({
                ...snapshot,
                annotation_id: annotationIds.resolve(snapshot.annotation_id)
            }));
            await restoreMutation.mutateAsync({
                path,
                body: { annotation_source_id: params.annotationSourceId, cuboids }
            });
            await refresh(sequence);
        };
        // A clear of the history means that the user opened another view meanwhile.
        if (getHistoryGeneration() === historyGeneration) {
            invalidateRedo();
            addReversibleAction(
                {
                    id: `track-dimensions-${params.trackId}-${Date.now()}`,
                    description: 'Apply dimensions to track',
                    execute: () => restore(view.before),
                    redo: () => restore(view.after),
                    timestamp: new Date(),
                    groupId: TRACK_DIMENSIONS_GROUP_ID
                },
                undoStackBefore
            );
        }
        const count = view.changed_count;
        toast.success(`Dimensions applied to ${count} ${count === 1 ? 'cuboid' : 'cuboids'}.`);
        trackEvent('track_dimensions_applied', {
            dataset_id: path.dataset_id,
            sequence_id: path.sequence_id,
            changed_count: count
        });
        await refresh(sequence);
        return true;
    }

    return {
        handleApplyDimensions,
        /** True from the click until the workspace shows the applied dimensions. */
        isApplying: () => isApplying
    };
}
