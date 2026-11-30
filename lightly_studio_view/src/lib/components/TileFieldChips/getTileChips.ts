import type { ImageView } from '$lib/api/lightly_studio_local';
import {
    getMetadataKey,
    getTagId,
    TILE_FIELD_TAGS,
    type TileFieldKind
} from '$lib/hooks/useTileFields/useTileFields';
import { formatMetadataValue } from '$lib/utils/formatter';

export interface TileChip {
    id: string;
    kind: TileFieldKind;
    /** Muted lead text: the metadata key. */
    label?: string;
    /** The tag name or the metadata value. */
    text: string;
    /** Full text for the tooltip, naming the kind. */
    title: string;
}

type Tag = ImageView['tags'][number];

// Chips stack in this order whatever the order the fields were ticked in.
const KIND_ORDER: TileFieldKind[] = ['tag', 'class', 'source', 'metadata'];

/** Chips for an image tile, one per tag or metadata value, tags first. */
export const getImageTileChips = ({
    fields,
    sample
}: {
    fields: string[];
    sample: Pick<ImageView, 'tags' | 'metadata_dict'>;
}): TileChip[] => {
    const chips = fields.flatMap((fieldId) => getFieldChips(fieldId, sample));
    // "All tags" and a single tag field can both give the same tag; it shows once.
    const uniqueChips = chips.filter(
        (chip, index) => chips.findIndex((other) => other.id === chip.id) === index
    );
    // Array.sort is stable, so chips of one kind keep the order the fields were ticked in.
    return uniqueChips.sort((a, b) => KIND_ORDER.indexOf(a.kind) - KIND_ORDER.indexOf(b.kind));
};

const getFieldChips = (
    fieldId: string,
    sample: Pick<ImageView, 'tags' | 'metadata_dict'>
): TileChip[] => {
    // A field without a value draws no chip, so tiles without the field stay clean.
    if (fieldId === TILE_FIELD_TAGS) {
        return sample.tags.map((tag) => tagContent(tag));
    }
    const tagId = getTagId(fieldId);
    if (tagId !== undefined) {
        const tag = sample.tags.find((t) => t.tag_id === tagId);
        return tag ? [tagContent(tag)] : [];
    }
    const content = getMetadataContent(fieldId, sample.metadata_dict);
    return content ? [content] : [];
};

const tagContent = (tag: Tag): TileChip => ({
    id: tag.tag_id,
    kind: 'tag',
    text: tag.name,
    title: `Tag: ${tag.name}`
});

const getMetadataContent = (
    fieldId: string,
    metadata: ImageView['metadata_dict']
): TileChip | null => {
    const key = getMetadataKey(fieldId);
    if (key === undefined || metadata?.data[key] === undefined) return null;
    const text = formatMetadataValue(metadata.data[key]);
    return text === ''
        ? null
        : { id: fieldId, kind: 'metadata', label: key, text, title: `${key}: ${text}` };
};
