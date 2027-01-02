import { render, waitFor } from '@testing-library/svelte';
import { expect, it, vi } from 'vitest';
import { countVideoFrameAnnotations } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import QueryHarness from '#lib/testing/QueryHarness.test.svelte';
import { useVideoFrameAnnotationCounts } from './useVideoFrameAnnotationsCount';

vi.mock('#lib/api/lightly_studio_local/sdk.gen.ts', () => ({
    countVideoFrameAnnotations: vi.fn().mockResolvedValue({ data: [] })
}));

it('requests the counts of the current collection only while enabled', async () => {
    const params = $state({ collectionId: 'collection-1', filter: {}, enabled: false });
    render(QueryHarness, { setup: () => useVideoFrameAnnotationCounts(() => params) });
    expect(countVideoFrameAnnotations).not.toHaveBeenCalled();

    params.collectionId = 'collection-2';
    params.enabled = true;

    await waitFor(() => expect(countVideoFrameAnnotations).toHaveBeenCalledOnce());
    expect(countVideoFrameAnnotations).toHaveBeenCalledWith(
        expect.objectContaining({
            path: { video_frame_collection_id: 'collection-2' },
            body: { filter: {} }
        })
    );
});
