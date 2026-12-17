import { createRawSnippet } from 'svelte';
import { describe, it, expect, onTestFinished, vi } from 'vitest';
import { render, within } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import VideoPlayer from './VideoPlayer.svelte';
import { VideoPlayer as ExportedVideoPlayer } from '.';
import VideoPlayerPortalHarness from './VideoPlayerPortalHarness.svelte';

describe('VideoPlayer', () => {
    it('is exported for use outside this folder', () => {
        const { container } = render(ExportedVideoPlayer, { props: { src: 'a.mp4' } });
        expect(container.querySelector('video')).toBeTruthy();
    });

    it('starts with sound when videoProps asks for it', () => {
        const { container, getByRole } = render(VideoPlayer, {
            props: { src: 'a.mp4', videoProps: { muted: false } }
        });
        expect(container.querySelector('video')!.muted).toBe(false);
        expect(getByRole('button', { name: /^mute/i })).toBeInTheDocument();
    });

    it('should render video element', () => {
        const { container } = render(VideoPlayer, { props: { src: 'test-video.mp4' } });
        const video = container.querySelector('video');
        expect(video).toBeTruthy();
    });

    it('should render video as muted by default', () => {
        const { container } = render(VideoPlayer, { props: { src: 'test-video.mp4' } });
        const video = container.querySelector('video') as HTMLVideoElement;
        expect(video?.muted).toBe(true);
    });

    it('should render with preload metadata attribute by default', () => {
        const { container } = render(VideoPlayer, { props: { src: 'test-video.mp4' } });
        const video = container.querySelector('video');
        expect(video?.getAttribute('preload')).toBe('metadata');
    });

    it('should not show native controls by default', () => {
        const { container } = render(VideoPlayer, { props: { src: 'test-video.mp4' } });
        const video = container.querySelector('video');
        expect(video?.hasAttribute('controls')).toBe(false);
    });

    it('should force native controls off even when videoProps requests them', () => {
        const { container } = render(VideoPlayer, {
            props: { src: 'test-video.mp4', videoProps: { controls: true } }
        });
        const video = container.querySelector('video');
        expect(video?.hasAttribute('controls')).toBe(false);
    });

    it('should apply custom className via videoProps', () => {
        const { container } = render(VideoPlayer, {
            props: { src: 'test-video.mp4', videoProps: { class: 'custom-video-class' } }
        });
        const video = container.querySelector('video');
        expect(video?.className).toContain('custom-video-class');
    });

    it('should have playsinline attribute by default', () => {
        const { container } = render(VideoPlayer, { props: { src: 'test-video.mp4' } });
        const video = container.querySelector('video');
        expect(video?.hasAttribute('playsinline')).toBe(true);
    });

    it('should display error message when video fails to load', async () => {
        const { container } = render(VideoPlayer, { props: { src: 'test-video.mp4' } });
        const video = container.querySelector('video') as HTMLVideoElement;

        // Wait for effect to run
        await new Promise((resolve) => setTimeout(resolve, 0));

        // Mock error
        Object.defineProperty(video, 'error', {
            value: { code: 2 },
            writable: true
        });

        video.dispatchEvent(new Event('error'));

        // Wait for state update
        await new Promise((resolve) => setTimeout(resolve, 0));

        const errorMessage = container.querySelector('[role="status"]');
        expect(errorMessage).toBeTruthy();
        expect(errorMessage?.textContent).toContain('Network error while loading the video.');
    });

    it('should clear error message when video loads successfully', async () => {
        const { container } = render(VideoPlayer, { props: { src: 'test-video.mp4' } });
        const video = container.querySelector('video') as HTMLVideoElement;

        // Wait for effect to run
        await new Promise((resolve) => setTimeout(resolve, 0));

        // Trigger error
        Object.defineProperty(video, 'error', {
            value: { code: 3 },
            writable: true
        });
        video.dispatchEvent(new Event('error'));

        // Wait for state update
        await new Promise((resolve) => setTimeout(resolve, 0));

        let errorMessage = container.querySelector('[role="status"]');
        expect(errorMessage).toBeTruthy();

        // Trigger loadeddata
        video.dispatchEvent(new Event('loadeddata'));

        // Wait for state update
        await new Promise((resolve) => setTimeout(resolve, 0));

        errorMessage = container.querySelector('[role="status"]');
        expect(errorMessage).toBeFalsy();
    });

    it('should support unmuted video', () => {
        const { container } = render(VideoPlayer, {
            props: { src: 'test-video.mp4', videoProps: { muted: false } }
        });
        const video = container.querySelector('video') as HTMLVideoElement;
        expect(video?.muted).toBe(false);
    });

    it('should support different preload options', () => {
        const { container } = render(VideoPlayer, {
            props: { src: 'test-video.mp4', videoProps: { preload: 'auto' } }
        });
        const video = container.querySelector('video');
        expect(video?.getAttribute('preload')).toBe('auto');
    });

    it('should render the custom control bar', () => {
        const { getByRole, getByLabelText } = render(VideoPlayer, {
            props: { src: 'test-video.mp4' }
        });
        expect(getByRole('slider')).toBeTruthy();
        expect(getByLabelText('Play')).toBeTruthy();
    });

    it('renders the speed menu in the parent portal target outside full screen', async () => {
        // bits-ui Select uses pointer-capture APIs that jsdom does not implement.
        Element.prototype.hasPointerCapture = vi.fn(() => false);
        Element.prototype.setPointerCapture = vi.fn();
        Element.prototype.releasePointerCapture = vi.fn();
        const portalTarget = document.createElement('div');
        document.body.appendChild(portalTarget);
        const user = userEvent.setup();
        const { getByLabelText } = render(VideoPlayerPortalHarness, { props: { portalTarget } });

        await user.click(getByLabelText('Playback speed'));

        expect(await within(portalTarget).findByRole('option', { name: '1.5×' })).toBeTruthy();
        portalTarget.remove();
    });

    it('should not render an event bar when no events are given', () => {
        const { queryByTestId } = render(VideoPlayer, { props: { src: 'test-video.mp4' } });
        expect(queryByTestId('video-event-timeline')).toBeFalsy();
    });

    it('should render an event bar in the controls when events are given', () => {
        const { getByTestId, getByText } = render(VideoPlayer, {
            props: {
                src: 'test-video.mp4',
                durationS: 10,
                events: [
                    {
                        id: 'e1',
                        annotationCollectionId: 'coll-1',
                        label: 'Jump',
                        startTimeS: 2,
                        endTimeS: 4,
                        color: 'rgba(10, 20, 30, 0.7)',
                        contrastColor: 'rgba(245, 235, 225, 0.7)'
                    }
                ]
            }
        });

        expect(getByTestId('video-event-timeline')).toBeTruthy();
        expect(getByText('Jump')).toBeTruthy();
    });

    it('shows the event bar with an add button in edit mode even without events', () => {
        const { getByTestId } = render(VideoPlayer, {
            props: {
                src: 'test-video.mp4',
                durationS: 10,
                editableEvents: true,
                onEventAdd: () => {}
            }
        });

        expect(getByTestId('video-event-timeline')).toBeTruthy();
        expect(getByTestId('add-event-button')).toBeTruthy();
    });

    it('renders a delete affordance on events in edit mode', () => {
        const { getByTestId } = render(VideoPlayer, {
            props: {
                src: 'test-video.mp4',
                durationS: 10,
                editableEvents: true,
                onEventDelete: () => {},
                events: [
                    {
                        id: 'e1',
                        annotationCollectionId: 'coll-1',
                        label: 'Jump',
                        startTimeS: 2,
                        endTimeS: 4,
                        color: 'rgba(10, 20, 30, 0.7)',
                        contrastColor: 'rgba(245, 235, 225, 0.7)'
                    }
                ]
            }
        });

        expect(getByTestId('delete-event-button')).toBeTruthy();
    });

    it('keeps the overlay inside the element that goes fullscreen', async () => {
        const fullscreenTargets: Element[] = [];
        // jsdom has no Fullscreen API, so record the element that requests it.
        HTMLElement.prototype.requestFullscreen = async function (this: HTMLElement) {
            fullscreenTargets.push(this);
        };
        onTestFinished(() => {
            delete (HTMLElement.prototype as Partial<HTMLElement>).requestFullscreen;
        });
        const overlay = createRawSnippet(() => ({
            render: () => '<div data-testid="video-overlay"></div>'
        }));
        const { getByRole, getByTestId } = render(VideoPlayer, {
            props: { src: 'test-video.mp4', overlay }
        });

        await userEvent.click(getByRole('button', { name: 'Full screen' }));

        expect(fullscreenTargets).toHaveLength(1);
        expect(fullscreenTargets[0]).toContainElement(getByTestId('video-overlay'));
    });
});
