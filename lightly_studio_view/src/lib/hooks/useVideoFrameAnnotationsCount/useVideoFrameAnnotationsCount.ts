import type { VideoFrameFilter } from '#lib/api/lightly_studio_local/index.ts';
import { countVideoFrameAnnotationsOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createQuery } from '@tanstack/svelte-query';

export const useVideoFrameAnnotationCounts = (
    getParams: () => { collectionId: string; filter: VideoFrameFilter; enabled: boolean }
) =>
    createQuery(() => {
        const { collectionId, filter, enabled } = getParams();
        return {
            ...countVideoFrameAnnotationsOptions({
                path: { video_frame_collection_id: collectionId },
                body: { filter }
            }),
            enabled
        };
    });
