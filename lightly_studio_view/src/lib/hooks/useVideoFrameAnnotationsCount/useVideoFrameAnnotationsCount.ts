import type { VideoFrameFilter } from '#lib/api/lightly_studio_local/index.ts';
import { countVideoFrameAnnotationsOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { createQuery } from '@tanstack/svelte-query';

export const useVideoFrameAnnotationCounts = ({
    collectionId,
    filter
}: {
    collectionId: string;
    filter: VideoFrameFilter;
}) =>
    createQuery(() =>
        countVideoFrameAnnotationsOptions({
            path: { video_frame_collection_id: collectionId },
            body: {
                filter
            }
        })
    );
