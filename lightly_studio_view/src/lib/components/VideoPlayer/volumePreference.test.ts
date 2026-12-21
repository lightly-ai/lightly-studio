import { describe, it, expect, beforeEach, vi } from 'vitest';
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

        localStorage.setItem(STORAGE_KEY, JSON.stringify({ volume: -2, isMuted: false }));
        expect(readVolumePreference(FALLBACK)).toEqual({ volume: 0, isMuted: false });
    });

    it('keeps a preference in memory when storage does not accept it', () => {
        const setItem = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
            throw new DOMException('Quota exceeded', 'QuotaExceededError');
        });
        writeVolumePreference({ volume: 0.2, isMuted: false });
        expect(readVolumePreference(FALLBACK)).toEqual({ volume: 0.2, isMuted: false });

        setItem.mockRestore();
        writeVolumePreference({ volume: 0.7, isMuted: true });
        expect(readVolumePreference(FALLBACK)).toEqual({ volume: 0.7, isMuted: true });
    });
});
