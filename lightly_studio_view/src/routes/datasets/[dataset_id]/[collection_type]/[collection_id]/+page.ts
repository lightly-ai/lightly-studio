import { error, redirect } from '@sveltejs/kit';
import { SampleType } from '#lib/api/lightly_studio_local/index.ts';
import { routeHelpers } from '#lib/routes.ts';
import type { PageLoad } from './$types';

const sampleTypeRoutes: Partial<
    Record<SampleType, (datasetId: string, collectionType: string, collectionId: string) => string>
> = {
    [SampleType.VIDEO]: routeHelpers.toVideos,
    [SampleType.VIDEO_FRAME]: routeHelpers.toFrames,
    [SampleType.IMAGE]: routeHelpers.toImages,
    [SampleType.ANNOTATION]: routeHelpers.toAnnotations,
    [SampleType.CAPTION]: routeHelpers.toCaptions,
    [SampleType.GROUP]: routeHelpers.toGroups,
    [SampleType.SEQUENCE]: routeHelpers.toMcapSequences
};

export const load: PageLoad = async ({ parent, params }) => {
    const { collection } = await parent();
    const datasetId = params.dataset_id;

    if (!collection) {
        error(500, 'Collection not loaded by layout');
    }

    const routeBuilder = sampleTypeRoutes[collection.sample_type];
    if (!routeBuilder) {
        error(404, `Unknown sample type: ${collection.sample_type}`);
    }

    redirect(
        307,
        routeBuilder(datasetId, collection.sample_type.toLowerCase(), collection.collection_id)
    );
};
