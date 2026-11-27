import { render, screen } from '@testing-library/svelte';
import { describe, expect, it, vi } from 'vitest';
import TimeSeriesPlot from './TimeSeriesPlot.svelte';
import type { TimeSeriesMarker, TimeSeriesSignal } from './types';

type ChartClickHandler = (params: { data?: unknown }) => void;
type CanvasPointerHandler = (event: { offsetX: number; offsetY: number }) => void;

const echartsMock = vi.hoisted(() => {
    let chartClickHandler: ChartClickHandler | undefined;
    const canvasHandlers = new Map<string, CanvasPointerHandler>();
    const instance = {
        setOption: vi.fn(),
        resize: vi.fn(),
        dispose: vi.fn(),
        containPixel: vi.fn(() => true),
        convertFromPixel: vi.fn(() => [1.4, 0]),
        on: vi.fn((event: string, handler: ChartClickHandler) => {
            if (event === 'click') chartClickHandler = handler;
        }),
        getZr: () => ({
            on: vi.fn((event: string, handler: CanvasPointerHandler) => {
                canvasHandlers.set(event, handler);
            })
        })
    };
    return {
        init: vi.fn(() => instance),
        clickChart: (params: { data?: unknown }) => chartClickHandler?.(params),
        pressCanvas: (offsetX: number) =>
            canvasHandlers.get('mousedown')?.({ offsetX, offsetY: 10 }),
        clickCanvas: (offsetX = 10) => canvasHandlers.get('click')?.({ offsetX, offsetY: 10 })
    };
});

vi.mock('echarts/core', () => ({
    init: echartsMock.init,
    use: vi.fn()
}));
vi.mock('echarts/charts', () => ({ LineChart: {}, ScatterChart: {} }));
vi.mock('echarts/components', () => ({
    DataZoomInsideComponent: {},
    GridComponent: {},
    LegendComponent: {},
    MarkAreaComponent: {},
    MarkLineComponent: {},
    TitleComponent: {},
    TooltipComponent: {}
}));
vi.mock('echarts/renderers', () => ({ CanvasRenderer: {} }));

if (typeof globalThis.ResizeObserver === 'undefined') {
    globalThis.ResizeObserver = class {
        observe() {}
        unobserve() {}
        disconnect() {}
    } as unknown as typeof ResizeObserver;
}

const signals: TimeSeriesSignal[] = [
    {
        id: 'speed',
        label: 'Speed',
        points: [
            { x: 0, y: 1 },
            { x: 1, y: 2 },
            { x: 2, y: 3 }
        ]
    }
];
const marker: TimeSeriesMarker = { id: 'm1', x: 1, signalId: 'speed', label: 'Spike' };
const defaultProps = { title: 'Track quality', signals, markers: [marker] };

describe('TimeSeriesPlot', () => {
    it('renders the title', () => {
        render(TimeSeriesPlot, { props: defaultProps });

        expect(screen.getByText('Track quality')).toBeInTheDocument();
        expect(screen.queryByText('No data')).not.toBeInTheDocument();
    });

    it('renders "No data" for no signals', () => {
        render(TimeSeriesPlot, { props: { ...defaultProps, signals: [] } });

        expect(screen.getByText('No data')).toBeInTheDocument();
    });

    it('calls onMarkerClick with the clicked marker', () => {
        const onMarkerClick = vi.fn();
        const onXClick = vi.fn();
        render(TimeSeriesPlot, { props: { ...defaultProps, onMarkerClick, onXClick } });

        echartsMock.clickChart({ data: { value: [1, 2], markerId: 'm1' } });
        echartsMock.clickCanvas();

        expect(onMarkerClick).toHaveBeenCalledWith(marker);
        expect(onXClick).not.toHaveBeenCalled();
    });

    it('calls onXClick with the nearest x of the data on a click in a chart', () => {
        const onXClick = vi.fn();
        render(TimeSeriesPlot, { props: { ...defaultProps, onXClick } });

        echartsMock.pressCanvas(10);
        echartsMock.clickCanvas(10);

        expect(onXClick).toHaveBeenCalledWith(1);
    });

    it('does not call onXClick after a drag in a chart', () => {
        const onXClick = vi.fn();
        render(TimeSeriesPlot, { props: { ...defaultProps, onXClick } });

        echartsMock.pressCanvas(10);
        echartsMock.clickCanvas(60);

        expect(onXClick).not.toHaveBeenCalled();
    });
});
