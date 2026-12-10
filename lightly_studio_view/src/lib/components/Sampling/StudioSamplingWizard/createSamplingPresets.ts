import { createStrategyInstance } from '$lib/hooks';
import { isStrategyInstanceValid } from '$lib/hooks/useStrategyBuilder';
import type { PanelGoal } from '../samplingGoals';

export function createSamplingPresets() {
    const typical = createStrategyInstance('typicality');
    const outliers = structuredClone(typical);
    outliers.params.strength = -1;
    const presets = {
        diverse: [createStrategyInstance('diversity')],
        typical: [typical],
        outliers: [outliers]
    };
    const objects = createStrategyInstance('subpart_diversity');
    const deduplication = createStrategyInstance('deduplication');
    return (
        goal: PanelGoal,
        objectSource: string | undefined,
        eligible: boolean,
        minimumDistance: number
    ) => {
        if (goal === 'deduplicate') {
            const instance = {
                ...deduplication,
                params: {
                    ...deduplication.params,
                    stopping_condition_minimum_distance: minimumDistance
                }
            };
            return isStrategyInstanceValid(instance) ? [instance] : [];
        }
        if (goal !== 'diverse' || objectSource === undefined) return presets[goal];
        if (!eligible) return [];
        return [{ ...objects, params: { ...objects.params, annotation_source_id: objectSource } }];
    };
}
