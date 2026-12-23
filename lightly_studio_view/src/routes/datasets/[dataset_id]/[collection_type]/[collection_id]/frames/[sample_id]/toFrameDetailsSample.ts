import type { SampleView } from '#lib/api/lightly_studio_local/index.ts';

interface ToFrameDetailsSampleParams {
    sample: SampleView;
    width: number;
    height: number;
}

interface FrameDetailsSample extends SampleView {
    width: number;
    height: number;
}

// The size of the displayed frame, not of the video: they differ for a rotated video.
export const toFrameDetailsSample = ({
    sample,
    width,
    height
}: ToFrameDetailsSampleParams): FrameDetailsSample => ({
    ...sample,
    width,
    height
});
