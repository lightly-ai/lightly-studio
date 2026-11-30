import {
    metadataTileField,
    sourceTileField,
    tagTileField,
    TILE_FIELD_CLASSES,
    TILE_FIELD_TAGS,
    type TileFieldKind
} from '$lib/hooks/useTileFields/useTileFields';

export type TileFieldOption = { id: string; label: string };

export type TileFieldGroup = {
    label: string;
    /** The kind of the group's options, which picks the marker drawn in the group header. */
    kind: TileFieldKind;
    options: TileFieldOption[];
};

/**
 * The fields the "Show on tiles" menu offers, grouped under a header each. Tags and Annotations
 * always start with their "all" row; the Metadata group is left out without keys.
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
            label: 'Tags',
            kind: 'tag',
            options: [
                { id: TILE_FIELD_TAGS, label: 'All tags' },
                ...tags.map((tag) => ({ id: tagTileField(tag.tag_id), label: tag.name }))
            ]
        },
        {
            label: 'Annotations',
            kind: 'class',
            options: [
                { id: TILE_FIELD_CLASSES, label: 'Classes' },
                ...sources.map((source) => ({
                    id: sourceTileField(source.id),
                    label: source.name
                }))
            ]
        },
        {
            label: 'Metadata',
            kind: 'metadata',
            options: metadataKeys.map((key) => ({ id: metadataTileField(key), label: key }))
        }
    ];
    return groups.filter((group) => group.options.length > 0);
};

/** The fields the "Show on tiles" menu offers on the annotations grid. Tags and metadata follow later. */
export const getAnnotationTileFieldOptions = (): TileFieldGroup[] => [
    {
        label: 'Annotation',
        kind: 'class',
        options: [{ id: TILE_FIELD_CLASSES, label: 'Class name' }]
    }
];

/** Returns the stored fields that still exist among the options, in option order. */
export const getShownTileFields = (fields: string[], groups: TileFieldGroup[]): string[] =>
    groups
        .flatMap((group) => group.options.map((option) => option.id))
        .filter((id) => fields.includes(id));

/** Returns the options of the given field ids, in the given order. Ids without an option are skipped. */
export const getShowingGroup = (
    fieldIds: string[],
    groups: TileFieldGroup[]
): TileFieldOption[] => {
    const options = groups.flatMap((group) => group.options);
    return fieldIds.flatMap((id) => options.find((option) => option.id === id) ?? []);
};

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
