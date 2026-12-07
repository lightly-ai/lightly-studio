import { goto } from '$app/navigation';
import { useOnboarding } from '$lib/hooks/useOnboarding/useOnboarding';
import { routeHelpers } from '$lib/routes';

export type DetailsItemType = 'image' | 'video' | 'annotation' | 'sequence';

interface CollectionParams {
    datasetId: string;
    collectionType: string;
    collectionId: string;
}

interface OpenDetailsParams extends CollectionParams {
    itemId: string;
}

export function openImageDetails(params: CollectionParams & { sampleId: string }) {
    useOnboarding().dispatchOpeningSample(params.collectionId);
    void goto(routeHelpers.toSample(params));
}

export function openVideoDetails(
    params: Omit<CollectionParams, 'collectionType'> & { sampleId: string }
) {
    void goto(routeHelpers.toVideosDetails({ ...params, collectionType: 'video' }));
}

export function openAnnotationDetails(params: CollectionParams & { annotationId: string }) {
    void goto(routeHelpers.toSampleWithAnnotation(params));
}

export function openSequenceDetails(params: CollectionParams & { sequenceId: string }) {
    void goto(routeHelpers.toPointCloudLabeling(params));
}

/** Opens the details page of one item. The grid and the embedding plot both use it. */
export function openDetails(itemType: DetailsItemType, params: OpenDetailsParams) {
    const { itemId, ...collection } = params;
    switch (itemType) {
        case 'image':
            openImageDetails({ ...collection, sampleId: itemId });
            return;
        case 'video':
            openVideoDetails({ ...collection, sampleId: itemId });
            return;
        case 'annotation':
            openAnnotationDetails({ ...collection, annotationId: itemId });
            return;
        case 'sequence':
            openSequenceDetails({ ...collection, sequenceId: itemId });
    }
}
