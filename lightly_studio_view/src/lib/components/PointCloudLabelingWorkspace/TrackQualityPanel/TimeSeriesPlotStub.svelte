<script lang="ts" module>
    import type { TimeSeriesMarker } from '$lib/components/TimeSeriesPlot';

    export type StubPlotProps = {
        title: string;
        cursorX?: number;
        formatX?: (x: number) => string;
        onMarkerClick?: (marker: TimeSeriesMarker) => void;
        onXClick?: (x: number) => void;
    };

    /** The props of the last rendered stub, so tests can call its callbacks. */
    export const stubPlot: { props: StubPlotProps | undefined } = { props: undefined };
</script>

<script lang="ts">
    const props: StubPlotProps = $props();
    $effect.pre(() => {
        stubPlot.props = props;
    });
</script>

<h3>{props.title}</h3>
