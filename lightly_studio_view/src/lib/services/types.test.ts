import { describe, expect, it } from 'vitest';
import { AnnotationType } from '#lib/api/lightly_studio_local/index.ts';
import {
    isClassificationAnnotation,
    isObjectDetectionAnnotation,
    isPolygonAnnotation,
    isSegmentationMaskAnnotation,
    type Annotation
} from './types';

describe('annotation type guards', () => {
    it.each([
        { guard: isClassificationAnnotation, matchingType: AnnotationType.CLASSIFICATION },
        { guard: isObjectDetectionAnnotation, matchingType: AnnotationType.OBJECT_DETECTION },
        { guard: isPolygonAnnotation, matchingType: AnnotationType.POLYGON },
        { guard: isSegmentationMaskAnnotation, matchingType: AnnotationType.SEGMENTATION_MASK }
    ])('$guard.name accepts only $matchingType', ({ guard, matchingType }) => {
        const acceptedTypes = Object.values(AnnotationType).filter((annotationType) =>
            guard({ annotation_type: annotationType } as Annotation)
        );

        expect(acceptedTypes).toEqual([matchingType]);
    });
});
