import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { ReversibleAction } from '$lib/hooks/useReversibleActions';
import { useMoveSourceAnnotations } from './useMoveSourceAnnotations';

const mocks = vi.hoisted(() => ({
    move: vi.fn(),
    addTag: vi.fn(),
    removeTag: vi.fn(),
    trackEvent: vi.fn(),
    success: vi.fn(),
    error: vi.fn(),
    undoActions: [] as ReversibleAction[]
}));
vi.mock('$lib/hooks', () => ({
    useMoveAnnotationsToSource: () => ({ moveAnnotationsToSource: mocks.move }),
    useGlobalStorage: () => ({
        addReversibleAction: (action: ReversibleAction) => mocks.undoActions.push(action)
    }),
    usePostHog: () => ({ trackEvent: mocks.trackEvent })
}));
vi.mock('./sampleTag', () => ({
    createSampleTag: () => ({ add: mocks.addTag, remove: mocks.removeTag })
}));
vi.mock('svelte-sonner', () => ({ toast: { success: mocks.success, error: mocks.error } }));

const TRAIN_TAG = { id: 'train', name: 'train' };
const moveToGt = (tag: { id: string; name: string } | null) => ({
    annotationIds: ['prediction-1', 'prediction-2'],
    fromSourceId: 'predictions',
    toSource: { id: 'gt', name: 'ground_truth' },
    tag
});

describe('useMoveSourceAnnotations', () => {
    const refetch = vi.fn();
    let sampleTagIds: string[] = [];
    const { moveAll } = useMoveSourceAnnotations(() => ({
        collectionId: 'images',
        sampleId: 'image',
        sampleTagIds,
        refetch
    }));

    beforeEach(() => {
        vi.resetAllMocks();
        mocks.undoActions = [];
        sampleTagIds = [];
        mocks.move.mockResolvedValue(['gt-1', 'gt-2']);
        mocks.addTag.mockResolvedValue(undefined);
    });

    it('moves the annotations, adds the sample to the tag, and adds one undo action', async () => {
        expect(await moveAll(moveToGt(TRAIN_TAG))).toBe(true);

        expect(mocks.move).toHaveBeenCalledExactlyOnceWith(['prediction-1', 'prediction-2'], 'gt');
        expect(mocks.addTag).toHaveBeenCalledOnce();
        expect(mocks.undoActions).toHaveLength(1);
        expect(mocks.trackEvent).toHaveBeenCalledExactlyOnceWith('annotations_moved', {
            collection_id: 'images',
            annotation_count: 2,
            added_to_tag: true
        });
        expect(mocks.success).toHaveBeenCalledWith(
            'Moved 2 annotations to "ground_truth" and added the image to tag "train"'
        );
        expect(refetch).toHaveBeenCalled();
    });

    it('does not add the sample to a tag that it has already', async () => {
        sampleTagIds = ['train'];

        await moveAll(moveToGt(TRAIN_TAG));

        expect(mocks.addTag).not.toHaveBeenCalled();
        expect(mocks.trackEvent).toHaveBeenCalledWith(
            'annotations_moved',
            expect.objectContaining({ added_to_tag: false })
        );
        // The undo must not remove a tag that the sample had before the move.
        await mocks.undoActions[0].execute();
        expect(mocks.removeTag).not.toHaveBeenCalled();
    });

    it('keeps the move when the tag cannot be added', async () => {
        mocks.addTag.mockRejectedValue(new Error('offline'));

        expect(await moveAll(moveToGt(TRAIN_TAG))).toBe(true);

        expect(mocks.error).toHaveBeenCalledWith(
            'Moved the annotations, but failed to add the image to tag "train".'
        );
        expect(mocks.undoActions).toHaveLength(1);
    });

    it('adds nothing when the move fails', async () => {
        mocks.move.mockRejectedValue(new Error('offline'));

        expect(await moveAll(moveToGt(TRAIN_TAG))).toBe(false);

        expect(mocks.addTag).not.toHaveBeenCalled();
        expect(mocks.undoActions).toHaveLength(0);
        expect(mocks.trackEvent).not.toHaveBeenCalled();
        expect(mocks.error).toHaveBeenCalledWith(
            'Failed to move the annotations. Please try again.'
        );
    });
});
