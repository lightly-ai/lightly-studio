import { createMutation } from '@tanstack/svelte-query';
import { previewSamplingMutation } from '$lib/api/lightly_studio_local/@tanstack/svelte-query.gen';
import { useGlobalStorage, usePostHog } from '$lib/hooks';
import type { PanelGoal } from '../samplingGoals';

export function useSamplingPreview(goal: () => PanelGoal, onPreview: (ids: string[]) => void) {
    const { clearSelectAllSnapshot, setAllSelectedSampleIds } = useGlobalStorage();
    const { trackEvent } = usePostHog();
    return createMutation(() => ({
        ...previewSamplingMutation(),
        onSuccess: (ids, { path, signal, body }) => {
            if (signal?.aborted || !ids.length) return;
            onPreview(ids);
            clearSelectAllSnapshot(path.collection_id);
            setAllSelectedSampleIds(path.collection_id, new Set(ids));
            trackEvent('sampling_preview_created', {
                collection_id: path.collection_id,
                goal: goal(),
                has_preselection: Boolean(body.preselected_tag_id),
                strategies: body.strategies.map((strategy) => strategy.strategy_name),
                scope: 'current_view',
                sample_count: ids.length
            });
        }
    }));
}
