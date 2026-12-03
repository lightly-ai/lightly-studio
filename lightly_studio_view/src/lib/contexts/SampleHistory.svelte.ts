import type { HistoryGhost } from '$lib/components/SampleHistory/sampleHistoryRows';
import { getContext, setContext } from 'svelte';

export type SampleHistoryImage = { url: string; width: number; height: number };

export type SampleHistoryContext = {
    // The old shape of the hovered history row, drawn on the image.
    ghost: HistoryGhost | null;
    labelName: string | null;
    // The annotation of the hovered history row. The image dims the other annotations.
    annotationId: string | null;
    // The image of the shown sample, cropped in expanded history rows.
    image: SampleHistoryImage | null;
};

const CONTEXT_KEY = 'sample-history';

export function createSampleHistoryContext(): SampleHistoryContext {
    const context: SampleHistoryContext = $state({
        ghost: null,
        labelName: null,
        annotationId: null,
        image: null
    });
    setContext(CONTEXT_KEY, context);
    return context;
}

// Undefined where no SampleDetailsPanel is above the component.
export function useSampleHistoryContext(): SampleHistoryContext | undefined {
    return getContext<SampleHistoryContext | undefined>(CONTEXT_KEY);
}
