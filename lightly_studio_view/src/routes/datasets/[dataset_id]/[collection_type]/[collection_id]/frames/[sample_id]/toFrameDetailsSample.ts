import type { SampleView, VideoFrameView } from '$lib/api/lightly_studio_local';

type FrameDetailsSample = SampleView & { width: number; height: number };

// The size of the displayed frame, not of the video: they differ for a rotated video.
export const toFrameDetailsSample = ({
    sample,
    width,
    height
}: Pick<VideoFrameView, 'sample' | 'width' | 'height'>): FrameDetailsSample => ({
    ...sample,
    width,
    height
});
