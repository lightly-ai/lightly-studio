import { describe, it, expect, vi } from 'vitest';
import { render, fireEvent, screen } from '@testing-library/svelte';
import VolumeControl from './VolumeControl.svelte';

const defaultProps = {
    volume: 0.5,
    isMuted: false,
    onVolumeChange: vi.fn(),
    onToggleMute: vi.fn(),
    buttonClass: ''
};

describe('VolumeControl', () => {
    it('shows the volume and mutes on click', async () => {
        const onToggleMute = vi.fn();
        render(VolumeControl, { props: { ...defaultProps, onToggleMute } });

        expect(screen.getByRole('slider', { name: 'Volume' })).toHaveAttribute(
            'aria-valuenow',
            '0.5'
        );
        await fireEvent.click(screen.getByLabelText('Mute'));
        expect(onToggleMute).toHaveBeenCalledOnce();
    });

    it('shows volume 0 and an unmute button while muted', () => {
        render(VolumeControl, { props: { ...defaultProps, isMuted: true } });

        expect(screen.getByLabelText('Unmute')).toBeInTheDocument();
        expect(screen.getByRole('slider', { name: 'Volume' })).toHaveAttribute(
            'aria-valuenow',
            '0'
        );
    });

    it('changes the volume with the arrow keys and keeps them from other shortcuts', async () => {
        const onVolumeChange = vi.fn();
        render(VolumeControl, { props: { ...defaultProps, onVolumeChange } });

        // fireEvent returns false when a handler called preventDefault.
        const isNotPrevented = await fireEvent.keyDown(
            screen.getByRole('slider', { name: 'Volume' }),
            { key: 'ArrowRight' }
        );
        expect(isNotPrevented).toBe(false);
        expect(onVolumeChange).toHaveBeenCalledWith(0.55);
    });
});
