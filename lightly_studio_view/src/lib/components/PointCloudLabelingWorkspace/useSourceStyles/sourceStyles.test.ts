import { describe, expect, test } from 'vitest';
import {
    DEFAULT_SOURCE_STYLE,
    getSourceStyle,
    isSourceStyle,
    mapSourceStylesToIds
} from './sourceStyles';

const DASHED = { lineStyle: 'dashed', opacity: 0.5 } as const;

describe('getSourceStyle', () => {
    test('returns the default style for a source without a style', () => {
        expect(getSourceStyle({ a: DASHED }, 'b')).toEqual(DEFAULT_SOURCE_STYLE);
        expect(getSourceStyle({}, '__proto__')).toEqual(DEFAULT_SOURCE_STYLE);
    });

    test('returns the style of the source', () => {
        expect(getSourceStyle({ a: DASHED }, 'a')).toEqual(DASHED);
    });
});

describe('mapSourceStylesToIds', () => {
    test('keys the styles by source ID and skips sources without a style', () => {
        const sources = [
            { id: 'a', name: 'gt' },
            { id: 'b', name: 'pred' }
        ];

        expect(mapSourceStylesToIds(sources, { pred: DASHED })).toEqual({ b: DASHED });
    });

    test('ignores inherited names', () => {
        expect(mapSourceStylesToIds([{ id: 'a', name: 'toString' }], {})).toEqual({});
    });
});

describe('isSourceStyle', () => {
    test('accepts a valid style', () => {
        expect(isSourceStyle({ lineStyle: 'solid', opacity: 0.2 })).toBe(true);
    });

    test('rejects an invalid style', () => {
        expect(isSourceStyle({ lineStyle: 'solid', opacity: 0.1 })).toBe(false);
        expect(isSourceStyle({ lineStyle: 'solid', opacity: 1.5 })).toBe(false);
        expect(isSourceStyle({ lineStyle: 'dotted', opacity: 1 })).toBe(false);
        expect(isSourceStyle(null)).toBe(false);
    });
});
