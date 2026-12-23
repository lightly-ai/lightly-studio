import { fromStore } from 'svelte/store';
import type { SamplingRequest } from '#lib/api/lightly_studio_local/types.gen.ts';
import { useImageFilters } from '#lib/hooks/useImageFilters/useImageFilters.ts';
import { useMcapSequenceFilters } from '#lib/hooks/useMcapSequenceFilters/useMcapSequenceFilters.ts';
import { useVideoFilters } from '#lib/hooks/useVideoFilters/useVideoFilters.ts';

export function useSelectionFilter(
    getIsVideoCollection: () => boolean,
    getIsSequenceCollection: () => boolean = () => false
) {
    const image = fromStore(useImageFilters().imageFilter);
    const video = fromStore(useVideoFilters().videoFilter);
    const sequence = fromStore(useMcapSequenceFilters().mcapSequenceFilter);

    function buildSelectionFilter(): SamplingRequest['filter'] {
        if (getIsSequenceCollection()) {
            const f = sequence.current;
            return f ? { ...f, filter_type: 'mcap_sequence' } : null;
        }
        if (getIsVideoCollection()) {
            const f = video.current;
            return f ? { ...f, filter_type: 'video' } : null;
        }
        const f = image.current;
        return f ? { ...f, filter_type: 'image' } : null;
    }

    return { buildSelectionFilter };
}
