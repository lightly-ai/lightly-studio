import { getMcapSequenceSampleIds } from '$lib/api/lightly_studio_local/sdk.gen';
import type { McapSequenceFilter } from '$lib/api/lightly_studio_local/types.gen';

export async function fetchSampleIdsForMcapSequences(
    collectionId: string,
    filter: McapSequenceFilter | null
): Promise<string[]> {
    const { data } = await getMcapSequenceSampleIds({
        path: { collection_id: collectionId },
        body: { filter },
        // A failed request must reach the error toast, not select no sequences.
        throwOnError: true
    });
    return data ?? [];
}
