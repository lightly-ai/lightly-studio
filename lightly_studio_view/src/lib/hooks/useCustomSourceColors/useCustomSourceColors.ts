import { isHexColor } from '#lib/components/ui/color-picker/color-picker.helpers.ts';
import {
    createCustomColorStore,
    type CustomColor
} from '#lib/hooks/createCustomColorStore/index.ts';

type SourceColors = Record<string, CustomColor>;

// One key per source: tabs that save different sources never write the same key.
const STORAGE_KEY_PREFIX = 'lightlyStudio_annotationSourceColor_';

// Singleton instance
const store = createCustomColorStore();

// The dataset whose colors the store holds.
let currentDatasetId: string | undefined;

// True while the store takes in stored colors, which must not be written back.
let isLoadingStoredColors = false;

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
    currentDatasetId = datasetId;
    loadWithoutSaving(() => {
        store.reset();
        store.replaceSavedColors(readStoredColors(datasetId));
    });
};

store.savedColorsStore.subscribe((colors) => {
    const previous = lastSavedColors;
    lastSavedColors = colors;
    if (isLoadingStoredColors || currentDatasetId === undefined) return;
    for (const name of listChangedNames(previous, colors)) {
        writeStoredColor(currentDatasetId, name, getOwnColor(colors, name));
    }
});

// An event can arrive after a newer save, so the store loads the stored value, not the event value.
// A null key means that another tab cleared the storage.
if (typeof window !== 'undefined') {
    window.addEventListener('storage', (event) => {
        const datasetId = currentDatasetId;
        if (datasetId === undefined) return;
        const isOtherKey =
            event.key !== null && !event.key.startsWith(getDatasetKeyPrefix(datasetId));
        if (isOtherKey) return;
        loadWithoutSaving(() => store.replaceSavedColors(readStoredColors(datasetId)));
    });
}

function loadWithoutSaving(load: () => void): void {
    isLoadingStoredColors = true;
    try {
        load();
    } finally {
        isLoadingStoredColors = false;
    }
}

function getDatasetKeyPrefix(datasetId: string): string {
    // Encoded, so the dataset ID never contains the `:` that ends it.
    return `${STORAGE_KEY_PREFIX}${encodeURIComponent(datasetId)}:`;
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

function writeStoredColor(datasetId: string, name: string, color: CustomColor | undefined): void {
    const storage = getLocalStorage();
    if (!storage) return;
    const key = `${getDatasetKeyPrefix(datasetId)}${name}`;
    try {
        if (color) storage.setItem(key, JSON.stringify({ color: color.color, alpha: color.alpha }));
        else storage.removeItem(key);
    } catch (e) {
        console.warn('Failed to save the annotation source color', e);
    }
}

function readStoredColors(datasetId: string): SourceColors {
    // No prototype: a source can be named `__proto__`.
    const colors: SourceColors = Object.create(null);
    const storage = getLocalStorage();
    if (!storage) return colors;
    const prefix = getDatasetKeyPrefix(datasetId);
    for (let i = 0; i < storage.length; i++) {
        const key = storage.key(i);
        if (!key?.startsWith(prefix)) continue;
        const color = readStoredColor(storage, key);
        if (color) colors[key.slice(prefix.length)] = color;
    }
    return colors;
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
function readStoredColor(storage: Storage, key: string): CustomColor | undefined {
    let value: unknown;
    try {
        value = JSON.parse(storage.getItem(key) ?? 'null');
    } catch {
        // A failed read or a value that is not JSON: the source shows its default color.
        return undefined;
    }
    if (!isCustomColor(value)) return undefined;
    return { color: value.color, alpha: value.alpha };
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
