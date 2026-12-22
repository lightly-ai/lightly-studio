import { derived, type Readable, type Writable } from 'svelte/store';
import { useLocalStorage } from '#lib/hooks/useLocalStorage/useLocalStorage.ts';
import { isTileFieldId, type TileFieldId } from '#lib/utils/index.ts';

// Stored as plain strings: localStorage holds JSON, which may also come from an older version.
type TileFieldsByCollection = Record<string, string[]>;

interface UseTileFieldsReturn {
    /** The ticked field ids per collection id. */
    tileFields: Writable<TileFieldsByCollection>;
    /** Gives the fields a collection shows: `defaultFieldIds` until the user picks some. */
    shownTileFields: Readable<
        (collectionId: string, defaultFieldIds: TileFieldId[]) => TileFieldId[]
    >;
    toggleTileField: (
        collectionId: string,
        fieldId: TileFieldId,
        defaultFieldIds: TileFieldId[]
    ) => void;
    /** Forgets the user's choice, so the collection shows its default fields again. */
    resetTileFields: (collectionId: string) => void;
}

const getCollectionTileFields = (
    all: TileFieldsByCollection,
    collectionId: string,
    defaultFieldIds: TileFieldId[]
): TileFieldId[] => {
    // The value comes from localStorage, so it can be null, have a wrong shape or unknown ids.
    const fields = all?.[collectionId];
    return Array.isArray(fields) ? fields.filter(isTileFieldId) : defaultFieldIds;
};

// Kept in the browser, so the choice survives a reload.
const tileFields = useLocalStorage<TileFieldsByCollection>('lightlyStudio_tile_fields', {});

const shownTileFields = derived(
    tileFields,
    (all) => (collectionId: string, defaultFieldIds: TileFieldId[]) =>
        getCollectionTileFields(all, collectionId, defaultFieldIds)
);

/** The fields that grid tiles show, chosen per collection in the grid header. */
export const useTileFields = (): UseTileFieldsReturn => {
    const toggleTileField = (
        collectionId: string,
        fieldId: TileFieldId,
        defaultFieldIds: TileFieldId[]
    ): void => {
        tileFields.update((all) => {
            const current = getCollectionTileFields(all, collectionId, defaultFieldIds);
            const next = current.includes(fieldId)
                ? current.filter((id) => id !== fieldId)
                : [...current, fieldId];
            return { ...all, [collectionId]: next };
        });
    };

    const resetTileFields = (collectionId: string): void => {
        tileFields.update((all) => {
            const next = { ...all };
            delete next[collectionId];
            return next;
        });
    };

    return { tileFields, shownTileFields, toggleTileField, resetTileFields };
};
