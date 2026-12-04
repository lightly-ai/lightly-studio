import {
    metadataTileField,
    sourceTileField,
    tagTileField,
    TILE_FIELD_CLASSES,
    TILE_FIELD_CLASSIFICATIONS,
    TILE_FIELD_FILENAME,
    TILE_FIELD_TAGS,
    type TileFieldKind
} from '$lib/hooks/useTileFields/useTileFields';

export type TileFieldOption = { id: string; label: string; kind: TileFieldKind };

export type TileFieldGroup = {
    label: string;
    /** Picks the marker drawn in the group header. */
    kind: TileFieldKind;
    options: TileFieldOption[];
};

/**
 * The fields the "Show on thumbnails" menu offers on the images grid, grouped under a header each.
 * Everything a tile can show lives here, the filename and the classification pills included. The
 * Metadata group is left out when the collection has no metadata.
 */
export const getTileFieldOptions = ({
    tags,
    sources,
    metadataKeys
}: {
    tags: { tag_id: string; name: string }[];
    sources: { id: string; name: string }[];
    metadataKeys: string[];
}): TileFieldGroup[] => {
    const groups: TileFieldGroup[] = [
        {
            label: 'Image',
            kind: 'filename',
            options: [{ id: TILE_FIELD_FILENAME, label: 'Filename', kind: 'filename' }]
        },
        {
            label: 'Tags',
            kind: 'tag',
            options: [
                { id: TILE_FIELD_TAGS, label: 'All tags', kind: 'tag' },
                ...tags.map((tag) => ({
                    id: tagTileField(tag.tag_id),
                    label: tag.name,
                    kind: 'tag' as const
                }))
            ]
        },
        {
            label: 'Annotations',
            kind: 'class',
            options: [
                { id: TILE_FIELD_CLASSIFICATIONS, label: 'Classifications', kind: 'class' },
                { id: TILE_FIELD_CLASSES, label: 'Object classes', kind: 'class' },
                ...sources.map((source) => ({
                    id: sourceTileField(source.id),
                    label: source.name,
                    kind: 'source' as const
                }))
            ]
        },
        {
            label: 'Metadata',
            kind: 'metadata',
            options: metadataKeys.map((key) => ({
                id: metadataTileField(key),
                label: key,
                kind: 'metadata' as const
            }))
        }
    ];
    return groups.filter((group) => group.options.length > 0);
};

/** The fields the "Show on thumbnails" menu offers on the annotations grid. */
export const ANNOTATION_TILE_FIELD_OPTIONS: TileFieldGroup[] = [
    {
        label: 'Annotation',
        kind: 'class',
        options: [{ id: TILE_FIELD_CLASSES, label: 'Class name', kind: 'class' }]
    }
];

/** Returns the options of the given field ids, in option order. Ids without an option are skipped. */
export const getShownOptions = (fieldIds: string[], groups: TileFieldGroup[]): TileFieldOption[] =>
    groups.flatMap((group) => group.options).filter((option) => fieldIds.includes(option.id));

/** Keeps the options whose name contains the query, ignoring case, and drops emptied groups. */
export const filterTileFieldGroups = (
    groups: TileFieldGroup[],
    query: string
): TileFieldGroup[] => {
    const needle = query.trim().toLowerCase();
    if (needle === '') return groups;
    return groups
        .map((group) => ({
            ...group,
            options: group.options.filter((option) => option.label.toLowerCase().includes(needle))
        }))
        .filter((group) => group.options.length > 0);
};
