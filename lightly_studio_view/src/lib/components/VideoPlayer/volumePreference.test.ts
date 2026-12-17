import { describe, it, expect, beforeEach } from 'vitest';
import { readVolumePreference, writeVolumePreference } from './volumePreference';

const STORAGE_KEY = 'lightlyStudio_videoVolume';
const FALLBACK = { volume: 1, isMuted: true };

describe('volumePreference', () => {
    beforeEach(() => localStorage.clear());

    it('returns the fallback when nothing is stored', () => {
        expect(readVolumePreference(FALLBACK)).toEqual(FALLBACK);
    });

    it('reads back what was written', () => {
        writeVolumePreference({ volume: 0.3, isMuted: false });
        expect(readVolumePreference(FALLBACK)).toEqual({ volume: 0.3, isMuted: false });
    });

    it('returns the fallback for invalid data', () => {
        localStorage.setItem(STORAGE_KEY, '{not json');
        expect(readVolumePreference(FALLBACK)).toEqual(FALLBACK);

        localStorage.setItem(STORAGE_KEY, JSON.stringify({ volume: 'loud', isMuted: false }));
        expect(readVolumePreference(FALLBACK)).toEqual(FALLBACK);
    });

    it('clamps a stored volume to the range 0 to 1', () => {
        localStorage.setItem(STORAGE_KEY, JSON.stringify({ volume: 4, isMuted: false }));
        expect(readVolumePreference(FALLBACK)).toEqual({ volume: 1, isMuted: false });
    });
});
