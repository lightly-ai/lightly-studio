import { describe, expect, it } from 'vitest';
import type { VideoFrameView } from '#lib/api/lightly_studio_local/index.ts';
import { toFrameDetailsSample } from './toFrameDetailsSample';

describe('toFrameDetailsSample', () => {
    it('uses the size of the displayed frame of a rotated video', () => {
        const rotatedFrame = {
            sample: { sample_id: 'frame-1' },
            width: 32,
            height: 64,
            video: { width: 64, height: 32 }
        } as VideoFrameView;

        expect(toFrameDetailsSample(rotatedFrame)).toEqual({
            sample_id: 'frame-1',
            width: 32,
            height: 64
        });
    });
});
