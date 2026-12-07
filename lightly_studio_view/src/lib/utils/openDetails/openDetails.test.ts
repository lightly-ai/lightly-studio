import { beforeEach, describe, expect, it, vi } from 'vitest';
import { openDetails } from './openDetails';

const { goto, dispatchOpeningSample } = vi.hoisted(() => ({
    goto: vi.fn(),
    dispatchOpeningSample: vi.fn()
}));

vi.mock('$app/navigation', () => ({ goto }));
vi.mock('$lib/hooks/useOnboarding/useOnboarding', () => ({
    useOnboarding: () => ({ dispatchOpeningSample })
}));

describe('openDetails', () => {
    beforeEach(() => {
        vi.clearAllMocks();
    });

    it('opens the image details and tells the onboarding first', () => {
        openDetails('image', {
            datasetId: 'dataset-1',
            collectionType: 'image',
            collectionId: 'collection-1',
            itemId: 'sample-1'
        });

        expect(dispatchOpeningSample).toHaveBeenCalledWith('collection-1');
        expect(goto).toHaveBeenCalledWith('/datasets/dataset-1/image/collection-1/images/sample-1');
        expect(dispatchOpeningSample.mock.invocationCallOrder[0]).toBeLessThan(
            goto.mock.invocationCallOrder[0]
        );
    });

    it('opens the video details', () => {
        openDetails('video', {
            datasetId: 'dataset-1',
            collectionType: 'video',
            collectionId: 'collection-1',
            itemId: 'video-1'
        });

        expect(goto).toHaveBeenCalledWith('/datasets/dataset-1/video/collection-1/videos/video-1');
        expect(dispatchOpeningSample).not.toHaveBeenCalled();
    });

    it('opens the annotation details', () => {
        openDetails('annotation', {
            datasetId: 'dataset-1',
            collectionType: 'image',
            collectionId: 'collection-1',
            itemId: 'annotation-1'
        });

        expect(goto).toHaveBeenCalledWith(
            '/datasets/dataset-1/image/collection-1/annotations/annotation-1'
        );
    });

    it('opens the sequence details', () => {
        openDetails('sequence', {
            datasetId: 'dataset-1',
            collectionType: 'point_cloud',
            collectionId: 'collection-1',
            itemId: 'sequence-1'
        });

        expect(goto).toHaveBeenCalledWith(
            '/datasets/dataset-1/point_cloud/collection-1/mcap-sequences/sequence-1'
        );
    });
});
