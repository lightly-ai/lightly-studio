import type { CategoryCount } from '#lib/components/BarChart/index.ts';
import type { CategoricalMetadataBucket } from '#lib/hooks/useCategoricalMetadataDistribution/types.ts';
import type { CategoricalMetadataValue } from '#lib/services/types.ts';
import { MISSING_CATEGORICAL_VALUE, OTHER_CATEGORICAL_VALUE } from '#lib/services/types.ts';
import type { DistributionSource } from './types';
import { longTail } from '#lib/components/BarChart/BarChart.testHelpers.ts';
import {
    normal as numericConfidence,
    skewed as numericBrightness
} from '#lib/components/Histogram/Histogram.testHelpers.ts';

/**
 * Prototype fixtures showing how the distribution panel generalises beyond
 * class labels. Each source produces the same `CategoryCount[]` shape, so the
 * existing bar-chart / sort / top-N / orientation UI is reused unchanged — only
 * the source of the counts differs. Used by Storybook to answer "how would this
 * extend to tags, metadata keys, or eval data?".
 */

function counts(entries: [string, number][]): CategoryCount[] {
    return entries.map(([label, count]) => ({ label, count }));
}

/** Distribution of samples across dataset tags. */
const tags: CategoryCount[] = counts([
    ['reviewed', 3820],
    ['train_split', 3110],
    ['hard_case', 1240],
    ['val_split', 640],
    ['to_relabel', 415],
    ['occluded', 288],
    ['blurry', 132],
    ['duplicate', 47]
]);

/** Several metadata keys, each with its own value distribution. */
const metadataWeather: CategoryCount[] = counts([
    ['clear', 4180],
    ['cloudy', 2260],
    ['rain', 980],
    ['fog', 410],
    ['snow', 190],
    ['night', 120]
]);

const metadataCamera: CategoryCount[] = counts([
    ['cam_front', 2600],
    ['cam_front_left', 1450],
    ['cam_front_right', 1420],
    ['cam_back', 1380],
    ['cam_back_left', 900],
    ['cam_back_right', 880]
]);

const metadataSplit: CategoryCount[] = counts([
    ['train', 6100],
    ['val', 1300],
    ['test', 740]
]);

/** Per-class evaluation metric (average precision, ×100 for readability). */
const evalAP: CategoryCount[] = counts([
    ['car', 91],
    ['person', 84],
    ['bicycle', 77],
    ['truck', 73],
    ['bus', 69],
    ['traffic_light', 58],
    ['stop_sign', 52],
    ['motorcycle', 44]
]);

/** Confusion / error counts from an eval run. */
const evalErrors: CategoryCount[] = counts([
    ['true_positive', 8420],
    ['false_positive', 1310],
    ['false_negative', 940],
    ['misclassified', 512],
    ['duplicate_pred', 176]
]);

function categoricalBuckets(
    entries: [string | boolean | null, number][]
): CategoricalMetadataBucket[] {
    return entries.map(([value, count], i) => {
        const id = String(i);
        if (value === null || value === MISSING_CATEGORICAL_VALUE)
            return { id, kind: 'missing', value: null, label: '(missing)', count };
        if (value === OTHER_CATEGORICAL_VALUE)
            return { id, kind: 'other', label: 'Other (aggregated)', count };
        return { id, kind: 'value', value, label: String(value), count };
    });
}

/** Location-type metadata: urban / rural classification per sample. */
const locationTypeBuckets = categoricalBuckets([
    ['city', 5840],
    ['suburban', 3210],
    ['rural', 2470],
    ['village', 1390],
    ['town', 980],
    ['industrial', 540],
    ['highway', 420],
    [null, 115]
]);

/** Same distribution with an active filter on city + rural (foreground bars). */
const locationTypeFilteredBuckets = categoricalBuckets([
    ['city', 2910],
    ['suburban', 3210],
    ['rural', 1230],
    ['village', 1390],
    ['town', 980],
    ['industrial', 540],
    ['highway', 420],
    [null, 115]
]);

/**
 * A field cut off by the backend's top-N limit and missing from some samples, so
 * the `__other__` and `__missing__` aggregates carry the rest of its total.
 */
export const truncatedCategoricalBuckets = categoricalBuckets([
    ['city', 5840],
    ['suburban', 3210],
    ['rural', 2470],
    [OTHER_CATEGORICAL_VALUE, 1830],
    [MISSING_CATEGORICAL_VALUE, 650]
]);

/**
 * A metadata-only source list with a numeric key first, so the histogram
 * rendering is visible immediately. Switching to `weather` demonstrates the
 * numeric ↔ categorical chart swap within one source.
 */
export const numericMetadataSources: DistributionSource[] = [
    {
        id: 'metadata',
        label: 'Metadata',
        groupLabel: 'Metadata key',
        valueNoun: 'samples',
        groups: [
            { id: 'confidence', label: 'confidence (numeric)', histogram: numericConfidence },
            { id: 'brightness', label: 'brightness (numeric)', histogram: numericBrightness },
            { id: 'weather', label: 'weather', data: metadataWeather }
        ]
    }
];

/**
 * Single-source fixture for the categorical metadata story. Shows:
 * - value / missing bucket kinds
 * - active filter selection (city + rural) with filtered counts as foreground bars
 */
export const categoricalMetadataSources: DistributionSource[] = [
    {
        id: 'metadata',
        label: 'Metadata',
        groupLabel: 'Metadata key',
        valueNoun: 'samples',
        groups: [
            {
                id: 'location_type',
                label: 'location_type',
                categorical: {
                    buckets: locationTypeBuckets,
                    filteredBuckets: locationTypeFilteredBuckets,
                    selectedValues: ['city', 'rural'] satisfies CategoricalMetadataValue[]
                }
            }
        ]
    }
];

/**
 * All three data kinds in one panel: class labels (bar chart), categorical
 * metadata with an active filter (location_type), and numeric metadata
 * (confidence histogram). Useful for reviewing how source-switching feels
 * when the chart type changes between selections.
 */
export const mixedSources: DistributionSource[] = [
    {
        id: 'class',
        label: 'Class labels',
        data: longTail,
        valueNoun: 'annotations'
    },
    {
        id: 'metadata',
        label: 'Metadata',
        groupLabel: 'Metadata key',
        valueNoun: 'samples',
        groups: [
            {
                id: 'location_type',
                label: 'location_type',
                categorical: {
                    buckets: locationTypeBuckets,
                    filteredBuckets: locationTypeFilteredBuckets,
                    selectedValues: ['city', 'rural'] satisfies CategoricalMetadataValue[]
                }
            },
            { id: 'confidence', label: 'confidence (numeric)', histogram: numericConfidence }
        ]
    }
];

/**
 * The full set of example sources. `class` uses the existing long-tail class
 * fixture; the others demonstrate tags, metadata (multi-key), and eval.
 */
export const exampleSources: DistributionSource[] = [
    {
        id: 'class',
        label: 'Class labels',
        data: longTail,
        valueNoun: 'annotations'
    },
    {
        id: 'tags',
        label: 'Tags',
        data: tags,
        valueNoun: 'samples'
    },
    {
        id: 'metadata',
        label: 'Metadata',
        groupLabel: 'Metadata key',
        valueNoun: 'samples',
        groups: [
            { id: 'weather', label: 'weather', data: metadataWeather },
            { id: 'camera_id', label: 'camera_id', data: metadataCamera },
            { id: 'split', label: 'split', data: metadataSplit },
            // Numeric keys carry histogram bins instead of category counts and
            // render as a histogram — mirrors what the collection layout builds
            // from `useNumericMetadataDistribution`.
            { id: 'confidence', label: 'confidence (numeric)', histogram: numericConfidence },
            { id: 'brightness', label: 'brightness (numeric)', histogram: numericBrightness }
        ]
    },
    {
        id: 'eval',
        label: 'Eval',
        groupLabel: 'Metric',
        groups: [
            { id: 'ap', label: 'AP per class (×100)', data: evalAP },
            { id: 'errors', label: 'Error breakdown', data: evalErrors }
        ]
    }
];
