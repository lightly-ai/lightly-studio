import { getEgoMotionOptions } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import { createQuery } from '@tanstack/svelte-query';

/** Loads the ego motion of the active sequence while `enabled` is set. */
export function useEgoMotion(
    getParams: () => { datasetId: string; sequenceId: string; enabled: boolean }
) {
    const query = createQuery(() => {
        const { datasetId, sequenceId, enabled } = getParams();
        return {
            ...getEgoMotionOptions({
                path: { dataset_id: datasetId, sequence_id: sequenceId }
            }),
            enabled: enabled && Boolean(datasetId) && Boolean(sequenceId)
        };
    });
    return { query };
}
