import { readCollections } from '#lib/api/lightly_studio_local/sdk.gen.ts';
import { error, redirect } from '@sveltejs/kit';

export const load = async () => {
    const { data } = await readCollections({ throwOnError: true });

    if (data.length === 0) {
        error(404, 'No datasets found');
    }
    const mostRecentRootDataset = data
        .filter((collection) => collection.parent_collection_id == null)
        .toSorted(
            (a, b) => new Date(b.created_at || 0).getTime() - new Date(a.created_at || 0).getTime()
        )[0];

    if (!mostRecentRootDataset?.collection_id) {
        throw new Error('No valid root collection found');
    }

    redirect(
        307,
        `/datasets/${mostRecentRootDataset.collection_id}/${mostRecentRootDataset.sample_type.toLowerCase()}/${mostRecentRootDataset.collection_id}`
    );
};
