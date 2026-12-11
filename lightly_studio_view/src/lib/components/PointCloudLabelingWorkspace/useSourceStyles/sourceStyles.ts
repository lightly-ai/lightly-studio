import type { AnnotationSource } from '../domain';

/** How the edges of the cuboids of an annotation source are drawn. */
export type SourceLineStyle = 'solid' | 'dashed';

/** The look of the cuboids of one annotation source. The class color stays. */
export interface SourceStyle {
    lineStyle: SourceLineStyle;
    /** Edge opacity, from MIN_SOURCE_OPACITY to 1. */
    opacity: number;
}

/** Source styles by annotation source ID. A source without an entry has the default style. */
export type SourceStylesById = Readonly<Record<string, SourceStyle>>;

export const DEFAULT_SOURCE_STYLE: SourceStyle = { lineStyle: 'solid', opacity: 1 };

// Hiding a source is the job of the eye button, so a source never fades out completely.
export const MIN_SOURCE_OPACITY = 0.2;

const LINE_STYLES: readonly SourceLineStyle[] = ['solid', 'dashed'];

/** Returns the style of the annotation source, or the default style. */
export function getSourceStyle(styles: SourceStylesById, sourceId: string): SourceStyle {
    // Not `styles[sourceId]`: an ID such as `__proto__` reads an inherited property.
    return Object.hasOwn(styles, sourceId) ? styles[sourceId] : DEFAULT_SOURCE_STYLE;
}

/** Keys the styles, which are saved by source name, by the source IDs that renderers use. */
export function mapSourceStylesToIds(
    sources: readonly AnnotationSource[],
    stylesByName: Readonly<Record<string, SourceStyle>>
): SourceStylesById {
    const stylesById: Record<string, SourceStyle> = Object.create(null);
    for (const { id, name } of sources) {
        if (Object.hasOwn(stylesByName, name)) stylesById[id] = stylesByName[name];
    }
    return stylesById;
}

/** Whether the value is a valid source style, for example one read from storage. */
export function isSourceStyle(value: unknown): value is SourceStyle {
    if (typeof value !== 'object' || value === null) return false;
    const { lineStyle, opacity } = value as Record<string, unknown>;
    const isLineStyle = LINE_STYLES.includes(lineStyle as SourceLineStyle);
    const isOpacity = typeof opacity === 'number' && opacity >= MIN_SOURCE_OPACITY && opacity <= 1;
    return isLineStyle && isOpacity;
}
