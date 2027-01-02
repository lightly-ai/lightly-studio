import type { CollectionViewWithCount } from '#lib/api/lightly_studio_local/index.ts';
import { readCollection } from '#lib/api/lightly_studio_local/sdk.gen.ts';

export async function fetchCollection(collection_id: string): Promise<CollectionViewWithCount> {
    const { data } = await readCollection({ path: { collection_id }, throwOnError: true });
    return data;
}
