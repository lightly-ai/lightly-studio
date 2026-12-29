import { render, screen } from '@testing-library/svelte';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import PlaybackRateSelect from './PlaybackRateSelect.svelte';

describe('PlaybackRateSelect', () => {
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
