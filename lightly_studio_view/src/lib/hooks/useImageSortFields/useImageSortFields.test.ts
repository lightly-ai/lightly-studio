import { get, writable } from 'svelte/store';
import { flushSync } from 'svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { MetadataInfoView } from '#lib/api/lightly_studio_local/index.ts';
import type { EvaluationRunMetricsInfoView } from '#lib/api/lightly_studio_local/types.gen.ts';
import { formatEvaluationMetricLabel, useImageSortFields } from './useImageSortFields.svelte';

const metadataInfo = writable<MetadataInfoView[]>([]);

// In TanStack v6, useEvaluationSampleMetricsInfo returns a reactive proxy (not a store).
// Mock it as a plain object with .data and .dataUpdatedAt properties.
const metricsInfoMock: { data: EvaluationRunMetricsInfoView[] | null; dataUpdatedAt: number } = {
    data: null,
    dataUpdatedAt: 0
};

vi.mock('#lib/hooks/useMetadataFilters/useMetadataFilters.ts', () => ({
    useMetadataFilters: () => ({ metadataInfo })
}));

vi.mock('#lib/hooks/useEvaluationSampleMetricsInfo/useEvaluationSampleMetricsInfo.ts', () => ({
    useEvaluationSampleMetricsInfo: () => metricsInfoMock
}));

describe('useImageSortFields', () => {
    beforeEach(() => {
        metadataInfo.set([]);
        metricsInfoMock.data = null;
        metricsInfoMock.dataUpdatedAt = 0;
    });

    it.each([
        ['tp', 'Correct predictions (TP) · model'],
        ['fp', 'Extra predictions (FP) · model'],
        ['fn', 'Missed objects (FN) · model'],
        ['custom_metric', 'model.custom_metric'],
        ['constructor', 'model.constructor']
    ])('formats %s without changing custom metric names', (metricName, label) => {
        expect(formatEvaluationMetricLabel('model', metricName)).toBe(label);
    });

    describe('allSortFields', () => {
        it('contains the five base image sort fields', () => {
            const { allSortFields } = useImageSortFields({ datasetId: () => 'ds1' });
            flushSync();
            const fields = get(allSortFields);

            expect(fields).toEqual(
                expect.arrayContaining([
                    expect.objectContaining({ source: 'image', value: 'file_name' }),
                    expect.objectContaining({ source: 'image', value: 'file_path_abs' }),
                    expect.objectContaining({ source: 'image', value: 'created_at' }),
                    expect.objectContaining({ source: 'image', value: 'width' }),
                    expect.objectContaining({ source: 'image', value: 'height' })
                ])
            );
        });

        it('includes metadata fields of supported types with metadata. prefix label', () => {
            metadataInfo.set([
                { name: 'score', type: 'float' },
                { name: 'count', type: 'integer' },
                { name: 'label', type: 'string' },
                { name: 'active', type: 'boolean' }
            ]);
            const { allSortFields } = useImageSortFields({ datasetId: () => 'ds1' });
            flushSync();
            const fields = get(allSortFields);

            expect(fields).toEqual(
                expect.arrayContaining([
                    expect.objectContaining({
                        source: 'metadata',
                        value: 'score',
                        label: 'metadata.score'
                    }),
                    expect.objectContaining({
                        source: 'metadata',
                        value: 'count',
                        label: 'metadata.count'
                    }),
                    expect.objectContaining({
                        source: 'metadata',
                        value: 'label',
                        label: 'metadata.label'
                    }),
                    expect.objectContaining({
                        source: 'metadata',
                        value: 'active',
                        label: 'metadata.active'
                    })
                ])
            );
        });

        it('excludes list and dict metadata fields', () => {
            metadataInfo.set([
                { name: 'tags', type: 'list' },
                { name: 'nested', type: 'dict' },
                { name: 'score', type: 'float' }
            ]);
            const { allSortFields } = useImageSortFields({ datasetId: () => 'ds1' });
            flushSync();
            const fields = get(allSortFields);

            expect(fields.map((f) => ('value' in f ? f.value : null))).not.toContain('tags');
            expect(fields.map((f) => ('value' in f ? f.value : null))).not.toContain('nested');
        });

        it('includes evaluation metric fields with dot-formatted labels', () => {
            metricsInfoMock.data = [
                {
                    run_name: 'run1',
                    metrics: [
                        { metric_name: 'precision', min_value: 0, max_value: 1 },
                        { metric_name: 'recall', min_value: 0, max_value: 1 }
                    ]
                }
            ];
            const { allSortFields } = useImageSortFields({ datasetId: () => 'ds1' });
            flushSync();
            const fields = get(allSortFields);

            expect(fields).toEqual(
                expect.arrayContaining([
                    expect.objectContaining({
                        source: 'evaluation_metric',
                        evaluation_run_name: 'run1',
                        metric_name: 'precision',
                        label: 'run1.precision'
                    }),
                    expect.objectContaining({
                        source: 'evaluation_metric',
                        evaluation_run_name: 'run1',
                        metric_name: 'recall',
                        label: 'run1.recall'
                    })
                ])
            );
        });

        it('updates reactively when metadataInfo changes', () => {
            const { allSortFields } = useImageSortFields({ datasetId: () => 'ds1' });
            flushSync();

            expect(
                get(allSortFields).find((f) => 'value' in f && f.value === 'brightness')
            ).toBeUndefined();

            metadataInfo.set([{ name: 'brightness', type: 'float' }]);

            expect(
                get(allSortFields).find((f) => 'value' in f && f.value === 'brightness')
            ).toBeDefined();
        });
    });
});
