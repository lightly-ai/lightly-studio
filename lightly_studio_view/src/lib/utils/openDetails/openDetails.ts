import { goto } from '$app/navigation';
import { useOnboarding } from '#lib/hooks/index.ts';
import { routeHelpers } from '#lib/routes.ts';

export type DetailsItemType = 'image' | 'video' | 'annotation' | 'sequence';

type ImageDetailsParams = Parameters<typeof routeHelpers.toSample>[0];
type VideoDetailsParams = Parameters<typeof routeHelpers.toVideosDetails>[0];
type AnnotationDetailsParams = Parameters<typeof routeHelpers.toSampleWithAnnotation>[0];
type SequenceDetailsParams = Parameters<typeof routeHelpers.toPointCloudLabeling>[0];

type OpenDetailsParams = Pick<
    ImageDetailsParams,
    'datasetId' | 'collectionType' | 'collectionId'
> & {
    itemId: string;
};

export function openImageDetails(params: ImageDetailsParams) {
    useOnboarding().dispatchOpeningSample(params.collectionId);
    void goto(routeHelpers.toSample(params));
}

export function openVideoDetails(params: VideoDetailsParams) {
    void goto(routeHelpers.toVideosDetails(params));
}

export function openAnnotationDetails(params: AnnotationDetailsParams) {
    void goto(routeHelpers.toSampleWithAnnotation(params));
}

export function openSequenceDetails(params: SequenceDetailsParams) {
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
