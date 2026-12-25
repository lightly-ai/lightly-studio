import type { ConfusionCell, MetadataFilter } from '#lib/api/lightly_studio_local/index.ts';
import type { ImageSortExpr } from '#lib/hooks/useImagesInfinite/types.d.ts';
import type { DimensionBounds } from '#lib/services/loadDimensionBounds.ts';

export interface ImagesFilterHashParams {
    annotationLabelIds: string[];
    queryExpression: string | undefined;
    tagIds: Set<string>;
    dimensions: DimensionBounds | null;
    metadataFilters: MetadataFilter[];
    textQuery: string | undefined;
    confusionCell: ConfusionCell | null | undefined;
    namedFilters: Record<string, string[]> | null | undefined;
    /** The selected annotation sources, or undefined when the "No annotations" filter is off. */
    unannotatedSourceIds: string[] | undefined;
    sortBy: ImageSortExpr[] | null;
    /** Whether a sampling preview puts its samples first in the grid. */
    samplingPreview: boolean;
}

/** Returns the key of the image filters. The scroll position is saved for each key. */
export function getImagesFilterHash(params: ImagesFilterHashParams): string {
    const parts = [
        params.annotationLabelIds.join(','),
        params.queryExpression,
        Array.from(params.tagIds).join(','),
        `${params.dimensions?.min_width}-${params.dimensions?.max_width}`,
        `${params.dimensions?.min_height}-${params.dimensions?.max_height}`,
        JSON.stringify(params.metadataFilters),
        params.textQuery,
        params.confusionCell ? JSON.stringify(params.confusionCell) : undefined,
        params.namedFilters ? JSON.stringify(params.namedFilters) : undefined,
        params.unannotatedSourceIds && `unannotated:${params.unannotatedSourceIds.join(',')}`,
        JSON.stringify(params.sortBy),
        params.samplingPreview ? 'sampling-preview' : undefined
    ];

    return parts.filter(Boolean).join('|');
}
