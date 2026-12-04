import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useTriggerEvaluation } from './useTriggerEvaluation.svelte';

type MutateCallbacks = { onSuccess: () => void; onError: (error: unknown) => void };

const mocks = vi.hoisted(() => ({
    trackEvent: vi.fn(),
    mutationSucceeds: true
}));

vi.mock('@tanstack/svelte-query', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    createMutation: () => ({
        mutate: (_variables: unknown, callbacks: MutateCallbacks) =>
            mocks.mutationSucceeds ? callbacks.onSuccess() : callbacks.onError(new Error('stale'))
    }),
    useQueryClient: () => ({ invalidateQueries: vi.fn() })
}));
vi.mock('$lib/hooks', async (importOriginal) => ({
    ...(await importOriginal<object>()),
    usePostHog: () => ({ trackEvent: mocks.trackEvent })
}));
vi.mock('svelte-sonner', () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const instanceSegmentationBody = {
    task_type: 'instance_segmentation' as const,
    gt_annotation_source: 'gt',
    pred_annotation_source: 'pred',
    collection_id: 'collection-1',
    name: 'run',
    config: { iou_threshold: 0.7, classwise: false }
};

describe('useTriggerEvaluation', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        mocks.mutationSucceeds = true;
    });

    it('tracks the matching settings of a started instance segmentation run', async () => {
        const { trigger } = useTriggerEvaluation(() => ({ datasetId: 'dataset-1' }));

        expect(await trigger(instanceSegmentationBody)).toBe(true);

        expect(mocks.trackEvent).toHaveBeenCalledWith('evaluation_run_started', {
            collection_id: 'collection-1',
            evaluation_type: 'instance_segmentation',
            iou_threshold: 0.7,
            class_wise: false,
            has_tag_filter: false
        });
    });

    it('tracks that a run evaluates only the images of a tag', async () => {
        const { trigger } = useTriggerEvaluation(() => ({ datasetId: 'dataset-1' }));

        await trigger({
            ...instanceSegmentationBody,
            filter: { sample_filter: { tag_ids: ['tag-test'] } }
        });

        expect(mocks.trackEvent).toHaveBeenCalledWith(
            'evaluation_run_started',
            expect.objectContaining({ has_tag_filter: true })
        );
    });

    it('does not track a run that the API refuses', async () => {
        mocks.mutationSucceeds = false;
        const { trigger } = useTriggerEvaluation(() => ({ datasetId: 'dataset-1' }));

        expect(await trigger(instanceSegmentationBody)).toBe(false);

        expect(mocks.trackEvent).not.toHaveBeenCalled();
    });
});
