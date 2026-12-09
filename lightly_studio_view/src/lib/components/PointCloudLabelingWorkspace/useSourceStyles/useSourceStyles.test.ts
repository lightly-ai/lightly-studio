import { get } from 'svelte/store';
import { beforeEach, describe, expect, test } from 'vitest';
import { setSourceStyleDataset, useSourceStyles } from './useSourceStyles';

const DASHED = { lineStyle: 'dashed', opacity: 0.5 } as const;

// Each test starts on a fresh dataset, so the singleton store reloads from localStorage.
let datasetCounter = 0;
const openNewDataset = () => setSourceStyleDataset(`dataset-reset-${datasetCounter++}`);

const getKey = (datasetId: string, name: string) =>
    `lightlyStudio_mcapSourceStyle_${datasetId}:${name}`;

const getStyles = () => get(useSourceStyles().sourceStylesStore);

describe('useSourceStyles', () => {
    beforeEach(() => {
        openNewDataset();
        localStorage.clear();
    });

    test('saves a style under the key of its source', () => {
        setSourceStyleDataset('ds1');
        useSourceStyles().setSourceStyle('pred', DASHED);

        expect(JSON.parse(localStorage.getItem(getKey('ds1', 'pred')) ?? 'null')).toEqual(DASHED);
        expect(getStyles().pred).toEqual(DASHED);
    });

    test('a reset removes the saved style', () => {
        setSourceStyleDataset('ds1');
        useSourceStyles().setSourceStyle('pred', DASHED);
        useSourceStyles().resetSourceStyle('pred');

        expect(localStorage.getItem(getKey('ds1', 'pred'))).toBeNull();
        expect(Object.hasOwn(getStyles(), 'pred')).toBe(false);
    });

    test('loads only the styles of the current dataset', () => {
        localStorage.setItem(getKey('ds1', 'pred'), JSON.stringify(DASHED));
        localStorage.setItem(getKey('ds2', 'gt'), JSON.stringify(DASHED));

        setSourceStyleDataset('ds2');

        expect(Object.keys(getStyles())).toEqual(['gt']);
    });

    test('skips an invalid stored value', () => {
        localStorage.setItem(getKey('ds1', 'bad'), 'not json');
        localStorage.setItem(
            getKey('ds1', 'faint'),
            JSON.stringify({ lineStyle: 'solid', opacity: 0 })
        );

        setSourceStyleDataset('ds1');

        expect(Object.keys(getStyles())).toEqual([]);
    });

    test('keeps a source named __proto__', () => {
        setSourceStyleDataset('ds1');
        useSourceStyles().setSourceStyle('__proto__', DASHED);
        openNewDataset();
        setSourceStyleDataset('ds1');

        expect(Object.hasOwn(getStyles(), '__proto__')).toBe(true);
        expect(getStyles()['__proto__']).toEqual(DASHED);
    });
});
