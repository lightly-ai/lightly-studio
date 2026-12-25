import { derived, type Readable } from 'svelte/store';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';
import { toParamGetter, toParamStore, type HookParam } from '#lib/hooks/hookParam/index.ts';

interface SelectionSummary {
    selectedCount: Readable<number>;
    clearSelection: () => void;
}

export function useSelectionSummary(collectionId: HookParam<string>): SelectionSummary {
    const {
        selectedSampleIdsByCollection,
        selectedSampleAnnotationCropIds,
        clearSelectedSamples,
        clearSelectedSampleAnnotationCrops
    } = useGlobalStorage();

    const selectedCount = derived(
        [
            toParamStore(collectionId),
            selectedSampleIdsByCollection,
            selectedSampleAnnotationCropIds
        ],
        ([$collectionId, $selectedSampleIdsByCollection, $selectedSampleAnnotationCropIds]) => {
            const cropIds = $selectedSampleAnnotationCropIds[$collectionId] ?? new Set<string>();
            if (cropIds.size !== 0) {
                // If there are selected annotation crops, we display their count.
                // This is a special case we have to handle because sample and annotation
                // selection is stored separately in the global storage.
                return cropIds.size;
            } else {
                return $selectedSampleIdsByCollection[$collectionId]?.size ?? 0;
            }
        }
    );

    const clearSelection = () => {
        const currentCollectionId = toParamGetter(collectionId)();
        clearSelectedSamples(currentCollectionId);
        clearSelectedSampleAnnotationCrops(currentCollectionId);
    };

    return { selectedCount, clearSelection };
}
