/** One sample of a signal. A `null` value breaks the line. */
export type TimeSeriesPoint = { x: number; y: number | null };

/** A named sequence of points. Signals with the same `groupId` share one chart. */
export type TimeSeriesSignal = {
    id: string;
    label: string;
    unit?: string;
    groupId?: string;
    points: TimeSeriesPoint[];
    /** Drawn as a dashed line in the color of the signal. */
    threshold?: number;
};

/** The title and the y unit of the chart that shows the signals of the group. */
export type TimeSeriesGroup = { id: string; label: string; unit?: string };

/**
 * A point of interest. With `xEnd`, a band across every chart. With `signalId`, a point on the
 * line of that signal. Without both, a vertical line on every chart.
 *
 * A marker whose signal has a `null` y at `x`, or no point at `x`, is a vertical line on the
 * chart of that signal. A point marker with an unknown `signalId` is ignored.
 */
export type TimeSeriesMarker = {
    id: string;
    x: number;
    xEnd?: number;
    signalId?: string;
    label: string;
    severity?: 'warning' | 'error';
};
