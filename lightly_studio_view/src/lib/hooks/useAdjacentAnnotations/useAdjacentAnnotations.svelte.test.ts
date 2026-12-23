import { beforeEach, describe, expect, it, vi } from 'vitest';
import { writable } from 'svelte/store';
import {
    SampleType,
    type AnnotationEvaluationMetricSortExpr,
    type EmbeddingRegion
} from '#lib/api/lightly_studio_local/index.ts';
import type { TextEmbedding } from '#lib/hooks/useGlobalStorage.ts';

const useAdjacentSamplesMock = vi.fn();
let getRequest: () => unknown;
const selectedAnnotationFilterIds = writable<Set<string>>(new Set());
let tagsSelected: Record<string, Set<string>> = {};
const textEmbedding = writable<TextEmbedding | undefined>(undefined);
const annotationPlotRegion = writable<EmbeddingRegion | null>(null);
const annotationPlotPickedSampleIds = writable<string[]>([]);
const getSortByMock = vi.fn<(collectionId: string) => AnnotationEvaluationMetricSortExpr | null>();

vi.mock('../useAdjacentSamples/useAdjacentSamples', () => ({
    useAdjacentSamples: (getParams: () => unknown) => {
        getRequest = getParams;
        return useAdjacentSamplesMock({ params: getParams() });
    }
}));

vi.mock('../useGlobalStorage', () => ({
    useGlobalStorage: () => ({
        selectedAnnotationFilterIds,
        textEmbedding
    })
}));

vi.mock('../useTags/useTags', () => ({
    getTagsSelected: (collectionId: string) => tagsSelected[collectionId] ?? new Set()
}));

vi.mock('#lib/hooks/index.ts', () => ({
    useAnnotationSortBy: () => ({ getSortBy: getSortByMock }),
    useAnnotationPlotSelection: () => ({ annotationPlotRegion, annotationPlotPickedSampleIds })
}));

import { useAdjacentAnnotations } from './useAdjacentAnnotations.svelte';

describe('useAdjacentAnnotations', () => {
    beforeEach(() => {
        vi.clearAllMocks();
        useAdjacentSamplesMock.mockReset();
        selectedAnnotationFilterIds.set(new Set());
        tagsSelected = {};
        textEmbedding.set(undefined);
        annotationPlotRegion.set(null);
        annotationPlotPickedSampleIds.set([]);
        getSortByMock.mockReturnValue(null);
        useAdjacentSamplesMock.mockReturnValue({ query: 'query-result' });
    });

    it('calls useAdjacentSamplesMock with selected labels and tags and returns its result', () => {
        selectedAnnotationFilterIds.set(new Set(['label-1', 'label-2']));
        tagsSelected = { 'col-9': new Set(['tag-1']) };

        const result = useAdjacentAnnotations(() => ({
            sampleId: 'ann-123',
            collectionId: 'col-9'
        }));

        expect(useAdjacentSamplesMock).toHaveBeenCalledWith({
            params: {
                sampleId: 'ann-123',
                body: {
                    sample_type: SampleType.ANNOTATION,
                    collection_id: 'col-9',
                    filters: {
                        filter_type: 'annotations',
                        collection_ids: ['col-9'],
                        annotation_label_ids: ['label-1', 'label-2'],
                        tag_ids: ['tag-1']
                    },
                    annotation_sort_by: undefined
                }
            }
        });
        expect(result).toEqual({
            query: 'query-result',
            sortBy: undefined
        });
    });

    it('calls useAdjacentSamplesMock without label or tag filters when none are selected', () => {
        useAdjacentAnnotations(() => ({ sampleId: 'ann-456', collectionId: 'col-3' }));

        expect(useAdjacentSamplesMock).toHaveBeenCalledWith({
            params: {
                sampleId: 'ann-456',
                body: {
                    sample_type: SampleType.ANNOTATION,
                    collection_id: 'col-3',
                    filters: {
                        filter_type: 'annotations',
                        collection_ids: ['col-3'],
                        annotation_label_ids: undefined,
                        tag_ids: undefined
                    },
                    annotation_sort_by: undefined
                }
            }
        });
    });

    it('passes the embedding plot region and picked samples to useAdjacentSamples', () => {
        const embeddingRegion = {
            polygon: [
                { x: 0, y: 0 },
                { x: 1, y: 0 },
                { x: 1, y: 1 }
            ]
        };
        annotationPlotRegion.set(embeddingRegion);
        annotationPlotPickedSampleIds.set(['ann-1', 'ann-2']);

        useAdjacentAnnotations(() => ({ sampleId: 'ann-123', collectionId: 'col-9' }));

        expect(useAdjacentSamplesMock).toHaveBeenCalledWith(
            expect.objectContaining({
                params: expect.objectContaining({
                    body: expect.objectContaining({
                        filters: expect.objectContaining({
                            embedding_region: embeddingRegion,
                            sample_ids: ['ann-1', 'ann-2']
                        })
                    })
                })
            })
        );
    });

    it('passes annotation_sort_by to useAdjacentSamples when a sort is active', () => {
        const sort: AnnotationEvaluationMetricSortExpr = {
            evaluation_run_id: 'run-1',
            metric_name: 'iou',
            direction: 'desc'
        };
        getSortByMock.mockReturnValue(sort);

        const result = useAdjacentAnnotations(() => ({
            sampleId: 'ann-123',
            collectionId: 'col-9'
        }));

        expect(useAdjacentSamplesMock).toHaveBeenCalledWith(
            expect.objectContaining({
                params: expect.objectContaining({
                    body: expect.objectContaining({ annotation_sort_by: sort })
                })
            })
        );
        expect(result.sortBy).toEqual(sort);
    });

    it('suppresses annotation_sort_by when a similarity search is active', () => {
        const sort: AnnotationEvaluationMetricSortExpr = {
            evaluation_run_id: 'run-1',
            metric_name: 'iou',
            direction: 'desc'
        };
        getSortByMock.mockReturnValue(sort);
        textEmbedding.set({ queryText: 'a dog', embedding: [0.1, 0.2] });

        const result = useAdjacentAnnotations(() => ({
            sampleId: 'ann-123',
            collectionId: 'col-9'
        }));

        expect(useAdjacentSamplesMock).toHaveBeenCalledWith(
            expect.objectContaining({
                params: expect.objectContaining({
                    body: expect.objectContaining({ annotation_sort_by: undefined })
                })
            })
        );
        expect(result.sortBy).toBeUndefined();
    });

    it('keeps the applied sort until the sample changes in place', () => {
        const sort: AnnotationEvaluationMetricSortExpr = {
            evaluation_run_id: 'run-1',
            metric_name: 'iou',
            direction: 'desc'
        };
        const params = $state({ sampleId: 'ann-1', collectionId: 'col-9' });
        getSortByMock.mockReturnValue(sort);
        const result = useAdjacentAnnotations(() => params);
        expect(result.sortBy).toEqual(sort);

        getSortByMock.mockReturnValue(null);
        expect(result.sortBy).toEqual(sort);
        expect(getRequest()).toMatchObject({ body: { annotation_sort_by: sort } });

        params.sampleId = 'ann-2';
        expect(result.sortBy).toBeUndefined();
        expect(getRequest()).toMatchObject({
            sampleId: 'ann-2',
            body: { annotation_sort_by: undefined }
        });
    });
});
