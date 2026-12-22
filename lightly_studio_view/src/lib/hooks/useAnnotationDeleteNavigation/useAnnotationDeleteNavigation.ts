import { goto } from '$app/navigation';
import { routeHelpers } from '#lib/routes.ts';
import { useAnnotationLabelContext } from '#lib/contexts/SampleDetailsAnnotation.svelte.ts';
import { useSampleDetailsToolbarContext } from '#lib/contexts/SampleDetailsToolbar.svelte.ts';
import { useAdjacentAnnotations } from '../useAdjacentAnnotations/useAdjacentAnnotations';

export function useAnnotationDeleteNavigation({
    annotationId,
    collectionId,
    datasetId,
    collectionType
}: {
    annotationId: string;
    collectionId: string;
    datasetId: string;
    collectionType: string;
}) {
    const { setAnnotationId } = useAnnotationLabelContext();
    const { setStatus } = useSampleDetailsToolbarContext();
    const { query: adjacentAnnotationsQuery } = useAdjacentAnnotations({
        sampleId: annotationId,
        collectionId
    });

    const gotoNextAnnotation = () => {
        const nextAnnotationId = adjacentAnnotationsQuery.data?.next_sample_id;

        if (nextAnnotationId) {
            goto(
                routeHelpers.toSampleWithAnnotation({
                    datasetId,
                    collectionId,
                    collectionType,
                    annotationId: nextAnnotationId
                }),
                { refreshAll: true }
            );
        } else {
            goto(routeHelpers.toAnnotations(datasetId, collectionType, collectionId));
        }

        setStatus('cursor');
        setAnnotationId(null);
    };

    return { gotoNextAnnotation };
}
