import type { AnnotationView } from '$lib/api/lightly_studio_local';
import {
    isObjectDetectionAnnotation,
    isPolygonAnnotation,
    isSegmentationMaskAnnotation,
    type Annotation
} from '$lib/services/types';
import type { CustomColor } from '$lib/hooks/createCustomColorStore';
import type { BoundingBox } from '$lib/types';
import {
    getColorByLabel,
    getColorBySource,
    MIN_POLYGON_PART_VERTICES,
    normalizePolygonWinding,
    withAlpha
} from '$lib/utils';

export function getBoundingBox(annotation: Annotation): BoundingBox {
    let boundingBox: BoundingBox | null | undefined;

    if (isObjectDetectionAnnotation(annotation)) {
        boundingBox = annotation.object_detection_details;
    } else if (isSegmentationMaskAnnotation(annotation)) {
        boundingBox = annotation.segmentation_details;
    } else if (isPolygonAnnotation(annotation)) {
        boundingBox = annotation.polygon_details;
    } else {
        throw new Error(
            `Annotation type is not supported for bounding box extraction: ${annotation.annotation_type}`
        );
    }

    return {
        x: Math.round(boundingBox.x),
        y: Math.round(boundingBox.y),
        width: Math.round(boundingBox.width),
        height: Math.round(boundingBox.height)
    };
}

const STROKE_ALPHA = 1;
const FILL_ALPHA = 0.4;
const DISABLED_ALPHA = 0.1;

export type AnnotationHighlight = 'active' | 'disabled' | 'auto';

interface AnnotationColorSettings {
    colorBySource: boolean;
    collectionIdToName: Record<string, string>;
    customLabelColors: Record<string, CustomColor>;
    customSourceColors: Record<string, CustomColor>;
    highlight: AnnotationHighlight;
}

/** The colors of an annotation: by its source or by its class, a custom color first. */
export const getAnnotationColors = (
    annotation: Pick<Annotation, 'annotation_label' | 'annotation_collection_id'>,
    settings: AnnotationColorSettings
) => {
    const label = annotation.annotation_label.annotation_label_name;
    const colorSource = settings.colorBySource
        ? settings.collectionIdToName[annotation.annotation_collection_id]
        : undefined;
    const customColor =
        colorSource !== undefined
            ? settings.customSourceColors[colorSource]
            : settings.customLabelColors[label];
    const getColor = (alpha: number) =>
        colorSource !== undefined
            ? getColorBySource(colorSource, alpha)
            : getColorByLabel(label, alpha);

    const stroke = customColor?.color ?? getColor(STROKE_ALPHA).color;
    const fill = customColor?.color ?? getColor(FILL_ALPHA).color;
    const isDisabled = settings.highlight === 'disabled';
    return {
        colorText: getColor(STROKE_ALPHA),
        colorStroke: isDisabled ? withAlpha(stroke, DISABLED_ALPHA) : stroke,
        colorFill: getHighlightedFill(fill, settings.highlight),
        customAlpha: customColor?.alpha
    };
};

const getHighlightedFill = (fill: string, highlight: AnnotationHighlight) => {
    if (highlight === 'disabled') return withAlpha(fill, DISABLED_ALPHA);
    if (highlight === 'active') return withAlpha(fill, 0);
    return fill;
};

/*
We do have situations when smaller annotations can be covered by bigger one, 
and not reachable for click.
If we sort them, the last one should be at the end of the list and clickable first.
*/
export const sortByAnnotationArea = (a: Annotation, b: Annotation) => {
    const bbox1 = getBoundingBox(a);
    const bbox2 = getBoundingBox(b);

    const x1 = bbox1.height * bbox1.width;
    const x2 = bbox2.height * bbox2.width;

    return x2 - x1;
};

export const getAnnotations = (annotations: AnnotationView[]) => {
    if (annotations === undefined) {
        return [];
    }

    return annotations
        .filter((annotation) => annotation.annotation_type !== 'classification')
        .sort(sortByAnnotationArea);
};

export const getImageCoordsFromMouse = (
    event: MouseEvent,
    interactionRect: SVGRectElement | null,
    width: number,
    height: number
) => {
    if (!interactionRect) return null;

    const rect = interactionRect.getBoundingClientRect();

    return {
        x: ((event.clientX - rect.left) / rect.width) * width,
        y: ((event.clientY - rect.top) / rect.height) * height
    };
};

// Define the bounding box given a segmentation mask.
export const computeBoundingBoxFromMask = (
    mask: Uint8Array,
    imageWidth: number,
    imageHeight: number
): BoundingBox | null => {
    let minX = imageWidth;
    let minY = imageHeight;
    let maxX = -1;
    let maxY = -1;

    for (let y = 0; y < imageHeight; y++) {
        for (let x = 0; x < imageWidth; x++) {
            if (mask[y * imageWidth + x] === 1) {
                minX = Math.min(minX, x);
                minY = Math.min(minY, y);
                maxX = Math.max(maxX, x);
                maxY = Math.max(maxY, y);
            }
        }
    }

    if (maxX < minX || maxY < minY) return null;

    return {
        x: minX,
        y: minY,
        width: maxX - minX + 1,
        height: maxY - minY + 1
    };
};

// Encode the binary mask into a RLE reprensetation.
export const encodeBinaryMaskToRLE = (mask: Uint8Array): number[] => {
    const rle: number[] = [];
    let lastValue = 0; // background
    let count = 0;

    for (let i = 0; i < mask.length; i++) {
        if (mask[i] === lastValue) {
            count++;
        } else {
            rle.push(count);
            count = 1;
            lastValue = mask[i];
        }
    }

    rle.push(count);
    return rle;
};

export const applyBrushToMask = (
    mask: Uint8Array,
    imageWidth: number,
    imageHeight: number,
    path: { x: number; y: number }[],
    radius: number,
    value: 0 | 1
) => {
    const r2 = radius * radius;

    // Apply the brush for each point along the stroke path.
    for (const p of path) {
        // Round brush center to the nearest pixel.
        const cx = Math.round(p.x);
        const cy = Math.round(p.y);

        const minX = Math.max(0, cx - radius);
        const maxX = Math.min(imageWidth - 1, cx + radius);
        const minY = Math.max(0, cy - radius);
        const maxY = Math.min(imageHeight - 1, cy + radius);

        // Iterate only over pixels inside the bounding box.
        for (let y = minY; y <= maxY; y++) {
            for (let x = minX; x <= maxX; x++) {
                const dx = x - cx;
                const dy = y - cy;

                // Check whether the pixel lies inside the circular brush
                // using squared distance from the center.
                if (dx * dx + dy * dy <= r2) {
                    mask[y * imageWidth + x] = value;
                }
            }
        }
    }
};

export const decodeRLEToBinaryMask = (rle: number[], width: number, height: number): Uint8Array => {
    const mask = new Uint8Array(width * height);
    let idx = 0;
    let value = 0;

    for (const count of rle) {
        if (idx >= mask.length) break;

        const end = Math.min(idx + count, mask.length);
        mask.fill(value, idx, end);
        idx = end;
        value = value === 0 ? 1 : 0;
    }

    return mask;
};

// Convert a row-major RLE mask to an SVG path that covers exactly the mask pixels.
// Each foreground run becomes one 1px-high strip per image row it spans.
export const rleToSvgPath = (rle: number[], width: number): string => {
    if (width <= 0) return '';

    const strips: string[] = [];
    let pixelIndex = 0;
    rle.forEach((count, index) => {
        const isForeground = index % 2 === 1;
        if (isForeground) strips.push(...getRunStrips(pixelIndex, count, width));
        pixelIndex += count;
    });
    return strips.join('');
};

// Convert polygon parts to a closed SVG subpath each. All parts get the same winding, so the
// `nonzero` fill rule fills them all and never cuts a hole.
export const polygonsToSvgPath = (polygons: Array<Array<[number, number]>>): string =>
    normalizePolygonWinding(polygons)
        .filter((part) => part.length >= MIN_POLYGON_PART_VERTICES)
        .map((part) => `M${part.map(([x, y]) => `${x} ${y}`).join('L')}Z`)
        .join('');

const getRunStrips = (start: number, count: number, width: number): string[] => {
    const strips: string[] = [];
    const end = start + count;
    let pixelIndex = start;
    while (pixelIndex < end) {
        const x = pixelIndex % width;
        const y = Math.floor(pixelIndex / width);
        const length = Math.min(end - pixelIndex, width - x);
        strips.push(`M${x} ${y}h${length}v1h-${length}z`);
        pixelIndex += length;
    }
    return strips;
};

// Convert a binary mask directly to a data URL for fast preview rendering.
// This avoids the RLE encode/decode round-trip during drawing.
export function maskToDataUrl(
    mask: Uint8Array,
    width: number,
    height: number,
    color: { r: number; g: number; b: number; a: number }
): string {
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext('2d')!;
    const imageData = ctx.createImageData(width, height);
    const data = imageData.data;

    for (let i = 0; i < mask.length; i++) {
        if (mask[i] === 1) {
            const idx = i * 4;
            data[idx] = color.r;
            data[idx + 1] = color.g;
            data[idx + 2] = color.b;
            data[idx + 3] = color.a;
        }
    }

    ctx.putImageData(imageData, 0, 0);
    return canvas.toDataURL();
}

/**
 * Interpolate points along a line between two points.
 * Uses linear interpolation to ensure continuous brush strokes
 * even when mouse events are spaced far apart.
 */
export const interpolateLineBetweenPoints = (
    from: { x: number; y: number },
    to: { x: number; y: number }
): { x: number; y: number }[] => {
    const points: { x: number; y: number }[] = [];

    const dx = to.x - from.x;
    const dy = to.y - from.y;
    const distance = Math.sqrt(dx * dx + dy * dy);

    if (distance < 1) {
        return [to];
    }

    const steps = Math.ceil(distance / 0.5);
    const stepX = dx / steps;
    const stepY = dy / steps;

    for (let i = 1; i <= steps; i++) {
        points.push({
            x: from.x + stepX * i,
            y: from.y + stepY * i
        });
    }

    return points;
};
