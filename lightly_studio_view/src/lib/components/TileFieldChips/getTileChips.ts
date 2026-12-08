import type { TileFieldKind } from '$lib/utils';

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
