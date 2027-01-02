import { describe, expect, it, vi } from 'vitest';
import { useQueryClient } from '@tanstack/svelte-query';
import {
    getAnnotationGridQueryKeyPrefixes,
    useInvalidateAnnotationGridQueries
} from './useInvalidateAnnotationGridQueries';

vi.mock('@tanstack/svelte-query', () => ({ useQueryClient: vi.fn() }));

describe('useInvalidateAnnotationGridQueries', () => {
    it('builds the collection-scoped grid and preview count query-key prefixes', () => {
        expect(getAnnotationGridQueryKeyPrefixes('col-1')).toEqual([
            ['readImagesInfinite', 'col-1'],
            [{ _id: 'getAllVideos', _infinite: true, path: { collection_id: 'col-1' } }],
            [
                {
                    _id: 'getAllFrames',
                    _infinite: true,
                    path: { video_frame_collection_id: 'col-1' }
                }
            ],
            ['readAnnotationsWithPayloadInfinite', 'col-1'],
            ['sampling-view-count', 'col-1'],
            [{ _id: 'countSamplingPreselection', path: { collection_id: 'col-1' } }]
        ]);
    });

    it('cancels the collection’s preview count and invalidates each grid prefix', () => {
        const cancelQueries = vi.fn();
        const invalidateQueries = vi.fn();
        vi.mocked(useQueryClient).mockReturnValue({
            cancelQueries,
            invalidateQueries
        } as unknown as ReturnType<typeof useQueryClient>);

        useInvalidateAnnotationGridQueries()('col-1');

        expect(cancelQueries.mock.calls).toEqual([
            [{ queryKey: ['sampling-view-count', 'col-1'] }],
            [{ queryKey: [{ _id: 'countSamplingPreselection', path: { collection_id: 'col-1' } }] }]
        ]);
        expect(invalidateQueries.mock.calls).toEqual(
            getAnnotationGridQueryKeyPrefixes('col-1').map((queryKey) => [{ queryKey }])
        );
    });
});
