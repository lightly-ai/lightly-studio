import { isHexColor } from '$lib/components/ui/color-picker/color-picker.helpers';
import { createCustomColorStore, type CustomColor } from '$lib/hooks/createCustomColorStore';

const STORAGE_KEY_PREFIX = 'lightlyStudio_annotationSourceColors_';

// Singleton instance
const store = createCustomColorStore();

// The dataset whose colors the store holds. Undefined while the store loads a dataset.
let currentDatasetId: string | undefined;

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

store.savedColorsStore.subscribe((colors) => {
    if (currentDatasetId === undefined || typeof localStorage === 'undefined') return;
    try {
        localStorage.setItem(getStorageKey(currentDatasetId), JSON.stringify(colors));
    } catch (e) {
        console.warn('Failed to save the annotation source colors', e);
    }
});

// Each tab writes its whole map, so a tab takes in the saves of other tabs before its next write.
if (typeof window !== 'undefined') {
    window.addEventListener('storage', (event) => {
        if (currentDatasetId === undefined) return;
        if (event.key !== getStorageKey(currentDatasetId)) return;
        store.replaceSavedColors(parseStoredJson(event.newValue));
    });
}

function getStorageKey(datasetId: string): string {
    return `${STORAGE_KEY_PREFIX}${datasetId}`;
}

function readStoredColors(datasetId: string): Record<string, CustomColor> {
    if (typeof localStorage === 'undefined') return {};
    return parseStoredJson(localStorage.getItem(getStorageKey(datasetId)));
}

function parseStoredJson(json: string | null): Record<string, CustomColor> {
    try {
        return parseStoredColors(JSON.parse(json ?? '{}'));
    } catch (e) {
        console.warn('Failed to read the annotation source colors', e);
        return {};
    }
}

// The stored value can come from an older version or a manual edit, so it is not trusted.
function parseStoredColors(value: unknown): Record<string, CustomColor> {
    // No prototype: a source can be named `__proto__`.
    const colors: Record<string, CustomColor> = Object.create(null);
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
