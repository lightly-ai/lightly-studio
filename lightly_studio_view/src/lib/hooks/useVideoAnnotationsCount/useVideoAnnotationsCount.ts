import { createQuery } from '@tanstack/svelte-query';
import { countVideoFrameAnnotationsByVideoCollectionOptions } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import type {
    AnnotationType,
    CountVideoFrameAnnotationsByVideoCollectionResponse,
    ReadVideoCountAnnotationsRequest,
    VideoFilter
} from '#lib/api/lightly_studio_local/index.ts';

interface VideoAnnotationCountsParams {
    collectionId: string;
    filter?: VideoFilter | null;
    /** Restrict counts to a single annotation type (e.g. classification). */
    annotationType?: AnnotationType;
}

interface VideoAnnotationCountsRequest {
    path: { collection_id: string };
    body: ReadVideoCountAnnotationsRequest;
}

export function buildVideoAnnotationCountsRequest({
    collectionId,
    filter,
    annotationType
}: VideoAnnotationCountsParams): VideoAnnotationCountsRequest {
    return {
        path: { collection_id: collectionId },
        body: {
            filter,
            ...(annotationType ? { annotation_type: annotationType } : {})
        }
    };
}

/**
 * Counts the videos of each annotation class. A video counts for a class when
 * the video or one of its frames has an annotation of that class.
 */
export const useVideoAnnotationCounts = (
    getParams: () => VideoAnnotationCountsParams & {
        /** Set to false to prevent the query from fetching. Default: true. */
        enabled?: boolean;
    }
) =>
    createQuery(() => {
        const { enabled = true, ...params } = getParams();
        return {
            ...countVideoFrameAnnotationsByVideoCollectionOptions(
                buildVideoAnnotationCountsRequest(params)
            ),
            // The key changes with the collection and the filter. Keep showing the
            // previous data while the new key's request is in flight so the counts
            // don't flash empty.
            placeholderData: (
                previousData: CountVideoFrameAnnotationsByVideoCollectionResponse | undefined
            ) => previousData,
            enabled
        };
    });
