import type { FrameView, SampleView, AnnotationView } from '#lib/api/lightly_studio_local/index.ts';
import { getColorByLabel, stripAlpha } from '#lib/utils/index.ts';
import calculateBinaryMaskFromRLE from '#lib/components/SampleAnnotation/SampleAnnotationSegmentationRLE/calculateBinaryMaskFromRLE/calculateBinaryMaskFromRLE.ts';

interface UseVideoFrameAnnotationsParams {
    frames: FrameView[];
}

interface FrameAnnotationDataURL {
    frameId: string;
    sample_id: string;
    dataUrl: string;
    width: number;
    height: number;
}

/**
 * Pre-renders annotation masks for video frames as data URLs for efficient rendering.
 *
 * This hook processes all frames and their segmentation annotations, converting them
 * into ready-to-use data URLs. This avoids re-rendering segmentation masks on every
 * frame change during video playback.
 *
 * The masks of each frame are decoded with the width of that frame in display orientation.
 *
 * @param params - Configuration object
 * @param params.frames - Array of video frames with their annotations
 *
 * @returns Map of frame IDs to arrays of their pre-rendered annotation data URLs
 *
 * @example
 * ```ts
 * const { frames } = useVideoFrames({ video });
 * const frameAnnotations = useVideoFrameAnnotations({ frames });
 * const currentAnnotations = frameAnnotations.get(currentFrame.sample_id);
 * ```
 */
export function useVideoFrameAnnotations({
    frames
}: UseVideoFrameAnnotationsParams): Map<string, FrameAnnotationDataURL[]> {
    const annotationDataUrls = new Map<string, FrameAnnotationDataURL[]>();
    for (const frame of frames) {
        const sample = frame.sample as SampleView;
        const annotations: AnnotationView[] = sample.annotations ?? [];

        // Find all segmentation annotations with masks
        const segmentationAnnotations = annotations.filter(
            (annotation) =>
                annotation.annotation_type === 'segmentation_mask' &&
                annotation.segmentation_details?.segmentation_mask
        );

        const frameAnnotations: FrameAnnotationDataURL[] = [];

        for (const segmentationAnnotation of segmentationAnnotations) {
            const segmentationMask = segmentationAnnotation.segmentation_details?.segmentation_mask;
            const label = segmentationAnnotation.annotation_label?.annotation_label_name;

            if (segmentationMask && label) {
                const opaqueColor = stripAlpha(getColorByLabel(label, 0.4).color);

                try {
                    const { dataUrl, height } = calculateBinaryMaskFromRLE(
                        segmentationMask,
                        frame.width,
                        opaqueColor
                    );

                    frameAnnotations.push({
                        frameId: frame.sample_id,
                        sample_id: segmentationAnnotation.sample_id,
                        dataUrl,
                        width: frame.width,
                        height
                    });
                } catch (error) {
                    console.error(
                        `Failed to render annotation for frame ${frame.sample_id}:`,
                        error
                    );
                }
            }
        }

        if (frameAnnotations.length > 0) {
            annotationDataUrls.set(frame.sample_id, frameAnnotations);
        }
    }

    return annotationDataUrls;
}
