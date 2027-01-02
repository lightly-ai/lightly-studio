import { describe, it, expect } from 'vitest';
import { toTrackPercent } from './VideoControls.helpers';

describe('toTrackPercent', () => {
    it('returns the position of a time as a percentage of the duration', () => {
        expect(toTrackPercent(5, 20)).toBe(25);
    });

    it('clamps a time outside the duration to the track', () => {
        expect(toTrackPercent(30, 20)).toBe(100);
        expect(toTrackPercent(-2, 20)).toBe(0);
    });

    it('returns 0 before the duration is known', () => {
        expect(toTrackPercent(5, 0)).toBe(0);
    });
});
