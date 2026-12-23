import {
    buildCategoricalComparisonBuckets,
    buildCategoricalComparisonSeries,
    buildTagHistogramSeries,
    type DistributionSource
} from '#lib/components/DatasetDistributionPanel/index.ts';
import type { CategoricalMetadataBucket } from '#lib/hooks/useCategoricalMetadataDistribution/index.ts';
import type { SampleTagMetadataDistributions } from '#lib/hooks/useMetadataDistributionsBySampleTags/index.ts';
import type { HistogramData, HistogramRange } from '#lib/components/Histogram/index.ts';
import type { CategoricalMetadataValue } from '#lib/services/types.ts';

/** The metadata-key descriptors the collection reports. */
interface MetadataInfo {
    name: string;
    type: string;
}

/** A sample tag as the comparison select offers it. */
interface ComparisonTagItem {
    value: string;
    label: string;
}

/**
 * Metadata keys whose values are categorical.
 */
export const selectCategoricalMetadataKeys = (metadataInfo: MetadataInfo[] | undefined): string[] =>
    (metadataInfo ?? [])
        .filter((info) => info.type === 'string' || info.type === 'boolean')
        .map((info) => info.name);

/** Numeric keys remain selectable before their histograms have loaded. */
export const selectNumericMetadataKeys = (metadataInfo: MetadataInfo[] | undefined): string[] =>
    (metadataInfo ?? [])
        .filter((info) => info.type === 'integer' || info.type === 'float')
        .map((info) => info.name);

/** The selected comparison tags, in the order the select offers them. */
export const selectComparisonSampleTags = (
    items: ComparisonTagItem[],
    selectedIds: string[]
): { id: string; label: string }[] =>
    items
        .filter(({ value }) => selectedIds.includes(value))
        .map(({ value, label }) => ({ id: value, label }));

interface CategoricalQueryState {
    isFetching: boolean;
    data: Record<string, unknown> | undefined;
}

/**
 * Splits the fetch state of the categorical queries of one field. The panel waits while a
 * query has nothing to show for the field ("loading"), for example on the first load or after
 * a field switch. When the old bars are still for this field, for example after a filter
 * change, they stay on screen ("updating").
 */
export const selectCategoricalFetchState = (
    queries: CategoricalQueryState[],
    field: string | undefined
): { loading: boolean; updating: boolean } => {
    if (field === undefined) return { loading: false, updating: false };
    const fetching = queries.filter((query) => query.isFetching);
    const loading = fetching.some((query) => query.data?.[field] === undefined);
    return { loading, updating: !loading && fetching.length > 0 };
};

interface MetadataDistributionSourceParams {
    /** Numeric distributions for the current view, keyed by group ID. */
    histograms: Record<string, HistogramData>;
    /**
     * Built-in fields of the samples, such as the image width. They are listed in an "Image"
     * section before the metadata keys, which are then listed in a "Custom" section.
     */
    imageFields?: { id: string; label: string }[];
    /** Numeric metadata keys remain selectable before their histogram loads. */
    numericKeys: string[];
    /** Metadata keys that hold categorical values, in the order to show them. */
    categoricalKeys: string[];
    /** Categorical distributions for the current view, keyed by metadata key. */
    categorical: Record<string, CategoricalMetadataBucket[]>;
    /**
     * The same distributions with every sidebar filter applied, for the
     * background bars. Undefined while that second request is still in flight -
     * the panel then defers the background rather than drawing it at zero.
     */
    filteredCategorical?: Record<string, CategoricalMetadataBucket[]>;
    /** Active numeric filter per group ID; bins outside it render dimmed. */
    selectedRanges: Record<string, HistogramRange | undefined>;
    /** Active categorical filter per key. */
    selectedValues: Record<string, CategoricalMetadataValue[] | undefined>;
    /** Per-tag distributions backing the comparison series. */
    tagDistributions: SampleTagMetadataDistributions[];
    /** What the counts count, for the panel header and chart summaries. Default: samples. */
    valueNoun?: string;
    /** Whether the current view's categorical request is in flight. */
    categoricalLoading?: boolean;
    categoricalUpdating?: boolean;
    numericLoading?: boolean;
    /** Message for a failed categorical request for the current view. */
    categoricalError?: string;
    /** Whether the per-tag comparison requests are in flight. */
    comparisonLoading?: boolean;
    /** Message for a failed per-tag comparison request. */
    comparisonError?: string;
}

/**
 * The distribution panel's "Metadata" source: one group per image field and metadata key,
 * each rendering as a histogram (numeric) or a bar chart (categorical), with the
 * selected sample tags layered on as comparison series.
 *
 * Returns null when there is nothing to show, so the panel's source
 * picker does not offer a source that can never show anything.
 */
export function buildMetadataDistributionSource(
    params: MetadataDistributionSourceParams
): DistributionSource | null {
    const imageFields = params.imageFields ?? [];
    const numericKeys = params.numericKeys;
    if (imageFields.length === 0 && numericKeys.length === 0 && params.categoricalKeys.length === 0)
        return null;

    const metadataSection = imageFields.length > 0 ? 'Custom' : undefined;

    return {
        id: 'metadata',
        label: 'Metadata',
        groupLabel: 'Metadata key',
        valueNoun: params.valueNoun ?? 'samples',
        comparisonLoading: params.comparisonLoading,
        comparisonError: params.comparisonError,
        groups: [
            ...imageFields.map(({ id, label }) => ({
                ...buildNumericGroup(params, id),
                label,
                section: 'Image'
            })),
            ...numericKeys.map((key) => ({
                ...buildNumericGroup(params, key),
                section: metadataSection
            })),
            ...params.categoricalKeys.map((key) => ({
                ...buildCategoricalGroup(params, key),
                section: metadataSection
            }))
        ]
    };
}

const buildNumericGroup = (params: MetadataDistributionSourceParams, key: string) => ({
    id: key,
    label: key,
    histogram: params.histograms[key],
    loading: params.numericLoading,
    histogramSeries: buildTagHistogramSeries(params.tagDistributions, key),
    // Highlight the active filter range; bins outside it dim.
    selectedRange: params.selectedRanges[key]
});

const buildCategoricalGroup = (params: MetadataDistributionSourceParams, key: string) => ({
    id: key,
    label: key,
    categorical: {
        buckets: params.categorical[key] ?? [],
        // undefined until the filtered query has returned so the distribution
        // panel waits before showing background bars.
        filteredBuckets: params.filteredCategorical?.[key],
        // Values only a comparison tag holds still need something to filter on.
        comparisonBuckets: buildCategoricalComparisonBuckets(params.tagDistributions, key),
        selectedValues: params.selectedValues[key] ?? [],
        loading: params.categoricalLoading,
        updating: params.categoricalUpdating,
        error: params.categoricalError
    },
    comparisonSeries: buildCategoricalComparisonSeries(params.tagDistributions, key)
});
