import { derived, readonly, writable, type Readable } from 'svelte/store';
import { toParamGetter, toParamStore, type HookParam } from '#lib/hooks/hookParam/index.ts';

export type PlotColorByType = 'annotation_label' | 'tags' | 'metadata';

interface UsePlotColorByTypeReturn {
    selectedColorByType: Readable<PlotColorByType | null>;
    setSelectedColorByType: (type: PlotColorByType | null) => void;
    clearSelectedColorByType: () => void;
}

const selectedColorByTypeByCollection = writable<Record<string, PlotColorByType | null>>({});

export function usePlotColorByType(collectionId: HookParam<string>): UsePlotColorByTypeReturn {
    const getCollectionId = toParamGetter(collectionId);
    const selectedColorByType = derived(
        [selectedColorByTypeByCollection, toParamStore(collectionId)],
        ([$selectedColorByTypeByCollection, $collectionId]) =>
            $selectedColorByTypeByCollection[$collectionId] ?? null
    );

    const setSelectedColorByType = (type: PlotColorByType | null) => {
        selectedColorByTypeByCollection.update((selectedByCollection) => ({
            ...selectedByCollection,
            [getCollectionId()]: type
        }));
    };

    const clearSelectedColorByType = () => {
        setSelectedColorByType(null);
    };

    return {
        selectedColorByType: readonly(selectedColorByType),
        setSelectedColorByType,
        clearSelectedColorByType
    };
}
