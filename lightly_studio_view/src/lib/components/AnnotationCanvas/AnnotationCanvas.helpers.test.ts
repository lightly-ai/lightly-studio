import { describe, expect, it } from 'vitest';
import {
    buildRenderPayload,
    toPolygonInput,
    type AnnotationCanvasAnnotation
} from './AnnotationCanvas.helpers';

const RED: [number, number, number, number] = [255, 0, 0, 255];
const parseColor = () => RED;
const noCustomColors = { label: {}, source: {} };
const bbox = { x: 1.4, y: 2.6, width: 10.2, height: 20.5 };

describe('buildRenderPayload', () => {
    it('uses the color and opacity set on the annotation for its mask and box', () => {
        const annotations: AnnotationCanvasAnnotation[] = [
            {
                annotation_type: 'segmentation_mask',
                annotation_label_name: 'cat',
                segmentation_mask: [0, 4],
                object_detection_details: bbox,
                color: 'red',
                opacity: 0.5
            }
        ];

        const payload = buildRenderPayload({
            annotations,
            alpha: 0.4,
            customColorMaps: noCustomColors,
            parseColor
        });

        expect(payload).toEqual({
            masks: [{ rle: [0, 4], color: [255, 0, 0, 128] }],
            boxes: [{ x: 1, y: 3, width: 10, height: 21, color: [255, 0, 0, 128] }],
            polygons: []
        });
    });

    it('gives the mask the canvas alpha and the box full alpha without an annotation opacity', () => {
        const annotations: AnnotationCanvasAnnotation[] = [
            {
                annotation_type: 'segmentation_mask',
                annotation_label_name: 'cat',
                segmentation_mask: [0, 4],
                object_detection_details: bbox,
                color: 'red'
            }
        ];

        const payload = buildRenderPayload({
            annotations,
            alpha: 0.4,
            customColorMaps: noCustomColors,
            parseColor
        });

        expect(payload.masks[0].color).toEqual([255, 0, 0, 102]);
        expect(payload.boxes[0].color).toEqual([255, 0, 0, 255]);
    });

    it('multiplies the custom class alpha into the mask and box colors', () => {
        const annotations: AnnotationCanvasAnnotation[] = [
            {
                annotation_type: 'segmentation_mask',
                annotation_label_name: 'cat',
                segmentation_mask: [0, 4],
                object_detection_details: bbox
            }
        ];

        const payload = buildRenderPayload({
            annotations,
            alpha: 0.4,
            customColorMaps: { label: { cat: { color: 'red', alpha: 0.5 } }, source: {} },
            parseColor
        });

        expect(payload.masks[0].color).toEqual([255, 0, 0, 51]);
        expect(payload.boxes[0].color).toEqual([255, 0, 0, 128]);
    });

    it('copies a typed mask into a plain array', () => {
        const segmentationMask = new Int32Array([0, 4]) as unknown as number[];
        const annotations: AnnotationCanvasAnnotation[] = [
            {
                annotation_type: 'segmentation_mask',
                annotation_label_name: 'cat',
                segmentation_mask: segmentationMask,
                color: 'red'
            }
        ];

        const payload = buildRenderPayload({
            annotations,
            alpha: 0.4,
            customColorMaps: noCustomColors,
            parseColor
        });

        expect(Array.isArray(payload.masks[0].rle)).toBe(true);
        expect(payload.masks[0].rle).toEqual([0, 4]);
    });
});

describe('toPolygonInput', () => {
    it('makes the stroke opaque and gives the fill alpha only to the fill', () => {
        const polygons: Array<Array<[number, number]>> = [
            [
                [0, 0],
                [4, 0],
                [4, 4]
            ]
        ];

        const input = toPolygonInput(polygons, (colorAlpha) => [
            10,
            20,
            30,
            Math.round(colorAlpha * 100)
        ]);

        expect(input).toEqual({
            parts: polygons,
            strokeColor: [10, 20, 30, 255],
            fillColor: [10, 20, 30, 40]
        });
        expect(input.parts[0]).not.toBe(polygons[0]);
    });
});
