import { useDimensions } from '#lib/hooks/useDimensions/useDimensions.ts';
import type { LayoutLoad, LayoutLoadEvent } from './$types';

import { useTags } from '#lib/hooks/useTags/useTags.ts';
import { useGlobalStorage } from '#lib/hooks/useGlobalStorage.ts';

export type LayoutLoadResult = {
    samplesSelectedTagsIds: ReturnType<typeof useTags>['tagsSelected'];
    samplesDimensions: ReturnType<typeof useDimensions>['dimensionsValues'];
    samplesTextEmbedding: ReturnType<typeof useGlobalStorage>['textEmbedding'];
};

export const load: LayoutLoad = async ({
    params: { collection_id }
}: LayoutLoadEvent): Promise<LayoutLoadResult> => {
    const { textEmbedding } = useGlobalStorage();

    const { tagsSelected } = useTags({
        collection_id: collection_id as string
    });

    const { dimensionsValues } = useDimensions();

    return {
        samplesSelectedTagsIds: tagsSelected,
        samplesDimensions: dimensionsValues,
        samplesTextEmbedding: textEmbedding
    };
};
