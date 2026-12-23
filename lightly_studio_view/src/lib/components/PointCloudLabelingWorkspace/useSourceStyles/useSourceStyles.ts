import { writable, type Readable } from 'svelte/store';
import { isSourceStyle, type SourceStyle } from './sourceStyles';

type SourceStylesByName = Readonly<Record<string, SourceStyle>>;

// One key per source, separate from the image source colors.
const STORAGE_KEY_PREFIX = 'lightlyStudio_mcapSourceStyle_';

// Singleton: every MCAP workspace component shows the same styles.
const styles = writable<SourceStylesByName>(createEmptyStyles());

// The dataset whose styles the store holds.
let currentDatasetId: string | undefined;

interface UseSourceStylesReturn {
    /** Saved styles by annotation source name. */
    sourceStylesStore: Readable<SourceStylesByName>;
    setSourceStyle: (sourceName: string, style: SourceStyle) => void;
    /** Removes the saved style, so the source shows the default style. */
    resetSourceStyle: (sourceName: string) => void;
}

// An event can arrive after a newer save, so the store loads the stored value, not the event value.
// A null key means that another tab cleared the storage.
if (typeof window !== 'undefined') {
    window.addEventListener('storage', (event) => {
        const datasetId = currentDatasetId;
        if (datasetId === undefined) return;
        const isOtherKey =
            event.key !== null && !event.key.startsWith(getDatasetKeyPrefix(datasetId));
        if (isOtherKey) return;
        styles.set(readStoredStyles(datasetId));
    });
}

/** The MCAP workspace styles of the annotation sources, saved in the browser per dataset. */
export function useSourceStyles(): UseSourceStylesReturn {
    return { sourceStylesStore: styles, setSourceStyle, resetSourceStyle };
}

/** Loads the saved source styles of the dataset. A call with the same dataset does nothing. */
export function setSourceStyleDataset(datasetId: string): void {
    if (datasetId === currentDatasetId) return;
    currentDatasetId = datasetId;
    styles.set(readStoredStyles(datasetId));
}

function setSourceStyle(sourceName: string, style: SourceStyle): void {
    styles.update((current) => {
        const next = copyStyles(current);
        next[sourceName] = style;
        return next;
    });
    writeStoredStyle(sourceName, style);
}

function resetSourceStyle(sourceName: string): void {
    styles.update((current) => {
        const next = copyStyles(current);
        delete next[sourceName];
        return next;
    });
    writeStoredStyle(sourceName, undefined);
}

// No prototype: a source can be named `__proto__`.
function createEmptyStyles(): Record<string, SourceStyle> {
    return Object.create(null);
}

function copyStyles(current: SourceStylesByName): Record<string, SourceStyle> {
    return Object.assign(createEmptyStyles(), current);
}

function getDatasetKeyPrefix(datasetId: string): string {
    // Encoded, so the dataset ID never contains the `:` that ends it.
    return `${STORAGE_KEY_PREFIX}${encodeURIComponent(datasetId)}:`;
}

function writeStoredStyle(sourceName: string, style: SourceStyle | undefined): void {
    const storage = getLocalStorage();
    if (!storage || currentDatasetId === undefined) return;
    const key = `${getDatasetKeyPrefix(currentDatasetId)}${sourceName}`;
    try {
        if (style) storage.setItem(key, JSON.stringify(style));
        else storage.removeItem(key);
    } catch (e) {
        console.warn('Failed to save the annotation source style', e);
    }
}

function readStoredStyles(datasetId: string): SourceStylesByName {
    const stored = createEmptyStyles();
    const storage = getLocalStorage();
    if (!storage) return stored;
    const prefix = getDatasetKeyPrefix(datasetId);
    for (let i = 0; i < storage.length; i++) {
        const key = storage.key(i);
        if (!key?.startsWith(prefix)) continue;
        const style = readStoredStyle(storage, key);
        if (style) stored[key.slice(prefix.length)] = style;
    }
    return stored;
}

// The stored value can come from an older version or a manual edit, so it is not trusted.
function readStoredStyle(storage: Storage, key: string): SourceStyle | undefined {
    let value: unknown;
    try {
        value = JSON.parse(storage.getItem(key) ?? 'null');
    } catch {
        // A value that is not JSON: the source shows the default style.
        return undefined;
    }
    if (!isSourceStyle(value)) return undefined;
    return { lineStyle: value.lineStyle, opacity: value.opacity };
}

function getLocalStorage(): Storage | undefined {
    try {
        return typeof localStorage === 'undefined' ? undefined : localStorage;
    } catch {
        // Denied storage access throws. The styles then stay in memory only.
        return undefined;
    }
}
