import { createMutation } from '@tanstack/svelte-query';
import { previewSamplingMutation } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import { useGlobalStorage, usePostHog } from '$lib/hooks';

export interface SamplingPreview {
    collectionId: string;
    ids: string[];
}

export function useSamplingPreview(onPreview: (snapshot: SamplingPreview) => void) {
    const { clearSelectAllSnapshot, setAllSelectedSampleIds } = useGlobalStorage();
    const { trackEvent } = usePostHog();
    return createMutation(() => ({
        ...previewSamplingMutation(),
        onSuccess: (ids, { path, signal }) => {
            if (signal?.aborted || !ids.length) return;
            onPreview({ collectionId: path.collection_id, ids });
            clearSelectAllSnapshot(path.collection_id);
            setAllSelectedSampleIds(path.collection_id, new Set(ids));
            trackEvent('sampling_preview_created', {
                collection_id: path.collection_id,
                goal: 'diverse',
                scope: 'current_view',
                sample_count: ids.length
            });
        }
    }));
}
