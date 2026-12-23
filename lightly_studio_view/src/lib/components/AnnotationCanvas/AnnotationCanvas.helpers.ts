import type { CustomColor } from '#lib/hooks/useCustomLabelColors.ts';
import type { BoundingBox } from '#lib/types.ts';
import { getColorByLabel, getColorBySource } from '#lib/utils/index.ts';
import type { PolygonInput } from '#lib/workers/maskRendererUtils.ts';

type Rgba = [number, number, number, number];

const POLYGON_FILL_ALPHA = 0.4;
const OPAQUE_ALPHA_BYTE = 255;
const TRANSPARENT: Rgba = [0, 0, 0, 0];

interface InstanceAnnotation {
    annotation_type: 'segmentation_mask';
    annotation_label_name: string;
    segmentation_mask?: number[] | null;
    object_detection_details?: BoundingBox;
    color?: string;
    opacity?: number;
    // If set, color by this source instead of by class.
    sourceName?: string;
}

interface ObjectDetectionAnnotation {
    annotation_type: 'object_detection';
    annotation_label_name: string;
    object_detection_details: BoundingBox;
    segmentation_mask?: undefined;
    color?: string;
    opacity?: number;
    // If set, color by this source instead of by class.
    sourceName?: string;
}

export interface PolygonAnnotation {
    annotation_type: 'polygon';
    annotation_label_name: string;
    polygons: Array<Array<[number, number]>>;
    segmentation_mask?: undefined;
    object_detection_details?: undefined;
    color?: undefined;
    opacity?: undefined;
    // If set, color by this source instead of by class.
    sourceName?: string;
}

export type AnnotationCanvasAnnotation =
    | InstanceAnnotation
    | ObjectDetectionAnnotation
    | PolygonAnnotation;

export type ColorParser = (color: string) => Rgba;

type CustomColorMap = Record<string, CustomColor>;

export interface CustomColorMaps {
    label: CustomColorMap;
    source: CustomColorMap;
}

interface MaskPayload {
    rle: number[];
    color: Rgba;
}

export interface BoxPayload {
    x: number;
    y: number;
    width: number;
    height: number;
    color: Rgba;
}

export interface RenderPayload {
    masks: MaskPayload[];
    boxes: BoxPayload[];
    polygons: PolygonInput[];
}

interface BuildRenderPayloadParams {
    annotations: AnnotationCanvasAnnotation[];
    alpha: number;
    customColorMaps: CustomColorMaps;
    parseColor: ColorParser;
}

/** Parses a CSS color to RGBA bytes by painting it on a 1x1 canvas. */
export const createColorParser = (): ColorParser => {
    if (typeof document === 'undefined') {
        return () => TRANSPARENT;
    }

    const canvas = document.createElement('canvas');
    canvas.width = 1;
    canvas.height = 1;
    const ctx = canvas.getContext('2d');

    return (color: string) => {
        if (!ctx) {
            return TRANSPARENT;
        }

        ctx.clearRect(0, 0, 1, 1);
        ctx.fillStyle = color;
        ctx.fillRect(0, 0, 1, 1);
        const data = ctx.getImageData(0, 0, 1, 1).data;
        return [data[0], data[1], data[2], data[3]];
    };
};

/** Collects mask RLEs, bounding boxes, and polygons in image space. */
export const buildRenderPayload = ({
    annotations,
    alpha,
    customColorMaps,
    parseColor
}: BuildRenderPayloadParams): RenderPayload => {
    const masks: MaskPayload[] = [];
    const boxes: BoxPayload[] = [];
    const polygons: PolygonInput[] = [];

    for (const annotation of annotations) {
        const resolveColor = (colorAlpha: number) =>
            resolveAnnotationColor(annotation, colorAlpha, customColorMaps, parseColor);

        if (annotation.annotation_type === 'polygon') {
            polygons.push(toPolygonInput(annotation.polygons, resolveColor));
            continue;
        }

        const rle = toCloneableRLE(annotation.segmentation_mask);
        if (rle.length) {
            masks.push({ rle, color: resolveColor(alpha) });
        }

        // We also include boxes for instance masks when bbox details are present.
        const bbox = annotation.object_detection_details;
        if (bbox) {
            boxes.push({
                x: Math.round(bbox.x),
                y: Math.round(bbox.y),
                width: Math.round(bbox.width),
                height: Math.round(bbox.height),
                color: resolveColor(1)
            });
        }
    }

    return { masks, boxes, polygons };
};

/** Builds the worker input for a polygon. `resolveColor` gives the color for an alpha. */
export const toPolygonInput = (
    polygons: PolygonAnnotation['polygons'],
    resolveColor: (colorAlpha: number) => Rgba
): PolygonInput => {
    // The custom alpha applies only to the fill, as in the detail view.
    const [r, g, b] = resolveColor(1);
    return {
        // Plain arrays, so postMessage never receives reactive proxies.
        parts: polygons.map((part) => part.map(([x, y]) => [x, y])),
        strokeColor: [r, g, b, OPAQUE_ALPHA_BYTE],
        fillColor: resolveColor(POLYGON_FILL_ALPHA)
    };
};

const clampAlpha = (value: number): number => Math.max(0, Math.min(value, 1));

const toAlphaByte = (value: number): number => Math.round(clampAlpha(value) * OPAQUE_ALPHA_BYTE);

const resolveAnnotationColor = (
    annotation: AnnotationCanvasAnnotation,
    colorAlpha: number,
    customColorMaps: CustomColorMaps,
    parseColor: ColorParser
): Rgba => {
    if (annotation.color) {
        const [r, g, b] = parseColor(annotation.color);
        return [r, g, b, toAlphaByte(annotation.opacity ?? colorAlpha)];
    }
    if (annotation.sourceName) {
        return resolveNamedColor({
            name: annotation.sourceName,
            colorAlpha,
            customColors: customColorMaps.source,
            getDefaultColor: getColorBySource,
            parseColor
        });
    }
    return resolveNamedColor({
        name: annotation.annotation_label_name || 'label',
        colorAlpha,
        customColors: customColorMaps.label,
        getDefaultColor: getColorByLabel,
        parseColor
    });
};

interface ResolveNamedColorParams {
    name: string;
    colorAlpha: number;
    customColors: CustomColorMap;
    getDefaultColor: typeof getColorByLabel;
    parseColor: ColorParser;
}

const resolveNamedColor = ({
    name,
    colorAlpha,
    customColors,
    getDefaultColor,
    parseColor
}: ResolveNamedColorParams): Rgba => {
    const customColor = customColors[name];
    if (!customColor) {
        return parseColor(getDefaultColor(name, colorAlpha).color);
    }

    const [r, g, b] = parseColor(customColor.color);
    return [r, g, b, toAlphaByte(customColor.alpha * colorAlpha)];
};

const toCloneableRLE = (mask?: ArrayLike<number> | null): number[] => {
    if (!mask?.length) {
        return [];
    }

    // Ensure worker postMessage receives a plain cloneable array (no reactive proxies).
    if (Array.isArray(mask)) {
        return mask.slice();
    }

    return Array.from(mask, (value) => Number(value) || 0);
};
