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

const SOLID = { lineStyle: 'solid', opacity: 0.8 } as const;

// Another tab saves a style; jsdom does not send storage events between windows.
const saveInOtherTab = (datasetId: string, name: string, style: typeof DASHED) => {
    const key = getKey(datasetId, name);
    localStorage.setItem(key, JSON.stringify(style));
    window.dispatchEvent(new StorageEvent('storage', { key, newValue: JSON.stringify(style) }));
};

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

    test('loads a style that another tab saves', () => {
        setSourceStyleDataset('ds1');

        saveInOtherTab('ds1', 'pred', DASHED);

        expect(getStyles().pred).toEqual(DASHED);
    });

    test('ignores storage events of another dataset', () => {
        setSourceStyleDataset('ds1');

        saveInOtherTab('ds2', 'pred', DASHED);

        expect(Object.hasOwn(getStyles(), 'pred')).toBe(false);
    });

    test('a late storage event does not bring back an older style', () => {
        setSourceStyleDataset('ds1');
        const key = getKey('ds1', 'pred');
        localStorage.setItem(key, JSON.stringify(DASHED));

        window.dispatchEvent(new StorageEvent('storage', { key, newValue: JSON.stringify(SOLID) }));

        expect(getStyles().pred).toEqual(DASHED);
    });

    test('removes the styles when another tab clears the storage', () => {
        setSourceStyleDataset('ds1');
        useSourceStyles().setSourceStyle('pred', DASHED);
        localStorage.clear();

        window.dispatchEvent(new StorageEvent('storage', { key: null }));

        expect(Object.keys(getStyles())).toEqual([]);
    });
});
