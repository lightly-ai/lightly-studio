export interface VolumePreference {
    /** Volume from 0 to 1, as `HTMLMediaElement.volume`. */
    volume: number;
    isMuted: boolean;
}

const STORAGE_KEY = 'lightlyStudio_videoVolume';

// The last preference that storage did not accept. It lasts until storage accepts a write or
// the page reloads.
let unsavedPreference: VolumePreference | null = null;

const clampVolume = (volume: number) => Math.min(1, Math.max(0, volume));

/** The volume and mute state that the user chose last, or `fallback` if there is none. */
export function readVolumePreference(fallback: VolumePreference): VolumePreference {
    if (unsavedPreference) return unsavedPreference;
    try {
        const stored = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null');
        const hasValidShape =
            typeof stored?.volume === 'number' &&
            Number.isFinite(stored.volume) &&
            typeof stored?.isMuted === 'boolean';
        if (!hasValidShape) return fallback;
        return { volume: clampVolume(stored.volume), isMuted: stored.isMuted };
    } catch {
        return fallback;
    }
}

/** Saves the volume and mute state for the next video and the next visit. */
export function writeVolumePreference(preference: VolumePreference) {
    try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(preference));
        unsavedPreference = null;
    } catch {
        unsavedPreference = preference;
    }
}
