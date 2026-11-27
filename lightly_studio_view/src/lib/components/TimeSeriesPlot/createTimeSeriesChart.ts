import * as echarts from 'echarts/core';
import { LineChart, ScatterChart } from 'echarts/charts';
import {
    DataZoomInsideComponent,
    GridComponent,
    LegendComponent,
    MarkAreaComponent,
    MarkLineComponent,
    TitleComponent,
    TooltipComponent
} from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';

echarts.use([
    LineChart,
    ScatterChart,
    DataZoomInsideComponent,
    GridComponent,
    LegendComponent,
    MarkAreaComponent,
    MarkLineComponent,
    TitleComponent,
    TooltipComponent,
    CanvasRenderer
]);

const REPLACED_COMPONENTS = ['title', 'legend', 'grid', 'xAxis', 'yAxis', 'series'];
// A pointer that moves farther than this between mousedown and click pans the zoom.
const DRAG_THRESHOLD_PX = 4;

interface CreateTimeSeriesChartOptions {
    /** Element the chart mounts into; also observed for resizes. */
    container: HTMLDivElement;
    /** Current number of charts (grids), read lazily so it tracks data changes. */
    getChartCount: () => number;
    /** Called with the `markerId` of a clicked marker item. */
    onMarkerClick: (markerId: string) => void;
    /** Called with the x value of a click in a chart that does not hit a marker. */
    onXClick: (x: number) => void;
}

interface TimeSeriesChartSetup {
    /** The initialized ECharts instance, for pushing options via `setOption`. */
    chart: echarts.ECharts;
    /** Tears down the resize observer and the chart instance. */
    destroy: () => void;
}

/** The subset of a zrender pointer event that the click handlers read. */
interface CanvasPointerEvent {
    offsetX: number;
    offsetY: number;
}

export function createTimeSeriesChart(options: CreateTimeSeriesChartOptions): TimeSeriesChartSetup {
    const chart = echarts.init(options.container, null, { renderer: 'canvas' });
    setupClickListeners(chart, options);
    const resizeObserver = new ResizeObserver(() => chart.resize());
    resizeObserver.observe(options.container);

    return {
        chart,
        destroy: () => {
            resizeObserver.disconnect();
            chart.dispose();
        }
    };
}

function setupClickListeners(chart: echarts.ECharts, options: CreateTimeSeriesChartOptions) {
    // ECharts emits its item click from its own canvas click listener, which runs before this
    // canvas listener. The flag keeps a marker click from also counting as a click on the x axis.
    let isMarkerClick = false;
    chart.on('click', (params: { data?: unknown }) => {
        const markerId = readMarkerId(params.data);
        if (markerId === undefined) return;
        isMarkerClick = true;
        options.onMarkerClick(markerId);
    });
    let pressOffsetX = 0;
    let pressOffsetY = 0;
    chart.getZr().on('mousedown', (event: CanvasPointerEvent) => {
        pressOffsetX = event.offsetX;
        pressOffsetY = event.offsetY;
    });
    chart.getZr().on('click', (event: CanvasPointerEvent) => {
        if (isMarkerClick) {
            isMarkerClick = false;
            return;
        }
        const dragDistance = Math.hypot(event.offsetX - pressOffsetX, event.offsetY - pressOffsetY);
        if (dragDistance > DRAG_THRESHOLD_PX) return;
        const x = pixelToX(chart, [event.offsetX, event.offsetY], options.getChartCount());
        if (x !== undefined) options.onXClick(x);
    });
}

function readMarkerId(itemData: unknown): string | undefined {
    if (typeof itemData !== 'object' || itemData === null || !('markerId' in itemData)) {
        return undefined;
    }
    return typeof itemData.markerId === 'string' ? itemData.markerId : undefined;
}

function pixelToX(
    chart: echarts.ECharts,
    pixel: [number, number],
    chartCount: number
): number | undefined {
    for (let gridIndex = 0; gridIndex < chartCount; gridIndex++) {
        if (!chart.containPixel({ gridIndex }, pixel)) continue;
        const [x] = chart.convertFromPixel({ gridIndex }, pixel) as number[];
        return x;
    }
    return undefined;
}

/**
 * Replaces the charts, axes and series but merges the zoom, so that the zoom window stays when
 * the cursor or the data changes.
 */
export function setTimeSeriesOption(
    chart: echarts.ECharts,
    option: echarts.EChartsCoreOption
): void {
    chart.setOption(option, { replaceMerge: REPLACED_COMPONENTS });
}
