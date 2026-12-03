import { flushSync } from 'svelte';
import { afterEach, expect, it, vi } from 'vitest';
import { useWorkspacePresentation } from './useWorkspacePresentation.svelte';

// No API settings hook is supplied: scene preferences must be entirely local.
vi.mock('$lib/hooks', async () => {
    const { writable } = await import('svelte/store');
    return { useGlobalStorage: () => ({ isEditingMode: writable(true) }) };
});

const key = 'lightlyStudio_pointCloudOrthographicViewsEnabled';
const trackQualityDockKey = 'lightlyStudio_pointCloudTrackQualityDock';
const egoMotionDockKey = 'lightlyStudio_pointCloudEgoMotionDock';
const cleanups: (() => void)[] = [];
afterEach(() => {
    cleanups.splice(0).forEach((dispose) => dispose());
    sessionStorage.removeItem(key);
    sessionStorage.removeItem(trackQualityDockKey);
    sessionStorage.removeItem(egoMotionDockKey);
});

function setup() {
    let presentation!: ReturnType<typeof useWorkspacePresentation>;
    cleanups.push(
        $effect.root(() => {
            presentation = useWorkspacePresentation();
        })
    );
    flushSync();
    return presentation;
}

it('stores orthographic visibility locally and restores it in a new workspace', () => {
    const presentation = setup();
    expect(presentation.showOrthographicViews).toBe(true);
    presentation.toggleOrthographicProjections(false);
    expect(presentation.showOrthographicViews).toBe(false);
    expect(sessionStorage.getItem(key)).toBe('false');
    expect(setup().showOrthographicViews).toBe(false);
});

it('docks the track quality panel at the bottom by default and stores a new dock', () => {
    const presentation = setup();
    expect(presentation.trackQualityDock).toBe('bottom');
    presentation.setTrackQualityDock('right');
    expect(presentation.trackQualityDock).toBe('right');
    expect(setup().trackQualityDock).toBe('right');
});

it('docks the ego motion panel at the bottom by default and stores a new dock', () => {
    const presentation = setup();
    expect(presentation.egoMotionDock).toBe('bottom');
    presentation.setEgoMotionDock('right');
    expect(presentation.egoMotionDock).toBe('right');
    expect(setup().egoMotionDock).toBe('right');
});
