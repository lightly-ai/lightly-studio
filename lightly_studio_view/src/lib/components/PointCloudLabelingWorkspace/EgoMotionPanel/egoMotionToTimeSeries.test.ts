import { describe, expect, it } from 'vitest';
import type { EgoMotionTickView } from '$lib/api/lightly_studio_local/types.gen';
import { egoMotionToTimeSeries } from './egoMotionToTimeSeries';

const tick = (overrides: Partial<EgoMotionTickView> = {}): EgoMotionTickView => ({
    seq_number: 0,
    speed_mps: null,
    yaw_rate_degrees_per_second: null,
    roll_degrees: 1,
    pitch_degrees: 2,
    height_m: 0.5,
    ...overrides
});

describe('egoMotionToTimeSeries', () => {
    it('puts each value of a tick into its signal', () => {
        const { signals } = egoMotionToTimeSeries([
            tick(),
            tick({ seq_number: 1, speed_mps: 1.5, yaw_rate_degrees_per_second: -20 })
        ]);

        const pointsById = Object.fromEntries(signals.map(({ id, points }) => [id, points]));
        expect(pointsById).toEqual({
            speed: [
                { x: 0, y: null },
                { x: 1, y: 1.5 }
            ],
            yaw_rate: [
                { x: 0, y: null },
                { x: 1, y: -20 }
            ],
            roll: [
                { x: 0, y: 1 },
                { x: 1, y: 1 }
            ],
            pitch: [
                { x: 0, y: 2 },
                { x: 1, y: 2 }
            ],
            height: [
                { x: 0, y: 0.5 },
                { x: 1, y: 0.5 }
            ]
        });
    });

    it('shows roll and pitch in one chart', () => {
        const { signals, groups } = egoMotionToTimeSeries([tick()]);

        expect(groups.map(({ id }) => id)).toEqual(['speed', 'yaw_rate', 'attitude', 'height']);
        expect(signals.filter(({ groupId }) => groupId === 'attitude').map(({ id }) => id)).toEqual(
            ['roll', 'pitch']
        );
        expect(signals.find(({ id }) => id === 'roll')?.unit).toBe('°');
    });
});
