import { fireEvent, render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import TrackQualityPanel from './TrackQualityPanel.svelte';
import { stubPlot } from './TimeSeriesPlotStub.svelte';
import type { TrackQualitySelection } from './selectTrackQuality';
import { createQuality, createTrack, createWarning } from './trackQualityFixtures';

vi.mock('$lib/components/TimeSeriesPlot', async () => ({
    TimeSeriesPlot: (await import('./TimeSeriesPlotStub.svelte')).default
}));

function trackSelection(
    quality = createQuality({
        warnings: [
            createWarning(),
            createWarning({ rule: 'gap', seq_number: 5, end_seq_number: 9, value: 5 })
        ]
    })
): TrackQualitySelection {
    return { kind: 'track', track: createTrack(), quality };
}

function renderPanel(
    selection: TrackQualitySelection,
    { isLoading = false, isError = false } = {}
) {
    const props = {
        selection,
        currentSeqNumber: 2,
        isLoading,
        isError,
        dock: 'bottom' as const,
        onDockChange: vi.fn(),
        onHide: vi.fn(),
        onSelectTick: vi.fn(),
        onSelectAnnotation: vi.fn()
    };
    render(TrackQualityPanel, props);
    return props;
}

describe('TrackQualityPanel', () => {
    it.each([
        [{ kind: 'none' }, 'Select a cuboid to see its track.'],
        [{ kind: 'untracked' }, 'The selected cuboid is not part of a track.'],
        [
            trackSelection(createQuality({ speeds: [] })),
            'This track has no drawn cuboids to compare.'
        ],
        [
            { kind: 'track', track: createTrack(), quality: undefined },
            'Track quality is not available yet.'
        ]
    ] as [TrackQualitySelection, string][])('shows an empty message', (selection, message) => {
        renderPanel(selection);
        expect(screen.getByText(message)).toBeInTheDocument();
    });

    it('shows a loading message while the request is pending', () => {
        renderPanel(
            { kind: 'track', track: createTrack(), quality: undefined },
            { isLoading: true }
        );
        expect(screen.getByText('Loading track quality…')).toBeInTheDocument();
        expect(screen.queryByText(/no drawn cuboids/)).not.toBeInTheDocument();
    });

    it('shows an error message when the request fails', () => {
        renderPanel({ kind: 'track', track: createTrack(), quality: undefined }, { isError: true });
        expect(screen.getByText('Could not load track quality.')).toBeInTheDocument();
        expect(screen.queryByText(/no drawn cuboids/)).not.toBeInTheDocument();
    });

    it('shows the plot title with the annotation source and the warning count', () => {
        renderPanel(trackSelection());
        expect(screen.getByText('car · Track 7 · Predictions · 2 warnings')).toBeInTheDocument();
    });

    it('shows the sensor frame note without a world frame', () => {
        renderPanel(trackSelection(createQuality({ in_world_frame: false })));
        expect(screen.getByText('Speed is relative to the sensor.')).toBeInTheDocument();
    });

    it('hides the panel with the X', async () => {
        const { onHide } = renderPanel({ kind: 'none' });
        await fireEvent.click(screen.getByRole('button', { name: 'Hide track quality' }));
        expect(onHide).toHaveBeenCalledOnce();
    });

    it('moves the panel to the right from the bottom', async () => {
        const { onDockChange } = renderPanel({ kind: 'none' });
        await fireEvent.click(
            screen.getByRole('button', { name: 'Show track quality on the right' })
        );
        expect(onDockChange).toHaveBeenCalledWith('right');
    });

    it('selects the tick and then the annotation of a clicked marker', () => {
        const { onSelectTick, onSelectAnnotation } = renderPanel(trackSelection());
        stubPlot.props!.onMarkerClick!({ id: 'speed_spike:3', x: 3, label: 'Speed jump' });
        expect(onSelectTick).toHaveBeenCalledWith(3);
        expect(onSelectAnnotation).toHaveBeenCalledWith('a-pred-3');
        expect(onSelectTick.mock.invocationCallOrder[0]).toBeLessThan(
            onSelectAnnotation.mock.invocationCallOrder[0]
        );
    });

    it('selects only the tick of a clicked gap', () => {
        const { onSelectTick, onSelectAnnotation } = renderPanel(trackSelection());
        stubPlot.props!.onMarkerClick!({ id: 'gap:5', x: 5, xEnd: 9, label: 'Gap of 5 frames' });
        expect(onSelectTick).toHaveBeenCalledWith(5);
        expect(onSelectAnnotation).not.toHaveBeenCalled();
    });

    it('selects the tick of a plain click and follows the current tick', () => {
        const { onSelectTick } = renderPanel(trackSelection());
        stubPlot.props!.onXClick!(4);
        expect(onSelectTick).toHaveBeenCalledWith(4);
        expect(stubPlot.props!.cursorX).toBe(2);
        expect(stubPlot.props!.formatX!(2)).toBe('Frame 3');
    });
});
