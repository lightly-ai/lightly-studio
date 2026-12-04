import { isHexColor } from '$lib/components/ui/color-picker/color-picker.helpers';
import { createCustomColorStore, type CustomColor } from '$lib/hooks/createCustomColorStore';

type SourceColors = Record<string, CustomColor>;

const STORAGE_KEY_PREFIX = 'lightlyStudio_annotationSourceColors_';

// Singleton instance
const store = createCustomColorStore();

// The dataset whose colors the store holds. Undefined while the store loads a dataset.
let currentDatasetId: string | undefined;

// The saved colors at the last store change, to find the sources that a change touches.
let lastSavedColors: SourceColors = {};

export const useCustomSourceColors = () => ({
    ...store,
    customSourceColorsStore: store.customColorsStore
});

// Loads the saved source colors of the dataset from the browser. A dataset switch also drops
// previews; a call with the same dataset keeps them.
export const setAnnotationSourceDataset = (datasetId: string): void => {
    if (datasetId === currentDatasetId) return;
    // Stops the subscriber from writing the empty reset state over the stored colors.
    currentDatasetId = undefined;
    store.reset();
    store.replaceSavedColors(readStoredColors(datasetId));
    currentDatasetId = datasetId;
};

// Other tabs save to the same key, so a tab writes only the sources that it changed.
store.savedColorsStore.subscribe((colors) => {
    const previous = lastSavedColors;
    lastSavedColors = colors;
    if (currentDatasetId === undefined) return;
    const changedNames = listChangedNames(previous, colors);
    if (changedNames.length === 0) return;
    writeChangedColors(currentDatasetId, colors, changedNames);
});

// An event can arrive after a newer save, so the store loads the stored value, not the event value.
if (typeof window !== 'undefined') {
    window.addEventListener('storage', (event) => {
        if (currentDatasetId === undefined) return;
        if (event.key !== getStorageKey(currentDatasetId)) return;
        store.replaceSavedColors(readStoredColors(currentDatasetId));
    });
}

function getStorageKey(datasetId: string): string {
    return `${STORAGE_KEY_PREFIX}${datasetId}`;
}

function listChangedNames(previous: SourceColors, current: SourceColors): string[] {
    const names = new Set([...Object.keys(previous), ...Object.keys(current)]);
    return [...names].filter(
        (name) => !isSameColor(getOwnColor(previous, name), getOwnColor(current, name))
    );
}

function getOwnColor(colors: SourceColors, name: string): CustomColor | undefined {
    // Not `colors[name]`: a source can be named `__proto__`.
    return Object.hasOwn(colors, name) ? colors[name] : undefined;
}

function isSameColor(a: CustomColor | undefined, b: CustomColor | undefined): boolean {
    return a?.color === b?.color && a?.alpha === b?.alpha;
}

function writeChangedColors(datasetId: string, colors: SourceColors, names: string[]): void {
    const storage = getLocalStorage();
    if (!storage) return;
    const key = getStorageKey(datasetId);
    try {
        const merged = readStoredColors(datasetId);
        for (const name of names) {
            const color = getOwnColor(colors, name);
            if (color) merged[name] = color;
            else delete merged[name];
        }
        const json = JSON.stringify(merged);
        if (json !== storage.getItem(key)) storage.setItem(key, json);
    } catch (e) {
        console.warn('Failed to save the annotation source colors', e);
    }
}

function readStoredColors(datasetId: string): SourceColors {
    const storage = getLocalStorage();
    if (!storage) return Object.create(null);
    try {
        return parseStoredColors(JSON.parse(storage.getItem(getStorageKey(datasetId)) ?? '{}'));
    } catch (e) {
        console.warn('Failed to read the annotation source colors', e);
        return Object.create(null);
    }
}

function getLocalStorage(): Storage | undefined {
    try {
        return typeof localStorage === 'undefined' ? undefined : localStorage;
    } catch {
        // Denied storage access throws. The colors then stay in memory only.
        return undefined;
    }
}

// The stored value can come from an older version or a manual edit, so it is not trusted.
function parseStoredColors(value: unknown): SourceColors {
    // No prototype: a source can be named `__proto__`.
    const colors: SourceColors = Object.create(null);
    if (!isRecord(value) || Array.isArray(value)) return colors;
    for (const [name, entry] of Object.entries(value)) {
        if (!isCustomColor(entry)) continue;
        colors[name] = { color: entry.color, alpha: entry.alpha };
    }
    return colors;
}

function isRecord(value: unknown): value is Record<string, unknown> {
    return typeof value === 'object' && value !== null;
}

function isCustomColor(value: unknown): value is CustomColor {
    if (!isRecord(value)) return false;
    const { color, alpha } = value;
    return typeof color === 'string' && isHexColor(color) && isOpacity(alpha);
}

function isOpacity(value: unknown): value is number {
    return typeof value === 'number' && value >= 0 && value <= 1;
}
