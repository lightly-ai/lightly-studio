import { writable } from 'svelte/store';

const autoLabelCollectionId = writable<string | null>(null);

export function useAutoLabelDialog() {
    return {
        autoLabelCollectionId,
        openAutoLabelDialog: (collectionId: string) => autoLabelCollectionId.set(collectionId),
        closeAutoLabelDialog: () => autoLabelCollectionId.set(null)
    };
}
