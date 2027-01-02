import type { TagView } from '#lib/api/lightly_studio_local/index.ts';
import {
    metadataTileField,
    sourceTileField,
    tagTileField,
    TILE_FIELD_CLASSES,
    TILE_FIELD_CLASSIFICATIONS,
    TILE_FIELD_FILENAME,
    TILE_FIELD_TAGS,
    type TileFieldId,
    type TileFieldKind
} from '#lib/utils/index.ts';

export interface TileFieldOption {
    id: TileFieldId;
    label: string;
    kind: TileFieldKind;
}

export interface TileFieldGroup {
    label: string;
    options: TileFieldOption[];
}

/** What the "Show on thumbnails" menu offers on one grid, and what it shows until the user picks. */
export interface TileFieldGrid {
    groups: TileFieldGroup[];
    defaultFieldIds: TileFieldId[];
}

const FILENAME_OPTION: TileFieldOption = {
    id: TILE_FIELD_FILENAME,
    label: 'Filename',
    kind: 'filename'
};

interface GetImageTileFieldGroupsParams {
    tags: Pick<TagView, 'tag_id' | 'name'>[];
    /** Annotation source names by id. */
    collectionIdToName: Record<string, string>;
    metadataKeys: string[];
}

/**
 * The fields the "Show on thumbnails" menu offers on the images grid, grouped under a header each.
 * Everything a tile can show lives here, the filename and the classification pills included. The
 * Metadata group is left out when the collection has no metadata.
 */
export const getImageTileFieldGroups = ({
    tags,
    collectionIdToName,
    metadataKeys
}: GetImageTileFieldGroupsParams): TileFieldGroup[] => {
    const groups: TileFieldGroup[] = [
        {
            label: 'Image',
            options: [FILENAME_OPTION]
        },
        {
            label: 'Tags',
            options: [
                { id: TILE_FIELD_TAGS, label: 'All tags', kind: 'tag' },
                ...tags.map(
                    (tag): TileFieldOption => ({
                        id: tagTileField(tag.tag_id),
                        label: tag.name,
                        kind: 'tag'
                    })
                )
            ]
        },
        {
            label: 'Annotations',
            options: [
                { id: TILE_FIELD_CLASSIFICATIONS, label: 'Classifications', kind: 'class' },
                { id: TILE_FIELD_CLASSES, label: 'Object classes', kind: 'class' },
                ...Object.entries(collectionIdToName).map(
                    ([sourceId, name]): TileFieldOption => ({
                        id: sourceTileField(sourceId),
                        label: name,
                        kind: 'source'
                    })
                )
            ]
        },
        {
            label: 'Metadata',
            options: metadataKeys.map(
                (key): TileFieldOption => ({
                    id: metadataTileField(key),
                    label: key,
                    kind: 'metadata'
                })
            )
        }
    ];
    return groups.filter((group) => group.options.length > 0);
};

/**
 * The images grid shows the classifications until the user picks fields, as tiles did before. Its
 * groups depend on the collection, so getImageTileFieldGroups builds them.
 */
export const IMAGE_TILE_FIELD_GRID: Pick<TileFieldGrid, 'defaultFieldIds'> = {
    defaultFieldIds: [TILE_FIELD_CLASSIFICATIONS]
};

export const ANNOTATION_TILE_FIELD_GRID: TileFieldGrid = {
    groups: [
        {
            label: 'Annotation',
            options: [{ id: TILE_FIELD_CLASSES, label: 'Class name', kind: 'class' }]
        }
    ],
    defaultFieldIds: [TILE_FIELD_CLASSES]
};

/**
 * The annotations grid has the collection id of the images grid, so it keeps its fields under its
 * own key. Without it, a field ticked on one grid changes the other.
 */
export const annotationTileFieldsKey = (collectionId: string): string =>
    `${collectionId}/annotations`;

export const MCAP_TILE_FIELD_GRID: TileFieldGrid = {
    groups: [{ label: 'Sequence', options: [FILENAME_OPTION] }],
    defaultFieldIds: []
};

/** Returns the options of the given field ids, in option order. Ids without an option are skipped. */
export const getOptionsForFieldIds = (
    fieldIds: TileFieldId[],
    groups: TileFieldGroup[]
): TileFieldOption[] =>
    groups.flatMap((group) => group.options).filter((option) => fieldIds.includes(option.id));

/** The DOM id of a field's row in the menu, so the list can name its highlighted row. */
// Encoded, because a metadata key can hold spaces, which an id cannot.
export const tileFieldRowId = (fieldId: string): string =>
    `tile-field-row-${encodeURIComponent(fieldId)}`;

/** Tells if the grid shows other fields than its default. Ids without an option are skipped. */
export const isChangedFromDefault = (
    fieldIds: TileFieldId[],
    { groups, defaultFieldIds }: TileFieldGrid
): boolean => {
    const shownIds = getOptionsForFieldIds(fieldIds, groups).map((option) => option.id);
    const defaultIds = getOptionsForFieldIds(defaultFieldIds, groups).map((option) => option.id);
    return (
        shownIds.length !== defaultIds.length ||
        shownIds.some((fieldId, index) => fieldId !== defaultIds[index])
    );
};
