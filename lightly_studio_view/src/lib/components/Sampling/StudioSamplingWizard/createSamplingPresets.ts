import { createStrategyInstance } from '$lib/hooks';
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
    return (goal: PanelGoal, objectSource: string | undefined, eligible: boolean) => {
        if (goal !== 'diverse' || objectSource === undefined) return presets[goal];
        if (!eligible) return [];
        return [{ ...objects, params: { ...objects.params, annotation_source_id: objectSource } }];
    };
}
