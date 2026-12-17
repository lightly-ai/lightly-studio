import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import PlaybackRateSelect from './PlaybackRateSelect.svelte';

describe('PlaybackRateSelect', () => {
    beforeAll(() => {
        // bits-ui Select uses pointer-capture APIs that jsdom does not implement.
        Element.prototype.hasPointerCapture = vi.fn(() => false);
        Element.prototype.setPointerCapture = vi.fn();
        Element.prototype.releasePointerCapture = vi.fn();
    });

    it('shows the current rate and reports the chosen rate as a number', async () => {
        const onPlaybackRateChange = vi.fn();
        const user = userEvent.setup();
        render(PlaybackRateSelect, { props: { playbackRate: 1, onPlaybackRateChange } });

        const trigger = screen.getByLabelText('Playback speed');
        expect(trigger).toHaveTextContent('1×');

        await user.click(trigger);
        await user.click(await screen.findByRole('option', { name: '1.5×' }));
        expect(onPlaybackRateChange).toHaveBeenCalledWith(1.5);
    });
});
