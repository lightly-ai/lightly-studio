import { AnnotationType, type AnnotationView, type ImageView } from '$lib/api/lightly_studio_local';
import {
    getMetadataKey,
    getSourceId,
    getTagId,
    tagTileField,
    TILE_FIELD_CLASSES,
    TILE_FIELD_TAGS,
    type TileFieldKind
} from '$lib/hooks/useTileFields/useTileFields';
import { getColorBySource, getLabelColor } from '$lib/utils';
import { formatMetadataValue } from '$lib/utils/formatter';

export interface TileChip {
    id: string;
    kind: TileFieldKind;
    /** Muted lead text: the metadata key or the annotation source name. */
    label?: string;
    /** The tag name or the metadata value. */
    text: string;
    /** Full text for the tooltip, naming the kind. */
    title: string;
    /** The class color of a class chip, or the source color of a source chip. */
    color?: string;
}

type Tag = ImageView['tags'][number];

// Chips stack in this order whatever the order the fields were ticked in.
const KIND_ORDER: TileFieldKind[] = ['tag', 'class', 'source', 'metadata'];

type CustomColors = Parameters<typeof getLabelColor>[0];
type ImageSample = Pick<ImageView, 'annotations' | 'tags' | 'metadata_dict'>;

/** Chips for an image tile: one per tag, class, class of a source, or metadata value. */
export const getImageTileChips = ({
    fields,
    sample,
    isSourceVisible,
    sourceNames,
    customColors,
    customSourceColors
}: {
    fields: string[];
    sample: ImageSample;
    isSourceVisible: (sourceId: string) => boolean;
    /** Annotation source names by id, for the chips of single sources. */
    sourceNames: Record<string, string>;
    /** The custom label colors, so chip colors follow changes made in the side panel. */
    customColors: CustomColors;
    /** The custom source colors, set in the Annotation Sources panel. */
    customSourceColors: CustomColors;
}): TileChip[] => {
    const chips = fields.flatMap((fieldId) =>
        getFieldChips({
            fieldId,
            sample,
            isSourceVisible,
            sourceNames,
            customColors,
            customSourceColors
        })
    );
    // "All tags" and a single tag field can both give the same tag; it shows once.
    const uniqueChips = chips.filter(
        (chip, index) => chips.findIndex((other) => other.id === chip.id) === index
    );
    // Array.sort is stable, so chips of one kind keep the order the fields were ticked in.
    return uniqueChips.sort((a, b) => KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind));
};

/** Chips for an annotation tile: its class name. */
export const getAnnotationTileChips = ({
    fields,
    annotation,
    customColors
}: {
    fields: string[];
    annotation: AnnotationView;
    /** The custom label colors, so chip colors follow changes made in the side panel. */
    customColors: CustomColors;
}): TileChip[] => {
    if (!fields.includes(TILE_FIELD_CLASSES)) return [];
    const name = annotation.annotation_label.annotation_label_name;
    return [
        {
            id: 'class',
            kind: 'class',
            text: name,
            title: `Class: ${name}`,
            color: getLabelColor(customColors, name)
        }
    ];
};

const getFieldChips = ({
    fieldId,
    sample,
    isSourceVisible,
    sourceNames,
    customColors,
    customSourceColors
}: {
    fieldId: string;
    sample: ImageSample;
    isSourceVisible: (sourceId: string) => boolean;
    sourceNames: Record<string, string>;
    customColors: CustomColors;
    customSourceColors: CustomColors;
}): TileChip[] => {
    // A field without a value draws no chip, so tiles without the field stay clean.
    if (fieldId === TILE_FIELD_TAGS) {
        return sample.tags.map((tag) => tagChip(tag));
    }
    if (fieldId === TILE_FIELD_CLASSES) {
        return classChips(sample, isSourceVisible, customColors);
    }
    const sourceId = getSourceId(fieldId);
    if (sourceId !== undefined) {
        // A ticked source shows even while the source filter hides it: the user asked for it.
        const sourceName = sourceNames[sourceId] ?? 'Annotation source';
        return sourceChips(sample, sourceId, sourceName, customSourceColors);
    }
    const tagId = getTagId(fieldId);
    if (tagId !== undefined) {
        const tag = sample.tags.find((t) => t.tag_id === tagId);
        return tag ? [tagChip(tag)] : [];
    }
    const chip = metadataChip(fieldId, sample.metadata_dict);
    return chip ? [chip] : [];
};

/** Counts the annotations per class name, skipping classifications, which have their own pills. */
const countClasses = (annotations: ImageView['annotations']): Map<string, number> => {
    const counts = new Map<string, number>();
    for (const annotation of annotations) {
        if (annotation.annotation_type === AnnotationType.CLASSIFICATION) continue;
        const name = annotation.annotation_label.annotation_label_name;
        counts.set(name, (counts.get(name) ?? 0) + 1);
    }
    return counts;
};

const classText = (name: string, count: number): string => (count > 1 ? `${name} ×${count}` : name);

const classChips = (
    sample: ImageSample,
    isSourceVisible: (sourceId: string) => boolean,
    customColors: CustomColors
): TileChip[] => {
    const visible = sample.annotations.filter((annotation) =>
        isSourceVisible(annotation.annotation_collection_id)
    );
    return [...countClasses(visible)].map(([name, count]) => ({
        id: `class:${name}`,
        kind: 'class',
        text: classText(name, count),
        title: `Class: ${classText(name, count)}`,
        color: getLabelColor(customColors, name)
    }));
};

const sourceChips = (
    sample: ImageSample,
    sourceId: string,
    sourceName: string,
    customSourceColors: CustomColors
): TileChip[] => {
    const own = sample.annotations.filter(
        (annotation) => annotation.annotation_collection_id === sourceId
    );
    return [...countClasses(own)].map(([name, count]) => ({
        id: `source:${sourceId}:${name}`,
        kind: 'source',
        label: sourceName,
        text: classText(name, count),
        title: `Source ${sourceName}: ${classText(name, count)}`,
        color: customSourceColors[sourceName]?.color ?? getColorBySource(sourceName).color
    }));
};

const tagChip = (tag: Tag): TileChip => ({
    id: tagTileField(tag.tag_id),
    kind: 'tag',
    text: tag.name,
    title: `Tag: ${tag.name}`
});

const metadataChip = (fieldId: string, metadata: ImageView['metadata_dict']): TileChip | null => {
    const key = getMetadataKey(fieldId);
    if (key === undefined || metadata?.data[key] === undefined) return null;
    const text = formatMetadataValue(metadata.data[key]);
    return text === ''
        ? null
        : { id: fieldId, kind: 'metadata', label: key, text, title: `${key}: ${text}` };
};
