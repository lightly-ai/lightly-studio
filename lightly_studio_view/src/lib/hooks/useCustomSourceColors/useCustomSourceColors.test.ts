import { get } from 'svelte/store';
import { beforeEach, describe, expect, test, vi } from 'vitest';
import type { CustomColor } from '$lib/hooks/createCustomColorStore';
import { setAnnotationSourceDataset, useCustomSourceColors } from './useCustomSourceColors';

const KEY_A = 'lightlyStudio_annotationSourceColors_dataset-a';
const KEY_B = 'lightlyStudio_annotationSourceColors_dataset-b';
const RED = { color: '#ff0000', alpha: 0.5 };
const BLUE = { color: '#0000ff', alpha: 1 };

// Each test starts on a fresh dataset, so the singleton store reloads from localStorage.
let datasetCounter = 0;
const openNewDataset = () => setAnnotationSourceDataset(`dataset-reset-${datasetCounter++}`);

const saveColor = (name: string, color: CustomColor) => {
    const store = useCustomSourceColors();
    store.setSavedColor(name, color, store.beginSave(name));
};

describe('setAnnotationSourceDataset', () => {
    beforeEach(() => {
        openNewDataset();
        localStorage.clear();
    });

    test('a saved color is stored for the dataset', () => {
        setAnnotationSourceDataset('dataset-a');
        saveColor('ground_truth', RED);

        expect(JSON.parse(localStorage.getItem(KEY_A) ?? '{}')).toEqual({ ground_truth: RED });
    });

    test('loads the stored colors of the dataset after a refresh', () => {
        localStorage.setItem(KEY_A, JSON.stringify({ ground_truth: RED }));

        setAnnotationSourceDataset('dataset-a');

        expect(useCustomSourceColors().getCustomColor('ground_truth')).toEqual(RED);
    });

    test('a preview is not stored', () => {
        setAnnotationSourceDataset('dataset-a');
        useCustomSourceColors().setPreviewColor('ground_truth', RED, Symbol());

        expect(JSON.parse(localStorage.getItem(KEY_A) ?? '{}')).toEqual({});
    });

    test('a dataset switch loads the colors of the new dataset and keeps the old ones', () => {
        localStorage.setItem(KEY_A, JSON.stringify({ ground_truth: RED }));
        localStorage.setItem(KEY_B, JSON.stringify({ ground_truth: BLUE }));

        setAnnotationSourceDataset('dataset-a');
        setAnnotationSourceDataset('dataset-b');

        expect(useCustomSourceColors().getCustomColor('ground_truth')).toEqual(BLUE);
        expect(JSON.parse(localStorage.getItem(KEY_A) ?? '{}')).toEqual({ ground_truth: RED });
    });

    test('a call with the same dataset keeps previews', () => {
        setAnnotationSourceDataset('dataset-a');
        useCustomSourceColors().setPreviewColor('ground_truth', RED, Symbol());

        setAnnotationSourceDataset('dataset-a');

        expect(get(useCustomSourceColors().customSourceColorsStore).ground_truth).toEqual(RED);
    });

    test('ignores stored data that is not valid JSON', () => {
        localStorage.setItem(KEY_A, '{not json');

        setAnnotationSourceDataset('dataset-a');

        expect(get(useCustomSourceColors().customSourceColorsStore)).toEqual({});
    });

    test('ignores stored entries that are not colors', () => {
        localStorage.setItem(
            KEY_A,
            JSON.stringify({
                ground_truth: RED,
                missing_alpha: { color: '#00ff00' },
                wrong_type: { color: 1, alpha: 1 },
                not_hex: { color: 'red', alpha: 1 },
                short_hex: { color: '#f00', alpha: 1 },
                alpha_above_one: { color: '#00ff00', alpha: 5 },
                alpha_below_zero: { color: '#00ff00', alpha: -0.1 },
                not_an_object: 'red'
            })
        );

        setAnnotationSourceDataset('dataset-a');

        expect(Object.entries(get(useCustomSourceColors().customSourceColorsStore))).toEqual([
            ['ground_truth', RED]
        ]);
    });

    test('ignores stored data that is not an object', () => {
        localStorage.setItem(KEY_A, JSON.stringify(['ground_truth']));

        setAnnotationSourceDataset('dataset-a');

        expect(get(useCustomSourceColors().customSourceColorsStore)).toEqual({});
    });

    test('loads the colors that another tab saves for the dataset', () => {
        setAnnotationSourceDataset('dataset-a');
        saveColor('ground_truth', RED);

        // Another tab saved both colors; jsdom does not send storage events between windows.
        const newValue = JSON.stringify({ ground_truth: RED, predictions: BLUE });
        localStorage.setItem(KEY_A, newValue);
        window.dispatchEvent(new StorageEvent('storage', { key: KEY_A, newValue }));

        expect(useCustomSourceColors().getCustomColor('predictions')).toEqual(BLUE);
    });

    test('ignores storage events of another dataset', () => {
        setAnnotationSourceDataset('dataset-a');
        const newValue = JSON.stringify({ predictions: BLUE });

        window.dispatchEvent(new StorageEvent('storage', { key: KEY_B, newValue }));

        expect(useCustomSourceColors().getCustomColor('predictions')).toBeUndefined();
    });

    test('a late storage event does not bring back an older color', () => {
        setAnnotationSourceDataset('dataset-a');
        // The other tab saved RED and then BLUE; the event of the first save comes last.
        localStorage.setItem(KEY_A, JSON.stringify({ predictions: BLUE }));
        const staleValue = JSON.stringify({ predictions: RED });

        window.dispatchEvent(new StorageEvent('storage', { key: KEY_A, newValue: staleValue }));

        expect(useCustomSourceColors().getCustomColor('predictions')).toEqual(BLUE);
        expect(JSON.parse(localStorage.getItem(KEY_A) ?? '{}')).toEqual({ predictions: BLUE });
    });

    test('keeps the save of another tab whose storage event has not arrived yet', () => {
        setAnnotationSourceDataset('dataset-a');
        // Both tabs start with no colors. The other tab saves first.
        localStorage.setItem(KEY_A, JSON.stringify({ predictions: BLUE }));

        saveColor('ground_truth', RED);
        // Refresh.
        openNewDataset();
        setAnnotationSourceDataset('dataset-a');

        expect(useCustomSourceColors().getCustomColor('predictions')).toEqual(BLUE);
        expect(useCustomSourceColors().getCustomColor('ground_truth')).toEqual(RED);
    });

    test('keeps the colors in memory when storage access is denied', () => {
        const deniedStorage = vi.spyOn(globalThis, 'localStorage', 'get').mockImplementation(() => {
            throw new DOMException('Access is denied', 'SecurityError');
        });
        try {
            expect(() => setAnnotationSourceDataset('dataset-a')).not.toThrow();
            saveColor('ground_truth', RED);

            expect(useCustomSourceColors().getCustomColor('ground_truth')).toEqual(RED);
        } finally {
            deniedStorage.mockRestore();
        }
    });

    // __proto__ is a valid source name and must not hit Object.prototype.
    test('loads a source named __proto__', () => {
        localStorage.setItem(KEY_A, '{"__proto__": {"color": "#ff0000", "alpha": 0.5}}');

        setAnnotationSourceDataset('dataset-a');

        expect(useCustomSourceColors().getCustomColor('__proto__')).toEqual(RED);
    });
});
