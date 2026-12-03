import { describe, it, expect, vi } from 'vitest';
import { render, waitFor } from '@testing-library/svelte';
import { createRawSnippet, type ComponentProps } from 'svelte';
import VideoPlayer from './VideoPlayer.svelte';
import { loadVideoPlayerElements } from './loadVideoPlayerElements';

// jsdom cannot run the Video.js elements. Without them, the player elements stay unknown
// elements that still render their children, such as the <video>.
vi.mock('./loadVideoPlayerElements', () => ({
    loadVideoPlayerElements: vi.fn(() => Promise.resolve())
}));

const jumpEvent = {
    id: 'e1',
    annotationCollectionId: 'coll-1',
    label: 'Jump',
    startTimeS: 2,
    endTimeS: 4,
    color: 'rgba(10, 20, 30, 0.7)',
    contrastColor: 'rgba(245, 235, 225, 0.7)'
};

async function renderPlayer(props: Partial<ComponentProps<typeof VideoPlayer>> = {}) {
    const result = render(VideoPlayer, { props: { src: 'test-video.mp4', ...props } });
    const video = await waitFor(() => {
        const element = result.container.querySelector('video');
        if (!element) throw new Error('The video player has not loaded yet.');
        return element;
    });
    return { ...result, video };
}

async function dispatchAndSettle(video: HTMLVideoElement, type: string) {
    video.dispatchEvent(new Event(type));
    await new Promise((resolve) => setTimeout(resolve, 0));
}

describe('VideoPlayer', () => {
    it('renders a muted, inline video that preloads metadata by default', async () => {
        const { video } = await renderPlayer();
        expect(video.muted).toBe(true);
        expect(video.hasAttribute('playsinline')).toBe(true);
        expect(video.getAttribute('preload')).toBe('metadata');
    });

    it('forces native controls off even when videoProps requests them', async () => {
        const { video } = await renderPlayer({ videoProps: { controls: true } });
        expect(video.hasAttribute('controls')).toBe(false);
    });

    it('applies videoProps to the video', async () => {
        const { video } = await renderPlayer({
            videoProps: { class: 'custom-video-class', muted: false, preload: 'auto' }
        });
        expect(video.className).toContain('custom-video-class');
        expect(video.muted).toBe(false);
        expect(video.getAttribute('preload')).toBe('auto');
    });

    it('renders the video inside the skin with the speed options', async () => {
        const { container, video } = await renderPlayer();
        const player = container.querySelector('video-player');
        expect(player?.getAttribute('default-playback-rates')).toBe('0.25 0.5 0.75 1 1.25 1.5 2');
        expect(video.parentElement?.matches('media-container.media-skin')).toBe(true);
        expect(container.querySelector('button[aria-label="Settings"]')).toBeTruthy();
    });

    it('shows an error message when the video fails to load and clears it on load', async () => {
        const { container, video } = await renderPlayer();

        Object.defineProperty(video, 'error', { value: { code: 2 }, writable: true });
        await dispatchAndSettle(video, 'error');
        expect(container.querySelector('[role="status"]')?.textContent).toContain(
            'Network error while loading the video.'
        );

        await dispatchAndSettle(video, 'loadeddata');
        expect(container.querySelector('[role="status"]')).toBeFalsy();
    });

    it('shows an alert when the player elements fail to load', async () => {
        vi.mocked(loadVideoPlayerElements).mockRejectedValueOnce(new Error('Chunk failed'));
        const { findByRole } = render(VideoPlayer, { props: { src: 'test-video.mp4' } });
        expect((await findByRole('alert')).textContent).toContain(
            'Failed to load the video player.'
        );
    });

    it('renders the overlay over the video', async () => {
        const overlay = createRawSnippet(() => ({
            render: () => '<span data-testid="overlay-content"></span>'
        }));
        const { getByTestId } = await renderPlayer({ overlay });
        expect(getByTestId('overlay-content').closest('media-container')).toBeTruthy();
    });

    it('does not render an event bar when no events are given', async () => {
        const { queryByTestId } = await renderPlayer();
        expect(queryByTestId('video-event-timeline')).toBeFalsy();
    });

    it('renders an event bar below the player when events are given', async () => {
        const { getByTestId, getByText } = await renderPlayer({
            durationS: 10,
            events: [jumpEvent]
        });
        expect(getByTestId('video-event-timeline')).toBeTruthy();
        expect(getByText('Jump')).toBeTruthy();
    });

    it('shows the event bar with add and delete buttons in edit mode', async () => {
        const { getByTestId } = await renderPlayer({
            durationS: 10,
            editableEvents: true,
            onEventAdd: () => {},
            onEventDelete: () => {},
            events: [jumpEvent]
        });
        expect(getByTestId('add-event-button')).toBeTruthy();
        expect(getByTestId('delete-event-button')).toBeTruthy();
    });
});
