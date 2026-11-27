import type {
    SequenceTrackView,
    TrackQualityTickView,
    TrackQualityView,
    TrackQualityWarningView
} from '$lib/api/lightly_studio_local/types.gen';

export function createTrack(
    overrides: Partial<SequenceTrackView> & { annotationIds?: string[] } = {}
): SequenceTrackView {
    const { annotationIds = ['a-pred-0', 'a-pred-1', 'a-pred-2', 'a-pred-3'], ...rest } = overrides;
    return {
        object_track_id: 't1',
        object_track_number: 7,
        annotation_source_id: 'pred',
        annotation_source_name: 'Predictions',
        annotation_label_name: 'car',
        annotations: annotationIds.map((annotationId, seqNumber) => ({
            seq_number: seqNumber,
            annotation_id: annotationId,
            annotation_source_id: 'pred',
            frame_id: `f${seqNumber}`,
            interpolated: false
        })),
        ...rest
    };
}

export function createTick(
    seqNumber: number,
    overrides: Partial<TrackQualityTickView> = {}
): TrackQualityTickView {
    return {
        seq_number: seqNumber,
        annotation_id: `a-pred-${seqNumber}`,
        speed_mps: 10,
        size_change_percent: 1,
        heading_change_degrees: 2,
        ...overrides
    };
}

export function createQuality(
    overrides: Partial<TrackQualityView> & { speeds?: (number | null)[] } = {}
): TrackQualityView {
    const { speeds = [10, 10, 10, 40], ...rest } = overrides;
    return {
        object_track_id: 't1',
        annotation_source_id: 'pred',
        in_world_frame: true,
        values: speeds.map((speed, seqNumber) => createTick(seqNumber, { speed_mps: speed })),
        warnings: [],
        ...rest
    };
}

export function createWarning(
    overrides: Partial<TrackQualityWarningView> = {}
): TrackQualityWarningView {
    return { rule: 'speed_spike', seq_number: 3, end_seq_number: 3, value: 40, ...overrides };
}
