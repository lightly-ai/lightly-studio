import { AnnotationType, type ImageView } from '$lib/api/lightly_studio_local';
import {
    getSampleClassificationPills,
    getSourceName
} from '$lib/components/SampleClassificationPills/getSampleClassificationPills';
import type { CustomColor } from '$lib/hooks/useCustomLabelColors';
import {
    getDefaultColor,
    getReadableTextColor,
    hexToRgb,
    parseTileField,
    TILE_FIELD_CLASSES,
    TILE_FIELD_CLASSIFICATIONS,
    TILE_FIELD_PREFIX,
    type TileFieldId,
    type TileFieldKind
} from '$lib/utils';
import { getColorPair } from '$lib/utils/getColorPair';

export interface TileChip {
    id: string;
    /** The filename is a bar of its own, not a chip. */
    kind: Exclude<TileFieldKind, 'filename'>;
    /** Muted lead text: the metadata key or the annotation source name. */
    label?: string;
    /** The value the chip shows: class name with count, tag name, or metadata value. */
    text: string;
    /** The full text for the tooltip. */
    title: string;
    /** The class color of a class chip, the source color of a source chip, or the tag color. */
    color?: string;
    /** The text color on a class chip, which is filled with `color`. */
    textColor?: string;
}

type CustomColors = Record<string, CustomColor | undefined>;
type ImageSample = Pick<ImageView, 'annotations'>;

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

/** Chips for an image tile: one per class or class of a source. */
export const getImageTileChips = ({ fields, ...context }: GetImageTileChipsParams): TileChip[] => {
    const parsedFields = fields.map(parseTileField);
    return Object.entries(FIELD_CHIPS).flatMap(([prefix, getChips]) =>
        parsedFields
            .filter((field) => field.prefix === prefix)
            .flatMap((field) => getChips(field.key, context))
    );
};

type FieldChipsHandler = (key: string, context: ImageTileChipContext) => TileChip[];

const countClasses = (annotations: ImageView['annotations']): Map<string, number> => {
    const counts = new Map<string, number>();
    for (const annotation of annotations) {
        const name = annotation.annotation_label.annotation_label_name;
        counts.set(name, (counts.get(name) ?? 0) + 1);
    }
    return counts;
};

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
const classificationChips = ({
    sample,
    isSourceVisible,
    collectionIdToName,
    customColors
}: ImageTileChipContext): TileChip[] =>
    getSampleClassificationPills({
        annotations: sample.annotations,
        isSourceVisible,
        collectionIdToName,
        multipleSourcesVisible: false,
        enforceColoringByClass: true
    }).map((pill) => ({
        id: `classification:${pill.id}`,
        kind: 'class',
        text: pill.label,
        title: pill.title,
        ...getFillColors(customColors, pill.label)
    }));

const classChip = (name: string, count: number, customColors: CustomColors): TileChip => ({
    id: `class:${name}`,
    kind: 'class',
    text: classText(name, count),
    title: `Class: ${classText(name, count)}`,
    ...getFillColors(customColors, name)
});

const classChips = ({
    sample,
    isSourceVisible,
    customColors
}: ImageTileChipContext): TileChip[] => {
    // Classifications have their own field, so object classes are the other annotation types.
    const objects = sample.annotations.filter(
        (annotation) =>
            annotation.annotation_type !== AnnotationType.CLASSIFICATION &&
            isSourceVisible(annotation.annotation_collection_id)
    );
    return [...countClasses(objects)].map(([name, count]) => classChip(name, count, customColors));
};

// A ticked source shows even while the source filter hides it: the user asked for it.
const sourceChips = (
    sourceId: string,
    { sample, collectionIdToName, customSourceColors }: ImageTileChipContext
): TileChip[] => {
    const sourceName = getSourceName(sourceId, collectionIdToName);
    const own = sample.annotations.filter(
        (annotation) => annotation.annotation_collection_id === sourceId
    );
    return [...countClasses(own)].map(([name, count]) => ({
        id: `source:${sourceId}:${name}`,
        kind: 'source',
        label: sourceName,
        text: classText(name, count),
        title: `Source ${sourceName}: ${classText(name, count)}`,
        color: getFillColors(customSourceColors, sourceName).color
    }));
};

// A field without a value draws no chip, so tiles without the field stay clean. Chips stack in the
// order of these keys, whatever the order the fields were ticked in. Unknown fields and the
// filename draw no chip.
const FIELD_CHIPS: Record<string, FieldChipsHandler> = {
    [TILE_FIELD_CLASSIFICATIONS]: (_key, context) => classificationChips(context),
    [TILE_FIELD_CLASSES]: (_key, context) => classChips(context),
    [TILE_FIELD_PREFIX.source]: sourceChips
};
