import type { SamplingPreviewRequest } from '$lib/api/lightly_studio_local/types.gen';
import type { StrategyInstance } from '$lib/hooks/useStrategyBuilder';
import { getMetadataComputations } from './getMetadataComputations';
import { toApiStrategy } from './strategyApiMapping';

export interface SamplingRequestParams {
    instances: StrategyInstance[];
    nSamplesToSelect: number;
    selectionFilter: SamplingPreviewRequest['filter'];
    preselectedTagId?: string;
    similaritySearch?: boolean;
}

export function buildSamplingRequest({
    instances,
    nSamplesToSelect,
    selectionFilter,
    preselectedTagId,
    similaritySearch
}: SamplingRequestParams): SamplingPreviewRequest {
    return {
        n_samples_to_select: nSamplesToSelect,
        strategies: instances.map(toApiStrategy),
        metadata_computations: getMetadataComputations(instances),
        filter: selectionFilter ?? undefined,
        preselected_tag_id: preselectedTagId,
        similarity_search: similaritySearch
    };
}
