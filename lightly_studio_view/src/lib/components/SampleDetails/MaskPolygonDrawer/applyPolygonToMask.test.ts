import { describe, expect, it } from 'vitest';
import type { PolygonPoint } from '$lib/utils';
import { applyPolygonToMask } from './applyPolygonToMask';

const WIDTH = 6;
const HEIGHT = 4;

const toRows = (mask: Uint8Array): string[] =>
    Array.from({ length: HEIGHT }, (_, row) =>
        Array.from(mask.slice(row * WIDTH, (row + 1) * WIDTH)).join('')
    );

const fill = (vertices: PolygonPoint[], mask = new Uint8Array(WIDTH * HEIGHT)) =>
    toRows(applyPolygonToMask({ mask, vertices, width: WIDTH, height: HEIGHT, value: 1 }));

describe('applyPolygonToMask', () => {
    it('fills the pixels of a rectangle on pixel borders', () => {
        expect(
            fill([
                [1, 1],
                [4, 1],
                [4, 3],
                [1, 3]
            ])
        ).toEqual(['000000', '011100', '011100', '000000']);
    });

    it('fills only pixels whose center is inside a triangle', () => {
        expect(
            fill([
                [0, 0],
                [6, 0],
                [0, 4]
            ])
        ).toEqual(['111110', '111100', '110000', '100000']);
    });

    it('fills a concave polygon without its notch', () => {
        expect(
            fill([
                [0, 0],
                [2, 0],
                [2, 2],
                [6, 2],
                [6, 4],
                [0, 4]
            ])
        ).toEqual(['110000', '110000', '111111', '111111']);
    });

    it('clips a polygon that leaves the image', () => {
        expect(
            fill([
                [-5, -5],
                [3, -5],
                [3, 2],
                [-5, 2]
            ])
        ).toEqual(['111000', '111000', '000000', '000000']);
    });

    it('cuts the polygon out with value 0 and keeps the input mask', () => {
        const mask = new Uint8Array(WIDTH * HEIGHT).fill(1);

        const result = applyPolygonToMask({
            mask,
            vertices: [
                [2, 0],
                [4, 0],
                [4, 4],
                [2, 4]
            ],
            width: WIDTH,
            height: HEIGHT,
            value: 0
        });

        expect(toRows(result)).toEqual(['110011', '110011', '110011', '110011']);
        expect(mask.every((pixel) => pixel === 1)).toBe(true);
    });
});
