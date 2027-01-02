import type { SamplingPreviewRequest } from '#lib/api/lightly_studio_local/types.gen.ts';
import type { StrategyInstance } from '#lib/hooks/useStrategyBuilder/index.ts';
import { getMetadataComputations } from './getMetadataComputations';
import { toApiStrategy } from './strategyApiMapping';

export interface SamplingRequestParams {
    instances: StrategyInstance[];
    nSamplesToSelect: number;
    selectionFilter: SamplingPreviewRequest['filter'];
    preselectedTagId?: string;
    expectedPreselectedCount?: number;
    similaritySearch?: boolean;
}

export function buildSamplingRequest({
    instances,
    nSamplesToSelect,
    selectionFilter,
    preselectedTagId,
    expectedPreselectedCount,
    similaritySearch
}: SamplingRequestParams): SamplingPreviewRequest {
    return {
        n_samples_to_select: nSamplesToSelect,
        strategies: instances.map(toApiStrategy),
        metadata_computations: getMetadataComputations(instances),
        filter: selectionFilter ?? undefined,
        preselected_tag_id: preselectedTagId,
        expected_preselected_count: expectedPreselectedCount,
        similarity_search: similaritySearch
    };
}
