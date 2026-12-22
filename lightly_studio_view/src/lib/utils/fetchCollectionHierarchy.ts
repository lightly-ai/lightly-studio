import type { CollectionView } from '#lib/api/lightly_studio_local/index.ts';
import { readCollectionHierarchy } from '#lib/api/lightly_studio_local/sdk.gen.ts';

export async function fetchCollectionHierarchy(dataset_id: string): Promise<CollectionView[]> {
    const { data } = await readCollectionHierarchy({
        path: { collection_id: dataset_id },
        throwOnError: true
    });
    return data;
}
