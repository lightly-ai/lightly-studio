import type { CollectionView } from '#lib/api/lightly_studio_local/index.ts';

type NamedCollection = Pick<CollectionView, 'collection_id' | 'name'>;

/**
 * Returns the name of the dataset, the root collection with the ID `datasetId`, from the
 * collections that the page loaded.
 */
export function getDatasetName(
    collections: (NamedCollection | undefined)[],
    datasetId: string | undefined
): string | undefined {
    return collections.find((collection) => collection?.collection_id === datasetId)?.name;
}
