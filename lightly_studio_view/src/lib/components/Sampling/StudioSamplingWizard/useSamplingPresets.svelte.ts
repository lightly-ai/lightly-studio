import { createStrategyInstance, useAnnotationCollections } from '$lib/hooks';
import { croppableAnnotationSources } from '../croppableAnnotationSources';
import type { PanelGoal } from '../samplingGoals';

export function useSamplingPresets(collectionId: () => string, onchange: () => void) {
    let goal = $state<PanelGoal>('diverse');
    const collections = useAnnotationCollections(() => ({ collectionId: collectionId() }));
    const sources = $derived(croppableAnnotationSources(collections.data ?? []));
    let objectSource = $state<string>();
    const typical = createStrategyInstance('typicality');
    const outliers = structuredClone(typical);
    outliers.params.strength = -1;
    const presets = {
        diverse: [createStrategyInstance('diversity')],
        typical: [typical],
        outliers: [outliers]
    };
    const objects = createStrategyInstance('subpart_diversity');
    const eligible = $derived(
        objectSource ? sources.some(({ id }) => id === objectSource) : sources.length > 0
    );
    const instances = $derived.by(() => {
        if (goal !== 'diverse' || objectSource === undefined) return presets[goal];
        if (!eligible) return [];
        return [{ ...objects, params: { ...objects.params, annotation_source_id: objectSource } }];
    });
    return {
        get sources() {
            return sources;
        },
        get objectSource() {
            return objectSource;
        },
        chooseObjectSource(value: string | undefined) {
            onchange();
            objectSource = value;
        },
        get goal() {
            return goal;
        },
        chooseGoal(value: PanelGoal) {
            onchange();
            goal = value;
        },
        get instances() {
            return instances;
        }
    };
}
