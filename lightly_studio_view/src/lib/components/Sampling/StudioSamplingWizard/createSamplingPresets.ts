import { createStrategyInstance } from '#lib/hooks/index.ts';
import { isMetadataGoal, metadataPreset } from './MetadataGoalSettings/metadataGoals';
import type { PresetSettings } from './useSamplingRequest.svelte';

export function createSamplingPresets() {
    const typical = createStrategyInstance('typicality');
    const outliers = structuredClone(typical);
    outliers.params.strength = -1;
    const presets = {
        diverse: [createStrategyInstance('diversity')],
        typical: [typical],
        outliers: [outliers]
    };
    const similarity = createStrategyInstance('similarity');
    const objects = createStrategyInstance('subpart_diversity');
    const deduplication = createStrategyInstance('deduplication');
    return (
        { goal, objectSource, minimumDistance, numericStrength, exampleTagId }: PresetSettings,
        field: string | undefined
    ) => {
        if (isMetadataGoal(goal)) return metadataPreset(goal, field, numericStrength);
        if (goal === 'similar') {
            if (!exampleTagId) return [similarity];
            return [
                {
                    ...similarity,
                    // Different example tags need independent similarity metadata.
                    id: exampleTagId,
                    params: { ...similarity.params, query_tag_id: exampleTagId }
                }
            ];
        }
        if (goal === 'deduplicate') {
            const instance = {
                ...deduplication,
                params: {
                    ...deduplication.params,
                    stopping_condition_minimum_distance: minimumDistance
                }
            };
            return [instance];
        }
        if (goal !== 'diverse' || objectSource === undefined) return presets[goal];
        return [{ ...objects, params: { ...objects.params, annotation_source_id: objectSource } }];
    };
}
