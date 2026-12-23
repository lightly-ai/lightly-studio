import { describe, expect, it } from 'vitest';
import {
    buildMetadataDistributionSource,
    selectCategoricalFetchState,
    selectCategoricalMetadataKeys,
    selectNumericMetadataKeys,
    selectComparisonSampleTags
} from './metadataDistributionSource';
import type { SampleTagMetadataDistributions } from '#lib/hooks/useMetadataDistributionsBySampleTags/index.ts';

const width = { binEdges: [0, 1, 2], counts: [3, 4] };

const zurich = {
    id: 'zurich',
    kind: 'value' as const,
    value: 'Zurich',
    label: 'Zurich',
    count: 10
};
const bern = { id: 'bern', kind: 'value' as const, value: 'Bern', label: 'Bern', count: 6 };

const tagDistributions: SampleTagMetadataDistributions[] = [
    {
        id: 'tag-a',
        label: 'Reviewed',
        histograms: { width },
        categorical: { city: [bern] }
    }
];

const params = {
    histograms: { width },
    numericKeys: ['width'],
    categoricalKeys: ['city'],
    categorical: { city: [zurich] },
    selectedRanges: { width: { min: 0, max: 1 } },
    selectedValues: { city: ['Zurich'] },
    tagDistributions
};

describe('buildMetadataDistributionSource', () => {
    it('scopes base loading states to numeric and categorical groups', () => {
        const source = buildMetadataDistributionSource({ ...params, numericLoading: true });
        expect(source?.groups?.[0].loading).toBe(true);
        expect(source?.groups?.[1].categorical?.loading).toBeUndefined();
    });

    it('keeps unloaded numeric keys selectable when only one histogram is fetched', () => {
        const source = buildMetadataDistributionSource({
            ...params,
            numericKeys: ['width', 'height'],
            categoricalKeys: []
        });
        expect(source?.groups?.map(({ id }) => id)).toEqual(['width', 'height']);
        expect(source?.groups?.[0].histogram).toEqual(width);
        expect(source?.groups?.[1].histogram).toBeUndefined();
    });

    it('returns null when the dataset has no metadata at all', () => {
        expect(
            buildMetadataDistributionSource({
                ...params,
                histograms: {},
                numericKeys: [],
                categoricalKeys: []
            })
        ).toBeNull();
    });

    it('keeps the source when only categorical keys exist', () => {
        const source = buildMetadataDistributionSource({
            ...params,
            histograms: {},
            numericKeys: []
        });
        expect(source?.groups?.map(({ id }) => id)).toEqual(['city']);
    });

    it('keeps the source when only image fields exist', () => {
        const source = buildMetadataDistributionSource({
            ...params,
            imageFields: [{ id: 'image:width', label: 'width' }],
            histograms: {},
            numericKeys: [],
            categoricalKeys: []
        });
        expect(source?.groups?.map(({ id }) => id)).toEqual(['image:width']);
    });

    it('lists image fields in an Image section before the metadata keys', () => {
        const imageWidth = { binEdges: [100, 200, 300], counts: [5, 1] };
        const source = buildMetadataDistributionSource({
            ...params,
            imageFields: [{ id: 'image:width', label: 'width' }],
            histograms: { width, 'image:width': imageWidth },
            selectedRanges: { width: { min: 0, max: 1 }, 'image:width': { min: 100, max: 200 } },
            tagDistributions: [
                {
                    id: 'tag-a',
                    label: 'Reviewed',
                    histograms: { 'image:width': imageWidth },
                    categorical: {}
                }
            ]
        });
        // A user metadata key with the same name as an image field stays a separate group.
        expect(source?.groups).toMatchObject([
            {
                id: 'image:width',
                label: 'width',
                section: 'Image',
                histogram: imageWidth,
                histogramSeries: [{ id: 'tag-a', label: 'Reviewed', data: imageWidth }],
                selectedRange: { min: 100, max: 200 }
            },
            { id: 'width', label: 'width', section: 'Custom', histogram: width },
            { id: 'city', section: 'Custom' }
        ]);
    });

    it('lists metadata keys without a section when there are no image fields', () => {
        const source = buildMetadataDistributionSource(params);
        expect(source?.groups?.map(({ section }) => section)).toEqual([undefined, undefined]);
    });

    it('renders numeric keys first, each with its tag series and filter range', () => {
        const source = buildMetadataDistributionSource(params);
        expect(source).toMatchObject({
            id: 'metadata',
            valueNoun: 'samples',
            groups: [
                {
                    id: 'width',
                    histogram: width,
                    histogramSeries: [{ id: 'tag-a', label: 'Reviewed', data: width }],
                    selectedRange: { min: 0, max: 1 }
                },
                { id: 'city' }
            ]
        });
    });

    it('carries the comparison tags buckets so their values stay filterable', () => {
        const source = buildMetadataDistributionSource(params);
        expect(source?.groups?.[1].categorical).toMatchObject({
            buckets: [zurich],
            comparisonBuckets: [{ id: 'bern', value: 'Bern' }],
            selectedValues: ['Zurich']
        });
        expect(source?.groups?.[1].comparisonSeries).toMatchObject([
            { id: 'tag-a', data: [{ id: 'bern', label: 'Bern', count: 6 }] }
        ]);
    });

    it('defers the background bars until the filtered request has returned', () => {
        expect(
            buildMetadataDistributionSource(params)?.groups?.[1].categorical?.filteredBuckets
        ).toBeUndefined();
        expect(
            buildMetadataDistributionSource({
                ...params,
                filteredCategorical: { city: [{ ...zurich, count: 4 }] }
            })?.groups?.[1].categorical?.filteredBuckets
        ).toMatchObject([{ id: 'zurich', count: 4 }]);
    });

    it('falls back to empty selections for a key with no filter applied', () => {
        const source = buildMetadataDistributionSource({
            ...params,
            selectedRanges: {},
            selectedValues: {}
        });
        expect(source?.groups?.[0].selectedRange).toBeUndefined();
        expect(source?.groups?.[1].categorical?.selectedValues).toEqual([]);
        expect(source?.groups?.[1].categorical?.buckets).toEqual([zurich]);
    });

    it('surfaces the categorical and comparison request states separately', () => {
        const source = buildMetadataDistributionSource({
            ...params,
            categoricalLoading: true,
            categoricalError: 'values failed',
            comparisonLoading: true,
            comparisonError: 'tags failed'
        });
        expect(source).toMatchObject({ comparisonLoading: true, comparisonError: 'tags failed' });
        expect(source?.groups?.[1].categorical).toMatchObject({
            loading: true,
            error: 'values failed'
        });
    });

    it('reports an unknown key as empty rather than throwing', () => {
        const source = buildMetadataDistributionSource({ ...params, categoricalKeys: ['country'] });
        expect(source?.groups?.[1].categorical?.buckets).toEqual([]);
        expect(source?.groups?.[1].categorical?.comparisonBuckets).toEqual([]);
    });
});

describe('selectNumericMetadataKeys', () => {
    it('selects numeric keys from metadata descriptors, including before data arrives', () => {
        expect(selectNumericMetadataKeys(undefined)).toEqual([]);
        expect(
            selectNumericMetadataKeys([
                { name: 'width', type: 'integer' },
                { name: 'score', type: 'float' },
                { name: 'city', type: 'string' },
                { name: 'reviewed', type: 'boolean' }
            ])
        ).toEqual(['width', 'score']);
    });
});

describe('selectCategoricalMetadataKeys', () => {
    it('keeps string and boolean keys and drops numeric ones', () => {
        expect(
            selectCategoricalMetadataKeys([
                { name: 'city', type: 'string' },
                { name: 'width', type: 'float' },
                { name: 'reviewed', type: 'boolean' },
                { name: 'count', type: 'int' }
            ])
        ).toEqual(['city', 'reviewed']);
    });

    it('treats missing metadata info as no keys', () => {
        expect(selectCategoricalMetadataKeys(undefined)).toEqual([]);
    });
});

describe('selectComparisonSampleTags', () => {
    const items = [
        { value: 'tag-a', label: 'Reviewed' },
        { value: 'tag-b', label: 'Priority' }
    ];

    it('keeps the select order rather than the selection order', () => {
        expect(selectComparisonSampleTags(items, ['tag-b', 'tag-a'])).toEqual([
            { id: 'tag-a', label: 'Reviewed' },
            { id: 'tag-b', label: 'Priority' }
        ]);
    });

    it('ignores an id no longer offered', () => {
        expect(selectComparisonSampleTags(items, ['tag-c'])).toEqual([]);
    });
});

describe('selectCategoricalFetchState', () => {
    const idle = { isFetching: false, data: { city: [zurich] } };
    const refetching = { isFetching: true, data: { city: [zurich] } };

    it('is idle when no query is fetching', () => {
        expect(selectCategoricalFetchState([idle, idle], 'city')).toEqual({
            loading: false,
            updating: false
        });
    });

    it('keeps the old bars while a query refetches the same field', () => {
        expect(selectCategoricalFetchState([idle, refetching], 'city')).toEqual({
            loading: false,
            updating: true
        });
    });

    it('waits while a query has no data for the field', () => {
        const firstLoad = { isFetching: true, data: undefined };
        const otherField = { isFetching: true, data: { country: [bern] } };

        expect(selectCategoricalFetchState([idle, firstLoad], 'city').loading).toBe(true);
        expect(selectCategoricalFetchState([refetching, otherField], 'city')).toEqual({
            loading: true,
            updating: false
        });
    });

    it('is idle when no categorical field is active', () => {
        expect(selectCategoricalFetchState([refetching], undefined)).toEqual({
            loading: false,
            updating: false
        });
    });
});
