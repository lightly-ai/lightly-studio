/** What a field shows; each kind has its own marker on tiles and in the menu. */
export type TileFieldKind = 'tag' | 'class' | 'source' | 'metadata' | 'filename';

/** The annotation classes of the tile, without the classifications. */
export const TILE_FIELD_CLASSES = 'classes' as const;
/** All tags of the sample. */
export const TILE_FIELD_TAGS = 'tags' as const;
/** The classes of the image's classification annotations, drawn as pills. */
export const TILE_FIELD_CLASSIFICATIONS = 'classifications' as const;
/** The filename bar at the bottom of the tile. */
export const TILE_FIELD_FILENAME = 'filename' as const;

/** The prefixes of the field ids that select one tag, annotation source or metadata key. */
export const TILE_FIELD_PREFIX = {
    tag: 'tag',
    source: 'source',
    metadata: 'metadata'
} as const;

/** The id of a field that a grid tile can show. */
export type TileFieldId =
    | typeof TILE_FIELD_CLASSES
    | typeof TILE_FIELD_TAGS
    | typeof TILE_FIELD_CLASSIFICATIONS
    | typeof TILE_FIELD_FILENAME
    | `${typeof TILE_FIELD_PREFIX.tag}:${string}`
    | `${typeof TILE_FIELD_PREFIX.source}:${string}`
    | `${typeof TILE_FIELD_PREFIX.metadata}:${string}`;

const FIELD_IDS_WITHOUT_KEY: readonly string[] = [
    TILE_FIELD_CLASSES,
    TILE_FIELD_TAGS,
    TILE_FIELD_CLASSIFICATIONS,
    TILE_FIELD_FILENAME
];

/** The field id of one tag: `tag:<tag_id>`. */
export const tagTileField = (tagId: string): TileFieldId => `${TILE_FIELD_PREFIX.tag}:${tagId}`;
/** The field id of one annotation source: `source:<collection_id>`. */
export const sourceTileField = (sourceId: string): TileFieldId =>
    `${TILE_FIELD_PREFIX.source}:${sourceId}`;
/** The field id of one metadata key: `metadata:<key>`. */
export const metadataTileField = (key: string): TileFieldId =>
    `${TILE_FIELD_PREFIX.metadata}:${key}`;

/** Whether a value, for example one read from localStorage, is a known tile field id with its key. */
export const isTileFieldId = (value: unknown): value is TileFieldId =>
    typeof value === 'string' &&
    (FIELD_IDS_WITHOUT_KEY.includes(value) ||
        Object.values(TILE_FIELD_PREFIX).some(
            (prefix) => value.startsWith(`${prefix}:`) && value.length > prefix.length + 1
        ));

interface ParsedTileField {
    /** The text before the first colon, or the whole id when it has no colon. */
    prefix: string;
    /** The tag id, the annotation source id, or the metadata key. Empty without a colon. */
    key: string;
}

/**
 * Splits a field id into its prefix and its key: `tag:t1` gives the prefix `tag` and the key `t1`.
 * A field id without a colon, such as `tags`, is all prefix.
 */
export const parseTileField = (fieldId: TileFieldId): ParsedTileField => {
    const colonIndex = fieldId.indexOf(':');
    if (colonIndex === -1) return { prefix: fieldId, key: '' };
    return { prefix: fieldId.slice(0, colonIndex), key: fieldId.slice(colonIndex + 1) };
};
