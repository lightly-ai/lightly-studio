import { ApiError } from '$lib/api/ApiError';
import { createSampling, type SamplingPreviewRequest } from '$lib/api/lightly_studio_local';
import { usePostHog } from '$lib/hooks';

export interface CurrentViewRequest {
    body: SamplingPreviewRequest;
    filteredCount: number;
}

export function useSaveCurrentView(collectionId: string) {
    const { trackEvent } = usePostHog();
    return async (name: string, { body, filteredCount }: CurrentViewRequest) => {
        const properties = {
            collection_id: collectionId,
            strategies: body.strategies.map((strategy) => strategy.strategy_name),
            n_samples: body.n_samples_to_select,
            filtered_sample_count: filteredCount,
            trigger: 'sampling_panel'
        };
        trackEvent('sampling_submitted', properties);
        try {
            const { data } = await createSampling({
                path: { collection_id: collectionId },
                body: { ...body, sampling_result_tag_name: name },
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
