import { describe, expect, it } from 'vitest';
import { mergeAccumulatedFrames } from './mergeAccumulatedFrames';

const frame = (channelId: number, timestampNs: string) => ({
    batch: {
        positions: new Float32Array([channelId, 0, 0]),
        intensities: new Float32Array([1]),
        count: 1
    },
    channelId,
    timestampNs,
    frameId: 'map',
    sourcePointCount: 1,
    bounds: null,
    channels: [{ channelId, timestampNs, frameId: 'map' }]
});

const tickOf = (...pointClouds: ReturnType<typeof frame>[]) => ({ pointClouds, cameraFrames: {} });

describe('mergeAccumulatedFrames current tick', () => {
    it('marks the current tick batches of an accumulated frame', () => {
        const ticks = [tickOf(frame(1, '100')), tickOf(frame(1, '200')), tickOf(frame(1, '300'))];
        const merged = mergeAccumulatedFrames(ticks, undefined, 1);
        expect(merged.currentTickBatches).toEqual([ticks[1].pointClouds[0].batch]);
    });

    it('marks a capture the current tick shares with an earlier tick', () => {
        const ticks = [tickOf(frame(1, '100')), tickOf(frame(1, '100'), frame(1, '200'))];
        const merged = mergeAccumulatedFrames(ticks, undefined, 1);
        expect(merged.currentTickBatches).toEqual([
            ticks[0].pointClouds[0].batch,
            ticks[1].pointClouds[1].batch
        ]);
        expect(merged.currentTickBatches?.[0]).toBe(ticks[0].pointClouds[0].batch);
    });

    it('leaves currentTickBatches out without accumulation', () => {
        const merged = mergeAccumulatedFrames([tickOf(frame(1, '100'))], undefined, 0);
        expect(merged.currentTickBatches).toBeUndefined();
    });
});
