import { describe, expect, it } from 'vitest';
import { applyPlaybackRateLabels, formatPlaybackRate } from './VideoPlayer.helpers';

describe('formatPlaybackRate', () => {
    it('says Normal for 1 and the plain number for other rates', () => {
        expect(formatPlaybackRate(1)).toBe('Normal');
        expect(formatPlaybackRate(0.25)).toBe('0.25');
        expect(formatPlaybackRate(1.5)).toBe('1.5');
    });
});

describe('applyPlaybackRateLabels', () => {
    it('sets the label format as a property of the speed menu', () => {
        const rateGroup = document.createElement('media-playback-rate-radio-group');

        applyPlaybackRateLabels(rateGroup);

        expect((rateGroup as unknown as { formatRate: unknown }).formatRate).toBe(
            formatPlaybackRate
        );
    });
});
