import type { AnnotationUpdateInput } from '#lib/api/lightly_studio_local/index.ts';
import {
    computeBoundingBoxFromMask,
    decodeRLEToBinaryMask,
    encodeBinaryMaskToRLE
} from '#lib/components/SampleAnnotation/utils.ts';
import type { OverriddenSegmentationAnnotations, RemoveOverlapParams } from './types';

/**
 * `removeOverlapFromOtherSegmentationAnnotations` clears pixels from other
 * segmentation mask annotations that overlap the new mask while respecting
 * locked annotations.
 */
export const removeOverlapFromOtherSegmentationAnnotations = async ({
    newMask,
    skipId,
    lockedAnnotationIds,
    annotations,
    sample,
    collectionId,
    updateAnnotations
}: RemoveOverlapParams): Promise<OverriddenSegmentationAnnotations> => {
    if (!annotations?.length) return [];

    const updates: AnnotationUpdateInput[] = [];
    const overriddenAnnotations: OverriddenSegmentationAnnotations = [];

    annotations
        .filter((ann) => {
            const isTargetType = ann.annotation_type === 'segmentation_mask';
            const hasMask = ann.segmentation_details?.segmentation_mask;
            const isSame = ann.sample_id === skipId;
            const isLocked = lockedAnnotationIds?.has(ann.sample_id);
            return isTargetType && hasMask && !isSame && !isLocked;
        })
        .forEach((ann) => {
            const segmentationMask = ann.segmentation_details?.segmentation_mask;
            if (!segmentationMask) return;

            const otherMask = decodeRLEToBinaryMask(segmentationMask, sample.width, sample.height);

            let changed = false;
            for (let i = 0; i < newMask.length; i++) {
                if (newMask[i] === 1 && otherMask[i] === 1) {
                    otherMask[i] = 0;
                    changed = true;
                }
            }

            if (!changed) return;

            overriddenAnnotations.push(ann);
            const bbox = computeBoundingBoxFromMask(otherMask, sample.width, sample.height);
            updates.push({
                annotation_id: ann.sample_id,
                collection_id: collectionId,
                segmentation_mask: encodeBinaryMaskToRLE(otherMask),
                bounding_box: bbox ?? null
            });
        });

    if (updates.length) {
        await updateAnnotations(updates);
    }

    return overriddenAnnotations;
};
