import type {
    SequenceTrackView,
    TrackQualityView,
    TrackQualityWarningRule,
    TrackQualityWarningView
} from '$lib/api/lightly_studio_local/types.gen';
import type {
    TimeSeriesGroup,
    TimeSeriesMarker,
    TimeSeriesSignal
} from '$lib/components/TimeSeriesPlot';

/** Mirrors the thresholds of the backend warnings. */
export const TRACK_QUALITY_THRESHOLDS = {
    medianFactor: 3,
    minValuesForMedian: 3,
    speedFloorMps: 2,
    sizeChangeFloorPercent: 10,
    headingFlipDegrees: 150
};

export type TrackQualityTarget = { seqNumber: number; annotationId: string | null };

type SignalId = 'speed' | 'size_change' | 'heading_change';

const SIGNAL_LABELS: Record<SignalId, { label: string; unit: string }> = {
    speed: { label: 'Speed', unit: 'm/s' },
    size_change: { label: 'Size change', unit: '%' },
    heading_change: { label: 'Heading change', unit: '°' }
};
const SIGNAL_IDS = Object.keys(SIGNAL_LABELS) as SignalId[];

const MARKER_SIGNAL_IDS: Record<TrackQualityWarningRule, SignalId | undefined> = {
    speed_spike: 'speed',
    size_change: 'size_change',
    heading_flip: 'heading_change',
    heading_spike: 'heading_change',
    gap: undefined
};

function median(values: number[]): number {
    const sorted = [...values].sort((a, b) => a - b);
    const middle = Math.floor(sorted.length / 2);
    return sorted.length % 2 === 1 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function getMedianThreshold(
    values: (number | null)[],
    getFloor: (medianValue: number) => number
): number | undefined {
    const measured = values.filter((value): value is number => value !== null);
    if (measured.length < TRACK_QUALITY_THRESHOLDS.minValuesForMedian) return undefined;
    const medianValue = median(measured);
    return Math.max(TRACK_QUALITY_THRESHOLDS.medianFactor * medianValue, getFloor(medianValue));
}

function getMarkerLabel(warning: TrackQualityWarningView): string {
    switch (warning.rule) {
        case 'speed_spike':
            return 'Speed jump';
        case 'size_change':
            return 'Size change';
        case 'heading_flip':
            return 'Heading flip';
        case 'heading_spike':
            return 'Heading jump';
        case 'gap':
            return `Gap of ${warning.value} frames`;
    }
}

function toMarker(warning: TrackQualityWarningView): TimeSeriesMarker {
    const isGap = warning.rule === 'gap';
    return {
        id: `${warning.rule}:${warning.seq_number}`,
        x: warning.seq_number,
        ...(isGap ? { xEnd: warning.end_seq_number } : {}),
        signalId: MARKER_SIGNAL_IDS[warning.rule],
        label: getMarkerLabel(warning),
        severity: 'error'
    };
}

function toTarget(track: SequenceTrackView, warning: TrackQualityWarningView): TrackQualityTarget {
    if (warning.rule === 'gap') return { seqNumber: warning.seq_number, annotationId: null };
    const annotation = track.annotations.find(
        (candidate) => candidate.seq_number === warning.seq_number
    );
    return { seqNumber: warning.seq_number, annotationId: annotation?.annotation_id ?? null };
}

/** Converts the values and warnings of a track into signals, groups and markers of a plot. */
export function trackQualityToTimeSeries({
    track,
    quality
}: {
    track: SequenceTrackView;
    quality: TrackQualityView;
}): {
    signals: TimeSeriesSignal[];
    groups: TimeSeriesGroup[];
    markers: TimeSeriesMarker[];
    targets: Map<string, TrackQualityTarget>;
} {
    const values: Record<SignalId, (number | null)[]> = {
        speed: quality.values.map((tick) => tick.speed_mps),
        size_change: quality.values.map((tick) => tick.size_change_percent),
        heading_change: quality.values.map((tick) => tick.heading_change_degrees)
    };
    const thresholds: Record<SignalId, number | undefined> = {
        speed: getMedianThreshold(
            values.speed,
            (medianValue) => medianValue + TRACK_QUALITY_THRESHOLDS.speedFloorMps
        ),
        size_change: getMedianThreshold(
            values.size_change,
            () => TRACK_QUALITY_THRESHOLDS.sizeChangeFloorPercent
        ),
        heading_change: TRACK_QUALITY_THRESHOLDS.headingFlipDegrees
    };
    const signals = SIGNAL_IDS.map((id) => ({
        id,
        ...SIGNAL_LABELS[id],
        groupId: id,
        points: quality.values.map((tick, index) => ({ x: tick.seq_number, y: values[id][index] })),
        threshold: thresholds[id]
    }));
    const groups = SIGNAL_IDS.map((id) => ({ id, ...SIGNAL_LABELS[id] }));
    const markers = quality.warnings.map(toMarker);
    const targets = new Map(
        quality.warnings.map((warning, index) => [markers[index].id, toTarget(track, warning)])
    );
    return { signals, groups, markers, targets };
}
