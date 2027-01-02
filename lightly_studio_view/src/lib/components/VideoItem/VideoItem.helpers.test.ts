import { describe, expect, it } from 'vitest';
import { isLargeTile } from './VideoItem.helpers';

describe('isLargeTile', () => {
    it.each([
        { size: 100, devicePixelRatio: 1, expected: false },
        { size: 480, devicePixelRatio: 1, expected: false },
        { size: 600, devicePixelRatio: 1, expected: true },
        { size: 300, devicePixelRatio: 2, expected: true },
        // The ratio is capped at 2, so 200 px is 400 device px.
        { size: 200, devicePixelRatio: 3, expected: false }
    ])(
        'returns $expected for $size px at a device pixel ratio of $devicePixelRatio',
        ({ size, devicePixelRatio, expected }) => {
            expect(isLargeTile({ size, devicePixelRatio })).toBe(expected);
        }
    );
});
