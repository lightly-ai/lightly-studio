import { describe, expect, it } from 'vitest';
import { getImagesFilterHash, type ImagesFilterHashParams } from './getImagesFilterHash';

describe('getImagesFilterHash', () => {
    const emptyParams: ImagesFilterHashParams = {
        annotationLabelIds: [],
        queryExpression: undefined,
        tagIds: new Set(),
        dimensions: null,
        metadataFilters: [],
        textQuery: undefined,
        confusionCell: undefined,
        namedFilters: undefined,
        unannotatedSourceIds: undefined,
        sortBy: null,
        samplingPreview: false
    };

    it('keeps only the dimension and JSON parts when no filter is set', () => {
        expect(getImagesFilterHash(emptyParams)).toBe(
            'undefined-undefined|undefined-undefined|[]|null'
        );
    });

    it('joins every set filter in a fixed order', () => {
        const hash = getImagesFilterHash({
            annotationLabelIds: ['label-1', 'label-2'],
            queryExpression: 'width > 10',
            tagIds: new Set(['tag-1']),
            dimensions: { min_width: 1, max_width: 2, min_height: 3, max_height: 4 },
            metadataFilters: [],
            textQuery: 'a dog',
            confusionCell: { evaluation_run_id: 'run-1', gt_label: 'cat', pred_label: 'dog' },
            namedFilters: { parity: ['even'] },
            unannotatedSourceIds: ['source-1'],
            sortBy: null,
            samplingPreview: true
        });

        expect(hash).toBe(
            [
                'label-1,label-2',
                'width > 10',
                'tag-1',
                '1-2',
                '3-4',
                '[]',
                'a dog',
                '{"evaluation_run_id":"run-1","gt_label":"cat","pred_label":"dog"}',
                '{"parity":["even"]}',
                'unannotated:source-1',
                'null',
                'sampling-preview'
            ].join('|')
        );
    });

    it('marks the "No annotations" filter also when no source is selected', () => {
        const hash = getImagesFilterHash({ ...emptyParams, unannotatedSourceIds: [] });

        expect(hash).toContain('|unannotated:|');
    });

    it('ignores a null confusion cell', () => {
        expect(getImagesFilterHash({ ...emptyParams, confusionCell: null })).toBe(
            getImagesFilterHash(emptyParams)
        );
    });
});
