import type { EgoMotionTickView } from '$lib/api/lightly_studio_local/types.gen';
import type { TimeSeriesGroup, TimeSeriesSignal } from '$lib/components/TimeSeriesPlot';

type SignalId = 'speed' | 'yaw_rate' | 'roll' | 'pitch' | 'height';

type SignalDefinition = {
    id: SignalId;
    label: string;
    groupId: string;
    getValue: (tick: EgoMotionTickView) => number | null;
};

const GROUPS: TimeSeriesGroup[] = [
    { id: 'speed', label: 'Speed', unit: 'm/s' },
    { id: 'yaw_rate', label: 'Yaw rate', unit: '°/s' },
    { id: 'attitude', label: 'Roll and pitch', unit: '°' },
    { id: 'height', label: 'Height', unit: 'm' }
];

const SIGNALS: SignalDefinition[] = [
    { id: 'speed', label: 'Speed', groupId: 'speed', getValue: (tick) => tick.speed_mps },
    {
        id: 'yaw_rate',
        label: 'Yaw rate',
        groupId: 'yaw_rate',
        getValue: (tick) => tick.yaw_rate_degrees_per_second
    },
    { id: 'roll', label: 'Roll', groupId: 'attitude', getValue: (tick) => tick.roll_degrees },
    { id: 'pitch', label: 'Pitch', groupId: 'attitude', getValue: (tick) => tick.pitch_degrees },
    { id: 'height', label: 'Height', groupId: 'height', getValue: (tick) => tick.height_m }
];

const UNIT_BY_GROUP_ID = new Map(GROUPS.map((group) => [group.id, group.unit]));

/** Converts the per-tick ego motion values into the signals and groups of a plot. */
export function egoMotionToTimeSeries(values: EgoMotionTickView[]): {
    signals: TimeSeriesSignal[];
    groups: TimeSeriesGroup[];
} {
    const signals = SIGNALS.map(({ id, label, groupId, getValue }) => ({
        id,
        label,
        unit: UNIT_BY_GROUP_ID.get(groupId),
        groupId,
        points: values.map((tick) => ({ x: tick.seq_number, y: getValue(tick) }))
    }));
    return { signals, groups: GROUPS };
}
