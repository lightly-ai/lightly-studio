import {
    AnnotationType,
    type ImageView,
    type ImageViewTag
} from '#lib/api/lightly_studio_local/index.ts';
import {
    getSampleClassificationPills,
    getSourceName
} from '#lib/components/SampleClassificationPills/index.ts';
import type { CustomColor } from '#lib/hooks/useCustomLabelColors.ts';
import {
    formatMetadataValue,
    getDefaultColor,
    getReadableTextColor,
    hexToRgb,
    metadataTileField,
    parseTileField,
    tagTileField,
    TILE_FIELD_CLASSES,
    TILE_FIELD_CLASSIFICATIONS,
    TILE_FIELD_PREFIX,
    TILE_FIELD_TAGS,
    type TileFieldId,
    type TileFieldKind
} from '#lib/utils/index.ts';
import { getColorPair } from '#lib/utils/getColorPair.ts';
import { uniqBy } from 'lodash-es';

export interface TileChip {
    id: string;
    /** The filename is a bar of its own, not a chip. */
    kind: Exclude<TileFieldKind, 'filename'>;
    /** Muted lead text: the metadata key or the annotation source name. */
    label?: string;
    /** The value the chip shows: class name with count, tag name, or metadata value. */
    text: string;
    /** Names the line of the chip in the +N tooltip: the kind, source name or metadata key. */
    group: string;
    /** The class color of a class chip, the source color of a source chip, or the tag color. */
    color?: string;
    /** The text color on a class chip, which is filled with `color`. */
    textColor?: string;
}

type TileTag = Pick<ImageViewTag, 'tag_id' | 'name'>;

type CustomColors = Record<string, CustomColor | undefined>;
type ImageSample = Pick<ImageView, 'annotations' | 'tags' | 'metadata_dict'>;

interface ImageTileChipContext {
    sample: ImageSample;
    /** Whether the source filter shows the annotations of a source. */
    isSourceVisible: (sourceId: string) => boolean;
    /** Annotation source names by id. */
    collectionIdToName: Record<string, string>;
    /** The custom label colors, so chip colors follow changes made in the side panel. */
    customColors: CustomColors;
    /** The custom source colors, set in the Annotation Sources panel. */
    customSourceColors: CustomColors;
}

interface GetImageTileChipsParams extends ImageTileChipContext {
    fields: TileFieldId[];
}

interface FieldChipsContext extends ImageTileChipContext {
    /** Sources ticked as fields. Their classes show as source chips, not as class chips. */
    tickedSourceIds: Set<string>;
}

interface GetAnnotationTileChipsParams {
    fields: TileFieldId[];
    className: string;
    /** The custom label colors, so chip colors follow changes made in the side panel. */
    customColors: CustomColors;
}

/** Chips for an image tile: one per tag, class, class of a source, or metadata value. */
export const getImageTileChips = ({ fields, ...context }: GetImageTileChipsParams): TileChip[] => {
    const parsedFields = fields.map(parseTileField);
    const tickedSourceIds = new Set(
        parsedFields
            .filter((field) => field.prefix === TILE_FIELD_PREFIX.source)
            .map((field) => field.key)
    );
    const fieldContext = { ...context, tickedSourceIds };
    const chips = Object.entries(FIELD_CHIPS).flatMap(([prefix, getChips]) =>
        parsedFields
            .filter((field) => field.prefix === prefix)
            .flatMap((field) => getChips(field.key, fieldContext))
    );
    // "All tags" and a single tag field can both give the same tag; it shows once.
    return uniqBy(chips, 'id');
};

/** Chips for an annotation tile: its class name. */
export const getAnnotationTileChips = ({
    fields,
    className,
    customColors
}: GetAnnotationTileChipsParams): TileChip[] =>
    fields.includes(TILE_FIELD_CLASSES) ? [classChip(className, 1, customColors)] : [];

type FieldChipsHandler = (key: string, context: FieldChipsContext) => TileChip[];

/** The class names with their annotation counts, the highest count first, then by name. */
const countClasses = (annotations: ImageView['annotations']): [string, number][] => {
    const counts = annotations.reduce((countByName, { annotation_label }) => {
        const name = annotation_label.annotation_label_name;
        return countByName.set(name, (countByName.get(name) ?? 0) + 1);
    }, new Map<string, number>());
    return [...counts].sort(
        ([nameA, countA], [nameB, countB]) => countB - countA || nameA.localeCompare(nameB)
    );
};

/** Whether the classes of a source show as class chips: a ticked source shows them itself. */
const showsClassChipsOf =
    ({
        isSourceVisible,
        tickedSourceIds
    }: Pick<FieldChipsContext, 'isSourceVisible' | 'tickedSourceIds'>) =>
    (sourceId: string): boolean =>
        isSourceVisible(sourceId) && !tickedSourceIds.has(sourceId);

const classText = (name: string, count: number): string => (count > 1 ? `${name} ×${count}` : name);

/** The fill color of a class or source name, and the text color that reads best on it. */
const getFillColors = (
    customColors: CustomColors,
    name: string
): Pick<TileChip, 'color' | 'textColor'> => {
    const customColor = customColors[name];
    // Chips are labels, so they are opaque. The alpha of a custom color is for the overlays.
    const { color } = customColor
        ? getColorPair(hexToRgb(customColor.color), 1)
        : getDefaultColor(name, 1);
    return { color, textColor: getReadableTextColor(color) };
};

/** The classification pills as chips, colored by class. */
const classificationChips = (context: FieldChipsContext): TileChip[] =>
    getSampleClassificationPills({
        annotations: context.sample.annotations,
        isSourceVisible: showsClassChipsOf(context),
        collectionIdToName: context.collectionIdToName,
        multipleSourcesVisible: false,
        enforceColoringByClass: true
    }).map((pill) => ({
        id: `classification:${pill.id}`,
        kind: 'class',
        text: pill.label,
        group: 'Classifications',
        ...getFillColors(context.customColors, pill.label)
    }));

const classChip = (name: string, count: number, customColors: CustomColors): TileChip => ({
    id: `class:${name}`,
    kind: 'class',
    text: classText(name, count),
    group: 'Classes',
    ...getFillColors(customColors, name)
});

const classChips = (context: FieldChipsContext): TileChip[] => {
    const showsClassChips = showsClassChipsOf(context);
    // Classifications have their own field, so object classes are the other annotation types.
    const objects = context.sample.annotations.filter(
        (annotation) =>
            annotation.annotation_type !== AnnotationType.CLASSIFICATION &&
            showsClassChips(annotation.annotation_collection_id)
    );
    return countClasses(objects).map(([name, count]) =>
        classChip(name, count, context.customColors)
    );
};

// A ticked source shows even while the source filter hides it: the user asked for it.
const sourceChips = (
    sourceId: string,
    { sample, collectionIdToName, customSourceColors }: FieldChipsContext
): TileChip[] => {
    const sourceName = getSourceName(sourceId, collectionIdToName);
    const own = sample.annotations.filter(
        (annotation) => annotation.annotation_collection_id === sourceId
    );
    return countClasses(own).map(([name, count]) => ({
        id: `source:${sourceId}:${name}`,
        kind: 'source',
        label: sourceName,
        text: classText(name, count),
        group: sourceName,
        color: getFillColors(customSourceColors, sourceName).color
    }));
};

const tagChip = (tag: TileTag): TileChip => ({
    id: tagTileField(tag.tag_id),
    kind: 'tag',
    text: tag.name,
    group: 'Tags',
    color: getDefaultColor(tag.name, 1).color
});

const metadataChips = (key: string, metadata: ImageView['metadata_dict']): TileChip[] => {
    const metadataValues = metadata?.data ?? {};
    if (!Object.hasOwn(metadataValues, key) || metadataValues[key] == null) return [];
    const text = formatMetadataValue(metadataValues[key]);
    return [{ id: metadataTileField(key), kind: 'metadata', label: key, text, group: key }];
};

// A field without a value draws no chip, so tiles without the field stay clean. Chips stack in the
// order of these keys, whatever the order the fields were ticked in. Unknown fields and the
// filename draw no chip.
const FIELD_CHIPS: Record<string, FieldChipsHandler> = {
    [TILE_FIELD_TAGS]: (_key, { sample }) => sample.tags.map(tagChip),
    [TILE_FIELD_PREFIX.tag]: (tagId, { sample }) =>
        sample.tags.filter((tag) => tag.tag_id === tagId).map(tagChip),
    [TILE_FIELD_CLASSIFICATIONS]: (_key, context) => classificationChips(context),
    [TILE_FIELD_CLASSES]: (_key, context) => classChips(context),
    [TILE_FIELD_PREFIX.source]: sourceChips,
    [TILE_FIELD_PREFIX.metadata]: (key, { sample }) => metadataChips(key, sample.metadata_dict)
};
