import { ApiError } from '#lib/api/ApiError.ts';
import {
    createSampling,
    type SamplingPreviewRequest
} from '#lib/api/lightly_studio_local/index.ts';
import { usePostHog } from '#lib/hooks/index.ts';
import type { SamplingGoalSelection } from '../../samplingGoals';

export interface CurrentViewRequest {
    body: SamplingPreviewRequest;
    filteredCount: number;
    goal: SamplingGoalSelection;
}

export function useSaveCurrentView(collectionId: string) {
    const { trackEvent } = usePostHog();
    return async (name: string, { body, filteredCount, goal }: CurrentViewRequest) => {
        const properties = {
            collection_id: collectionId,
            goal,
            has_preselection: Boolean(body.preselected_tag_id),
            strategies: body.strategies.map((strategy) => strategy.strategy_name),
            n_samples: body.n_samples_to_select,
            filtered_sample_count: filteredCount,
            trigger: 'sampling_panel'
        };
        trackEvent('sampling_submitted', properties);
        try {
            const { data } = await createSampling({
                path: { collection_id: collectionId },
                body: {
                    ...body,
                    sampling_result_tag_name: name,
                    require_new_tag: body.preselected_tag_id ? true : undefined
                },
                throwOnError: true
            });
            trackEvent('sampling_triggered', { ...properties, success: true, error_message: null });
            return data;
        } catch (error) {
            trackEvent('sampling_triggered', {
                ...properties,
                success: false,
                error_message:
                    error instanceof ApiError ? 'HTTP ' + error.status : 'Sampling request failed'
            });
            throw error;
        }
    };
}
