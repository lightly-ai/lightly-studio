import { derived, writable, type Readable } from 'svelte/store';
import type { EmbeddingRegion } from '#lib/api/lightly_studio_local/index.ts';

// The plot narrows the grid with a drawn region or with single picked samples, never both.
export interface PlotSelection {
    embeddingRegion: EmbeddingRegion | null;
    sampleIds: string[];
}

export const EMPTY_PLOT_SELECTION: PlotSelection = { embeddingRegion: null, sampleIds: [] };

// Per-collection count of items currently selected by the embedding-plot lasso/rectangle.
const selectionCountByCollection = writable<Record<string, number>>({});

export function setPlotSelectionCount(collectionId: string, count: number): void {
    selectionCountByCollection.update((counts) => ({ ...counts, [collectionId]: count }));
}

export function clearPlotSelectionCount(collectionId: string): void {
    selectionCountByCollection.update((counts) => {
        if (!(collectionId in counts)) {
            return counts;
        }
        const next = { ...counts };
        delete next[collectionId];
        return next;
    });
}

export function clearPlotSelectionForCollection(
    collectionId: string,
    setRangeSelectionForCollection: (collectionId: string, selection: null) => void
): void {
    setRangeSelectionForCollection(collectionId, null);
    clearPlotSelectionCount(collectionId);
}

export function getPlotSelectionCount(collectionId: Readable<string>): Readable<number> {
    return derived(
        [selectionCountByCollection, collectionId],
        ([$counts, $collectionId]) => $counts[$collectionId] ?? 0
    );
}
