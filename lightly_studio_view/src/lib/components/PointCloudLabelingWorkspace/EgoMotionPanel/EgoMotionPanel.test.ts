import { fireEvent, render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import type { EgoMotionView } from '$lib/api/lightly_studio_local/types.gen';
import EgoMotionPanel from './EgoMotionPanel.svelte';
import { stubPlot } from '../TrackQualityPanel/TimeSeriesPlotStub.svelte';

vi.mock('$lib/components/TimeSeriesPlot', async () => ({
    TimeSeriesPlot: (await import('../TrackQualityPanel/TimeSeriesPlotStub.svelte')).default
}));

const egoMotion: EgoMotionView = {
    ego_frame_id: 'base',
    world_frame_id: 'odom',
    values: [
        {
            seq_number: 0,
            speed_mps: null,
            yaw_rate_degrees_per_second: null,
            roll_degrees: 0,
            pitch_degrees: 0,
            height_m: 0.1
        }
    ]
};

function renderPanel({
    data = egoMotion as EgoMotionView | undefined,
    isLoading = false,
    isError = false
} = {}) {
    const props = {
        egoMotion: data,
        currentSeqNumber: 2,
        isLoading,
        isError,
        dock: 'bottom' as const,
        onDockChange: vi.fn(),
        onHide: vi.fn(),
        onSelectTick: vi.fn()
    };
    render(EgoMotionPanel, props);
    return props;
}

describe('EgoMotionPanel', () => {
    it('plots the motion of the ego frame in the world frame', () => {
        renderPanel();

        expect(screen.getByRole('heading', { name: 'base in odom' })).toBeInTheDocument();
        expect(stubPlot.props?.cursorX).toBe(2);
        expect(stubPlot.props?.formatX?.(0)).toBe('Frame 1');
    });

    it('jumps to the clicked tick', () => {
        const props = renderPanel();

        stubPlot.props?.onXClick?.(4);

        expect(props.onSelectTick).toHaveBeenCalledWith(4);
    });

    it.each([
        [{ isLoading: true, data: undefined }, 'Loading ego motion…'],
        [{ isError: true, data: undefined }, 'Could not load ego motion.'],
        [
            { data: { ego_frame_id: null, world_frame_id: null, values: [] } },
            'This sequence has no transforms of a moving frame.'
        ]
    ])('shows an empty message: %o', (options, message) => {
        renderPanel(options);

        expect(screen.getByText(message)).toBeInTheDocument();
    });

    it('hides the panel with the X', async () => {
        const props = renderPanel();

        await fireEvent.click(screen.getByRole('button', { name: 'Hide ego motion' }));

        expect(props.onHide).toHaveBeenCalledOnce();
    });
});
