import { describe, expect, it } from 'vitest';
import type { HistoryShape } from '../sampleHistoryRows';
import { cropViewBox } from './cropViewBox';

const IMAGE = { width: 640, height: 426 };

describe('cropViewBox', () => {
    it('pads both boxes, widens to 2.4:1 and shifts the crop into the image', () => {
        const before = { kind: 'box', x: 7, y: 167, width: 149, height: 94 } as const;
        const after = { kind: 'box', x: 30, y: 150, width: 149, height: 110 } as const;

        const crop = cropViewBox({ before, after, image: IMAGE });

        // Union 7..179 x 150..261, padding 43, height 197, width 197 * 2.4.
        expect(crop.x).toBe(0);
        expect(crop.y).toBeCloseTo(107);
        expect(crop.width).toBeCloseTo(472.8);
        expect(crop.height).toBeCloseTo(197);
    });

    it('clips the crop to the image when the boxes fill it', () => {
        const box = { kind: 'box', x: 0, y: 0, width: 640, height: 426 } as const;

        expect(cropViewBox({ before: box, after: box, image: IMAGE })).toEqual({
            x: 0,
            y: 0,
            width: 640,
            height: 426
        });
    });

    it('uses the bounds of polygon points', () => {
        const before: HistoryShape = {
            kind: 'polygon',
            polygons: [
                [
                    [300, 200],
                    [340, 200],
                    [340, 220]
                ]
            ]
        };
        const after: HistoryShape = {
            kind: 'polygon',
            polygons: [
                [
                    [300, 200],
                    [360, 200],
                    [360, 220]
                ]
            ]
        };

        const crop = cropViewBox({ before, after, image: IMAGE });

        // Union 300..360 x 200..220, padding 16, height 52, width 52 * 2.4.
        expect(crop.height).toBeCloseTo(52);
        expect(crop.width).toBeCloseTo(124.8);
        expect(crop.x + crop.width / 2).toBeCloseTo(330);
        expect(crop.y + crop.height / 2).toBeCloseTo(210);
    });
});
