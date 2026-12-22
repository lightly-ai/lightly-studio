import { describe, expect, it } from 'vitest';
import type { CloudPointFrame } from '#lib/hooks/useCloudPointFrame/types.d.ts';
import { getCurrentTickPoints } from './currentTickPoints';

const batchOf = (count: number) => ({
    positions: new Float32Array(count * 3),
    intensities: new Float32Array(count),
    count
});

const frameOf = (
    batch: CloudPointFrame['batch'],
    currentTickBatches?: CloudPointFrame['batch'][]
) => ({
    batch,
    channelId: 1,
    timestampNs: '100',
    frameId: 'map',
    sourcePointCount: batch.count,
    bounds: null,
    channels: [],
    currentTickBatches
});

describe('getCurrentTickPoints', () => {
    it('returns the frame batch when nothing accumulates', () => {
        const batch = batchOf(4);
        expect(getCurrentTickPoints(frameOf(batch))).toBe(batch);
    });

    it('packs the current tick batches without segments', () => {
        const points = getCurrentTickPoints(frameOf(batchOf(9), [batchOf(2), batchOf(3)]));
        expect(points.count).toBe(5);
        expect(points.segments).toBeUndefined();
    });
});
