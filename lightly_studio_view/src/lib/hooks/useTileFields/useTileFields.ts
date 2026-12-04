import { derived, type Readable } from 'svelte/store';
import { useFeatureFlags } from '$lib/hooks/useFeatureFlags/useFeatureFlags';
import { useLocalStorage } from '$lib/hooks/useLocalStorage/useLocalStorage';

/**
 * Field ids that a grid tile can show. One tag uses `tag:<tag_id>`, one annotation source uses
 * `source:<collection_id>`, and a metadata field uses `metadata:<key>`.
 */
export const TILE_FIELD_CLASSES = 'classes';
export const TILE_FIELD_TAGS = 'tags';
/** The classes of the image's classification annotations, the pills tiles have always shown. */
export const TILE_FIELD_CLASSIFICATIONS = 'classifications';
/** The filename bar at the bottom of the tile. */
export const TILE_FIELD_FILENAME = 'filename';
const TAG_PREFIX = 'tag:';
const SOURCE_PREFIX = 'source:';
const METADATA_PREFIX = 'metadata:';

export const tagTileField = (tagId: string): string => `${TAG_PREFIX}${tagId}`;
export const sourceTileField = (sourceId: string): string => `${SOURCE_PREFIX}${sourceId}`;
export const metadataTileField = (key: string): string => `${METADATA_PREFIX}${key}`;

const stripPrefix = (fieldId: string, prefix: string): string | undefined =>
    fieldId.startsWith(prefix) ? fieldId.slice(prefix.length) : undefined;

/** Returns the tag id of a field id, or undefined when the field is not one tag. */
export const getTagId = (fieldId: string): string | undefined => stripPrefix(fieldId, TAG_PREFIX);

/** Returns the annotation source id of a field id, or undefined when the field is not one source. */
export const getSourceId = (fieldId: string): string | undefined =>
    stripPrefix(fieldId, SOURCE_PREFIX);

/** Returns the metadata key of a field id, or undefined when the field is not metadata. */
export const getMetadataKey = (fieldId: string): string | undefined =>
    stripPrefix(fieldId, METADATA_PREFIX);

/** What a field shows; each kind has its own marker on tiles and in the menu. */
export type TileFieldKind = 'tag' | 'class' | 'source' | 'metadata' | 'filename';

// Until the user picks fields, tiles show what they showed before the feature: the pills.
const DEFAULT_TILE_FIELDS = [TILE_FIELD_CLASSIFICATIONS];

/** Returns the fields a collection shows on its tiles. Until the user picks some, the pills. */
export const getCollectionTileFields = (
    all: Record<string, string[]>,
    collectionId: string
): string[] => all[collectionId] ?? DEFAULT_TILE_FIELDS;

// Ticked fields per collection id. Kept in the browser, so they survive a reload.
const tileFields = useLocalStorage<Record<string, string[]>>('tileFields', {});

/** The fields shown on grid tiles, chosen per collection in the grid header. */
export const useTileFields = () => {
    const toggleTileField = (collectionId: string, fieldId: string): void => {
        tileFields.update((all) => {
            const current = getCollectionTileFields(all, collectionId);
            const next = current.includes(fieldId)
                ? current.filter((id) => id !== fieldId)
                : [...current, fieldId];
            return { ...all, [collectionId]: next };
        });
    };

    const clearTileFields = (collectionId: string): void => {
        tileFields.update((all) => ({ ...all, [collectionId]: [] }));
    };

    return { tileFields, toggleTileField, clearTileFields };
};

// One feature flags request per app, made when the first caller asks.
let tileFieldsEnabled: Readable<boolean> | undefined;

/** Whether the backend has switched on the "Show on thumbnails" feature. */
export const useTileFieldsEnabled = (): Readable<boolean> => {
    tileFieldsEnabled ??= derived(useFeatureFlags().featureFlags, (flags) =>
        flags.includes('tile_fields')
    );
    return tileFieldsEnabled;
};
