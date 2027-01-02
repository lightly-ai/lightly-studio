import { AnnotationType, type AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { decodeRLEToBinaryMask } from '#lib/components/SampleAnnotation/utils.ts';
import type { AnnotationOrigin, AnnotationsCache, EncodedMask, PixelMask } from './types';

/** An annotation that a stroke can change. */
export interface EditableAnnotation {
    mask: PixelMask;
    /** The stored encoding of `mask`, for the undo entry. */
    encoded: EncodedMask;
    origin: AnnotationOrigin;
}

interface CreateCachedMasksParams {
    cache: AnnotationsCache;
    size: { width: number; height: number };
    /**
     * True when an undo re-created the annotation with a new ID. The server no longer has the old
     * ID, but the cache keeps it until a load.
     */
    isReplaced: (annotationId: string) => boolean;
}

/** The segmentation masks in the cache now, decoded once each. */
export interface CachedMasks {
    /** The decoded cached mask; null when the cache has none. */
    mask(annotationId: string): PixelMask | null;
    /** Each cached segmentation annotation that has a mask, with its mask, encoding and origin. */
    editable(): Map<string, EditableAnnotation>;
}

export function createCachedMasks({
    cache,
    size,
    isReplaced
}: CreateCachedMasksParams): CachedMasks {
    const decodedMasks = new WeakMap<number[], PixelMask>();

    function segmentationAnnotations(): AnnotationView[] {
        return cache.annotations().filter((annotation) => {
            const isSegmentation = annotation.annotation_type === AnnotationType.SEGMENTATION_MASK;
            return isSegmentation && !isReplaced(annotation.sample_id);
        });
    }

    function decodedMask(rle: number[]): PixelMask {
        let mask = decodedMasks.get(rle);
        if (mask === undefined) {
            mask = decodeRLEToBinaryMask(rle, size.width, size.height);
            decodedMasks.set(rle, mask);
        }
        return mask;
    }

    function mask(annotationId: string): PixelMask | null {
        const annotation = segmentationAnnotations().find(
            (candidate) => candidate.sample_id === annotationId
        );
        const rle = annotation?.segmentation_details?.segmentation_mask;
        return rle ? decodedMask(rle) : null;
    }

    function toEditable(annotation: AnnotationView): EditableAnnotation | null {
        const details = annotation.segmentation_details;
        const rle = details?.segmentation_mask;
        if (!details || !rle) return null;
        const { x, y, width, height } = details;
        return {
            mask: decodedMask(rle),
            encoded: { rle, boundingBox: { x, y, width, height } },
            origin: { kind: 'existing', annotation }
        };
    }

    function editable(): Map<string, EditableAnnotation> {
        const editableAnnotations = new Map<string, EditableAnnotation>();
        for (const annotation of segmentationAnnotations()) {
            const cached = toEditable(annotation);
            if (cached !== null) editableAnnotations.set(annotation.sample_id, cached);
        }
        return editableAnnotations;
    }

    return { mask, editable };
}
