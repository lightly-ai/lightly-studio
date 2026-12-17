import { AnnotationType, type AnnotationView } from '$lib/api/lightly_studio_local';
import { decodeRLEToBinaryMask } from '$lib/components/SampleAnnotation/utils';
import type { AnnotationOrigin, AnnotationsCache, PixelMask } from './types';

/** An annotation that a stroke can change. */
export interface EditableAnnotation {
    mask: PixelMask;
    origin: AnnotationOrigin;
}

interface CreateCachedMasksParams {
    cache: AnnotationsCache;
    size: { width: number; height: number };
}

/** The segmentation masks in the cache now, decoded once each. */
export interface CachedMasks {
    /** The decoded cached mask; null when the cache has none. */
    mask(annotationId: string): PixelMask | null;
    /** Each cached segmentation annotation that has a mask, with its mask and origin. */
    editable(): Map<string, EditableAnnotation>;
}

export function createCachedMasks({ cache, size }: CreateCachedMasksParams): CachedMasks {
    const decodedMasks = new WeakMap<number[], PixelMask>();

    function segmentationAnnotations(): AnnotationView[] {
        return cache
            .annotations()
            .filter(
                (annotation) => annotation.annotation_type === AnnotationType.SEGMENTATION_MASK
            );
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
        const rle = annotation.segmentation_details?.segmentation_mask;
        if (!rle) return null;
        return { mask: decodedMask(rle), origin: { kind: 'existing', annotation } };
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
