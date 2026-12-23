import { get } from 'svelte/store';
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest';
import type { CustomColor } from '#lib/hooks/createCustomColorStore/index.ts';
import { setAnnotationSourceDataset, useCustomSourceColors } from './useCustomSourceColors';

const RED = { color: '#ff0000', alpha: 0.5 };
const BLUE = { color: '#0000ff', alpha: 1 };

// Each test starts on a fresh dataset, so the singleton store reloads from localStorage.
let datasetCounter = 0;
const openNewDataset = () => setAnnotationSourceDataset(`dataset-reset-${datasetCounter++}`);

const getKey = (datasetId: string, name: string) =>
    `lightlyStudio_annotationSourceColor_${datasetId}:${name}`;

const storeValue = (datasetId: string, name: string, value: unknown) =>
    localStorage.setItem(
        getKey(datasetId, name),
        typeof value === 'string' ? value : JSON.stringify(value)
    );

const readStoredValue = (datasetId: string, name: string): unknown =>
    JSON.parse(localStorage.getItem(getKey(datasetId, name)) ?? 'null');

// Another tab saves a color; jsdom does not send storage events between windows.
const saveInOtherTab = (datasetId: string, name: string, color: CustomColor) => {
    storeValue(datasetId, name, color);
    const key = getKey(datasetId, name);
    window.dispatchEvent(new StorageEvent('storage', { key, newValue: JSON.stringify(color) }));
};

const saveColor = (name: string, color: CustomColor) => {
    const store = useCustomSourceColors();
    store.setSavedColor(name, color, store.beginSave(name));
};

const getColor = (name: string) => useCustomSourceColors().getCustomColor(name);

describe('setAnnotationSourceDataset', () => {
    beforeEach(() => {
        openNewDataset();
        localStorage.clear();
    });

    afterEach(() => {
        vi.restoreAllMocks();
    });

    test('a saved color is stored under the key of its source', () => {
        setAnnotationSourceDataset('dataset-a');
        saveColor('ground_truth', RED);

        expect(readStoredValue('dataset-a', 'ground_truth')).toEqual(RED);
    });

    test('loads the stored colors of the dataset after a refresh', () => {
        storeValue('dataset-a', 'ground_truth', RED);

        setAnnotationSourceDataset('dataset-a');

        expect(getColor('ground_truth')).toEqual(RED);
    });

    test('a preview is not stored', () => {
        setAnnotationSourceDataset('dataset-a');
        useCustomSourceColors().setPreviewColor('ground_truth', RED, Symbol());

        expect(localStorage.length).toBe(0);
    });

    test('a removed color is removed from storage', () => {
        storeValue('dataset-a', 'ground_truth', RED);
        setAnnotationSourceDataset('dataset-a');

        useCustomSourceColors().deleteCustomColor('ground_truth');

        expect(localStorage.length).toBe(0);
    });

    test('a dataset switch loads the colors of the new dataset and keeps the old ones', () => {
        storeValue('dataset-a', 'ground_truth', RED);
        storeValue('dataset-b', 'ground_truth', BLUE);

        setAnnotationSourceDataset('dataset-a');
        setAnnotationSourceDataset('dataset-b');

        expect(getColor('ground_truth')).toEqual(BLUE);
        expect(readStoredValue('dataset-a', 'ground_truth')).toEqual(RED);
    });

    test('a call with the same dataset keeps previews', () => {
        setAnnotationSourceDataset('dataset-a');
        useCustomSourceColors().setPreviewColor('ground_truth', RED, Symbol());

        setAnnotationSourceDataset('dataset-a');

        expect(get(useCustomSourceColors().customSourceColorsStore).ground_truth).toEqual(RED);
    });

    test('ignores stored values that are not colors', () => {
        storeValue('dataset-a', 'ground_truth', RED);
        storeValue('dataset-a', 'not_json', '{not json');
        storeValue('dataset-a', 'missing_alpha', { color: '#00ff00' });
        storeValue('dataset-a', 'wrong_type', { color: 1, alpha: 1 });
        storeValue('dataset-a', 'not_hex', { color: 'red', alpha: 1 });
        storeValue('dataset-a', 'short_hex', { color: '#f00', alpha: 1 });
        storeValue('dataset-a', 'alpha_above_one', { color: '#00ff00', alpha: 5 });
        storeValue('dataset-a', 'alpha_below_zero', { color: '#00ff00', alpha: -0.1 });
        storeValue('dataset-a', 'not_an_object', JSON.stringify('red'));

        setAnnotationSourceDataset('dataset-a');

        expect(Object.entries(get(useCustomSourceColors().customSourceColorsStore))).toEqual([
            ['ground_truth', RED]
        ]);
    });

    test('loads the colors that another tab saves for the dataset', () => {
        setAnnotationSourceDataset('dataset-a');

        saveInOtherTab('dataset-a', 'predictions', BLUE);

        expect(getColor('predictions')).toEqual(BLUE);
    });

    test('ignores storage events of another dataset', () => {
        setAnnotationSourceDataset('dataset-a');

        saveInOtherTab('dataset-b', 'predictions', BLUE);

        expect(getColor('predictions')).toBeUndefined();
    });

    test('a late storage event does not bring back an older color', () => {
        setAnnotationSourceDataset('dataset-a');
        // The other tab saved RED and then BLUE; the event of the first save comes last.
        storeValue('dataset-a', 'predictions', BLUE);
        const key = getKey('dataset-a', 'predictions');

        window.dispatchEvent(new StorageEvent('storage', { key, newValue: JSON.stringify(RED) }));

        expect(getColor('predictions')).toEqual(BLUE);
        expect(readStoredValue('dataset-a', 'predictions')).toEqual(BLUE);
    });

    test('does not write back the colors that it loads from another tab', () => {
        setAnnotationSourceDataset('dataset-a');
        storeValue('dataset-a', 'predictions', BLUE);
        const setItem = vi.spyOn(Storage.prototype, 'setItem');
        const key = getKey('dataset-a', 'predictions');

        window.dispatchEvent(new StorageEvent('storage', { key, newValue: JSON.stringify(BLUE) }));

        expect(getColor('predictions')).toEqual(BLUE);
        expect(setItem).not.toHaveBeenCalled();
    });

    test('a save writes only the key of its source', () => {
        setAnnotationSourceDataset('dataset-a');
        // Both tabs start with no colors. The other tab saves first; its event has not arrived.
        storeValue('dataset-a', 'predictions', BLUE);
        const setItem = vi.spyOn(Storage.prototype, 'setItem');

        saveColor('ground_truth', RED);
        // Refresh.
        openNewDataset();
        setAnnotationSourceDataset('dataset-a');

        expect(setItem.mock.calls.map(([key]) => key)).toEqual([
            getKey('dataset-a', 'ground_truth')
        ]);
        expect(getColor('predictions')).toEqual(BLUE);
        expect(getColor('ground_truth')).toEqual(RED);
    });

    test('drops the colors when another tab clears the storage', () => {
        storeValue('dataset-a', 'ground_truth', RED);
        setAnnotationSourceDataset('dataset-a');

        localStorage.clear();
        window.dispatchEvent(new StorageEvent('storage', { key: null }));

        expect(getColor('ground_truth')).toBeUndefined();
    });

    test('loads the other colors when one stored color fails to read', () => {
        storeValue('dataset-a', 'ground_truth', RED);
        storeValue('dataset-a', 'predictions', BLUE);
        const failingKey = getKey('dataset-a', 'ground_truth');
        const getItem = Storage.prototype.getItem;
        vi.spyOn(Storage.prototype, 'getItem').mockImplementation(function (this: Storage, key) {
            if (key === failingKey) throw new DOMException('Storage is corrupted');
            return getItem.call(this, key);
        });

        expect(() => setAnnotationSourceDataset('dataset-a')).not.toThrow();

        expect(getColor('ground_truth')).toBeUndefined();
        expect(getColor('predictions')).toEqual(BLUE);
    });

    test('keeps the colors in memory when storage access is denied', () => {
        vi.spyOn(globalThis, 'localStorage', 'get').mockImplementation(() => {
            throw new DOMException('Access is denied', 'SecurityError');
        });

        expect(() => setAnnotationSourceDataset('dataset-a')).not.toThrow();
        saveColor('ground_truth', RED);

        expect(getColor('ground_truth')).toEqual(RED);
    });

    test('keeps the color in memory when storage is full', () => {
        setAnnotationSourceDataset('dataset-a');
        vi.spyOn(console, 'warn').mockImplementation(() => undefined);
        vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
            throw new DOMException('Storage is full', 'QuotaExceededError');
        });

        saveColor('ground_truth', RED);

        expect(getColor('ground_truth')).toEqual(RED);
        expect(console.warn).toHaveBeenCalled();
    });

    // __proto__ is a valid source name and must not hit Object.prototype.
    test('saves and loads a source named __proto__', () => {
        setAnnotationSourceDataset('dataset-a');
        saveColor('__proto__', RED);

        openNewDataset();
        setAnnotationSourceDataset('dataset-a');

        expect(getColor('__proto__')).toEqual(RED);
    });
});
