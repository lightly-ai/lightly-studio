import { describe, expect, it } from 'vitest';
import { AnnotationType } from '#lib/api/lightly_studio_local/index.ts';
import { getAllowedPolygonOutputs, getPolygonOutputOnActivate } from './polygonOutput';

describe('getAllowedPolygonOutputs', () => {
    it('allows both outputs in the sample view, and only polygons without segmentation', () => {
        const sampleView = { isOnAnnotationDetailsView: false };
        expect(getAllowedPolygonOutputs({ ...sampleView, canSegment: true })).toEqual([
            'polygon',
            'mask'
        ]);
        expect(getAllowedPolygonOutputs({ ...sampleView, canSegment: false })).toEqual(['polygon']);
    });

    it('allows only masks on the details view of a mask', () => {
        const detailsView = { isOnAnnotationDetailsView: true };
        expect(getAllowedPolygonOutputs({ ...detailsView, canSegment: true })).toEqual(['mask']);
        expect(getAllowedPolygonOutputs({ ...detailsView, canSegment: false })).toEqual([]);
    });
});

describe('getPolygonOutputOnActivate', () => {
    const both = ['polygon', 'mask'] as const;

    it('follows the type of the selected annotation', () => {
        expect(
            getPolygonOutputOnActivate({
                selectedType: AnnotationType.SEGMENTATION_MASK,
                lastOutput: 'polygon',
                allowedOutputs: [...both]
            })
        ).toBe('mask');
        expect(
            getPolygonOutputOnActivate({
                selectedType: AnnotationType.POLYGON,
                lastOutput: 'mask',
                allowedOutputs: [...both]
            })
        ).toBe('polygon');
    });

    it('keeps the last output without a matching selection', () => {
        for (const selectedType of [undefined, AnnotationType.OBJECT_DETECTION]) {
            expect(
                getPolygonOutputOnActivate({
                    selectedType,
                    lastOutput: 'mask',
                    allowedOutputs: [...both]
                })
            ).toBe('mask');
        }
    });

    it('never returns an output that the view does not allow', () => {
        expect(
            getPolygonOutputOnActivate({
                selectedType: AnnotationType.SEGMENTATION_MASK,
                lastOutput: 'mask',
                allowedOutputs: ['polygon']
            })
        ).toBe('polygon');
        expect(
            getPolygonOutputOnActivate({
                selectedType: undefined,
                lastOutput: 'polygon',
                allowedOutputs: ['mask']
            })
        ).toBe('mask');
    });
});
