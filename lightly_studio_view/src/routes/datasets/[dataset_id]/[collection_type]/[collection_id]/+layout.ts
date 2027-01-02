import type {
    CollectionView,
    CollectionViewWithCount
} from '#lib/api/lightly_studio_local/index.ts';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import { routeHelpers } from '#lib/routes.ts';
import { fetchCollection, fetchCollectionHierarchy } from '#lib/utils/index.ts';
import { error, redirect } from '@sveltejs/kit';
import { validate as validateUUID } from 'uuid';

import type { LayoutLoad, LayoutLoadEvent } from './$types';

export type LayoutLoadResult = {
    collection: CollectionViewWithCount;
    collectionHierarchy: CollectionView[];
    globalStorage: ReturnType<typeof useGlobalStorage>;
    sampleSize: ReturnType<typeof useGlobalStorage>['sampleSize'];
};

export const load: LayoutLoad = async ({
    params: { dataset_id, collection_type, collection_id }
}: LayoutLoadEvent): Promise<LayoutLoadResult> => {
    // If we have some invalid params, we should just redirect to the home page
    if (!validateUUID(dataset_id) || !validateUUID(collection_id)) {
        redirect(307, routeHelpers.toHome());
    }

    const collectionData = await fetchCollection(collection_id);

    // If collection type does not match the sample type
    if (collectionData.sample_type.toLowerCase() !== collection_type.toLowerCase()) {
        redirect(
            307,
            routeHelpers.toCollectionHome(
                dataset_id,
                collectionData.sample_type.toLowerCase(),
                collection_id
            )
        );
    }

    let collectionHierarchy: CollectionView[] = [];

    if (collection_id !== dataset_id) {
        const hierarchy = await fetchCollectionHierarchy(dataset_id);

        if (!hierarchy.some((collection) => collection.collection_id === collection_id)) {
            error(404, `Collection ${collection_id} does not belong to dataset ${dataset_id}`);
        }
        collectionHierarchy = hierarchy;
    }

    const globalStorage = useGlobalStorage();

    return {
        collection: collectionData,
        collectionHierarchy,
        globalStorage,
        sampleSize: globalStorage.sampleSize
    };
};
