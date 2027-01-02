import { createMutation } from '@tanstack/svelte-query';
import { previewSamplingMutation } from '#lib/api/lightly_studio_local/@tanstack/svelte-query.gen.ts';
import { useGlobalStorage, usePostHog } from '#lib/hooks/index.ts';
import type { SamplingGoalSelection } from '../samplingGoals';

export function useSamplingPreview(
    goal: () => SamplingGoalSelection,
    onResult: (signal: AbortSignal, publish: () => string[]) => void
) {
    const { clearSelectAllSnapshot, setAllSelectedSampleIds } = useGlobalStorage();
    const { trackEvent } = usePostHog();
    return createMutation(() => ({
        ...previewSamplingMutation(),
        onSuccess: (ids, { path, signal, body }) => {
            if (!signal || signal.aborted || !ids.length) return;
            onResult(signal, () => {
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
                return ids;
            });
        }
    }));
}
