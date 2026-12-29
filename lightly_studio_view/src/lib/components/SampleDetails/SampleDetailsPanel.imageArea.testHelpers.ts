import type { AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import type { AnnotationsCache } from '#lib/services/maskEditStore/index.ts';

export const IMAGE_SIZE = 100;
export const SAMPLE_ID = 'sample-1';

export const createAnnotation = (sampleId: string, overrides: Partial<AnnotationView> = {}) => ({
    sample_id: sampleId,
    parent_sample_id: SAMPLE_ID,
    annotation_collection_id: 'source-1',
    annotation_type: 'object_detection' as const,
    annotation_label: { annotation_label_name: 'car' },
    object_detection_details: { x: 10, y: 20, width: 30, height: 40 },
    created_at: new Date('2024-01-01T00:00:00Z'),
    ...overrides
});
export const box = createAnnotation('box-1');
// Only the first pixel of the image is in the mask.
const backgroundPixelCount = IMAGE_SIZE * IMAGE_SIZE - 1;
export const mask = createAnnotation('mask-1', {
    annotation_type: 'segmentation_mask',
    object_detection_details: undefined,
    segmentation_details: {
        x: 0,
        y: 0,
        width: 1,
        height: 1,
        segmentation_mask: [0, 1, backgroundPixelCount]
    }
});

// The mask tools save no stroke before the first load, so each reload finishes at once.
export const createAnnotationsCache = (annotations: AnnotationView[]): AnnotationsCache => {
    let notifyLoaded = () => {};
    return {
        annotations: () => annotations,
        reload: () => notifyLoaded(),
        isLoading: () => false,
        onLoaded: (listener) => {
            notifyLoaded = listener;
            return () => {};
        }
    };
};
