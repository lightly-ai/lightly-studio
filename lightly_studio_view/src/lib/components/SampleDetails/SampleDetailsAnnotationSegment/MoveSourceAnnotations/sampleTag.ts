import { addSampleIdsToTagId, removeTagFromSample } from '$lib/api/lightly_studio_local';

export interface SampleTag {
    add: () => Promise<void>;
    remove: () => Promise<void>;
}

/** Adds a sample to a tag and removes it again. Both throw when the request fails. */
export const createSampleTag = ({
    collectionId,
    sampleId,
    tagId
}: {
    collectionId: string;
    sampleId: string;
    tagId: string;
}): SampleTag => ({
    add: async () => {
        await addSampleIdsToTagId({
            path: { collection_id: collectionId, tag_id: tagId },
            body: { sample_ids: [sampleId] },
            throwOnError: true
        });
    },
    remove: async () => {
        await removeTagFromSample({
            path: { collection_id: collectionId, sample_id: sampleId, tag_id: tagId },
            throwOnError: true
        });
    }
});
